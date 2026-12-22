import { getRendererBridge, logRendererError } from "../services/ipc";
import React, { useEffect, useMemo, useRef, useState } from "react";
import { ChevronRight, ExternalLink, MessageSquarePlus, Search, Send, X } from "lucide-react";
import { mondayApi } from "../services/api";

interface Props {
  activeConversationId: string | null;
  onSelectConversation: (convId: string) => void;
  handleStyle?: string;
}

function groupLabelForIso(iso: string): "Today" | "Yesterday" | "Earlier" {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "Earlier";
  const now = new Date();
  const diffDays = Math.floor((now.setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 86400000);
  if (diffDays <= 0) return "Today";
  if (diffDays === 1) return "Yesterday";
  return "Earlier";
}

export const SidePanel: React.FC<Props> = ({ activeConversationId, onSelectConversation, handleStyle = "translucent" }) => {
  const [expanded, setExpanded] = useState(false);
  const [loadError, setLoadError] = useState("");

  useEffect(() => {
    const desktop = getRendererBridge();
    let active = true;
    const stop = desktop?.onSidePanelExpanded?.(setExpanded);
    desktop?.getSidePanelExpanded?.().then((value) => { if (active) setExpanded(value); }).catch(() => {});
    return () => {
      active = false;
      stop?.();
    };
  }, []);
  const [conversations, setConversations] = useState<any[]>([]);
  const searchRef = useRef<HTMLInputElement>(null);
  const [search, setSearch] = useState("");
  const [selectedIdx, setSelectedIdx] = useState(0);
  const [activeConv, setActiveConv] = useState<any | null>(null);
  const [followUp, setFollowUp] = useState("");

  const loadConversations = async () => {
    try {
      const list = await mondayApi.listConversations();
      setConversations(list);
      if (activeConversationId) {
        const hit = list.find((c) => c.id === activeConversationId);
        if (hit) setActiveConv(hit);
      }
      setLoadError("");
    } catch (error) {
      const message = error instanceof Error ? error.message : "Could not load conversations.";
      setLoadError(message);
      logRendererError("Side panel", message);
    }
  };

  useEffect(() => {
    if (expanded) {
      searchRef.current?.focus();
      loadConversations();
    }
  }, [expanded, activeConversationId]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return conversations;
    return conversations.filter((c) => {
      const hay = `${c.title || ""} ${(c.messages || []).map((m: any) => m.content).join(" ")}`.toLowerCase();
      return hay.includes(q);
    });
  }, [conversations, search]);

  const grouped = useMemo(() => {
    const groups: Record<"Today" | "Yesterday" | "Earlier", any[]> = {
      Today: [],
      Yesterday: [],
      Earlier: [],
    };
    for (const c of filtered) {
      groups[groupLabelForIso(c.updated_at || c.created_at || "")].push(c);
    }
    return groups;
  }, [filtered]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!expanded) return;
      const inSearch = e.target === searchRef.current;
      const editing = e.target instanceof HTMLElement && e.target.closest("input, textarea, [contenteditable]");
      if (editing && !inSearch && e.key !== "Escape") return;
      if (e.key === "Enter" && inSearch) {
        const picked = filtered[selectedIdx];
        if (!picked) return;
        e.preventDefault();
        setActiveConv(picked);
        onSelectConversation(picked.id);
      } else if (e.key === "ArrowDown") {
        if (filtered.length > 0) {
          e.preventDefault();
          setSelectedIdx((i) => (i + 1) % filtered.length);
        }
      } else if (e.key === "ArrowUp") {
        if (filtered.length > 0) {
          e.preventDefault();
          setSelectedIdx((i) => (i - 1 + filtered.length) % filtered.length);
        }
      } else if (expanded && e.key === "Escape") {
        setExpanded(false);
        (window as any).mondayDesktop?.toggleSidePanel?.(false);
      }
    };
    const onKeyUp = (e: KeyboardEvent) => {
      if (e.key === "Alt" && expanded && filtered[selectedIdx]) {
        const picked = filtered[selectedIdx];
        setActiveConv(picked);
        onSelectConversation(picked.id);
      }
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("keyup", onKeyUp);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("keyup", onKeyUp);
    };
  }, [expanded, filtered, selectedIdx, onSelectConversation]);

  const panelSurfaceStyle: React.CSSProperties =
    handleStyle === "solid"
      ? { background: "var(--sidepanel-solid)", backdropFilter: "none" }
      : { background: "var(--sidepanel-glass)", backdropFilter: "blur(var(--glass-blur))" };

  if (!expanded) {
    return (
      <div
        onClick={() => {
          setExpanded(true);
          (window as any).mondayDesktop?.toggleSidePanel?.(true);
        }}
        title="Open MONDAY Side Panel (Alt+`)"
        role="button"
        tabIndex={0}
        style={{
          width: 18,
          height: 96,
          margin: "2px 0 0 2px",
          borderRadius: "0 12px 12px 0",
          border: "1px solid var(--border-strong)",
          borderLeft: "none",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          gap: 6,
          cursor: "pointer",
          color: "var(--accent)",
          ...panelSurfaceStyle,
        }}
      >
        <div
          style={{
            width: 4,
            height: 28,
            borderRadius: 99,
            background: "repeating-linear-gradient(to bottom, var(--accent) 0 3px, transparent 3px 6px)",
          }}
        />
        <ChevronRight size={12} />
      </div>
    );
  }

  const startNewChat = async () => {
    const created = await mondayApi.createNewConversation("New Chat");
    await loadConversations();
    setActiveConv(created);
    onSelectConversation(created.id);
  };

  const sendFollowUp = async (e: React.FormEvent) => {
    e.preventDefault();
    const clean = followUp.trim();
    if (!clean) return;
    setFollowUp("");
    const cid = activeConv?.id || activeConversationId;
    await mondayApi.sendCommand(clean, "text", cid);
    if (cid) {
      const refreshed = await mondayApi.getConversation(cid);
      setActiveConv(refreshed);
    }
    await loadConversations();
  };

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        padding: 4,
        background: "transparent",
      }}
    >
      <div
        style={{
          width: "100%",
          height: "100%",
          borderRadius: 14,
          border: "1px solid var(--border-strong)",
          padding: 12,
          display: "flex",
          flexDirection: "column",
          gap: 10,
          color: "var(--text)",
          ...panelSurfaceStyle,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 6 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span className="coral-ring-icon" style={{ width: 12, height: 12, display: "inline-block" }} />
            <span style={{ fontSize: 13, fontWeight: 600 }}>History</span>
            {loadError && <button className="btn" role="alert" title={loadError} onClick={loadConversations}>Reload history</button>}
          </div>
          <div style={{ display: "flex", gap: 5 }}>
            <button className="btn btn-primary" style={{ padding: "4px 9px", fontSize: 11.5 }} onClick={startNewChat}>
              <MessageSquarePlus size={12} />
              New chat
            </button>
            <button
              className="btn"
              style={{ padding: "4px 7px" }}
              onClick={() => {
                setExpanded(false);
                (window as any).mondayDesktop?.toggleSidePanel?.(false);
              }}
              title="Minimize Side Panel"
            >
              <X size={13} />
            </button>
          </div>
        </div>

        <div style={{ position: "relative" }}>
          <Search size={13} style={{ position: "absolute", left: 10, top: 10, color: "var(--text-faint)" }} />
          <input
            ref={searchRef}
            aria-label="Search conversations"
            className="input"
            value={search}
            onChange={(e) => { setSearch(e.target.value); setSelectedIdx(0); }}
            placeholder="Search tasks & chats..."
            style={{ paddingLeft: 30, fontSize: 12.5, background: "var(--bg-raised)" }}
          />
        </div>

        {activeConv ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 8, flex: 1, minHeight: 0 }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 6 }}>
              <button className="btn" style={{ padding: "3px 8px", fontSize: 11 }} onClick={() => setActiveConv(null)}>
                All chats
              </button>
              <button
                className="btn"
                style={{ padding: "3px 8px", fontSize: 11 }}
                onClick={() => (window as any).mondayDesktop?.openWorkspace?.()}
              >
                <ExternalLink size={11} />
                Workspace
              </button>
            </div>
            <div style={{ fontSize: 12.5, fontWeight: 600, color: "var(--accent-text)" }}>{activeConv.title}</div>
            <div style={{ flex: 1, overflowY: "auto", display: "flex", flexDirection: "column", gap: 6 }}>
              {(activeConv.messages || []).map((m: any) => (
                <div
                  key={m.id}
                  style={{
                    padding: "7px 9px",
                    borderRadius: 10,
                    background: m.role === "user" ? "var(--accent-soft)" : "var(--bg-raised)",
                    fontSize: 12,
                    lineHeight: 1.4,
                  }}
                >
                  <div style={{ fontSize: 10, color: "var(--text-muted)", marginBottom: 2 }}>
                    {m.role === "user" ? "You" : "MONDAY"}
                  </div>
                  {m.content}
                </div>
              ))}
            </div>
            <form onSubmit={sendFollowUp} style={{ display: "flex", gap: 6 }}>
              <input
                className="input"
                value={followUp}
                onChange={(e) => setFollowUp(e.target.value)}
                placeholder="Continue chat..."
                style={{ fontSize: 12, padding: "6px 9px" }}
              />
              <button type="submit" className="btn btn-primary" style={{ padding: "0 10px" }}>
                <Send size={12} />
              </button>
            </form>
          </div>
        ) : (
          <div style={{ flex: 1, overflowY: "auto", display: "flex", flexDirection: "column", gap: 10 }}>
            {(["Today", "Yesterday", "Earlier"] as const).map((grp) =>
              grouped[grp].length > 0 ? (
                <div key={grp}>
                  <div style={{ fontSize: 11, fontWeight: 600, color: "var(--text-faint)", marginBottom: 5 }}>{grp}</div>
                  <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    {grouped[grp].map((c) => {
                      const idx = filtered.indexOf(c);
                      const isSel = idx === selectedIdx;
                      return (
                        <button
                          key={c.id}
                          aria-current={isSel ? "true" : undefined}
                          onClick={async () => {
                            const full = await mondayApi.getConversation(c.id);
                            setActiveConv(full);
                            onSelectConversation(c.id);
                          }}
                          style={{
                            textAlign: "left",
                            padding: "8px 10px",
                            borderRadius: 10,
                            border: isSel ? "1px solid var(--accent)" : "1px solid var(--border)",
                            background: isSel ? "var(--accent-soft)" : "var(--bg-surface)",
                            color: "var(--text)",
                            cursor: "pointer",
                          }}
                        >
                          <div style={{ fontSize: 12.5, fontWeight: 500, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                            {c.title || "Untitled Chat"}
                          </div>
                          <div style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 2 }}>
                            {(c.messages || []).length} messages
                          </div>
                        </button>
                      );
                    })}
                  </div>
                </div>
              ) : null
            )}
            {filtered.length === 0 && (
              <div style={{ fontSize: 12, color: "var(--text-faint)", textAlign: "center", marginTop: 24 }}>
                No conversations match yet.
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
