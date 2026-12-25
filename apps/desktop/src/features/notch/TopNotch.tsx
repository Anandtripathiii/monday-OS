import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { getRendererBridge } from "../../services/ipc";
import { FadeText } from "./FadeText";
import { HintLine } from "./HintLine";
import {
  mayNotchExpand,
  NOTCH_HOVER_DWELL_MS,
  NOTCH_IDLE_HEIGHT,
  NOTCH_IDLE_WIDTH,
  NOTCH_MAX_HEIGHT,
  NOTCH_MAX_WIDTH,
  NOTCH_POST_SESSION_HOLD_MS,
  NOTCH_RETRACT_DELAY_MS,
  trimToNotchViewportText,
  type NotchState,
  type TopNotchVisibilityMode,
} from "./notchMachine";
import { NotchOrb } from "./NotchOrb";
import { NotchShell } from "./NotchShell";
import { useNotchSize } from "./useNotchSize";

export interface NotchPreview {
  id: string;
  summary: string;
  raw_command: string;
}

export interface NotchSolution {
  id: string;
  problem: string;
  solutions: Array<{ id: string; label: string }>;
}

export interface TopNotchProps {
  voiceState: string;
  audioLevel: number;
  speakingLevel: number;
  partialTranscript: string;
  thinkingText: string;
  replyText: string;
  replySeq: number;
  isSpeaking: boolean;
  errorText: string;
  errorSeq: number;
  shortcutAgent?: string;
  visibilityMode?: TopNotchVisibilityMode;
  hasUnread?: boolean;
  hidden?: boolean;
  reducedMotion?: boolean;
  dictationActive?: boolean;
  dictationDoneText?: string;
  preview: NotchPreview | null;
  solution?: NotchSolution | null;
  onSendCommand: (text: string) => Promise<void>;
  onResolvePreview: (action: "confirm" | "edit" | "cancel", edited?: string) => Promise<void>;
  onResolveSolution?: (solutionId: string, optionId: string) => Promise<void>;
}

const POST_REPLY_HOLD_MS = 3000;
const FADE_OUT_MS = 220;
const CONFIRM_TIMEOUT_SEC = 30;

export const TopNotch: React.FC<TopNotchProps> = ({
  voiceState,
  audioLevel,
  speakingLevel,
  partialTranscript,
  thinkingText,
  replyText,
  replySeq,
  isSpeaking,
  errorText,
  errorSeq,
  shortcutAgent,
  visibilityMode = "hover",
  hasUnread = false,
  hidden = false,
  reducedMotion = false,
  dictationActive = false,
  dictationDoneText = "",
  preview,
  solution = null,
  onSendCommand,
  onResolvePreview,
  onResolveSolution,
}) => {
  const [typingOpen, setTypingOpen] = useState(false);
  const [typingText, setTypingText] = useState("");
  const [localThinking, setLocalThinking] = useState(false);
  const [showingReply, setShowingReply] = useState(false);
  const [showingError, setShowingError] = useState(false);
  const [fadingOut, setFadingOut] = useState(false);
  const [activeText, setActiveText] = useState("");
  const [editingConfirm, setEditingConfirm] = useState(false);
  const [confirmDraft, setConfirmDraft] = useState("");
  const [confirmBusy, setConfirmBusy] = useState(false);
  const [confirmSecondsLeft, setConfirmSecondsLeft] = useState(CONFIRM_TIMEOUT_SEC);
  const [timeoutNotice, setTimeoutNotice] = useState("");
  const [hoverRevealed, setHoverRevealed] = useState(false);
  const [postSessionHold, setPostSessionHold] = useState(false);
  const inZoneRef = useRef(false);
  const zoneSourcesRef = useRef({ dom: false, native: false });
  const dwellTimerRef = useRef<number | null>(null);
  const retractTimerRef = useRef<number | null>(null);
  const postSessionTimerRef = useRef<number | null>(null);
  const wasActiveSessionRef = useRef(false);

  const inputRef = useRef<HTMLInputElement | null>(null);
  const editInputRef = useRef<HTMLInputElement | null>(null);
  const measureRef = useRef<HTMLDivElement | null>(null);
  const [measuredDims, setMeasuredDims] = useState({ width: NOTCH_IDLE_WIDTH, height: NOTCH_IDLE_HEIGHT });
  const shrinkTimersRef = useRef<{ hold?: number; clear?: number }>({});
  const lastPreviewIdRef = useRef<string | null>(null);

  const clearShrinkTimers = useCallback(() => {
    if (shrinkTimersRef.current.hold) window.clearTimeout(shrinkTimersRef.current.hold);
    if (shrinkTimersRef.current.clear) window.clearTimeout(shrinkTimersRef.current.clear);
    shrinkTimersRef.current = {};
  }, []);

  // Listen for single-tap Agent shortcut opening the notch typing box without expansion
  useEffect(() => {
    const handleAction = (payload: any) => {
      if (payload?.action === "agent_tap" || payload?.action === "notch_type") {
        clearShrinkTimers();
        setShowingReply(false);
        setShowingError(false);
        setFadingOut(false);
        setTypingOpen(true);
      } else if (payload?.action === "notch_cancel") {
        setTypingOpen(false);
        setTypingText("");
      } else if (payload?.action === "test_reply" && typeof payload?.text === "string") {
        clearShrinkTimers();
        setLocalThinking(false);
        setTypingOpen(false);
        setShowingError(false);
        setTimeoutNotice("");
        setFadingOut(false);
        setActiveText(payload.text.trim());
        setShowingReply(true);
      } else if (payload?.action === "test_clear_reply") {
        clearShrinkTimers();
        setShowingReply(false);
        setShowingError(false);
        setFadingOut(false);
        setActiveText("");
      }
    };
    const offShortcut = getRendererBridge()?.onShortcutAction?.(handleAction);
    const onWinEvt = (ev: Event) => handleAction((ev as CustomEvent).detail);
    window.addEventListener("monday:notch-hotkey", onWinEvt);
    return () => {
      offShortcut?.();
      window.removeEventListener("monday:notch-hotkey", onWinEvt);
    };
  }, [clearShrinkTimers]);

  // Reply trigger: expands ONLY for spoken or text replies
  useEffect(() => {
    if (!replySeq || !replyText.trim()) return;
    clearShrinkTimers();
    setLocalThinking(false);
    setTypingOpen(false);
    setShowingError(false);
    setTimeoutNotice("");
    setFadingOut(false);
    setActiveText(replyText.trim());
    setShowingReply(true);
  }, [replySeq, replyText, clearShrinkTimers]);

  // Also keep expanded while TTS speech is active
  useEffect(() => {
    if (isSpeaking && replyText.trim()) {
      clearShrinkTimers();
      setFadingOut(false);
      setActiveText(replyText.trim());
      setShowingReply(true);
    }
  }, [isSpeaking, replyText, clearShrinkTimers]);

  // Wait 3s AFTER both reply AND speech output finish, then fade out and shrink
  useEffect(() => {
    if (!showingReply || isSpeaking || preview || solution) return;
    clearShrinkTimers();
    shrinkTimersRef.current.hold = window.setTimeout(() => {
      setFadingOut(true);
      shrinkTimersRef.current.clear = window.setTimeout(() => {
        setShowingReply(false);
        setFadingOut(false);
        setActiveText("");
      }, reducedMotion ? 150 : FADE_OUT_MS);
    }, POST_REPLY_HOLD_MS);
    return clearShrinkTimers;
  }, [showingReply, isSpeaking, preview, reducedMotion, clearShrinkTimers]);

  // Error trigger: errors count as a reply and expand identically
  useEffect(() => {
    if (!errorSeq || !errorText.trim()) return;
    clearShrinkTimers();
    setLocalThinking(false);
    setTypingOpen(false);
    setShowingReply(false);
    setFadingOut(false);
    setActiveText(errorText.trim());
    setShowingError(true);
    shrinkTimersRef.current.hold = window.setTimeout(() => {
      setFadingOut(true);
      shrinkTimersRef.current.clear = window.setTimeout(() => {
        setShowingError(false);
        setFadingOut(false);
        setActiveText("");
      }, reducedMotion ? 150 : FADE_OUT_MS);
    }, POST_REPLY_HOLD_MS);
    return clearShrinkTimers;
  }, [errorSeq, errorText, reducedMotion, clearShrinkTimers]);

  // Risky action preview lifecycle + strict 30s auto-cancel without auto-confirm
  useEffect(() => {
    if (!preview?.id) {
      lastPreviewIdRef.current = null;
      setEditingConfirm(false);
      setConfirmDraft("");
      setConfirmBusy(false);
      return;
    }
    if (lastPreviewIdRef.current !== preview.id) {
      lastPreviewIdRef.current = preview.id;
      clearShrinkTimers();
      setLocalThinking(false);
      setTypingOpen(false);
      setShowingReply(false);
      setShowingError(false);
      setTimeoutNotice("");
      setFadingOut(false);
      setEditingConfirm(false);
      setConfirmDraft(preview.raw_command);
      setConfirmSecondsLeft(CONFIRM_TIMEOUT_SEC);
    }

    const tickId = window.setInterval(() => {
      setConfirmSecondsLeft((prev) => {
        if (prev <= 1) {
          window.clearInterval(tickId);
          void onResolvePreview("cancel").catch(() => {});
          setTimeoutNotice("Confirmation timed out after 30 seconds — action cancelled.");
          return 0;
        }
        return prev - 1;
      });
    }, 1000);
    return () => window.clearInterval(tickId);
  }, [preview?.id, preview?.raw_command, clearShrinkTimers, onResolvePreview]);

  // Clear timeout notice after 3s
  useEffect(() => {
    if (!timeoutNotice) return;
    const t = window.setTimeout(() => setTimeoutNotice(""), POST_REPLY_HOLD_MS);
    return () => window.clearTimeout(t);
  }, [timeoutNotice]);

  // Resolve core active state before bump vs idle decision
  const activeNotchState: NotchState = (() => {
    if (preview || solution) return "confirming";
    if (timeoutNotice) return "replying";
    if (showingError || voiceState === "error") return "error";
    if (showingReply || isSpeaking) return "replying";
    if (typingOpen) return "typing";
    if (dictationActive) return "listening";
    if (voiceState === "listening" || voiceState === "wake_word_detected") return "listening";
    if (localThinking || voiceState === "understanding") return "thinking";
    return "idle";
  })();

  const isSessionActive = activeNotchState !== "idle" || Boolean(dictationDoneText);

  // Hold revealed state for 1.5s after a session ends before shrinking back to bump (unless hovered)
  useEffect(() => {
    if (isSessionActive) {
      wasActiveSessionRef.current = true;
      setPostSessionHold(false);
      if (postSessionTimerRef.current) {
        window.clearTimeout(postSessionTimerRef.current);
        postSessionTimerRef.current = null;
      }
      return;
    }
    if (wasActiveSessionRef.current && visibilityMode === "hover") {
      wasActiveSessionRef.current = false;
      setPostSessionHold(true);
      if (postSessionTimerRef.current) window.clearTimeout(postSessionTimerRef.current);
      postSessionTimerRef.current = window.setTimeout(() => {
        setPostSessionHold(false);
      }, NOTCH_POST_SESSION_HOLD_MS);
    }
    return () => {
      if (postSessionTimerRef.current) window.clearTimeout(postSessionTimerRef.current);
    };
  }, [isSessionActive, visibilityMode]);

  const syncCombinedZone = useCallback((source: "dom" | "native", inside: boolean) => {
    zoneSourcesRef.current[source] = inside;
    const inZone = zoneSourcesRef.current.dom || zoneSourcesRef.current.native;
    if (inZone === inZoneRef.current) return;
    inZoneRef.current = inZone;
    if (dwellTimerRef.current) {
      window.clearTimeout(dwellTimerRef.current);
      dwellTimerRef.current = null;
    }
    if (retractTimerRef.current) {
      window.clearTimeout(retractTimerRef.current);
      retractTimerRef.current = null;
    }
    if (inZone) {
      dwellTimerRef.current = window.setTimeout(() => {
        setHoverRevealed(true);
      }, NOTCH_HOVER_DWELL_MS);
    } else {
      retractTimerRef.current = window.setTimeout(() => {
        setHoverRevealed(false);
      }, NOTCH_RETRACT_DELAY_MS);
    }
  }, []);

  const handleRevealZoneChange = useCallback(
    (inZone: boolean) => syncCombinedZone("dom", inZone),
    [syncCombinedZone],
  );

  useEffect(() => {
    const offNative = getRendererBridge()?.onNotchHotzone?.((inside: boolean, forceLeaveDom?: boolean) => {
      if (forceLeaveDom && !inside) {
        zoneSourcesRef.current.dom = false;
      }
      syncCombinedZone("native", inside);
    });
    const onWinHotzone = (ev: Event) => {
      const detail = (ev as CustomEvent).detail;
      syncCombinedZone("native", Boolean(detail?.inside));
    };
    window.addEventListener("monday:notch-hotzone", onWinHotzone);
    return () => {
      offNative?.();
      window.removeEventListener("monday:notch-hotzone", onWinHotzone);
    };
  }, [syncCombinedZone]);

  useEffect(() => {
    return () => {
      if (dwellTimerRef.current) window.clearTimeout(dwellTimerRef.current);
      if (retractTimerRef.current) window.clearTimeout(retractTimerRef.current);
      if (postSessionTimerRef.current) window.clearTimeout(postSessionTimerRef.current);
    };
  }, []);

  const effectivelyHidden = hidden || visibilityMode === "hidden";
  const state: NotchState = (() => {
    if (isSessionActive) return activeNotchState;
    if (visibilityMode === "always" || hoverRevealed || postSessionHold) {
      return "idle";
    }
    return "bump";
  })();

  useEffect(() => {
    getRendererBridge()?.setNotchBumpState?.(state === "bump");
  }, [state]);

  // Electron focus & visibility coordination: never take focus unless a text box is open
  const needsFocus = state === "typing" || (state === "confirming" && editingConfirm);
  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        await getRendererBridge()?.setNotchFocusable?.(needsFocus);
      } catch {
        // ignore outside Electron
      }
      if (cancelled) return;
      if (state === "typing") {
        inputRef.current?.focus();
      } else if (state === "confirming" && editingConfirm) {
        editInputRef.current?.focus();
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [needsFocus, state, editingConfirm]);

  useEffect(() => {
    void getRendererBridge()?.setNotchHidden?.(effectivelyHidden).catch(() => {});
  }, [effectivelyHidden]);

  const bodyText =
    state === "confirming" && preview
      ? preview.summary
      : state === "confirming" && solution
        ? solution.problem
        : timeoutNotice
        ? timeoutNotice
        : state === "error"
          ? activeText || "Something went wrong."
          : state === "replying"
            ? activeText
            : "";

  // Measure real text height whenever expanded text/buttons change (NOT per animation frame)
  useLayoutEffect(() => {
    if (!mayNotchExpand(state) || !measureRef.current) {
      setMeasuredDims({ width: NOTCH_IDLE_WIDTH, height: NOTCH_IDLE_HEIGHT });
      return;
    }
    const rect = measureRef.current.getBoundingClientRect();
    const contentW = Math.max(NOTCH_IDLE_WIDTH, Math.min(NOTCH_MAX_WIDTH, Math.ceil(rect.width) + 44));
    const buttonExtra = state === "confirming" ? 44 : 0;
    const rawH = Math.ceil(rect.height) + 54 + buttonExtra;
    const contentH = Math.max(108, Math.min(NOTCH_MAX_HEIGHT, rawH));
    setMeasuredDims({ width: contentW, height: contentH });
  }, [state, bodyText, editingConfirm]);

  const { targetWidth, targetHeight, contentStyle, onFrameSize } = useNotchSize(
    state,
    measuredDims.width,
    measuredDims.height,
    reducedMotion,
  );

  const handlePointerPresence = useCallback((inside: boolean) => {
    void getRendererBridge()?.setNotchInteractive?.(inside).catch(() => {});
  }, []);

  const handleConfirmResolve = useCallback(
    async (action: "confirm" | "edit" | "cancel") => {
      if (!preview || confirmBusy) return;
      if (action === "edit" && !editingConfirm) {
        setEditingConfirm(true);
        setConfirmDraft(preview.raw_command);
        return;
      }
      setConfirmBusy(true);
      try {
        await onResolvePreview(action, action === "edit" ? confirmDraft.trim() : undefined);
      } finally {
        setConfirmBusy(false);
        setEditingConfirm(false);
      }
    },
    [preview, confirmBusy, editingConfirm, confirmDraft, onResolvePreview],
  );

  // Keyboard Confirm (Enter) / Cancel (Escape) when confirming
  useEffect(() => {
    if (state !== "confirming") return;
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === "Escape") {
        ev.preventDefault();
        void handleConfirmResolve("cancel");
      } else if (ev.key === "Enter" && !editingConfirm) {
        ev.preventDefault();
        void handleConfirmResolve("confirm");
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [state, editingConfirm, handleConfirmResolve]);

  const submitTypedCommand = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const clean = (inputRef.current?.value ?? typingText).trim();
    if (!clean) {
      setTypingOpen(false);
      return;
    }
    setTypingOpen(false);
    setTypingText("");
    setLocalThinking(true);
    try {
      await onSendCommand(clean);
    } catch (err) {
      setLocalThinking(false);
      setActiveText(err instanceof Error ? err.message : "Could not reach MONDAY.");
      setShowingError(true);
    }
  };

  if (effectivelyHidden) return null;

  const orbLevel = state === "replying" ? speakingLevel : audioLevel;
  const displayReply = trimToNotchViewportText(bodyText, 240);

  return (
    <>
      {/* Hidden intrinsic measurer so targetWidth/targetHeight fit real text up to 3 lines */}
      <div
        aria-hidden="true"
        style={{
          position: "fixed",
          visibility: "hidden",
          pointerEvents: "none",
          top: -9999,
          left: -9999,
          maxWidth: NOTCH_MAX_WIDTH - 44,
          minWidth: NOTCH_IDLE_WIDTH - 44,
        }}
      >
        <div
          ref={measureRef}
          className="notch-measure-box"
          style={{
            fontSize: 15,
            fontWeight: 500,
            lineHeight: "22px",
            display: "-webkit-box",
            WebkitLineClamp: 3,
            WebkitBoxOrient: "vertical",
            overflow: "hidden",
          }}
        >
          {displayReply}
        </div>
      </div>

      <NotchShell
        state={state}
        targetWidth={targetWidth}
        targetHeight={targetHeight}
        reducedMotion={reducedMotion}
        hasUnread={hasUnread}
        onFrameSize={onFrameSize}
        onPointerPresence={handlePointerPresence}
        onRevealZoneChange={handleRevealZoneChange}
        onNotchClick={() => {
          if (state === "idle") {
            setTypingOpen(true);
          }
        }}
      >
        {/* Row 1: top-left 22px MONDAY orb with 14px left padding */}
        <div className="notch-row-1" style={{ display: "flex", alignItems: "center", justifyContent: "space-between", minHeight: 24 }}>
          <NotchOrb state={state} level={orbLevel} reducedMotion={reducedMotion} size={22} />
          {state === "confirming" && (
            <span className="notch-countdown mono" style={{ fontSize: 11, color: "var(--notch-text-muted)" }}>
              {confirmSecondsLeft}s
            </span>
          )}
        </div>

        {/* Row 2+: state-driven single-line idle/typing/listening/thinking vs expanded reply/confirm/error */}
        <div className="notch-row-2" style={{ ...contentStyle, display: "flex", flexDirection: "column", justifyContent: "center", gap: 8, minHeight: 26 }}>
          {state === "idle" && (
            dictationDoneText ? (
              <div className="notch-status-line" role="status">{dictationDoneText}</div>
            ) : (
              <HintLine shortcutAgent={shortcutAgent} />
            )
          )}

          {state === "typing" && (
            <form onSubmit={(e) => void submitTypedCommand(e)} style={{ display: "flex", width: "100%", alignItems: "center" }}>
              <input
                ref={inputRef}
                className="notch-type-input"
                aria-label="Ask MONDAY"
                spellCheck={false}
                autoComplete="off"
                placeholder="Type a command and press Enter"
                value={typingText}
                onChange={(e) => setTypingText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    void submitTypedCommand();
                  } else if (e.key === "Escape") {
                    e.preventDefault();
                    setTypingOpen(false);
                    setTypingText("");
                  }
                }}
                onBlur={() => {
                  if (!(inputRef.current?.value ?? typingText).trim()) {
                    setTypingOpen(false);
                  }
                }}
              />
            </form>
          )}

          {state === "listening" && (
            partialTranscript ? (
              <FadeText text={partialTranscript} singleLine reducedMotion={reducedMotion} />
            ) : (
              <div className="notch-status-line">{dictationActive ? "Dictating..." : "Listening..."}</div>
            )
          )}

          {state === "thinking" && (
            <div className="notch-status-line">{thinkingText || "Thinking..."}</div>
          )}

          {(state === "replying" || state === "error") && (
            <FadeText
              text={displayReply}
              fadingOut={fadingOut}
              reducedMotion={reducedMotion}
              urgent={state === "error"}
            />
          )}

          {state === "confirming" && !preview && solution && (
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              <FadeText text={displayReply} reducedMotion={reducedMotion} />
              <div className="notch-actions" role="group" aria-label="Decision options">
                {(solution.solutions || []).slice(0, 3).map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    disabled={confirmBusy}
                    onClick={async () => {
                      if (!onResolveSolution || confirmBusy) return;
                      setConfirmBusy(true);
                      try {
                        await onResolveSolution(solution.id, opt.id);
                      } finally {
                        setConfirmBusy(false);
                      }
                    }}
                  >
                    {opt.label}
                  </button>
                ))}
                <button
                  type="button"
                  disabled={confirmBusy}
                  onClick={async () => {
                    if (!onResolveSolution || confirmBusy) return;
                    setConfirmBusy(true);
                    try {
                      await onResolveSolution(solution.id, "cancel");
                    } finally {
                      setConfirmBusy(false);
                    }
                  }}
                >
                  Cancel
                </button>
              </div>
            </div>
          )}

          {state === "confirming" && preview && (
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              <FadeText text={displayReply} reducedMotion={reducedMotion} />
              {editingConfirm && (
                <input
                  ref={editInputRef}
                  className="notch-edit-input"
                  aria-label="Edit pending action"
                  value={confirmDraft}
                  onChange={(e) => setConfirmDraft(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      void handleConfirmResolve("edit");
                    } else if (e.key === "Escape") {
                      e.preventDefault();
                      setEditingConfirm(false);
                    }
                  }}
                />
              )}
              <div className="notch-actions" role="group" aria-label="Action confirmation">
                <button
                  type="button"
                  disabled={confirmBusy || (editingConfirm && !confirmDraft.trim())}
                  onClick={() => void handleConfirmResolve(editingConfirm ? "edit" : "confirm")}
                >
                  {editingConfirm ? "Apply" : "Confirm"}
                </button>
                <button
                  type="button"
                  disabled={confirmBusy}
                  onClick={() => {
                    if (editingConfirm) setEditingConfirm(false);
                    else void handleConfirmResolve("edit");
                  }}
                >
                  {editingConfirm ? "Back" : "Edit"}
                </button>
                <button
                  type="button"
                  disabled={confirmBusy}
                  onClick={() => void handleConfirmResolve("cancel")}
                >
                  Cancel
                </button>
              </div>
            </div>
          )}
        </div>
      </NotchShell>
    </>
  );
};
