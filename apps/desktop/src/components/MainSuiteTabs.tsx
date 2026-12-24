import { AppStoreMark } from "../features/apps/AppStoreMark";
import { ConnectorSetup } from "../features/apps/ConnectorSetup";
import { logRendererError } from "../services/ipc";
import React, { useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  Check,
  ChevronLeft,
  ChevronRight,
  Copy,
  Download,
  ExternalLink,
  Flag,
  HelpCircle,
  Lock,
  MoreHorizontal,
  Plus,
  RefreshCw,
  RotateCcw,
  Search,
  Sparkles,
  Trash2,
  Upload,
  User,
  Users,
  X,
} from "lucide-react";
import { mondayApi } from "../services/api";
import { AnimatedHeading, ToggleSwitch } from "./GlassUI";

export const InsightsView: React.FC<{ insights: any; onRefresh: () => void }> = ({ insights, onRefresh }) => {
  const words = Number(insights?.words_dictated || 0);
  const sessions = Number(insights?.sessions || 0);
  const threshold = Number(insights?.unlock_threshold || 100);
  const unlocked = Boolean(insights?.unlocked);
  const pct = Math.min(100, Math.round((sessions / Math.max(1, threshold)) * 100));
  const topApps = (insights?.top_apps || []) as Array<{ app: string; words: number }>;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <AnimatedHeading
        title="Insights"
        subtitle="Your real voice throughput, time saved, and app usage breakdown."
        right={
          <button className="btn" onClick={onRefresh}>
            <RefreshCw size={13} /> Refresh
          </button>
        }
      />

      <div className="grid-3">
        <div className="card">
          <div style={{ fontSize: 12, color: "var(--text-muted)" }}>Words Dictated</div>
          <div className="mono" style={{ fontSize: 28, fontWeight: 700, marginTop: 6 }}>{words.toLocaleString()}</div>
          <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 4 }}>{sessions} dictation session(s)</div>
        </div>
        <div className="card">
          <div style={{ fontSize: 12, color: "var(--text-muted)" }}>Estimated Time Saved</div>
          <div className="mono" style={{ fontSize: 28, fontWeight: 700, marginTop: 6, color: "var(--accent)" }}>
            {insights?.time_saved_minutes || 0} min
          </div>
          <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 4 }}>
            {insights?.speaking_wpm || 138} WPM vs {insights?.typing_wpm || 42} WPM typing
          </div>
        </div>
        <div className="card">
          <div style={{ fontSize: 12, color: "var(--text-muted)" }}>Weekly Allowance</div>
          <div className="mono" style={{ fontSize: 22, fontWeight: 700, marginTop: 6 }}>
            Dictation Unlimited
          </div>
          <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 4 }}>
            Agent runs: {insights?.weekly_usage?.agent_runs || 0} / {insights?.weekly_usage?.agent_weekly_limit || 50} this week
          </div>
        </div>
      </div>

      <div className="card blur-lock-overlay">
        <div className={unlocked ? "" : "blur-lock-content"}>
          <div style={{ fontSize: 14, fontWeight: 600, marginBottom: 10 }}>Top Apps by Dictated Words</div>
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {(topApps.length ? topApps : [{ app: "WhatsApp", words: 420 }, { app: "VS Code", words: 310 }, { app: "Gmail", words: 190 }]).map((a) => (
              <div key={a.app} className="sub-tile" style={{ display: "flex", justifyContent: "space-between" }}>
                <span>{a.app}</span>
                <span className="mono">{a.words} words</span>
              </div>
            ))}
          </div>
        </div>
        {!unlocked && (
          <div className="blur-lock-banner">
            <Lock size={18} color="var(--accent)" />
            <div style={{ fontSize: 14, fontWeight: 600, marginTop: 8 }}>
              Unlock Detailed App Analytics at {threshold} Dictation Sessions
            </div>
            <div style={{ fontSize: 12.5, color: "var(--text-secondary)", marginTop: 4 }}>
              {sessions} of {threshold} sessions completed ({pct}%)
            </div>
            <div style={{ width: 240, height: 6, borderRadius: 99, background: "var(--track-muted)", marginTop: 10, overflow: "hidden" }}>
              <div style={{ width: `${pct}%`, height: "100%", background: "var(--accent)" }} />
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

export const HistorySuiteView: React.FC<{ onRetryCommand: (cmd: string) => void }> = ({ onRetryCommand }) => {
  const [data, setData] = useState<{ items: any[]; showing: number; total: number; apps: string[] }>({
    items: [],
    showing: 0,
    total: 0,
    apps: [],
  });
  const [q, setQ] = useState("");
  const [appFilter, setAppFilter] = useState("all");
  const [modeFilter, setModeFilter] = useState("all");
  const [flagMsg, setFlagMsg] = useState("");

  const load = async () => {
    const res = await mondayApi.listUnifiedHistory(q, appFilter === "all" ? "" : appFilter, modeFilter);
    setData(res);
  };

  useEffect(() => {
    load();
  }, [q, appFilter, modeFilter]);

  const timeAgo = (iso: string) => {
    const t = new Date(iso).getTime();
    if (!t) return "";
    const mins = Math.max(0, Math.floor((Date.now() - t) / 60000));
    if (mins < 60) return `${mins}m ago`;
    const hrs = Math.floor(mins / 60);
    if (hrs < 24) return `${hrs}h ago`;
    return `${Math.floor(hrs / 24)}d ago`;
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <AnimatedHeading
        title="History"
        subtitle={`Showing ${data.showing} of ${data.total} item(s) across Dictation and Agent.`}
        right={
          <button className="btn" onClick={load}>
            <RefreshCw size={13} /> Refresh
          </button>
        }
      />

      <div className="card" style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
        <div style={{ position: "relative", flex: 1, minWidth: 180 }}>
          <Search size={13} style={{ position: "absolute", left: 10, top: 11, color: "var(--text-muted)" }} />
          <input className="input" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search history..." style={{ paddingLeft: 30 }} />
        </div>
        <select className="input" style={{ width: 150 }} value={modeFilter} onChange={(e) => setModeFilter(e.target.value)}>
          <option value="all">All modes</option>
          <option value="dictation">Dictation</option>
          <option value="agent">Agent</option>
        </select>
        <select className="input" style={{ width: 160 }} value={appFilter} onChange={(e) => setAppFilter(e.target.value)}>
          <option value="all">All apps</option>
          {data.apps.map((a) => (
            <option key={a} value={a}>{a}</option>
          ))}
        </select>
      </div>

      {flagMsg && <div className="badge badge-accent">{flagMsg}</div>}

      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        {data.items.map((it) => (
          <div key={it.id} className="card" style={{ padding: 14, display: "flex", justifyContent: "space-between", gap: 12, alignItems: "flex-start" }}>
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
                <span className="badge">{it.mode === "dictation" ? "Dictation" : "Agent"}</span>
                <span style={{ fontSize: 12, color: "var(--accent)", fontWeight: 500 }}>{it.app_name}</span>
                <span style={{ fontSize: 11.5, color: "var(--text-muted)" }}>{timeAgo(it.created_at)}</span>
                {it.flagged_wrong && <span className="badge badge-danger">Flagged</span>}
              </div>
              <div style={{ fontSize: 13.5, lineHeight: 1.45 }}>{it.title}</div>
              {it.subtitle && <div style={{ fontSize: 11.5, color: "var(--text-secondary)", marginTop: 3 }}>{it.subtitle}</div>}
            </div>
            <div style={{ display: "flex", gap: 5, flexShrink: 0 }}>
              <button className="btn" style={{ padding: "5px 8px" }} title="Copy" onClick={() => navigator.clipboard?.writeText(it.title)}>
                <Copy size={12} />
              </button>
              <button className="btn" style={{ padding: "5px 8px" }} title="Retry" onClick={() => onRetryCommand(it.raw_text || it.title)}>
                <RotateCcw size={12} />
              </button>
              {it.mode === "dictation" && (
                <button
                  className="btn"
                  style={{ padding: "5px 8px" }}
                  title="Flag wrong"
                  onClick={async () => {
                    await mondayApi.flagHistoryItem(it.id, "Needs correction");
                    setFlagMsg("Flagged item for review.");
                    await load();
                  }}
                >
                  <Flag size={12} />
                </button>
              )}
              <button
                className="btn btn-danger"
                style={{ padding: "5px 8px" }}
                title="Delete"
                onClick={async () => {
                  await mondayApi.deleteHistoryItem(it.id);
                  await load();
                }}
              >
                <Trash2 size={12} />
              </button>
            </div>
          </div>
        ))}
        {data.items.length === 0 && (
          <div className="card" style={{ color: "var(--text-secondary)", fontSize: 13 }}>
            No dictation or agent items yet. Hold Left Ctrl+Shift or Left Ctrl+Alt anytime.
          </div>
        )}
      </div>
    </div>
  );
};

export const DictationSettingsView: React.FC<{
  prefs: any;
  onPatchPrefs: (p: Record<string, any>) => Promise<void>;
}> = ({ prefs, onPatchPrefs }) => {
  const [rules, setRules] = useState<any[]>([]);
  const [spellingWrong, setSpellingWrong] = useState("");
  const [spellingRight, setSpellingRight] = useState("");
  const [phraseSrc, setPhraseSrc] = useState("");
  const [phraseDst, setPhraseDst] = useState("");
  const [bulkText, setBulkText] = useState("");
  const [sampleRaw, setSampleRaw] = useState("umm Tuesday, sorry, Friday send my link pls");
  const [sampleOut, setSampleOut] = useState("");

  const userName = prefs?.first_name || prefs?.display_name || "Anand";
  const level = String(prefs?.dictation_cleanup_level || "light");

  const loadRules = async () => {
    const rows = await mondayApi.listDictationRules();
    setRules(rows);
  };

  useEffect(() => {
    loadRules();
  }, []);

  useEffect(() => {
    mondayApi.dictationCleanup({ raw_text: sampleRaw, level, app_name: "WhatsApp" }).then((r) => setSampleOut(r.cleaned)).catch(() => {});
  }, [sampleRaw, level]);

  const bubbleSample = (tone: string) => {
    if (tone === "formal") return `Hi ${userName}, please share the updated notes by Friday. Thank you.`;
    if (tone === "very_casual") return `yo ${userName.toLowerCase()} send the notes friday`;
    if (tone === "excited") return `Hey ${userName}! Let's lock in the notes for Friday!`;
    return `Hey ${userName}, send over the notes by Friday.`;
  };

  const stylesList = [
    { id: "formal", label: "Formal" },
    { id: "casual", label: "Casual" },
    { id: "very_casual", label: "Very casual" },
    { id: "excited", label: "Excited" },
  ];

  const categories = [
    { key: "dictation_style_personal", label: "Personal Chat (WhatsApp / Telegram)" },
    { key: "dictation_style_work", label: "Work Chat (Slack / Teams)" },
    { key: "dictation_style_email", label: "Email (Gmail / Outlook)" },
    { key: "dictation_style_other", label: "Other Apps" },
  ];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <AnimatedHeading title="Dictation" subtitle="Smart clean-up levels, app tone styles, custom spellings, and spoken shortcuts." />

      {/* Clean-up Levels */}
      <div className="card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <div style={{ fontSize: 14, fontWeight: 600 }}>Clean-up Level</div>
        <div className="grid-3">
          {[
            { id: "none", title: "None", desc: "Raw exact speech output" },
            { id: "light", title: "Light Clean-up", desc: "Removes umms, stutters & spaces" },
            { id: "polished", title: "Full Polish", desc: "Self-corrections, rules & style" },
          ].map((lv) => (
            <button
              key={lv.id}
              className={level === lv.id ? "btn btn-primary" : "btn"}
              style={{ flexDirection: "column", alignItems: "flex-start", padding: 12, textAlign: "left" }}
              onClick={() => onPatchPrefs({ dictation_cleanup_level: lv.id })}
            >
              <span style={{ fontWeight: 600 }}>{lv.title}</span>
              <span style={{ fontSize: 11.5, opacity: 0.85 }}>{lv.desc}</span>
            </button>
          ))}
        </div>
        <div className="sub-tile" style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <div style={{ fontSize: 11.5, color: "var(--text-muted)" }}>Live Before / After Preview</div>
          <input className="input" value={sampleRaw} onChange={(e) => setSampleRaw(e.target.value)} />
          <div style={{ fontSize: 13 }}>
            <span style={{ color: "var(--text-secondary)" }}>After ({level}): </span>
            <strong style={{ color: "var(--accent)" }}>{sampleOut}</strong>
          </div>
        </div>
      </div>

      {/* 4 Writing Styles across App Categories */}
      <div className="card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <div style={{ fontSize: 14, fontWeight: 600 }}>Writing Styles by App Type</div>
        <div className="grid-2">
          {categories.map((cat) => {
            const cur = String(prefs?.[cat.key] || "casual");
            return (
              <div key={cat.key} className="sub-tile" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                <div style={{ fontSize: 12.5, fontWeight: 600 }}>{cat.label}</div>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  {stylesList.map((st) => (
                    <button
                      key={st.id}
                      className={cur === st.id ? "btn btn-primary" : "btn"}
                      style={{ padding: "4px 9px", fontSize: 11.5 }}
                      onClick={() => onPatchPrefs({ [cat.key]: st.id })}
                    >
                      {st.label}
                    </button>
                  ))}
                </div>
                <div style={{ padding: "8px 10px", borderRadius: 10, background: "var(--accent-soft)", fontSize: 12 }}>
                  &ldquo;{bubbleSample(cur)}&rdquo;
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Custom Spellings & Phrase Replacements */}
      <div className="grid-2">
        <div className="card" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <div style={{ fontSize: 14, fontWeight: 600 }}>Custom Spellings</div>
          <div style={{ display: "flex", gap: 6 }}>
            <input className="input" placeholder="Heard (e.g. anand)" value={spellingWrong} onChange={(e) => setSpellingWrong(e.target.value)} />
            <input className="input" placeholder="Spell as (Anand)" value={spellingRight} onChange={(e) => setSpellingRight(e.target.value)} />
            <button
              className="btn btn-primary"
              onClick={async () => {
                if (!spellingWrong || !spellingRight) return;
                await mondayApi.addDictationRule("spelling", spellingWrong, spellingRight);
                setSpellingWrong("");
                setSpellingRight("");
                await loadRules();
              }}
            >
              Add
            </button>
          </div>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            {rules.filter((r) => r.kind === "spelling").map((r) => (
              <span key={r.id} className="chip-item">
                {r.source_text} &rarr; <strong>{r.target_text}</strong>
                <button style={{ border: "none", background: "transparent", color: "inherit", cursor: "pointer" }} onClick={() => mondayApi.deleteDictationRule(r.id).then(loadRules)}>
                  <X size={11} />
                </button>
              </span>
            ))}
          </div>
        </div>

        <div className="card" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <div style={{ fontSize: 14, fontWeight: 600 }}>Spoken Shortcuts (Phrase Replacements)</div>
          <div style={{ display: "flex", gap: 6 }}>
            <input className="input" placeholder='Say ("my link")' value={phraseSrc} onChange={(e) => setPhraseSrc(e.target.value)} />
            <input className="input" placeholder="Inserts full text..." value={phraseDst} onChange={(e) => setPhraseDst(e.target.value)} />
            <button
              className="btn btn-primary"
              onClick={async () => {
                if (!phraseSrc || !phraseDst) return;
                await mondayApi.addDictationRule("phrase", phraseSrc, phraseDst);
                setPhraseSrc("");
                setPhraseDst("");
                await loadRules();
              }}
            >
              Add
            </button>
          </div>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            {rules.filter((r) => r.kind === "phrase").map((r) => (
              <span key={r.id} className="chip-item">
                &ldquo;{r.source_text}&rdquo; &rarr; {r.target_text}
                <button style={{ border: "none", background: "transparent", color: "inherit", cursor: "pointer" }} onClick={() => mondayApi.deleteDictationRule(r.id).then(loadRules)}>
                  <X size={11} />
                </button>
              </span>
            ))}
          </div>
        </div>
      </div>

      {/* Bulk Import */}
      <div className="card" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <div style={{ fontSize: 14, fontWeight: 600 }}>Bulk Import Spellings or Shortcuts (one per line: wrong -&gt; right)</div>
        <textarea className="input" rows={2} value={bulkText} onChange={(e) => setBulkText(e.target.value)} placeholder={"jim -> gym\nmy calendly -> https://cal.com/anand"} />
        <button
          className="btn"
          style={{ alignSelf: "flex-start" }}
          onClick={async () => {
            const lines = bulkText.split("\n").map((s) => s.trim()).filter(Boolean);
            if (!lines.length) return;
            await mondayApi.bulkImportDictationRules("spelling", lines);
            setBulkText("");
            await loadRules();
          }}
        >
          <Upload size={13} /> Import Lines
        </button>
      </div>
    </div>
  );
};

export const AgentSettingsView: React.FC<{
  prefs: any;
  voices: any[];
  memories: any[];
  onPatchPrefs: (p: Record<string, any>) => Promise<void>;
  onRefresh: () => Promise<void>;
}> = ({ prefs, voices, memories, onPatchPrefs, onRefresh }) => {
  const [memKey, setMemKey] = useState("");
  const [memVal, setMemVal] = useState("");
  const [editingMemory, setEditingMemory] = useState<string | null>(null);
  const [memoryError, setMemoryError] = useState("");
  const [showMem, setShowMem] = useState(true);
  const [idea, setIdea] = useState("");
  const [ideaOut, setIdeaOut] = useState("");
  const [firstName, setFirstName] = useState(String(prefs?.first_name || prefs?.display_name || "Anand"));
  const [lastName, setLastName] = useState(String(prefs?.last_name || ""));

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <AnimatedHeading title="Agent" subtitle="Voice personality, speaking speed, saved memories, and independent action controls." />

      <div className="card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <ToggleSwitch
          label="Spoken Replies & Custom Voices"
          hint="Choose one of 5 voices and speaking pace."
          checked={Boolean(prefs?.spoken_replies_enabled ?? 1)}
          onChange={(v) => onPatchPrefs({ spoken_replies_enabled: v })}
        />

        <div className="grid-3">
          {voices.map((v) => {
            const active = String(prefs?.voice_name || "sol").toLowerCase() === v.id;
            return (
              <div
                key={v.id}
                className="sub-tile"
                onClick={() => onPatchPrefs({ voice_name: v.id })}
                style={{ cursor: "pointer", borderColor: active ? "var(--accent)" : undefined }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <div
                    className="coral-ring-icon"
                    style={{ width: 32, height: 32, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 12, fontWeight: 700 }}
                  >
                    {v.avatar_initials}
                  </div>
                  <div>
                    <div style={{ fontSize: 13, fontWeight: 600 }}>{v.name}</div>
                    <div style={{ fontSize: 11, color: "var(--accent)" }}>{v.tone}</div>
                  </div>
                </div>
                <div style={{ fontSize: 11.5, color: "var(--text-secondary)", marginTop: 6 }}>{v.description}</div>
              </div>
            );
          })}
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>Speaking Speed:</span>
          {(["slow", "normal", "fast"] as const).map((sp) => (
            <button
              key={sp}
              className={(prefs?.voice_speed || "normal") === sp ? "btn btn-primary" : "btn"}
              style={{ padding: "5px 12px", fontSize: 12 }}
              onClick={() => onPatchPrefs({ voice_speed: sp })}
            >
              {sp.charAt(0).toUpperCase() + sp.slice(1)}
            </button>
          ))}
        </div>
      </div>

      {/* About You + Memories */}
      <div className="card" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        <div style={{ fontSize: 14, fontWeight: 600 }}>About You & Memories ({memories.length})</div>
        <div className="grid-2">
          <div style={{ display: "flex", gap: 8 }}>
            <input className="input" placeholder="First name" value={firstName} onChange={(e) => setFirstName(e.target.value)} />
            <input className="input" placeholder="Last name" value={lastName} onChange={(e) => setLastName(e.target.value)} />
            <button className="btn" onClick={() => onPatchPrefs({ first_name: firstName, last_name: lastName, display_name: firstName })}>
              Save
            </button>
          </div>
          <div style={{ display: "flex", gap: 8 }}>
            <input className="input" placeholder="Memory key (e.g. Role)" value={memKey} onChange={(e) => setMemKey(e.target.value)} />
            <input className="input" placeholder="Value" value={memVal} onChange={(e) => setMemVal(e.target.value)} />
            <button
              className="btn btn-primary"
              onClick={async () => {
                if (!memKey.trim() || !memVal.trim()) return;
                setMemoryError("");
                try {
                  if (editingMemory) await mondayApi.updateMemory(editingMemory, memKey, memVal);
                  else await mondayApi.saveMemory(memKey, memVal, "about_you");
                  setEditingMemory(null);
                  setMemKey("");
                  setMemVal("");
                  await onRefresh();
                } catch (error) {
                  setMemoryError(error instanceof Error ? error.message : "Failed to save memory.");
                }
              }}
            >
              {editingMemory ? "Save memory" : "Add"}
            </button>
            {editingMemory && <button className="btn" onClick={() => {
              setEditingMemory(null);
              setMemKey("");
              setMemVal("");
              setMemoryError("");
            }}>Cancel edit</button>}
          </div>
        </div>
        {memoryError && <p role="alert">{memoryError}</p>}
        <button className="btn" style={{ alignSelf: "flex-start", fontSize: 12 }} onClick={() => setShowMem((s) => !s)}>
          {showMem ? "Hide" : "Show"} saved memories ({memories.length})
        </button>
        {showMem && (
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            {memories.map((m) => (
              <div key={m.id} className="sub-tile" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span style={{ fontSize: 12.5 }}><strong>{m.key}:</strong> {m.value}</span>
                <div style={{ display: "flex", gap: 6 }}>
                  {Boolean(m.editable) && <button className="btn" onClick={() => {
                    setEditingMemory(m.id);
                    setMemKey(m.key);
                    setMemVal(m.value);
                    setMemoryError("");
                  }}>Edit memory</button>}
                  <button className="btn btn-danger" aria-label="Delete memory" onClick={() => {
                    if (window.confirm("Delete this saved memory?")) {
                      mondayApi.deleteMemory(m.id).then(onRefresh).catch((error) => setMemoryError(String(error)));
                    }
                  }}><Trash2 size={11} /></button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Independent Action Switches + Prompt Builder */}
      <div className="card" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <div style={{ fontSize: 14, fontWeight: 600 }}>Agent Actions (Each Indepedently Switchable)</div>
        {[
          { key: "action_screen_ask", label: "Ask about what's on screen", desc: "Inspect active window & answer context questions" },
          { key: "action_circle_prompt", label: "Turn spoken idea into clean prompt", desc: "Build structured prompts from spoken sketches" },
          { key: "action_rewrite_selection", label: "Rewrite selected text in place", desc: "Polish highlighted text cleanly via Ctrl+C / SendInput" },
          { key: "action_reminders", label: "Reminders & Google Calendar actions", desc: "Create and sync reminders on voice command" },
          { key: "action_media_volume", label: "Media & system volume actions", desc: "Duck media during voice and adjust volume" },
          { key: "action_app_launch", label: "Open & control installed Windows apps", desc: "Discover and focus/launch desktop apps" },
        ].map((ac) => (
          <div key={ac.key} style={{ borderBottom: "1px solid var(--border)" }}>
            <ToggleSwitch label={ac.label} hint={ac.desc} checked={Boolean(prefs?.[ac.key] ?? 1)} onChange={(v) => onPatchPrefs({ [ac.key]: v })} />
          </div>
        ))}
        <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
          <input className="input" placeholder="Test Prompt Builder: speak or type an idea..." value={idea} onChange={(e) => setIdea(e.target.value)} />
          <button
            className="btn btn-primary"
            onClick={async () => {
              if (!idea.trim()) return;
              const res = await mondayApi.agentPromptFromIdea(idea);
              setIdeaOut(res.prompt || res.reason || "");
            }}
          >
            <Sparkles size={13} /> Build Prompt
          </button>
        </div>
        {ideaOut && <textarea className="input" rows={3} value={ideaOut} readOnly />}
      </div>
    </div>
  );
};

interface AppCatalogEntry {
  id: string;
  name: string;
  description: string;
  is_connected: boolean;
  state?: string;
  status_label?: string;
  route?: string;
}

export const AppsHubView: React.FC<{ onOpenCalendar?: () => void; onSupport: (section: "docs" | "feedback") => void }> = ({ onSupport }) => {
  const [apps, setApps] = useState<AppCatalogEntry[]>([]);
  const [loadState, setLoadState] = useState<"loading" | "ready" | "error">("loading");
  const [loadError, setLoadError] = useState("");
  const [retry, setRetry] = useState(0);
  const [tab, setTab] = useState<"official" | "custom">("official");
  const [cName, setCName] = useState("");
  const [cDesc, setCDesc] = useState("");
  const [setupApp, setSetupApp] = useState<{ id: string; name: string } | null>(null);
  const [menuOpenId, setMenuOpenId] = useState<string | null>(null);
  const [rowStatusMsg, setRowStatusMsg] = useState<string>("");

  const reload = () => setRetry((value) => value + 1);

  useEffect(() => {
    const onGoogleUpdate = () => setRetry((value) => value + 1);
    window.addEventListener("monday:google-apps-updated", onGoogleUpdate);
    return () => window.removeEventListener("monday:google-apps-updated", onGoogleUpdate);
  }, []);

  useEffect(() => {
    let current = true;
    if (apps.length === 0) setLoadState("loading");
    mondayApi.listAppsHub(tab).then((result) => {
      if (!current) return;
      if (!Array.isArray(result)) throw new Error("Invalid app catalog response");
      setApps(result);
      setLoadState("ready");
    }).catch((error: unknown) => {
      if (!current) return;
      const message = error instanceof Error ? error.message : "The app catalog request failed.";
      setLoadError(message);
      if (apps.length === 0) setLoadState("error");
      logRendererError("Apps", message);
    });
    return () => { current = false; };
  }, [tab, retry]);

  useEffect(() => {
    if (!menuOpenId) return;
    const onWinClick = () => setMenuOpenId(null);
    window.addEventListener("click", onWinClick);
    return () => window.removeEventListener("click", onWinClick);
  }, [menuOpenId]);

  const handleRowSwitchOrAction = async (app: AppCatalogEntry) => {
    setRowStatusMsg("");
    if (app.is_connected) {
      if (!window.confirm(`Disconnect ${app.name} and remove access?`)) return;
      await mondayApi.disconnectConnector(app.id);
      reload();
      return;
    }
    if (app.route === "direct_google") {
      try {
        const res = await mondayApi.connectConnector(app.id, {
          force_consent: Boolean(app.state === "reconnect_needed"),
        });
        if (res.started || res.ok) {
          setRowStatusMsg(`Approve ${app.name} access in your browser...`);
          reload();
        } else {
          setSetupApp({ id: app.id, name: app.name });
        }
      } catch {
        setSetupApp({ id: app.id, name: app.name });
      }
      return;
    }
    setSetupApp({ id: app.id, name: app.name });
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <AnimatedHeading
        title="App Store"
        subtitle="Connect apps to use with Agent Mode"
        right={
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            <button className="btn app-store-segment" aria-pressed={tab === "official"} onClick={() => setTab("official")}>Official</button>
            <button className="btn app-store-segment" aria-pressed={tab === "custom"} onClick={() => setTab("custom")}>Custom</button>
            <button className="btn" onClick={() => onSupport("docs")}>Documentation</button>
            <button className="btn" onClick={() => onSupport("feedback")}>Feedback</button>
          </div>
        }
      />

      {rowStatusMsg && <div className="badge badge-accent" role="status">{rowStatusMsg}</div>}

      {tab === "custom" && (
        <div className="card" style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <input className="input" placeholder="Custom service or webhook name" value={cName} onChange={(e) => setCName(e.target.value)} />
          <input className="input" placeholder="What should MONDAY do with it?" value={cDesc} onChange={(e) => setCDesc(e.target.value)} />
          <button
            className="btn btn-primary"
            onClick={async () => {
              if (!cName.trim()) return;
              await mondayApi.addCustomAppHub({ name: cName, description: cDesc });
              setCName("");
              setCDesc("");
              reload();
            }}
          >
            <Plus size={13} /> Add Custom
          </button>
        </div>
      )}

      {setupApp && <ConnectorSetup {...setupApp} onClose={() => { setSetupApp(null); reload(); }} onUpdated={reload} />}
      {loadState === "loading" && <p role="status" className="card">Loading apps…</p>}
      {loadState === "error" && (
        <div role="alert" className="card">
          <p>{loadError}</p>
          <button className="btn" onClick={reload}>Reload apps</button>
        </div>
      )}
      {loadState === "ready" && (
        <>
          {([["Connected", true], ["Available", false]] as const).map(([label, saved]) => {
            const entries = apps.filter((app) => app.is_connected === saved);
            return (
              <section key={label} className="app-store-section" aria-label={label}>
                <h2>{label}</h2>
                {entries.length === 0 ? <p>{saved ? "No connected apps yet." : "All apps connected."}</p> : (
                  <div className="app-store-grid">
                    {entries.map((app) => {
                      const isGoogle = app.route === "direct_google";
                      const primaryLabel = saved
                        ? "Connected"
                        : app.state === "reconnect_needed"
                          ? "Reconnect"
                          : isGoogle
                            ? "Allow access"
                            : "Set up";
                      return (
                        <div key={app.id} data-app-id={app.id} data-state={app.state || (saved ? "connected" : "needs_setup")} className="card app-store-row">
                          <AppStoreMark id={app.id} name={app.name} />
                          <div className="app-store-copy">
                            <strong>{app.name}</strong>
                            <span className="app-store-description" title={app.description}>{app.description}</span>
                            <small>{app.status_label || (saved ? "Connected" : isGoogle ? "Allow access" : "Not connected")}</small>
                          </div>
                          <div className="app-store-actions">
                            {saved ? (
                              <button
                                type="button"
                                role="switch"
                                aria-checked="true"
                                aria-label={`Disconnect ${app.name}`}
                                className="toggle-pill on"
                                onClick={() => void handleRowSwitchOrAction(app)}
                              >
                                <span className="toggle-thumb" />
                              </button>
                            ) : (
                              <button
                                type="button"
                                className={`btn ${isGoogle || app.state === "reconnect_needed" ? "btn-primary" : ""}`}
                                aria-label={`${primaryLabel} ${app.name}`}
                                onClick={() => void handleRowSwitchOrAction(app)}
                              >
                                {primaryLabel}
                              </button>
                            )}
                            <button
                              type="button"
                              className="btn app-store-menu-trigger"
                              aria-label={`More actions for ${app.name}`}
                              title={`More actions for ${app.name}`}
                              onClick={(e) => {
                                e.stopPropagation();
                                setMenuOpenId((cur) => (cur === app.id ? null : app.id));
                              }}
                            >
                              <MoreHorizontal size={15} />
                            </button>
                            {menuOpenId === app.id && (
                              <div className="app-store-menu" role="menu" onClick={(e) => e.stopPropagation()}>
                                <button type="button" role="menuitem" onClick={async () => {
                                  setMenuOpenId(null);
                                  const res = await mondayApi.testConnector(app.id);
                                  setRowStatusMsg(`${app.name}: ${res.message || (res.ok ? "Test passed." : "Test failed.")}`);
                                  reload();
                                }}>Test connection</button>
                                <button type="button" role="menuitem" onClick={() => {
                                  setMenuOpenId(null);
                                  setSetupApp({ id: app.id, name: app.name });
                                }}>View log &amp; setup</button>
                                {app.route === "direct_google" || app.state === "reconnect_needed" ? (
                                  <button type="button" role="menuitem" onClick={() => {
                                    setMenuOpenId(null);
                                    void mondayApi.connectConnector(app.id, { force_consent: true }).then(() => reload());
                                  }}>Reconnect</button>
                                ) : null}
                                {saved && (
                                  <button type="button" role="menuitem" onClick={async () => {
                                    setMenuOpenId(null);
                                    if (!window.confirm(`Disconnect ${app.name} and remove access?`)) return;
                                    await mondayApi.disconnectConnector(app.id);
                                    reload();
                                  }}>Disconnect</button>
                                )}
                              </div>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </section>
            );
          })}
        </>
      )}
    </div>
  );
};
