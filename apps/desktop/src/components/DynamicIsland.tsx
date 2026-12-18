import React, { useEffect, useRef, useState } from "react";
import {
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  Bell,
  Check,
  Chrome,
  Clock,
  FolderOpen,
  Maximize2,
  Mic,
  MicOff,
  Minimize2,
  Pause,
  Phone,
  Send,
  Square,
  StickyNote,
  Terminal,
  VolumeX,
  X,
  EyeOff,
  ExternalLink,
} from "lucide-react";
import {
  AudioBands,
  mondayApi,
  NotificationItem,
  PermissionRequestItem,
  SolutionRequestItem,
  TaskItem,
  VoiceSnapshot,
} from "../services/api";
import { AIVoiceOrb } from "./AIVoiceOrb";
import { RealAudioWaveform } from "./GlassUI";

interface Props {
  voice: VoiceSnapshot;
  audioLevel: number;
  speakingLevel: number;
  audioBands?: AudioBands;
  partialTranscript: string;
  thinkingStep: { phase: string; title: string; detail: string } | null;
  speakingState: { active: boolean; text: string; gender?: "male" | "female" };
  activeTask: TaskItem | undefined;
  pendingPerms: PermissionRequestItem[];
  pendingSolutions: SolutionRequestItem[];
  reminders: any[];
  notifications?: NotificationItem[];
  unreadCount?: number;
  notifBanner?: NotificationItem | null;
  onDismissBanner?: () => void;
  lastReply: string;
  voicePersona: "female" | "male";
  onChangeVoicePersona: (v: "female" | "male") => void;
  sizePreset?: string;
  autoHide?: boolean;
  capsuleStyle?: string;
  pendingPreview?: any | null;
  onResolvePreview?: (action: "confirm" | "edit" | "cancel", editedText?: string) => void;
  onOpenAnswer?: (conversationId?: string | null) => void;
  onHideCapsule?: () => void;
  orbConfig?: {
    accentColor?: string;
    orbStyle?: "neural" | "fluid" | "minimal";
    particleDensity?: number;
    lightingIntensity?: number;
    audioSensitivity?: number;
    fpsLimit?: number;
    performanceMode?: "balanced" | "quality" | "low_power";
    reducedMotion?: boolean;
  };
}

export const DynamicIsland: React.FC<Props> = ({
  voice,
  audioLevel,
  speakingLevel,
  audioBands,
  partialTranscript,
  thinkingStep,
  speakingState,
  activeTask,
  pendingPerms,
  pendingSolutions,
  reminders,
  notifications = [],
  unreadCount = 0,
  notifBanner = null,
  onDismissBanner,
  lastReply,
  voicePersona,
  onChangeVoicePersona,
  sizePreset = "medium",
  autoHide = false,
  capsuleStyle = "translucent",
  pendingPreview = null,
  onResolvePreview,
  onOpenAnswer,
  onHideCapsule,
  orbConfig = {},
}) => {
  const [manualExpanded, setManualExpanded] = useState(false);
  const [showAlerts, setShowAlerts] = useState(false);
  const [cmd, setCmd] = useState("");
  const [editingPreview, setEditingPreview] = useState(false);
  const [previewDraft, setPreviewDraft] = useState("");
  const [isDoneFlash, setIsDoneFlash] = useState(false);
  const dragMovedRef = useRef(false);

  const isListening = voice.voice_state === "listening" || voice.voice_state === "wake_word_detected";
  const isThinking = voice.voice_state === "understanding";
  const isError = voice.voice_state === "error" || activeTask?.state === "failed";
  const isActive = speakingState.active || isListening || isThinking || Boolean(activeTask);
  const needsDecision = pendingPerms.length > 0 || pendingSolutions.length > 0 || Boolean(pendingPreview);

  useEffect(() => {
    if (pendingPreview?.raw_command) {
      setPreviewDraft(String(pendingPreview.raw_command));
      setEditingPreview(false);
    }
  }, [pendingPreview?.id]);

  useEffect(() => {
    if (activeTask?.state === "completed") {
      setIsDoneFlash(true);
      const t = window.setTimeout(() => setIsDoneFlash(false), 2600);
      return () => window.clearTimeout(t);
    }
  }, [activeTask?.state]);

  const capsuleStatus: "idle" | "listening" | "thinking" | "replying" | "done" | "error" = isError
    ? "error"
    : speakingState.active
      ? "replying"
      : isThinking
        ? "thinking"
        : isListening
          ? "listening"
          : isDoneFlash
            ? "done"
            : "idle";

  const capsuleBgStyle: React.CSSProperties =
    capsuleStyle === "solid"
      ? { background: "#14161A", backdropFilter: "none" }
      : { background: "rgba(18, 20, 24, 0.84)", backdropFilter: "blur(18px)" };

  // V3 4-tier morphing: compact (standby) -> notification (transient banner) -> activity (live voice/task) -> expanded (card / decision / alerts)
  const islandMode: "compact" | "notification" | "activity" | "expanded" =
    manualExpanded || needsDecision || showAlerts
      ? "expanded"
      : isActive
        ? "activity"
        : notifBanner
          ? "notification"
          : "compact";
  const expanded = islandMode === "expanded";

  const startDrag = (e: React.PointerEvent, allowClickExpand = false) => {
    if ((e.target as HTMLElement)?.closest("button, input, textarea, select")) {
      return;
    }
    const startX = e.screenX;
    const startY = e.screenY;
    let totalDist = 0;
    let rafPending = false;
    let latestTotalDx = 0;
    let latestTotalDy = 0;
    dragMovedRef.current = false;

    const desktopApi = (window as any).mondayDesktop;
    desktopApi?.startIslandDrag?.();
    try {
      (e.currentTarget as HTMLElement)?.setPointerCapture?.(e.pointerId);
    } catch {
      // ignore if capture unavailable
    }

    const flushMove = () => {
      rafPending = false;
      if (desktopApi?.moveIslandDrag) {
        desktopApi.moveIslandDrag(latestTotalDx, latestTotalDy);
      } else {
        desktopApi?.moveIslandBy?.(latestTotalDx, latestTotalDy);
      }
    };

    const onMove = (ev: PointerEvent) => {
      const nextDx = ev.screenX - startX;
      const nextDy = ev.screenY - startY;
      totalDist = Math.max(totalDist, Math.hypot(nextDx, nextDy));
      if (totalDist >= 4) {
        dragMovedRef.current = true;
      }
      latestTotalDx = nextDx;
      latestTotalDy = nextDy;
      if (!rafPending && (nextDx !== 0 || nextDy !== 0)) {
        rafPending = true;
        window.requestAnimationFrame(flushMove);
      }
    };

    const onUp = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      window.removeEventListener("pointercancel", onUp);
      desktopApi?.endIslandDrag?.();
      if (allowClickExpand && !dragMovedRef.current) {
        setManualExpanded(true);
      }
    };

    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    window.addEventListener("pointercancel", onUp);
  };

  useEffect(() => {
    (window as any).mondayDesktop?.resizeIsland?.(expanded, sizePreset, islandMode);
  }, [expanded, sizePreset, islandMode]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && (manualExpanded || showAlerts)) {
        setManualExpanded(false);
        setShowAlerts(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [manualExpanded, showAlerts]);

  // Prevent Island overlays (e.g., showAlerts / manualExpanded) from staying stuck over user windows
  useEffect(() => {
    if (!manualExpanded && !showAlerts) return;
    if (cmd.trim().length > 0 || needsDecision || isActive) return;
    const delayMs = autoHide ? 4500 : showAlerts ? 9000 : 12000;
    const t = window.setTimeout(() => {
      setShowAlerts(false);
      if (autoHide || voice.voice_state === "standby" || voice.voice_state === "disabled") {
        setManualExpanded(false);
      }
    }, delayMs);
    return () => window.clearTimeout(t);
  }, [autoHide, manualExpanded, showAlerts, cmd, needsDecision, isActive, voice.voice_state]);

  const alertCount =
    pendingPerms.length +
    pendingSolutions.length +
    unreadCount +
    reminders.filter((r) => r.status === "pending").length;

  const quickRun = async (text: string) => {
    setShowAlerts(false);
    setManualExpanded(true);
    await mondayApi.sendCommand(text, "island", voice.active_conversation_id);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const clean = cmd.trim();
    if (!clean || !/[\p{L}\p{N}]/u.test(clean)) return;
    setCmd("");
    setShowAlerts(false);
    await mondayApi.sendCommand(clean, "island", voice.active_conversation_id);
  };

  const toggleMic = async (e?: React.MouseEvent) => {
    e?.stopPropagation();
    if (speakingState.active) {
      await mondayApi.setVoiceState("stop_speaking");
      await mondayApi.setVoiceState("listening");
      return;
    }
    if (voice.mic_muted || voice.voice_state === "disabled") {
      await mondayApi.setVoiceState("wake_enable");
      await mondayApi.setVoiceState("listening");
    } else if (voice.voice_state === "listening") {
      await mondayApi.setVoiceState("standby");
    } else {
      await mondayApi.setVoiceState("listening");
    }
  };

  const statusPillText = speakingState.active
    ? "Speaking"
    : isListening
      ? "Listening"
      : isThinking
        ? "Understanding"
        : pendingSolutions.length > 0
          ? "Decision Needed"
          : pendingPerms.length > 0
            ? "Permission Needed"
            : activeTask
              ? activeTask.current_step_label || activeTask.state
              : notifBanner
                ? notifBanner.source_app
                : voice.wake_enabled
                  ? "Monday"
                  : "Monday • Muted";

  const sharedOrbProps = {
    voiceState: notifBanner ? "notification" : voice.voice_state,
    audioLevel: speakingState.active ? speakingLevel : audioLevel,
    audioBands,
    isSpeaking: speakingState.active,
    voiceGender: voicePersona,
    notificationPulse: Boolean(notifBanner),
    ...orbConfig,
  };

  if (islandMode === "compact") {
    return (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          justifyContent: "center",
          alignItems: "center",
          background: "transparent",
        }}
      >
        <div
          onPointerDown={(e) => startDrag(e, true)}
          className={`island-capsule island-enter ${isActive ? "is-active" : ""}`}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => {
            if (e.target === e.currentTarget && (e.key === "Enter" || e.key === " ")) {
              e.preventDefault();
              setManualExpanded(true);
            }
          }}
          title="Click to expand or drag to move anywhere"
          style={{
            width: "96%",
            height: 40,
            borderRadius: 999,
            padding: "4px 8px 4px 7px",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 8,
            cursor: "grab",
            userSelect: "none",
            ...capsuleBgStyle,
          }}
        >
          <AIVoiceOrb {...sharedOrbProps} size={24} />
          <span className={`amber-dot-line ${capsuleStatus === "listening" || capsuleStatus === "thinking" || capsuleStatus === "replying" ? "live" : ""}`} />
          <span
            style={{
              fontSize: 12,
              fontWeight: 500,
              color: capsuleStatus === "error" ? "#FCA5A5" : capsuleStatus === "done" ? "#86EFAC" : "#F4F5F7",
              whiteSpace: "nowrap",
              overflow: "hidden",
              textOverflow: "ellipsis",
              flex: 1,
            }}
          >
            {capsuleStatus === "idle" ? statusPillText : capsuleStatus.charAt(0).toUpperCase() + capsuleStatus.slice(1)}
          </span>
          {onHideCapsule && (
            <button
              onClick={(e) => {
                e.stopPropagation();
                onHideCapsule();
              }}
              title="Hide capsule"
              style={{
                border: "none",
                background: "transparent",
                color: "#9CA3AF",
                width: 22,
                height: 22,
                borderRadius: 999,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                cursor: "pointer",
              }}
            >
              <EyeOff size={12} />
            </button>
          )}
          {alertCount > 0 && (
            <button
              onClick={(e) => {
                e.stopPropagation();
                setShowAlerts(true);
                setManualExpanded(true);
              }}
              title="View notifications & reminders"
              style={{
                background: "rgba(229, 181, 103, 0.22)",
                color: "#FBBF24",
                border: "1px solid rgba(229, 181, 103, 0.42)",
                borderRadius: 999,
                fontSize: 10.5,
                fontWeight: 600,
                padding: "1px 6px",
                cursor: "pointer",
              }}
            >
              {alertCount}
            </button>
          )}
          <button
            onClick={toggleMic}
            title="Toggle Microphone"
            style={{
              border: "none",
              background: isListening ? "var(--accent, #D71921)" : "rgba(255, 255, 255, 0.12)",
              color: "#FFFFFF",
              width: 26,
              height: 26,
              borderRadius: 999,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              cursor: "pointer",
            }}
          >
            {voice.mic_muted ? <MicOff size={13} /> : <Mic size={13} />}
          </button>
        </div>
      </div>
    );
  }

  if (islandMode === "notification" && notifBanner) {
    return (
      <div style={{ width: "100%", height: "100%", padding: 3, background: "transparent" }}>
        <div
          onPointerDown={(e) => startDrag(e, true)}
          className="island-capsule island-enter is-active"
          style={{
            width: "100%",
            height: "100%",
            borderRadius: 20,
            padding: "8px 12px",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 10,
            cursor: "grab",
            userSelect: "none",
          }}
        >
          <AIVoiceOrb {...sharedOrbProps} size={32} />
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ fontSize: 11.5, fontWeight: 600, color: "#FBBF24", display: "flex", alignItems: "center", gap: 6 }}>
              <span>{notifBanner.source_app}</span>
              {notifBanner.group_count > 1 && <span>({notifBanner.group_count})</span>}
              {notifBanner.source_kind === "test" && (
                <span style={{ fontSize: 10, opacity: 0.85, background: "rgba(255,255,255,0.1)", padding: "0 5px", borderRadius: 99 }}>
                  Preview
                </span>
              )}
            </div>
            <div
              style={{
                fontSize: 12.5,
                color: "#F5F5F5",
                whiteSpace: "nowrap",
                overflow: "hidden",
                textOverflow: "ellipsis",
              }}
            >
              {notifBanner.sender ? `${notifBanner.sender}: ` : ""}
              {notifBanner.title}
            </div>
          </div>
          <div style={{ display: "flex", gap: 4 }}>
            <button
              className="btn"
              style={{ padding: "4px 7px", fontSize: 11 }}
              onClick={async () => {
                await mondayApi.markNotificationRead(notifBanner.id);
                onDismissBanner?.();
              }}
              title="Mark Read"
            >
              <Check size={12} />
            </button>
            <button
              className="btn"
              style={{ padding: "4px 7px", fontSize: 11 }}
              onClick={async () => {
                await mondayApi.dismissNotification(notifBanner.id);
                onDismissBanner?.();
              }}
              title="Dismiss"
            >
              <X size={12} />
            </button>
          </div>
        </div>
      </div>
    );
  }

  if (islandMode === "activity") {
    const wfMode = speakingState.active ? "speaking" : isListening ? "listening" : "thinking";
    const wfLevel = speakingState.active ? speakingLevel : isListening ? audioLevel : 0;
    const liveLine = speakingState.active
      ? speakingState.text
      : partialTranscript
        ? `"${partialTranscript}"`
        : thinkingStep && thinkingStep.phase !== "done"
          ? `${thinkingStep.title}${thinkingStep.detail ? ` — ${thinkingStep.detail}` : ""}`
          : activeTask
            ? `${activeTask.current_step_label} (${activeTask.progress_current}/${activeTask.progress_total})`
            : isListening
              ? "Listening — speak naturally"
              : lastReply || "Ready";

    return (
      <div style={{ width: "100%", height: "100%", padding: 3, background: "transparent" }}>
        <div
          onPointerDown={(e) => startDrag(e, false)}
          className="island-capsule island-enter is-active"
          style={{
            width: "100%",
            height: "100%",
            borderRadius: 20,
            padding: "9px 12px",
            display: "flex",
            flexDirection: "column",
            justifyContent: "space-between",
            gap: 6,
            cursor: "grab",
            userSelect: "none",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8, minWidth: 0 }}>
              <AIVoiceOrb {...sharedOrbProps} audioLevel={wfLevel} size={28} />
              <span style={{ fontSize: 12, fontWeight: 600, color: "#F5F5F5" }}>{statusPillText}</span>
              <RealAudioWaveform active={true} level={wfLevel} mode={wfMode} bars={10} height={14} />
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 5 }}>
              {speakingState.active && (
                <button
                  className="btn btn-danger"
                  style={{ padding: "3px 7px", fontSize: 11 }}
                  onClick={() => mondayApi.setVoiceState("stop_speaking")}
                  title="Stop Speaking"
                >
                  <VolumeX size={12} />
                </button>
              )}
              <button
                onClick={toggleMic}
                className={isListening ? "btn btn-primary" : "btn"}
                style={{ padding: "3px 7px", fontSize: 11 }}
                title="Toggle Mic"
              >
                {voice.mic_muted ? <MicOff size={12} /> : <Mic size={12} />}
              </button>
              <button
                className="btn"
                style={{ padding: "3px 6px" }}
                onClick={() => setManualExpanded(true)}
                title="Expand Card"
              >
                <Maximize2 size={12} />
              </button>
            </div>
          </div>
          <div
            style={{
              fontSize: 12,
              lineHeight: 1.35,
              color: "#E5E7EB",
              display: "-webkit-box",
              WebkitLineClamp: 2,
              WebkitBoxOrient: "vertical",
              overflow: "hidden",
            }}
          >
            {liveLine}
          </div>
        </div>
      </div>
    );
  }

  const wfMode = speakingState.active ? "speaking" : isListening ? "listening" : isThinking ? "thinking" : "idle";
  const wfLevel = speakingState.active ? speakingLevel : isListening ? audioLevel : 0;

  return (
    <div style={{ width: "100%", height: "100%", padding: 4, background: "transparent" }}>
      <div
        className={`island-capsule island-enter ${isActive ? "is-active" : ""}`}
        style={{
          width: "100%",
          height: "100%",
          borderRadius: 16,
          padding: 13,
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          gap: 10,
          overflow: "hidden",
          ...capsuleBgStyle,
        }}
      >
        <div
          onPointerDown={(e) => startDrag(e, false)}
          title="Drag anywhere to move Island"
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 8,
            cursor: "grab",
            userSelect: "none",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 10, minWidth: 0 }}>
            <AIVoiceOrb {...sharedOrbProps} audioLevel={wfLevel} size={38} />
            <div style={{ minWidth: 0 }}>
              <div style={{ fontSize: 13, fontWeight: 600, color: "#F5F5F5", display: "flex", alignItems: "center", gap: 8 }}>
                <span>MONDAY</span>
                <span style={{ fontSize: 11, fontWeight: 400, color: "#B4B4B4" }}>{statusPillText}</span>
              </div>
              <div style={{ marginTop: 2 }}>
                <RealAudioWaveform
                  active={wfMode !== "idle"}
                  level={wfLevel}
                  mode={wfMode}
                  bars={16}
                  height={14}
                />
              </div>
            </div>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
            <button
              className="btn"
              style={{ padding: "4px 8px", fontSize: 11 }}
              onClick={() => onChangeVoicePersona(voicePersona === "female" ? "male" : "female")}
              title="Switch Voice"
            >
              {voicePersona === "female" ? "Ava" : "Andrew"}
            </button>
            {speakingState.active && (
              <button
                className="btn btn-danger"
                style={{ padding: "4px 8px", fontSize: 11 }}
                onClick={() => mondayApi.setVoiceState("stop_speaking")}
                title="Stop Speaking"
              >
                <VolumeX size={12} />
              </button>
            )}
            <button className="btn" style={{ padding: 5 }} onClick={() => (window as any).mondayDesktop?.setIslandPositionPreset?.("top", sizePreset)} title="Snap Top">
              <ArrowUp size={12} />
            </button>
            <button className="btn" style={{ padding: 5 }} onClick={() => (window as any).mondayDesktop?.setIslandPositionPreset?.("bottom", sizePreset)} title="Snap Bottom">
              <ArrowDown size={12} />
            </button>
            <button className="btn" style={{ padding: 5 }} onClick={() => (window as any).mondayDesktop?.setIslandPositionPreset?.("left", sizePreset)} title="Snap Left">
              <ArrowLeft size={12} />
            </button>
            <button className="btn" style={{ padding: 5 }} onClick={() => (window as any).mondayDesktop?.setIslandPositionPreset?.("right", sizePreset)} title="Snap Right">
              <ArrowRight size={12} />
            </button>
            <button className="btn" style={{ padding: 5 }} onClick={() => (window as any).mondayDesktop?.openWorkspace?.()} title="Open Workspace">
              <Maximize2 size={12} />
            </button>
            <button
              className="btn"
              style={{ padding: "4px 8px", fontSize: 11 }}
              onClick={() => {
                setManualExpanded(false);
                setShowAlerts(false);
                (window as any).mondayDesktop?.setIslandFocusable?.(false);
              }}
              title="Close card (Esc)"
            >
              Close
            </button>
          </div>
        </div>

        <div
          style={{
            background: "rgba(255, 255, 255, 0.04)",
            border: "1px solid rgba(255, 255, 255, 0.09)",
            borderRadius: 12,
            padding: "10px 12px",
            flex: 1,
            overflowY: "auto",
            display: "flex",
            flexDirection: "column",
            gap: 8,
          }}
        >
          {pendingPreview ? (
            <div>
              <div style={{ fontSize: 11.5, fontWeight: 600, color: "#F59E0B", marginBottom: 4 }}>
                Confirm Action Before Running
              </div>
              <div style={{ fontSize: 12.5, color: "#F5F5F5", marginBottom: 6 }}>
                {pendingPreview.summary}
              </div>
              {editingPreview && (
                <input
                  className="input"
                  value={previewDraft}
                  onFocus={() => (window as any).mondayDesktop?.setIslandFocusable?.(true)}
                  onChange={(e) => setPreviewDraft(e.target.value)}
                  style={{ marginBottom: 8, fontSize: 12 }}
                />
              )}
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                <button
                  className="btn btn-primary"
                  style={{ padding: "5px 12px", fontSize: 11.5 }}
                  onClick={() => onResolvePreview?.(editingPreview ? "edit" : "confirm", editingPreview ? previewDraft : undefined)}
                >
                  {editingPreview ? "Review edit" : "Confirm"}
                </button>
                <button
                  className="btn"
                  style={{ padding: "5px 10px", fontSize: 11.5 }}
                  onClick={() => {
                    setEditingPreview(true);
                    (window as any).mondayDesktop?.setIslandFocusable?.(true);
                  }}
                >
                  Edit
                </button>
                <button
                  className="btn btn-danger"
                  style={{ padding: "5px 10px", fontSize: 11.5 }}
                  onClick={() => onResolvePreview?.("cancel")}
                >
                  Cancel
                </button>
              </div>
            </div>
          ) : pendingSolutions.length > 0 ? (
            <div>
              <div style={{ fontSize: 11.5, fontWeight: 600, color: "var(--accent)", marginBottom: 4 }}>Decision Needed</div>
              <div style={{ fontSize: 12.5, color: "#F5F5F5", marginBottom: 4 }}>{pendingSolutions[0].problem}</div>
              {pendingSolutions[0].why && <div style={{ fontSize: 11.5, color: "#B4B4B4", marginBottom: 3 }}>{pendingSolutions[0].why}</div>}
              <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 6 }}>
                {pendingSolutions[0].solutions.map((opt) => (
                  <button key={opt.id} className="btn btn-primary" style={{ padding: "5px 10px", fontSize: 11.5 }} onClick={() => mondayApi.resolveSolution(pendingSolutions[0].id, opt.id)}>
                    {opt.label}
                  </button>
                ))}
                <button className="btn btn-danger" style={{ padding: "5px 10px", fontSize: 11.5 }} onClick={() => mondayApi.resolveSolution(pendingSolutions[0].id, "cancel")}>
                  Cancel
                </button>
              </div>
            </div>
          ) : pendingPerms.length > 0 ? (
            <div>
              <div style={{ fontSize: 11.5, fontWeight: 600, color: "#E5B567", marginBottom: 4 }}>Permission Needed: {pendingPerms[0].capability}</div>
              <div style={{ fontSize: 12.5, color: "#F5F5F5", marginBottom: 4 }}>{pendingPerms[0].reason}</div>
              {pendingPerms[0].why && <div style={{ fontSize: 11.5, color: "#B4B4B4", marginBottom: 6 }}>{pendingPerms[0].why}</div>}
              <div style={{ display: "flex", gap: 6 }}>
                <button className="btn btn-primary" style={{ padding: "5px 10px", fontSize: 11.5 }} onClick={() => mondayApi.resolvePermission(pendingPerms[0].id, "allow_once")}>
                  Allow Once
                </button>
                <button className="btn" style={{ padding: "5px 10px", fontSize: 11.5 }} onClick={() => mondayApi.resolvePermission(pendingPerms[0].id, "always_in_scope")}>
                  Always
                </button>
                <button className="btn btn-danger" style={{ padding: "5px 10px", fontSize: 11.5 }} onClick={() => mondayApi.resolvePermission(pendingPerms[0].id, "deny")}>
                  Deny
                </button>
              </div>
            </div>
          ) : showAlerts ? (
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 12, fontWeight: 600, color: "#F5F5F5" }}>
                <span>Smart Notifications & Reminders</span>
                <div style={{ display: "flex", gap: 4 }}>
                  {notifications.length > 0 && (
                    <button className="btn" style={{ padding: "2px 7px", fontSize: 10.5 }} onClick={() => mondayApi.dismissAllNotifications()}>
                      Clear All
                    </button>
                  )}
                  <button className="btn" style={{ padding: "2px 8px", fontSize: 10.5 }} onClick={() => setShowAlerts(false)}>
                    Close
                  </button>
                </div>
              </div>
              {notifications.slice(0, 4).map((n) => (
                <div key={n.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6, padding: "5px 8px", borderRadius: 8, background: "rgba(255,255,255,0.05)", fontSize: 11.5 }}>
                  <div style={{ minWidth: 0, flex: 1 }}>
                    <div style={{ color: "#F5F5F5", fontWeight: 500, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                      {n.source_app}{n.sender ? ` • ${n.sender}` : ""}{n.group_count > 1 ? ` (${n.group_count})` : ""}
                    </div>
                    <div style={{ color: "#B4B4B4", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{n.title}</div>
                  </div>
                  <div style={{ display: "flex", gap: 3 }}>
                    <button className="btn" style={{ padding: "2px 5px" }} onClick={() => mondayApi.snoozeNotification(n.id, 15)} title="Snooze 15m"><Clock size={11} /></button>
                    <button className="btn" style={{ padding: "2px 5px" }} onClick={() => mondayApi.dismissNotification(n.id)} title="Dismiss"><X size={11} /></button>
                  </div>
                </div>
              ))}
              {reminders.filter((r) => r.status === "pending").slice(0, 3).map((r) => (
                <div key={r.id} style={{ fontSize: 11.5, color: "#B4B4B4", paddingLeft: 4 }}>
                  • Reminder: {r.title}
                </div>
              ))}
              {notifications.length === 0 && reminders.filter((r) => r.status === "pending").length === 0 && (
                <div style={{ fontSize: 12, color: "#808080", marginTop: 4 }}>No pending notifications or reminders.</div>
              )}
            </div>
          ) : (
            <>
              {(partialTranscript || voice.last_transcript) && (
                <div style={{ fontSize: 11.5, color: "#FBBF24", fontStyle: "italic" }}>
                  You: "{partialTranscript || voice.last_transcript}"
                </div>
              )}
              {thinkingStep && thinkingStep.phase !== "done" && (
                <div style={{ fontSize: 11.5, color: "#F59E0B" }}>
                  {thinkingStep.title}{thinkingStep.detail ? ` — ${thinkingStep.detail}` : ""}
                </div>
              )}
              <div style={{ fontSize: 13, lineHeight: 1.48, color: "#F5F5F5" }}>
                {speakingState.active ? speakingState.text : lastReply || "Ready for dictation or agent commands."}
              </div>
              {lastReply && !speakingState.active && (
                <div style={{ display: "flex", justifyContent: "flex-end", marginTop: 2 }}>
                  <button
                    className="btn"
                    style={{ padding: "3px 9px", fontSize: 11 }}
                    onClick={() => {
                      if (onOpenAnswer) onOpenAnswer(voice.active_conversation_id);
                      else (window as any).mondayDesktop?.openWorkspace?.();
                    }}
                  >
                    <ExternalLink size={11} />
                    Open answer
                  </button>
                </div>
              )}
              {activeTask && (
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, marginTop: 4 }}>
                  <div style={{ flex: 1 }}>
                    <div style={{ fontSize: 11.5, color: "#B4B4B4" }}>
                      {activeTask.current_step_label} ({activeTask.progress_current}/{activeTask.progress_total})
                    </div>
                    <div style={{ height: 3, borderRadius: 99, background: "rgba(255,255,255,0.1)", marginTop: 4, overflow: "hidden" }}>
                      <div
                        style={{
                          height: "100%",
                          width: `${Math.min(100, Math.round((activeTask.progress_current / Math.max(1, activeTask.progress_total)) * 100))}%`,
                          background: "var(--accent)",
                          transition: "width 200ms ease",
                        }}
                      />
                    </div>
                  </div>
                  <div style={{ display: "flex", gap: 4 }}>
                    <button className="btn" style={{ padding: "3px 7px", fontSize: 11 }} onClick={() => mondayApi.pauseTask(activeTask.id)} title="Pause"><Pause size={11} /></button>
                    <button className="btn btn-danger" style={{ padding: "3px 7px", fontSize: 11 }} onClick={() => mondayApi.cancelTask(activeTask.id)} title="Cancel"><Square size={11} /></button>
                  </div>
                </div>
              )}
            </>
          )}
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(6, 1fr)", gap: 5 }}>
          {[
            { label: "Phone", icon: Phone, onClick: () => quickRun("open phone link") },
            { label: `Alerts${alertCount ? ` (${alertCount})` : ""}`, icon: Bell, onClick: () => setShowAlerts((s) => !s) },
            { label: "Browser", icon: Chrome, onClick: () => quickRun("open browser") },
            { label: "Notes", icon: StickyNote, onClick: () => quickRun("list my notes") },
            { label: "Files", icon: FolderOpen, onClick: () => quickRun("open downloads") },
            { label: "Screen", icon: Terminal, onClick: () => quickRun("what is on my screen") },
          ].map((item) => (
            <button
              key={item.label}
              onClick={item.onClick}
              className="btn"
              style={{
                padding: "6px 3px",
                flexDirection: "column",
                gap: 3,
                fontSize: 10.5,
                background: "rgba(255, 255, 255, 0.04)",
              }}
            >
              <item.icon size={13} color="var(--accent)" />
              <span>{item.label}</span>
            </button>
          ))}
        </div>

        <form onSubmit={handleSubmit} style={{ display: "flex", gap: 6 }}>
          <button
            type="button"
            onClick={toggleMic}
            className={isListening ? "btn btn-primary" : "btn"}
            style={{ padding: "0 11px", fontSize: 12 }}
          >
            {voice.mic_muted ? <MicOff size={13} /> : <Mic size={13} />}
            {isListening ? "Listening" : "Speak"}
          </button>
          <input
            className="input"
            value={cmd}
            onFocus={() => (window as any).mondayDesktop?.setIslandFocusable?.(true)}
            onBlur={() => {
              if (!manualExpanded) (window as any).mondayDesktop?.setIslandFocusable?.(false);
            }}
            onChange={(e) => setCmd(e.target.value)}
            placeholder="Follow up or ask MONDAY..."
            style={{ padding: "7px 10px", fontSize: 12.5 }}
          />
          <button type="submit" className="btn btn-primary" style={{ padding: "0 11px" }} title="Send">
            <Send size={13} />
          </button>
        </form>
      </div>
    </div>
  );
};
