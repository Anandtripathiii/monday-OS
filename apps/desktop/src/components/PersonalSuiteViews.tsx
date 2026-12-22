import React, { useMemo, useState } from "react";
import {
  Calendar,
  Check,
  CheckSquare,
  ChevronLeft,
  ChevronRight,
  Cloud,
  CloudOff,
  Cpu,
  MessageSquareText,
  Pencil,
  Plus,
  RefreshCw,
  Sparkles,
  Square,
  Trash2,
  Wallet,
} from "lucide-react";
import { mondayApi } from "../services/api";
import { AnimatedHeading } from "./GlassUI";

interface SharedProps {
  onRefresh: () => Promise<void>;
}

export const DashboardView: React.FC<
  SharedProps & {
    dashboard: any;
    userTasks: any[];
    onNavigate: (tab: any) => void;
  }
> = ({ dashboard, userTasks, onNavigate, onRefresh }) => {
  const expSum = dashboard?.expenses_summary || {};
  const calUp = dashboard?.calendar_upcoming || [];
  const calStatus = dashboard?.calendar_status || {};
  const rems = dashboard?.pending_reminders || [];
  const openTasks = userTasks.filter((t) => t.status !== "done");
  const cats = (expSum.categories || []) as Array<{ category: string; amount: number }>;
  const topCatAmt = cats[0]?.amount || 1;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <AnimatedHeading
        title="Dashboard"
        subtitle="Your day, spending, synced schedule, and AI tuning at a glance."
        right={
          <button className="btn" onClick={onRefresh}>
            <RefreshCw size={13} /> Refresh
          </button>
        }
      />

      <div className="grid-3">
        <div className="card" style={{ cursor: "pointer" }} onClick={() => onNavigate("expenses")}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span style={{ fontSize: 12, color: "var(--text-muted)", textTransform: "uppercase", letterSpacing: "0.06em" }}>
              Month Spend
            </span>
            <Wallet size={15} color="var(--accent)" />
          </div>
          <div className="mono" style={{ fontSize: 26, fontWeight: 700, marginTop: 8 }}>
            {expSum.currency || "INR"} {Number(expSum.month_spend || 0).toLocaleString()}
          </div>
          <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 4 }}>
            Today: <span className="mono">{expSum.today_spend || 0}</span> • {expSum.message_parsed_count || 0} auto-parsed from messages
          </div>
        </div>

        <div className="card" style={{ cursor: "pointer" }} onClick={() => onNavigate("calendar")}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span style={{ fontSize: 12, color: "var(--text-muted)", textTransform: "uppercase", letterSpacing: "0.06em" }}>
              Next on Calendar
            </span>
            <Calendar size={15} color={calStatus.connected ? "var(--success)" : "var(--text-secondary)"} />
          </div>
          <div style={{ fontSize: 16, fontWeight: 600, marginTop: 8, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
            {calUp[0]?.title || "No upcoming events"}
          </div>
          <div className="mono" style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 6 }}>
            {calUp[0]?.start_at ? calUp[0].start_at.slice(0, 16).replace("T", " ") : "Tap to add an event"}
            {" • "}
            {calStatus.connected ? "Google Synced" : "Local Calendar"}
          </div>
        </div>

        <div className="card" style={{ cursor: "pointer" }} onClick={() => onNavigate("tasks")}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span style={{ fontSize: 12, color: "var(--text-muted)", textTransform: "uppercase", letterSpacing: "0.06em" }}>
              Open Tasks & Reminders
            </span>
            <CheckSquare size={15} color="var(--text-secondary)" />
          </div>
          <div className="mono" style={{ fontSize: 26, fontWeight: 700, marginTop: 8 }}>
            {openTasks.length + rems.length}
          </div>
          <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 4 }}>
            {openTasks.length} task(s) • {rems.length} reminder(s) • {dashboard?.completed_tasks_count || 0} completed
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
            <h3 style={{ margin: 0, fontSize: 15, fontWeight: 600 }}>Upcoming Schedule & To-Do</h3>
            <button className="btn" style={{ padding: "4px 10px", fontSize: 12 }} onClick={() => onNavigate("calendar")}>
              Calendar
            </button>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {calUp.slice(0, 4).map((ev: any) => (
              <div key={ev.id} className="sub-tile" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
                <div>
                  <div style={{ fontWeight: 500, fontSize: 13.5 }}>{ev.title}</div>
                  <div className="mono" style={{ fontSize: 11.5, color: "var(--text-muted)" }}>
                    {ev.start_at.slice(0, 16).replace("T", " ")}
                  </div>
                </div>
                <span className={`badge ${ev.sync_status === "synced" ? "badge-accent" : ""}`}>{ev.sync_status}</span>
              </div>
            ))}
            {openTasks.slice(0, 3).map((t: any) => (
              <div key={t.id} className="sub-tile" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <button
                    className="btn"
                    style={{ padding: 4 }}
                    onClick={async () => {
                      await mondayApi.updateUserTask(t.id, { status: "done" });
                      await onRefresh();
                    }}
                  >
                    <Square size={12} />
                  </button>
                  <span style={{ fontSize: 13.5 }}>{t.title}</span>
                </div>
                <span className="badge">{t.priority}</span>
              </div>
            ))}
            {calUp.length === 0 && openTasks.length === 0 && (
              <div style={{ fontSize: 13, color: "var(--text-muted)" }}>Nothing scheduled or open right now.</div>
            )}
          </div>
        </div>

        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
            <h3 style={{ margin: 0, fontSize: 15, fontWeight: 600 }}>Spending Breakdown</h3>
            <button className="btn" style={{ padding: "4px 10px", fontSize: 12 }} onClick={() => onNavigate("expenses")}>
              Open Expenses
            </button>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            {cats.map((c, idx) => (
              <div key={c.category}>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12.5, marginBottom: 4 }}>
                  <span>{c.category}</span>
                  <span className="mono" style={{ fontWeight: 600 }}>{expSum.currency || "INR"} {c.amount.toLocaleString()}</span>
                </div>
                <div style={{ height: 5, borderRadius: 99, background: "var(--hover)", overflow: "hidden" }}>
                  <div
                    style={{
                      height: "100%",
                      width: `${Math.max(6, Math.round((c.amount / topCatAmt) * 100))}%`,
                      background: idx === 0 ? "var(--accent)" : "var(--text)",
                    }}
                  />
                </div>
              </div>
            ))}
            {cats.length === 0 && (
              <div style={{ fontSize: 13, color: "var(--text-muted)" }}>
                No expenses recorded yet. Paste bank/UPI messages in Expenses or allow message notifications to track automatically.
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export const CalendarView: React.FC<
  SharedProps & {
    events: any[];
    calStatus: any;
  }
> = ({ events, calStatus, onRefresh }) => {
  const [title, setTitle] = useState("");
  const [startAt, setStartAt] = useState(() => {
    const d = new Date();
    d.setMinutes(0, 0, 0);
    d.setHours(d.getHours() + 1);
    const local = new Date(d.getTime() - d.getTimezoneOffset() * 60_000);
    return local.toISOString().slice(0, 16);
  });
  const [location, setLocation] = useState("");
  const [sourceChoice, setSourceChoice] = useState<string>(String(calStatus?.default_source || "auto"));
  const [viewMode, setViewMode] = useState<"day" | "week" | "month">("week");
  const [anchorDate, setAnchorDate] = useState<Date>(() => {
    const d = new Date();
    d.setHours(0, 0, 0, 0);
    return d;
  });
  const [syncMsg, setSyncMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [editingEv, setEditingEv] = useState<any | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [dragEventId, setDragEventId] = useState<string | null>(null);
  const [outlookSetupOpen, setOutlookSetupOpen] = useState(false);
  const [msClientId, setMsClientId] = useState(String(calStatus?.microsoft?.client_id || ""));

  const ms = calStatus?.microsoft || {};

  const addEvent = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !startAt) return;
    setBusy(true);
    try {
      const res = await mondayApi.createCalendarEvent({
        title: title.trim(),
        start_at: new Date(startAt).toISOString(),
        location: location.trim(),
        source: sourceChoice,
      });
      setTitle("");
      setLocation("");
      setSyncMsg(
        res.source === "local"
          ? "Saved to Local calendar."
          : res.sync_status === "synced"
            ? `Added & synced to ${res.source === "outlook" ? "Outlook" : "Google"} Calendar.`
            : `Saved locally (${res.google_push_error || "pending push on next sync"}).`
      );
      await onRefresh();
    } finally {
      setBusy(false);
    }
  };

  const moveEventToDate = async (ev: any, targetDateStr: string, targetHour?: number) => {
    if (!ev || !ev.start_at) return;
    const oldStart = new Date(ev.start_at);
    const oldEnd = ev.end_at ? new Date(ev.end_at) : new Date(oldStart.getTime() + 3600_000);
    const durationMs = Math.max(1800_000, oldEnd.getTime() - oldStart.getTime());
    const [yy, mm, dd] = targetDateStr.split("-").map(Number);
    const nextStart = new Date(oldStart);
    nextStart.setFullYear(yy, mm - 1, dd);
    if (typeof targetHour === "number") {
      nextStart.setHours(targetHour, 0, 0, 0);
    }
    const nextEnd = new Date(nextStart.getTime() + durationMs);
    await mondayApi.updateCalendarEvent(ev.id, {
      start_at: nextStart.toISOString(),
      end_at: nextEnd.toISOString(),
    });
    setSyncMsg(`Moved "${ev.title}" to ${targetDateStr}.`);
    await onRefresh();
  };

  const dateKey = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

  const weekDays = useMemo(() => {
    const start = new Date(anchorDate);
    start.setDate(start.getDate() - start.getDay());
    return Array.from({ length: 7 }, (_, i) => {
      const d = new Date(start);
      d.setDate(start.getDate() + i);
      return d;
    });
  }, [anchorDate]);

  const monthDays = useMemo(() => {
    const first = new Date(anchorDate.getFullYear(), anchorDate.getMonth(), 1);
    const start = new Date(first);
    start.setDate(1 - first.getDay());
    return Array.from({ length: 35 }, (_, i) => {
      const d = new Date(start);
      d.setDate(start.getDate() + i);
      return d;
    });
  }, [anchorDate]);

  const stepAnchor = (dir: -1 | 1) => {
    const d = new Date(anchorDate);
    if (viewMode === "day") d.setDate(d.getDate() + dir);
    else if (viewMode === "week") d.setDate(d.getDate() + dir * 7);
    else d.setMonth(d.getMonth() + dir);
    setAnchorDate(d);
  };

  const eventsForDay = (dk: string) =>
    events.filter((ev) => String(ev.start_at || "").slice(0, 10) === dk);

  const gLabel = calStatus?.reconnect_needed
    ? "Google Calendar: Reconnect needed"
    : calStatus?.connected
      ? `Google Calendar: connected as ${calStatus.email || "Google user"}`
      : "Google Calendar: Not connected";

  const msLabel = ms?.connected
    ? `Outlook: connected as ${ms.email || "Microsoft 365"}`
    : ms?.state === "reconnect_needed"
      ? "Outlook: Reconnect needed"
      : "Outlook: Not connected";

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <AnimatedHeading
          title="Calendar"
          subtitle="Two-way sync with Google Calendar, Outlook, or your Local calendar."
          right={
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
              <select
                className="input"
                aria-label="Default calendar source"
                style={{ width: "auto", minWidth: 155 }}
                value={sourceChoice}
                onChange={async (e) => {
                  const val = e.target.value;
                  setSourceChoice(val);
                  await mondayApi.setGoogleCalendarCreds({ default_source: val });
                  await onRefresh();
                }}
              >
                <option value="auto">Auto (Connected)</option>
                <option value="google" disabled={!calStatus?.connected}>Google Calendar</option>
                <option value="outlook" disabled={!ms?.connected}>Outlook Calendar</option>
                <option value="local">Local calendar</option>
              </select>
              {(calStatus?.connected || ms?.connected) && (
                <button
                  className="btn"
                  disabled={busy}
                  onClick={async () => {
                    setBusy(true);
                    try {
                      const r = await mondayApi.syncGoogleCalendar();
                      setSyncMsg(`Synced (${r.mode || "incremental"}): pushed ${r.pushed}, pulled ${r.pulled}.${r.errors?.length ? ` ${r.errors[0]}` : ""}`);
                      await onRefresh();
                    } finally {
                      setBusy(false);
                    }
                  }}
                >
                  <RefreshCw size={13} /> Refresh
                </button>
              )}
            </div>
          }
        />

        {/* Single Google Calendar status chip & Outlook status chip below it */}
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <div className="sub-tile" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <span className={`badge ${calStatus?.connected ? "badge-accent" : ""}`} data-cal-chip="google">
              {calStatus?.connected ? <Cloud size={12} /> : <CloudOff size={12} />} {gLabel}
            </span>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {(!calStatus?.connected || calStatus?.reconnect_needed) ? (
                <button
                  className="btn btn-primary"
                  disabled={busy}
                  onClick={async () => {
                    setBusy(true);
                    try {
                      const res = await mondayApi.connectGoogleCalendar();
                      setSyncMsg(res.started ? "Approve Google Calendar access in your browser." : (res.error || res.reason || "Could not start Google consent."));
                      await onRefresh();
                    } finally {
                      setBusy(false);
                    }
                  }}
                >
                  {calStatus?.reconnect_needed ? "Reconnect" : "Allow Calendar access"}
                </button>
              ) : (
                <button
                  className="btn"
                  onClick={async () => {
                    await mondayApi.disconnectGoogleCalendar();
                    setSyncMsg("Disconnected Google Calendar.");
                    await onRefresh();
                  }}
                >
                  Disconnect
                </button>
              )}
            </div>
          </div>

          <div className="sub-tile" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <span className={`badge ${ms?.connected ? "badge-accent" : ""}`} data-cal-chip="outlook">
              {ms?.connected ? <Cloud size={12} /> : <CloudOff size={12} />} {msLabel}
            </span>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {!ms?.connected ? (
                <button
                  className="btn"
                  onClick={() => {
                    if (ms?.has_client_id) {
                      void mondayApi.startMicrosoftOAuth().then((r) => {
                        setSyncMsg(r.started ? "Approve Microsoft 365 access in your browser." : (r.error || "Failed to start Outlook sign-in."));
                      });
                    } else {
                      setOutlookSetupOpen((s) => !s);
                    }
                  }}
                >
                  {ms?.has_client_id ? "Connect Outlook" : "Setup Outlook"}
                </button>
              ) : (
                <button className="btn" onClick={() => mondayApi.disconnectMicrosoft().then(onRefresh)}>
                  Disconnect
                </button>
              )}
            </div>
          </div>
        </div>

        {outlookSetupOpen && !ms?.connected && (
          <div className="sub-tile" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <div style={{ fontSize: 12.5, fontWeight: 600 }}>Microsoft Entra Desktop Setup</div>
            <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
              Entra admin center &gt; App registrations &gt; New registration &gt; &ldquo;Accounts in any organizational directory and personal Microsoft accounts&rdquo; &gt; Mobile &amp; desktop redirect <code className="mono">http://localhost</code> &gt; Scopes: User.Read, offline_access, Calendars.ReadWrite, Mail.Read, Mail.Send.
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <input className="input mono" style={{ flex: 1, minWidth: 220 }} placeholder="Application (client) ID..." value={msClientId} onChange={(e) => setMsClientId(e.target.value)} />
              <button
                className="btn btn-primary"
                onClick={async () => {
                  await mondayApi.saveMicrosoftConfig(msClientId);
                  setOutlookSetupOpen(false);
                  const r = await mondayApi.startMicrosoftOAuth();
                  setSyncMsg(r.started ? "Approve Outlook access in browser." : (r.error || "Saved client ID."));
                  await onRefresh();
                }}
              >
                Save &amp; Connect
              </button>
            </div>
          </div>
        )}

        {syncMsg && <div className="badge badge-accent">{syncMsg}</div>}

        <form onSubmit={addEvent} style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
          <input className="input" style={{ flex: "1 1 200px", minWidth: 0 }} placeholder="Event title (e.g. Dentist, Project Demo)..." value={title} onChange={(e) => setTitle(e.target.value)} />
          <input className="input mono" style={{ flex: "0 1 190px", minWidth: 0 }} type="datetime-local" value={startAt} onChange={(e) => setStartAt(e.target.value)} />
          <input className="input" style={{ flex: "1 1 170px", minWidth: 0 }} placeholder="Location / Meet link (optional)" value={location} onChange={(e) => setLocation(e.target.value)} />
          <button className="btn btn-primary" type="submit" disabled={busy}>
            <Plus size={14} /> Add Event
          </button>
        </form>
      </div>

      {editingEv && (
        <div className="card" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <div style={{ fontSize: 14, fontWeight: 600 }}>Edit Event</div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            <input className="input" style={{ flex: "1 1 200px" }} value={editingEv.title} onChange={(e) => setEditingEv({ ...editingEv, title: e.target.value })} />
            <input className="input mono" style={{ flex: "0 1 210px" }} type="datetime-local" value={String(editingEv.start_at || "").slice(0, 16)} onChange={(e) => setEditingEv({ ...editingEv, start_at: e.target.value })} />
            <input className="input" style={{ flex: "1 1 180px" }} placeholder="Location" value={editingEv.location || ""} onChange={(e) => setEditingEv({ ...editingEv, location: e.target.value })} />
          </div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button
              className="btn btn-primary"
              onClick={async () => {
                await mondayApi.updateCalendarEvent(editingEv.id, {
                  title: editingEv.title,
                  start_at: editingEv.start_at,
                  location: editingEv.location,
                });
                setEditingEv(null);
                await onRefresh();
              }}
            >
              <Check size={13} /> Save Changes
            </button>
            <button className="btn" onClick={() => setEditingEv(null)}>Cancel</button>
          </div>
        </div>
      )}

      <div className="card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <button className="btn" aria-label="Previous" onClick={() => stepAnchor(-1)}><ChevronLeft size={14} /></button>
            <button className="btn" onClick={() => { const d = new Date(); d.setHours(0, 0, 0, 0); setAnchorDate(d); }}>Today</button>
            <button className="btn" aria-label="Next" onClick={() => stepAnchor(1)}><ChevronRight size={14} /></button>
            <span style={{ fontWeight: 600, fontSize: 14 }}>
              {anchorDate.toLocaleDateString(undefined, { month: "long", year: "numeric" })}
            </span>
          </div>
          <div style={{ display: "flex", gap: 6 }}>
            {(["day", "week", "month"] as const).map((vm) => (
              <button
                key={vm}
                className={viewMode === vm ? "btn btn-primary" : "btn"}
                onClick={() => setViewMode(vm)}
              >
                {vm.charAt(0).toUpperCase() + vm.slice(1)}
              </button>
            ))}
          </div>
        </div>

        {viewMode === "day" && (
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <div style={{ fontSize: 13, fontWeight: 600, color: "var(--text-secondary)" }}>
              {anchorDate.toDateString()} (Drag events onto hours to reschedule)
            </div>
            {Array.from({ length: 14 }, (_, idx) => idx + 7).map((hr) => {
              const dk = dateKey(anchorDate);
              const slotEvs = eventsForDay(dk).filter((ev) => {
                const h = Number(String(ev.start_at || "").slice(11, 13));
                return h === hr;
              });
              return (
                <div
                  key={hr}
                  className="sub-tile"
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={() => {
                    const ev = events.find((x) => x.id === dragEventId);
                    if (ev) void moveEventToDate(ev, dk, hr);
                    setDragEventId(null);
                  }}
                  style={{ display: "flex", gap: 12, alignItems: "center", minHeight: 42 }}
                >
                  <span className="mono" style={{ width: 52, fontSize: 12, color: "var(--text-muted)" }}>{String(hr).padStart(2, "0")}:00</span>
                  <div style={{ flex: 1, display: "flex", gap: 8, flexWrap: "wrap" }}>
                    {slotEvs.map((ev) => (
                      <span
                        key={ev.id}
                        draggable
                        onDragStart={() => setDragEventId(ev.id)}
                        className="badge badge-accent"
                        style={{ cursor: "grab", gap: 6 }}
                        onClick={() => setEditingEv(ev)}
                      >
                        {ev.title} ({ev.source === "google" ? "Google" : ev.source === "outlook" ? "Outlook" : "Local"})
                      </span>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {viewMode === "week" && (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 130px), 1fr))", gap: 8 }}>
            {weekDays.map((d) => {
              const dk = dateKey(d);
              const dayEvs = eventsForDay(dk);
              return (
                <div
                  key={dk}
                  className="sub-tile"
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={() => {
                    const ev = events.find((x) => x.id === dragEventId);
                    if (ev) void moveEventToDate(ev, dk);
                    setDragEventId(null);
                  }}
                  style={{ display: "flex", flexDirection: "column", gap: 6, minHeight: 110 }}
                >
                  <div style={{ fontSize: 12, fontWeight: 600 }}>
                    {d.toLocaleDateString(undefined, { weekday: "short", day: "numeric" })}
                  </div>
                  {dayEvs.map((ev) => (
                    <div
                      key={ev.id}
                      draggable
                      onDragStart={() => setDragEventId(ev.id)}
                      onClick={() => setEditingEv(ev)}
                      style={{
                        padding: "6px 8px",
                        borderRadius: 8,
                        border: "1px solid var(--border)",
                        background: "var(--surface)",
                        cursor: "pointer",
                        fontSize: 12,
                      }}
                    >
                      <div style={{ fontWeight: 600 }}>{ev.title}</div>
                      <div className="mono" style={{ fontSize: 11, color: "var(--text-muted)" }}>
                        {String(ev.start_at).slice(11, 16)} · {ev.source === "google" ? "Google" : ev.source === "outlook" ? "Outlook" : "Local"}
                      </div>
                    </div>
                  ))}
                </div>
              );
            })}
          </div>
        )}

        {viewMode === "month" && (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(7, minmax(0, 1fr))", gap: 6 }}>
            {monthDays.map((d) => {
              const dk = dateKey(d);
              const dayEvs = eventsForDay(dk);
              return (
                <div
                  key={dk}
                  className="sub-tile"
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={() => {
                    const ev = events.find((x) => x.id === dragEventId);
                    if (ev) void moveEventToDate(ev, dk);
                    setDragEventId(null);
                  }}
                  style={{ padding: 6, minHeight: 68, opacity: d.getMonth() === anchorDate.getMonth() ? 1 : 0.45 }}
                >
                  <div className="mono" style={{ fontSize: 11, fontWeight: 600 }}>{d.getDate()}</div>
                  {dayEvs.slice(0, 3).map((ev) => (
                    <div
                      key={ev.id}
                      draggable
                      onDragStart={() => setDragEventId(ev.id)}
                      onClick={() => setEditingEv(ev)}
                      style={{ fontSize: 11, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", cursor: "pointer", color: "var(--accent)" }}
                    >
                      {ev.title}
                    </div>
                  ))}
                </div>
              );
            })}
          </div>
        )}

        <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 4 }}>
          <div style={{ fontSize: 13.5, fontWeight: 600 }}>Upcoming ({events.length})</div>
          {events.map((ev) => (
            <div key={ev.id} className="sub-tile" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
              <div>
                <div style={{ fontWeight: 600, fontSize: 14 }}>{ev.title}</div>
                <div className="mono" style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 2 }}>
                  {String(ev.start_at).slice(0, 16).replace("T", " ")} {ev.location ? `• ${ev.location}` : ""}
                </div>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                <span className="badge">{ev.source === "google" ? "Google Calendar" : ev.source === "outlook" ? "Outlook" : "Local calendar"}</span>
                <span className={`badge ${ev.sync_status === "synced" ? "badge-accent" : ""}`}>{ev.sync_status}</span>
                <button className="btn" style={{ padding: "5px 8px" }} aria-label={`Edit ${ev.title}`} onClick={() => setEditingEv(ev)}>
                  <Pencil size={13} />
                </button>
                {confirmDeleteId === ev.id ? (
                  <div style={{ display: "flex", gap: 6 }}>
                    <button
                      className="btn btn-danger"
                      onClick={async () => {
                        await mondayApi.deleteCalendarEvent(ev.id);
                        setConfirmDeleteId(null);
                        await onRefresh();
                      }}
                    >
                      Confirm Delete
                    </button>
                    <button className="btn" onClick={() => setConfirmDeleteId(null)}>Cancel</button>
                  </div>
                ) : (
                  <button className="btn btn-danger" style={{ padding: "5px 8px" }} aria-label={`Delete ${ev.title}`} onClick={() => setConfirmDeleteId(ev.id)}>
                    <Trash2 size={13} />
                  </button>
                )}
              </div>
            </div>
          ))}
          {events.length === 0 && <div style={{ fontSize: 13.5, color: "var(--text-muted)" }}>No calendar events yet. Add one above!</div>}
        </div>
      </div>
    </div>
  );
};

export const TasksAndRemindersView: React.FC<
  SharedProps & {
    userTasks: any[];
    reminders: any[];
  }
> = ({ userTasks, reminders, onRefresh }) => {
  const [taskTitle, setTaskTitle] = useState("");
  const [taskPriority, setTaskPriority] = useState("medium");
  const [taskDue, setTaskDue] = useState("");
  const [pushCal, setPushCal] = useState(true);
  const [remTitle, setRemTitle] = useState("");
  const [remDue, setRemDue] = useState("");

  return (
    <div className="grid-2">
      <div className="card">
        <AnimatedHeading title="Task Manager" subtitle="Personal to-dos with optional Google Calendar deadline sync." />
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (!taskTitle.trim()) return;
            await mondayApi.createUserTask({ title: taskTitle.trim(), priority: taskPriority, due_at: taskDue, sync_calendar: pushCal && Boolean(taskDue) });
            setTaskTitle("");
            setTaskDue("");
            await onRefresh();
          }}
          style={{ display: "flex", flexDirection: "column", gap: 8, marginBottom: 14 }}
        >
          <input className="input" placeholder="New task title..." value={taskTitle} onChange={(e) => setTaskTitle(e.target.value)} />
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
            <select className="input" style={{ width: 120 }} value={taskPriority} onChange={(e) => setTaskPriority(e.target.value)}>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
            </select>
            <input className="input mono" style={{ flex: 1, minWidth: 170 }} type="datetime-local" value={taskDue} onChange={(e) => setTaskDue(e.target.value)} />
            <label style={{ fontSize: 12, display: "flex", alignItems: "center", gap: 5, cursor: "pointer" }}>
              <input type="checkbox" checked={pushCal} onChange={(e) => setPushCal(e.target.checked)} /> Calendar
            </label>
            <button className="btn btn-primary" type="submit"><Plus size={14} /> Add</button>
          </div>
        </form>

        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {userTasks.map((t) => (
            <div key={t.id} className="sub-tile" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 10, minWidth: 0 }}>
                <button
                  className="btn"
                  style={{ padding: 5 }}
                  onClick={async () => {
                    await mondayApi.updateUserTask(t.id, { status: t.status === "done" ? "todo" : "done" });
                    await onRefresh();
                  }}
                >
                  {t.status === "done" ? <Check size={13} color="var(--accent)" /> : <Square size={13} />}
                </button>
                <div>
                  <div style={{ fontSize: 13.5, fontWeight: 500, textDecoration: t.status === "done" ? "line-through" : "none", opacity: t.status === "done" ? 0.55 : 1 }}>
                    {t.title}
                  </div>
                  {t.due_at && <div className="mono" style={{ fontSize: 11.5, color: "var(--text-muted)" }}>{t.due_at.replace("T", " ").slice(0, 16)}</div>}
                </div>
              </div>
              <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                <span className="badge">{t.priority}</span>
                <button className="btn btn-danger" style={{ padding: "4px 7px" }} onClick={() => mondayApi.deleteUserTask(t.id).then(onRefresh)}>
                  <Trash2 size={12} />
                </button>
              </div>
            </div>
          ))}
          {userTasks.length === 0 && <div style={{ color: "var(--text-muted)", fontSize: 13.5 }}>No tasks yet.</div>}
        </div>
      </div>

      <div className="card">
        <AnimatedHeading title="Reminders" subtitle="Time-based alerts monitored in background." />
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (!remTitle.trim()) return;
            await mondayApi.createReminder(remTitle.trim(), remDue.trim());
            setRemTitle("");
            setRemDue("");
            await onRefresh();
          }}
          style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 14 }}
        >
          <input className="input" style={{ flex: "1 1 180px", minWidth: 0 }} placeholder="Remind me to..." value={remTitle} onChange={(e) => setRemTitle(e.target.value)} />
          <input className="input mono" style={{ maxWidth: 135 }} placeholder="5:30 PM" value={remDue} onChange={(e) => setRemDue(e.target.value)} />
          <button className="btn btn-primary" type="submit"><Plus size={14} /></button>
        </form>
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {reminders.map((r) => (
            <div key={r.id} className="sub-tile" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <button className="btn" style={{ padding: 5 }} onClick={() => mondayApi.toggleReminder(r.id).then(onRefresh)}>
                  {r.status !== "pending" ? <Check size={13} color="var(--accent)" /> : <Square size={13} />}
                </button>
                <div>
                  <div style={{ fontWeight: 500, fontSize: 13.5, textDecoration: r.status !== "pending" ? "line-through" : "none" }}>{r.title}</div>
                  {r.due_at && <div className="mono" style={{ fontSize: 11.5, color: "var(--text-muted)" }}>{r.due_at}</div>}
                </div>
              </div>
              <button className="btn btn-danger" style={{ padding: "4px 7px" }} onClick={() => mondayApi.deleteReminder(r.id).then(onRefresh)}>
                <Trash2 size={12} />
              </button>
            </div>
          ))}
          {reminders.length === 0 && <div style={{ color: "var(--text-muted)", fontSize: 13.5 }}>No reminders set.</div>}
        </div>
      </div>
    </div>
  );
};

export const ExpensesView: React.FC<
  SharedProps & {
    expensesData: { summary: any; items: any[] };
  }
> = ({ expensesData, onRefresh }) => {
  const [amount, setAmount] = useState("");
  const [merchant, setMerchant] = useState("");
  const [category, setCategory] = useState("");
  const [rawMsgs, setRawMsgs] = useState("");
  const [scanResult, setScanResult] = useState("");
  const summary = expensesData?.summary || {};
  const items = expensesData?.items || [];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="grid-3">
        <div className="card">
          <div style={{ fontSize: 11.5, color: "var(--text-muted)", textTransform: "uppercase" }}>Today Spend</div>
          <div className="mono" style={{ fontSize: 24, fontWeight: 700, marginTop: 6 }}>
            {summary.currency || "INR"} {Number(summary.today_spend || 0).toLocaleString()}
          </div>
        </div>
        <div className="card">
          <div style={{ fontSize: 11.5, color: "var(--text-muted)", textTransform: "uppercase" }}>This Month</div>
          <div className="mono" style={{ fontSize: 24, fontWeight: 700, marginTop: 6, color: "var(--accent)" }}>
            {summary.currency || "INR"} {Number(summary.month_spend || 0).toLocaleString()}
          </div>
        </div>
        <div className="card">
          <div style={{ fontSize: 11.5, color: "var(--text-muted)", textTransform: "uppercase" }}>Parsed From Messages</div>
          <div className="mono" style={{ fontSize: 24, fontWeight: 700, marginTop: 6 }}>
            {summary.message_parsed_count || 0} <span style={{ fontSize: 13, fontWeight: 400, color: "var(--text-secondary)" }}>alerts</span>
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <AnimatedHeading title="Log Expense" subtitle="Add manually or tell MONDAY by voice ('I spent 320 at Swiggy')." />
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              const num = parseFloat(amount);
              if (!num || !merchant.trim()) return;
              await mondayApi.createExpense({ amount: num, merchant: merchant.trim(), category });
              setAmount("");
              setMerchant("");
              setCategory("");
              await onRefresh();
            }}
            style={{ display: "grid", gridTemplateColumns: "100px 1fr 120px auto", gap: 8 }}
          >
            <input className="input mono" type="number" step="0.01" placeholder="Amount" value={amount} onChange={(e) => setAmount(e.target.value)} />
            <input className="input" placeholder="Merchant / Description" value={merchant} onChange={(e) => setMerchant(e.target.value)} />
            <select className="input" value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="">Auto</option>
              <option value="Food & Dining">Food</option>
              <option value="Transport">Transport</option>
              <option value="Shopping">Shopping</option>
              <option value="Bills & Utilities">Bills</option>
              <option value="Subscriptions">Subscriptions</option>
              <option value="Other">Other</option>
            </select>
            <button className="btn btn-primary" type="submit"><Plus size={14} /></button>
          </form>
        </div>

        <div className="card">
          <AnimatedHeading
            title="Message & Receipt Extractor"
            subtitle="Auto-parses SMS/notification bank alerts or scans Gmail receipts."
            right={
              <button
                className="btn"
                onClick={async () => {
                  const res = await mondayApi.scanGmailExpenses();
                  setScanResult(res.ok ? `Scanned ${res.scanned} email(s), imported ${res.imported} transaction(s).` : res.reason);
                  await onRefresh();
                }}
              >
                <MessageSquareText size={13} /> Scan Gmail
              </button>
            }
          />
          <textarea
            className="input mono"
            rows={2}
            placeholder="Paste SMS/bank alert lines here (e.g. 'Rs. 480 debited to VPA swiggy@axisbank')..."
            value={rawMsgs}
            onChange={(e) => setRawMsgs(e.target.value)}
          />
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 8, gap: 8 }}>
            <span style={{ fontSize: 12, color: "var(--text-secondary)" }}>{scanResult}</span>
            <button
              className="btn btn-primary"
              onClick={async () => {
                const lines = rawMsgs.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
                if (lines.length === 0) return;
                const r = await mondayApi.parseExpenseMessages(lines);
                setScanResult(`Extracted ${r.matched} transaction(s), added ${r.imported} new.`);
                setRawMsgs("");
                await onRefresh();
              }}
            >
              Parse Messages
            </button>
          </div>
        </div>
      </div>

      <div className="card">
        <h3 style={{ marginTop: 0, fontSize: 15, fontWeight: 600 }}>Transactions ({items.length})</h3>
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {items.map((ex) => (
            <div key={ex.id} className="sub-tile" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
              <div>
                <div style={{ fontWeight: 600, fontSize: 13.5 }}>
                  {ex.merchant} <span className="badge">{ex.category}</span> <span className="badge">{ex.source}</span>
                </div>
                <div className="mono" style={{ fontSize: 11.5, color: "var(--text-muted)", marginTop: 2 }}>
                  {String(ex.spent_at).slice(0, 16).replace("T", " ")} {ex.account_hint ? `• ${ex.account_hint}` : ""}
                </div>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <span className="mono" style={{ fontWeight: 700, fontSize: 14, color: ex.tx_type === "credit" ? "var(--success)" : "var(--text)" }}>
                  {ex.tx_type === "credit" ? "+" : "-"}{ex.currency} {Number(ex.amount).toLocaleString()}
                </span>
                <button className="btn btn-danger" style={{ padding: "4px 7px" }} onClick={() => mondayApi.deleteExpense(ex.id).then(onRefresh)}>
                  <Trash2 size={12} />
                </button>
              </div>
            </div>
          ))}
          {items.length === 0 && <div style={{ color: "var(--text-muted)", fontSize: 13.5 }}>No transactions recorded yet.</div>}
        </div>
      </div>
    </div>
  );
};

export const AiTuningPanel: React.FC<{ tuning: any; onReload: () => Promise<void> }> = ({ tuning, onReload }) => {
  const [q, setQ] = useState("");
  const [a, setA] = useState("");
  const [topic, setTopic] = useState("daily conversation & Hinglish");
  const [trainingOut, setTrainingOut] = useState("");
  const [busy, setBusy] = useState(false);
  const bm = tuning?.benchmark || {};
  const examples = tuning?.examples || [];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="card">
        <AnimatedHeading
          title="Human AI Q&A Tuning & LoRA Fine-Tuning"
          subtitle="Teach MONDAY how you like questions answered, generate synthetic Q&A pairs, or fine-tune local Qwen2.5 LoRA weights."
          right={
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button
                className="btn"
                disabled={busy}
                onClick={async () => {
                  setBusy(true);
                  await mondayApi.evaluateAiTuning();
                  await onReload();
                  setBusy(false);
                }}
              >
                <Sparkles size={13} /> Benchmark
              </button>
              <button
                className="btn btn-primary"
                disabled={busy}
                onClick={async () => {
                  setBusy(true);
                  setTrainingOut("Running CPU LoRA fine-tuning pass...");
                  try {
                    const res = await mondayApi.trainAiLora(8);
                    setTrainingOut(
                      res.ok
                        ? `Trained ${res.steps} steps on ${res.base_model} (${res.trainable_params} LoRA params): loss ${res.initial_loss} -> ${res.final_loss} in ${Math.round(res.elapsed_ms / 1000)}s.`
                        : `Error: ${res.error}`
                    );
                    await onReload();
                  } finally {
                    setBusy(false);
                  }
                }}
              >
                <Cpu size={13} /> {busy ? "Tuning..." : "Train LoRA"}
              </button>
            </div>
          }
        />

        <div className="grid-3" style={{ marginBottom: 14 }}>
          <div className="sub-tile">
            <div style={{ fontSize: 11.5, color: "var(--text-muted)" }}>Tuned Q&A Pairs</div>
            <div className="mono" style={{ fontSize: 20, fontWeight: 700, marginTop: 4 }}>{bm.total_qa_pairs || examples.length}</div>
          </div>
          <div className="sub-tile">
            <div style={{ fontSize: 11.5, color: "var(--text-muted)" }}>Human Cue Score</div>
            <div className="mono" style={{ fontSize: 20, fontWeight: 700, marginTop: 4 }}>{bm.human_cue_accuracy_pct ?? "—"}%</div>
          </div>
          <div className="sub-tile">
            <div style={{ fontSize: 11.5, color: "var(--text-muted)" }}>Robotic Cliché Rate</div>
            <div className="mono" style={{ fontSize: 20, fontWeight: 700, marginTop: 4, color: "var(--success)" }}>
              {bm.robotic_phrase_rate_pct ?? 0}%
            </div>
          </div>
        </div>

        {trainingOut && <div className="badge badge-accent" style={{ marginBottom: 12 }}>{trainingOut}</div>}

        <div style={{ display: "flex", gap: 8, marginBottom: 12, flexWrap: "wrap" }}>
          <input className="input" style={{ flex: 1, minWidth: 200 }} placeholder="Topic to generate Q&A pairs (e.g. expenses, college work)..." value={topic} onChange={(e) => setTopic(e.target.value)} />
          <button
            className="btn"
            onClick={async () => {
              const r = await mondayApi.generateAiTuning(topic, 8);
              setTrainingOut(`Generated ${r.added_count} new Q&A pairs.`);
              await onReload();
            }}
          >
            Generate Q&A Pairs
          </button>
        </div>

        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (!q.trim() || !a.trim()) return;
            await mondayApi.addAiTuningExample({ question: q.trim(), ideal_answer: a.trim() });
            setQ("");
            setA("");
            await onReload();
          }}
          style={{ display: "grid", gridTemplateColumns: "1fr 1.4fr auto", gap: 8 }}
        >
          <input className="input" placeholder="When user asks..." value={q} onChange={(e) => setQ(e.target.value)} />
          <input className="input" placeholder="Reply naturally like..." value={a} onChange={(e) => setA(e.target.value)} />
          <button className="btn btn-primary" type="submit"><Plus size={14} /> Teach</button>
        </form>
      </div>

      <div className="card">
        <h3 style={{ marginTop: 0, fontSize: 15, fontWeight: 600 }}>Active Q&A Tuning Corpus ({examples.length})</h3>
        <div style={{ display: "flex", flexDirection: "column", gap: 8, maxHeight: 340, overflowY: "auto" }}>
          {examples.slice(0, 40).map((ex: any) => (
            <div key={ex.id} className="sub-tile" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
              <div style={{ minWidth: 0 }}>
                <div style={{ fontSize: 13, fontWeight: 600 }}>Q: {ex.question}</div>
                <div style={{ fontSize: 12.5, color: "var(--text-secondary)", marginTop: 2 }}>A: {ex.ideal_answer}</div>
              </div>
              <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                <span className="badge">{ex.source}</span>
                <button className="btn btn-danger" style={{ padding: "4px 7px" }} onClick={() => mondayApi.deleteAiTuningExample(ex.id).then(onReload)}>
                  <Trash2 size={12} />
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
