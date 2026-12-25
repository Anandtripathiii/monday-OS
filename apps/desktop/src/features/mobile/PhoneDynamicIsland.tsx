import React, { useEffect, useRef, useState } from "react";
import { Check, Mic, MicOff, Send, Sparkles, X } from "lucide-react";
import { mondayApi } from "../../services/api";
import { NotchPreview, NotchSolution } from "../notch/TopNotch";

export interface PhoneDynamicIslandProps {
  voiceState: string;
  replyText: string;
  replySeq: number;
  errorText: string;
  errorSeq: number;
  preview: NotchPreview | null;
  solution: NotchSolution | null;
  onSendCommand: (text: string) => Promise<void>;
  onResolvePreview: (action: "confirm" | "edit" | "cancel", edited?: string) => Promise<void>;
  onResolveSolution?: (solutionId: string, optionId: string) => Promise<void>;
  onNavigateTab: (tab: any) => void;
}

export const PhoneDynamicIsland: React.FC<PhoneDynamicIslandProps> = ({
  voiceState,
  replyText,
  replySeq,
  errorText,
  errorSeq,
  preview,
  solution,
  onSendCommand,
  onResolvePreview,
  onResolveSolution,
  onNavigateTab,
}) => {
  const [expanded, setExpanded] = useState(false);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [recording, setRecording] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [showReply, setShowReply] = useState(false);
  const [bubblePos, setBubblePos] = useState<{ right: number; bottom: number }>({ right: 16, bottom: 22 });

  const dragRef = useRef<{ active: boolean; moved: boolean; x: number; y: number; r: number; b: number }>({
    active: false,
    moved: false,
    x: 0,
    y: 0,
    r: 16,
    b: 22,
  });
  const recRef = useRef<{ stop: () => Promise<string> } | null>(null);
  const hideTimerRef = useRef<number | null>(null);

  useEffect(() => {
    if (!replySeq || !replyText.trim()) return;
    setStatusMsg(replyText.trim());
    setShowReply(true);
    if (hideTimerRef.current) window.clearTimeout(hideTimerRef.current);
    hideTimerRef.current = window.setTimeout(() => {
      setShowReply(false);
    }, 4500);
    return () => {
      if (hideTimerRef.current) window.clearTimeout(hideTimerRef.current);
    };
  }, [replySeq, replyText]);

  useEffect(() => {
    if (!errorSeq || !errorText.trim()) return;
    setStatusMsg(errorText.trim());
    setShowReply(true);
    if (hideTimerRef.current) window.clearTimeout(hideTimerRef.current);
    hideTimerRef.current = window.setTimeout(() => setShowReply(false), 4500);
  }, [errorSeq, errorText]);

  const needsConfirm = Boolean(preview || solution);
  const isOpen = expanded || needsConfirm || recording;

  const submitCommand = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const clean = draft.trim();
    if (!clean || busy) return;
    setBusy(true);
    setDraft("");
    try {
      await onSendCommand(clean);
      setExpanded(false);
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Failed to send command.");
      setShowReply(true);
    } finally {
      setBusy(false);
    }
  };

  const toggleMic = async () => {
    if (recording && recRef.current) {
      setRecording(false);
      setBusy(true);
      try {
        const wavB64 = await recRef.current.stop();
        recRef.current = null;
        const tr = await mondayApi.transcribeAudio({ wav_base64: wavB64 });
        const spoken = String(tr?.final_text || tr?.cleaned_text || tr?.raw_text || "").trim();
        if (spoken) {
          await onSendCommand(spoken);
          setExpanded(false);
        } else {
          setStatusMsg("Didn't catch that. Try again.");
          setShowReply(true);
        }
      } catch (err) {
        setStatusMsg(err instanceof Error ? err.message : "Voice command failed.");
        setShowReply(true);
      } finally {
        setBusy(false);
      }
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const ctx = new AudioContext({ sampleRate: 16000 });
      const src = ctx.createMediaStreamSource(stream);
      const proc = ctx.createScriptProcessor(4096, 1, 1);
      const chunks: Float32Array[] = [];
      proc.onaudioprocess = (ev) => {
        chunks.push(new Float32Array(ev.inputBuffer.getChannelData(0)));
      };
      src.connect(proc);
      proc.connect(ctx.destination);
      recRef.current = {
        stop: async () => {
          proc.disconnect();
          src.disconnect();
          stream.getTracks().forEach((t) => t.stop());
          await ctx.close();
          const totalLen = chunks.reduce((a, c) => a + c.length, 0);
          const buf = new ArrayBuffer(44 + totalLen * 2);
          const view = new DataView(buf);
          const writeStr = (o: number, s: string) => {
            for (let i = 0; i < s.length; i++) view.setUint8(o + i, s.charCodeAt(i));
          };
          writeStr(0, "RIFF");
          view.setUint32(4, 36 + totalLen * 2, true);
          writeStr(8, "WAVEfmt ");
          view.setUint32(16, 16, true);
          view.setUint16(20, 1, true);
          view.setUint16(22, 1, true);
          view.setUint32(24, 16000, true);
          view.setUint32(28, 32000, true);
          view.setUint16(32, 2, true);
          view.setUint16(34, 16, true);
          writeStr(36, "data");
          view.setUint32(40, totalLen * 2, true);
          let off = 44;
          for (const c of chunks) {
            for (let i = 0; i < c.length; i++) {
              const s = Math.max(-1, Math.min(1, c[i]));
              view.setInt16(off, s < 0 ? s * 0x8000 : s * 0x7fff, true);
              off += 2;
            }
          }
          let bin = "";
          const bytes = new Uint8Array(buf);
          for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
          return btoa(bin);
        },
      };
      setRecording(true);
    } catch {
      setStatusMsg("Microphone permission needed on phone.");
      setShowReply(true);
    }
  };

  const pillLabel = recording
    ? "Listening..."
    : busy || voiceState === "understanding"
      ? "Thinking..."
      : showReply && statusMsg
        ? statusMsg
        : "MONDAY";

  return (
    <>
      {/* Safe-area Phone Dynamic Island (replaces desktop top-edge notch) */}
      <div className="phone-island-wrap" aria-live="polite">
        <div
          className={`phone-island${isOpen ? " is-open" : ""}${recording || busy ? " is-active" : ""}`}
          onClick={() => {
            if (!isOpen) setExpanded(true);
          }}
        >
          <div className="phone-island-header">
            <span className={`phone-island-orb${recording || busy ? " pulsing" : ""}`} />
            <span className="phone-island-label">{pillLabel}</span>
            {isOpen && !needsConfirm && (
              <button
                type="button"
                className="phone-island-close"
                aria-label="Close Dynamic Island"
                onClick={(e) => {
                  e.stopPropagation();
                  setExpanded(false);
                }}
              >
                <X size={14} />
              </button>
            )}
          </div>

          {needsConfirm && preview && (
            <div className="phone-island-body" onClick={(e) => e.stopPropagation()}>
              <div className="phone-island-msg">{preview.summary}</div>
              <div className="phone-island-actions">
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => void onResolvePreview("confirm")}
                >
                  <Check size={13} /> Confirm
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={() => void onResolvePreview("cancel")}
                >
                  Cancel
                </button>
              </div>
            </div>
          )}

          {needsConfirm && !preview && solution && (
            <div className="phone-island-body" onClick={(e) => e.stopPropagation()}>
              <div className="phone-island-msg">{solution.problem}</div>
              <div className="phone-island-actions">
                {(solution.solutions || []).slice(0, 3).map((opt: { id: string; label: string }) => (
                  <button
                    key={opt.id}
                    type="button"
                    className="btn"
                    onClick={() => void onResolveSolution?.(solution.id, opt.id)}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>
          )}

          {expanded && !needsConfirm && (
            <div className="phone-island-body" onClick={(e) => e.stopPropagation()}>
              <form className="phone-island-form" onSubmit={(e) => void submitCommand(e)}>
                <input
                  type="text"
                  placeholder="Ask MONDAY or control PC..."
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  autoFocus
                />
                <button
                  type="button"
                  className={`btn${recording ? " btn-primary" : ""}`}
                  aria-label={recording ? "Stop speaking" : "Speak"}
                  onClick={() => void toggleMic()}
                >
                  {recording ? <MicOff size={15} /> : <Mic size={15} />}
                </button>
                <button type="submit" className="btn btn-primary" disabled={busy || !draft.trim()} aria-label="Send">
                  <Send size={15} />
                </button>
              </form>
              <div className="phone-island-shortcuts">
                {[
                  ["home", "Home"],
                  ["tasks", "Tasks"],
                  ["calendar", "Calendar"],
                  ["notes", "Notes"],
                  ["apps", "Apps"],
                ].map(([id, label]) => (
                  <button
                    key={id}
                    type="button"
                    className="pill"
                    onClick={() => {
                      onNavigateTab(id);
                      setExpanded(false);
                    }}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Small draggable floating MONDAY quick-access icon */}
      <button
        type="button"
        className="phone-quick-bubble"
        aria-label="Quick access MONDAY"
        style={{ right: bubblePos.right, bottom: `calc(${bubblePos.bottom}px + env(safe-area-inset-bottom, 0px))` }}
        onPointerDown={(e) => {
          dragRef.current = {
            active: true,
            moved: false,
            x: e.clientX,
            y: e.clientY,
            r: bubblePos.right,
            b: bubblePos.bottom,
          };
          e.currentTarget.setPointerCapture(e.pointerId);
        }}
        onPointerMove={(e) => {
          if (!dragRef.current.active) return;
          const dx = e.clientX - dragRef.current.x;
          const dy = e.clientY - dragRef.current.y;
          if (Math.abs(dx) > 4 || Math.abs(dy) > 4) dragRef.current.moved = true;
          const nextR = Math.max(8, Math.min(window.innerWidth - 58, dragRef.current.r - dx));
          const nextB = Math.max(12, Math.min(window.innerHeight - 120, dragRef.current.b - dy));
          setBubblePos({ right: Math.round(nextR), bottom: Math.round(nextB) });
        }}
        onPointerUp={() => {
          const moved = dragRef.current.moved;
          dragRef.current.active = false;
          if (!moved) {
            setExpanded((cur) => !cur);
          }
        }}
      >
        <Sparkles size={18} />
      </button>
    </>
  );
};
