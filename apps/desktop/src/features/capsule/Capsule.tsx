import { useEffect, useState, type CSSProperties } from "react";
import { getRendererBridge } from "../../services/ipc";

type Preview = { id: string; summary: string; raw_command: string };
interface Props {
  phase: string;
  level: number;
  text: string;
  replying: boolean;
  hidden: boolean;
  preview: Preview | null;
  onResolve: (action: "confirm" | "edit" | "cancel", edited?: string) => Promise<void>;
}

export function Capsule({ phase, level, text, replying, hidden, preview, onResolve }: Props) {
  const [visibleText, setVisibleText] = useState(text);
  const [draft, setDraft] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    setVisibleText(text);
    if (!text) return;
    const timer = window.setTimeout(() => setVisibleText(""), 4000);
    return () => window.clearTimeout(timer);
  }, [text]);
  useEffect(() => setDraft(null), [preview?.id]);

  useEffect(() => {
    void getRendererBridge()?.layoutCapsule?.({
      active: phase !== "idle" || Boolean(visibleText || preview),
      interactive: Boolean(preview),
      hidden,
    }).catch(() => {});
  }, [phase, visibleText, preview, hidden]);

  async function resolve(action: "confirm" | "edit" | "cancel") {
    if (!preview || busy) return;
    setBusy(true);
    try {
      await onResolve(action, action === "edit" ? draft?.trim() : undefined);
    } finally {
      setBusy(false);
    }
  }

  if (hidden) return null;
  const words = visibleText.trim().split(/\s+/).filter(Boolean).slice(-30);
  return (
    <main className="voice-capsule" data-phase={phase} onKeyDown={(event) => {
      if (event.key === "Escape" && preview) void resolve("cancel");
    }}>
      <div className="voice-capsule-orb" style={{ "--capsule-level": Math.max(0, Math.min(1, level)) } as CSSProperties} aria-label="MONDAY voice activity" />
      {!preview && words.length > 0 && (
        <div className="voice-capsule-text" data-replying={replying} role="status">
          {words.map((word, index) => (
            <span key={`${index}:${word}`} style={{ animationDelay: replying ? `${index * 65}ms` : undefined }}>{word}{" "}</span>
          ))}
        </div>
      )}
      {preview && (
        <div className="voice-capsule-text">
          <p>{preview.summary}</p>
          {draft !== null && <input className="input" aria-label="Edit action" value={draft} onChange={(event) => setDraft(event.target.value)} />}
          <div className="voice-capsule-actions">
            <button disabled={busy || (draft !== null && !draft.trim())} onClick={() => void resolve(draft === null ? "confirm" : "edit")}>
              {draft === null ? "Confirm" : "Review edit"}
            </button>
            <button disabled={busy} onClick={() => setDraft(preview.raw_command)}>Edit</button>
            <button disabled={busy} onClick={() => void resolve("cancel")}>Cancel</button>
          </div>
        </div>
      )}
    </main>
  );
}
