import React, { useState } from "react";
import {
  Calendar,
  Check,
  CheckSquare,
  Cloud,
  CloudOff,
  Cpu,
  MessageSquareText,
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
    return d.toISOString().slice(0, 16);
  });
  const [location, setLocation] = useState("");
  const [showCreds, setShowCreds] = useState(false);
  const [clientId, setClientId] = useState("");
  const [clientSecret, setClientSecret] = useState("");
  const [accessToken, setAccessToken] = useState("");
  const [syncMsg, setSyncMsg] = useState("");

  const addEvent = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    const res = await mondayApi.createCalendarEvent({ title: title.trim(), start_at: startAt, location: location.trim() });
    setTitle("");
    setLocation("");
    setSyncMsg(
      res.sync_status === "synced"
        ? "Event added & pushed live to Google Calendar."
        : calStatus?.connected
          ? `Saved locally (${res.google_push_error || "pending push"}).`
          : "Added to MONDAY Calendar (will push once Google Calendar is connected)."
    );
    await onRefresh();
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="card">
        <AnimatedHeading
          title="Calendar & Google Sync"
          subtitle="Any event added here automatically pushes to your connected Google Calendar."
          right={
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <span className={`badge ${calStatus?.connected ? "badge-accent" : ""}`}>
                {calStatus?.connected ? <Cloud size={12} /> : <CloudOff size={12} />}
                {calStatus?.connected ? `Connected${calStatus.email ? `: ${calStatus.email}` : ""}` : "Not Connected"}
              </span>
              {calStatus?.connected && (
                <button
                  className="btn"
                  onClick={async () => {
                    const r = await mondayApi.syncGoogleCalendar();
                    setSyncMsg(`Synced: pushed ${r.pushed}, pulled ${r.pulled}.${r.errors?.length ? ` (${r.errors[0]})` : ""}`);
                    await onRefresh();
                  }}
                >
                  <RefreshCw size={13} /> Sync Now
                </button>
              )}
              <button className="btn btn-primary" onClick={() => setShowCreds((s) => !s)}>
                {calStatus?.connected ? "Connection Settings" : "Connect Google Calendar"}
              </button>
            </div>
          }
        />

        {showCreds && (
          <div className="sub-tile" style={{ marginBottom: 14, display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ fontSize: 13, fontWeight: 600 }}>Google Calendar OAuth2 Connection</div>
            <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
              Enter Desktop OAuth Client ID/Secret to sign in via browser PKCE, OR paste a Google OAuth Access/Refresh Token directly.
            </div>
            <div className="grid-2">
              <input className="input" placeholder="Google OAuth Client ID" value={clientId} onChange={(e) => setClientId(e.target.value)} />
              <input className="input" placeholder="Google OAuth Client Secret (optional)" type="password" value={clientSecret} onChange={(e) => setClientSecret(e.target.value)} />
            </div>
            <input className="input" placeholder="Direct OAuth Access Token (optional instant connect)" value={accessToken} onChange={(e) => setAccessToken(e.target.value)} />
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button
                className="btn btn-primary"
                onClick={async () => {
                  await mondayApi.setGoogleCalendarCreds({
                    client_id: clientId || undefined,
                    client_secret: clientSecret || undefined,
                    access_token: accessToken || undefined,
                  });
                  if (clientId && !accessToken) {
                    const fl = await mondayApi.connectGoogleCalendar();
                    setSyncMsg(fl.started ? "Opened Google sign-in in browser—complete approval there." : fl.reason);
                  } else {
                    setSyncMsg("Google Calendar credentials saved.");
                  }
                  await onRefresh();
                }}
              >
                {clientId && !accessToken ? "Save & Sign In with Google" : "Save Credentials"}
              </button>
              {calStatus?.connected && (
                <button
                  className="btn btn-danger"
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
        )}

        {syncMsg && <div className="badge badge-accent" style={{ marginBottom: 12 }}>{syncMsg}</div>}

        <form onSubmit={addEvent} style={{ display: "grid", gridTemplateColumns: "1.6fr 1fr 1fr auto", gap: 8, alignItems: "center" }}>
          <input className="input" placeholder="Event title (e.g. Dentist, Project Demo)..." value={title} onChange={(e) => setTitle(e.target.value)} />
          <input className="input mono" type="datetime-local" value={startAt} onChange={(e) => setStartAt(e.target.value)} />
          <input className="input" placeholder="Location / Meet link (optional)" value={location} onChange={(e) => setLocation(e.target.value)} />
          <button className="btn btn-primary" type="submit">
            <Plus size={14} /> Add Event
          </button>
        </form>
      </div>

      <div className="card">
        <h3 style={{ marginTop: 0, fontSize: 15, fontWeight: 600 }}>Scheduled Events ({events.length})</h3>
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {events.map((ev) => (
            <div key={ev.id} className="sub-tile" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
              <div>
                <div style={{ fontWeight: 600, fontSize: 14 }}>{ev.title}</div>
                <div className="mono" style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 2 }}>
                  {ev.start_at.slice(0, 16).replace("T", " ")} {ev.location ? `• ${ev.location}` : ""}
                </div>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <span className={`badge ${ev.sync_status === "synced" ? "badge-accent" : ""}`}>{ev.sync_status}</span>
                <button className="btn btn-danger" style={{ padding: "5px 8px" }} onClick={() => mondayApi.deleteCalendarEvent(ev.id).then(onRefresh)}>
                  <Trash2 size={13} />
                </button>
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
          style={{ display: "flex", gap: 8, marginBottom: 14 }}
        >
          <input className="input" placeholder="Remind me to..." value={remTitle} onChange={(e) => setRemTitle(e.target.value)} />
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
          title="Human AI Q&A Tuning & LoRA Adapter"
          subtitle="Teach MONDAY how you like questions answered, generate synthetic Q&A pairs, or fine-tune local Qwen2.5 LoRA weights."
          right={
            <div style={{ display: "flex", gap: 8 }}>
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
