import { useState, type FormEvent } from "react";
import { Dialog } from "../../components/ui/Dialog";
import { getRendererBridge } from "../../services/ipc";

const topics = [
  { title: "Getting started", text: "Open Dashboard to view your current shortcuts, talk to MONDAY, or check recent activity. Open Settings from your profile menu to test your microphone." },
  { title: "Shortcuts", text: "Open Settings from the profile menu to review Dictation Mode and Agent Mode assignments. Alt+` cycles through recent conversations. Ctrl+Shift+X stops current work." },
  { title: "Dictation", text: "Choose None, Light, or Full Polish on the Dictation page. Use spelling rules for names and replacements for phrases you use often." },
  { title: "Agent", text: "Ask a question in the dashboard or capsule. Review a pending action and choose Confirm, Edit, or Cancel." },
  { title: "Connecting apps", text: "Open Apps and choose a provider. Google Calendar opens the Calendar connection screen. Other services show setup requirements while their authorization flow is unavailable." },
  { title: "Privacy", text: "Use Private Mode in Settings to keep new dictation out of history. Saved feedback stays on this computer." },
  { title: "Troubleshooting", text: "If a page cannot load, use Reload to retry. For audio issues, check the selected input in Settings and confirm microphone access in Windows." },
];

interface Props {
  initial: "docs" | "feedback";
  onClose: () => void;
}

export function SupportCenter({ initial, onClose }: Props) {
  const [tab, setTab] = useState(initial);
  const [query, setQuery] = useState("");
  const [kind, setKind] = useState("Problem");
  const [message, setMessage] = useState("");
  const [status, setStatus] = useState("");
  const [saving, setSaving] = useState(false);
  const visible = topics.filter(({ title, text }) => `${title} ${text}`.toLowerCase().includes(query.trim().toLowerCase()));

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!message.trim() || saving) return;
    setSaving(true);
    setStatus("");
    try {
      const save = getRendererBridge()?.saveFeedback;
      if (!save) throw new Error("Open MONDAY in Electron to save feedback.");
      const saved = await save({ kind, message: message.trim() });
      setStatus(`Saved locally as ${saved.name}.`);
      setMessage("");
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "Could not save feedback.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <Dialog title="MONDAY Help" onClose={onClose}>
      <div className="support-tabs" aria-label="Help sections">
        <button className="btn" aria-pressed={tab === "docs"} onClick={() => setTab("docs")}>Documentation</button>
        <button className="btn" aria-pressed={tab === "feedback"} onClick={() => setTab("feedback")}>Feedback</button>
      </div>
      {tab === "docs" ? (
        <section className="support-stack">
          <label>Search documentation<input className="input" value={query} onChange={(event) => setQuery(event.target.value)} /></label>
          {visible.map((topic) => <details className="card" key={topic.title}><summary>{topic.title}</summary><p>{topic.text}</p></details>)}
          {visible.length === 0 && <p>No help topics match your search.</p>}
        </section>
      ) : (
        <form className="support-stack" onSubmit={submit}>
          <label>Type<select className="input" value={kind} onChange={(event) => setKind(event.target.value)}>
            <option>Problem</option><option>Suggestion</option><option>Question</option>
          </select></label>
          <label>Message<textarea className="input" rows={5} maxLength={8000} value={message} onChange={(event) => setMessage(event.target.value)} required /></label>
          <button className="btn btn-primary" disabled={saving || !message.trim()} type="submit">Save feedback locally</button>
          {status && <p role="status">{status}</p>}
        </form>
      )}
    </Dialog>
  );
}
