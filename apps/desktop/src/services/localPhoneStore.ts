// Lightweight localStorage-backed store so MONDAY runs standalone on Android/Phone without Wi-Fi or PC.

const STORE_KEY = "monday_standalone_store_v1";

interface StandaloneState {
  settings: Record<string, any>;
  notes: any[];
  reminders: any[];
  userTasks: any[];
  calendarEvents: any[];
  expenses: any[];
  conversations: any[];
  history: any[];
  dictationRules: any[];
  notifications: any[];
}

function defaultState(): StandaloneState {
  const now = new Date().toISOString();
  return {
    settings: {
      id: "default",
      first_name: "Anand",
      display_name: "Anand",
      theme: "dark",
      onboarding_completed: 1,
      wake_enabled: 0,
      mic_muted: 1,
      voice_name: "sol",
      voice_speed: "normal",
      spoken_replies_enabled: 0,
      dictation_provider: "local",
      dictation_cleanup_level: "light",
      dictation_hindi_script: "roman",
      reduced_motion: 0,
      performance_mode: "balanced",
    },
    notes: [],
    reminders: [],
    userTasks: [],
    calendarEvents: [],
    expenses: [],
    conversations: [
      {
        id: "phone-default",
        title: "MONDAY on Phone",
        created_at: now,
        updated_at: now,
        messages: [
          {
            role: "assistant",
            content: "MONDAY is ready on your phone. Add tasks, notes, reminders, expenses, or ask anything.",
          },
        ],
      },
    ],
    history: [],
    dictationRules: [],
    notifications: [],
  };
}

function loadState(): StandaloneState {
  try {
    const raw = localStorage.getItem(STORE_KEY);
    if (!raw) return defaultState();
    return { ...defaultState(), ...JSON.parse(raw) };
  } catch {
    return defaultState();
  }
}

function saveState(st: StandaloneState): void {
  try {
    localStorage.setItem(STORE_KEY, JSON.stringify(st));
  } catch {
    // ignore storage quota errors
  }
}

function uid(): string {
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
}

export function isStandalonePhoneOrigin(): boolean {
  return typeof window !== "undefined" && window.location.hostname === "appassets.androidplatform.net";
}

export function getPairedPcUrl(): string {
  try {
    return typeof localStorage !== "undefined" ? (localStorage.getItem("monday_pc_url") || "").trim() : "";
  } catch {
    return "";
  }
}

export async function handleStandaloneRequest(path: string, options?: RequestInit): Promise<any> {
  const st = loadState();
  const method = (options?.method || "GET").toUpperCase();
  const body = options?.body ? JSON.parse(String(options.body)) : {};
  const cleanPath = path.split("?")[0];
  const now = new Date().toISOString();

  if (cleanPath === "/health") return { ok: true, mode: "standalone-phone" };
  if (cleanPath === "/state") {
    return {
      voice: {
        voice_state: "standby",
        mic_muted: true,
        wake_enabled: false,
        self_echo_suppressed: false,
        in_followup_window: false,
        active_conversation_id: st.conversations[0]?.id || "phone-default",
        last_transcript: "",
      },
      tasks: [],
      pending_requests: [],
      devices: [{ id: "this-phone", name: "This Phone", platform: "android", status: "online", capabilities: ["mobile", "standalone"] }],
    };
  }
  if (cleanPath === "/settings") {
    if (method === "PATCH") {
      st.settings = { ...st.settings, ...body, updated_at: now };
      saveState(st);
    }
    return st.settings;
  }
  if (cleanPath === "/notes") {
    if (method === "POST") {
      const item = { id: uid(), title: body.title || "Note", content: body.content || "", created_at: now, updated_at: now };
      st.notes.unshift(item);
      saveState(st);
      return item;
    }
    return st.notes;
  }
  if (cleanPath.startsWith("/notes/") && method === "DELETE") {
    const id = cleanPath.split("/").pop();
    st.notes = st.notes.filter((n) => n.id !== id);
    saveState(st);
    return { deleted: true };
  }
  if (cleanPath === "/reminders") {
    if (method === "POST") {
      const item = { id: uid(), title: body.title || "Reminder", due_at: body.due_at || "", completed: false, created_at: now };
      st.reminders.unshift(item);
      saveState(st);
      return item;
    }
    return st.reminders;
  }
  if (cleanPath === "/user-tasks") {
    if (method === "POST") {
      const item = { id: uid(), title: body.title || "Task", status: "todo", priority: body.priority || "medium", due_at: body.due_at || "", created_at: now };
      st.userTasks.unshift(item);
      saveState(st);
      return item;
    }
    return st.userTasks;
  }
  if (cleanPath.startsWith("/user-tasks/")) {
    const id = cleanPath.split("/").pop();
    if (method === "DELETE") {
      st.userTasks = st.userTasks.filter((t) => t.id !== id);
      saveState(st);
      return { deleted: true };
    }
    if (method === "PATCH") {
      st.userTasks = st.userTasks.map((t) => (t.id === id ? { ...t, ...body } : t));
      saveState(st);
      return st.userTasks.find((t) => t.id === id) || {};
    }
  }
  if (cleanPath === "/calendar/events") {
    if (method === "POST") {
      const item = {
        id: uid(),
        title: body.title || "Event",
        start_at: body.start_at || now,
        end_at: body.end_at || now,
        source: "local",
      };
      st.calendarEvents.unshift(item);
      saveState(st);
      return item;
    }
    return {
      events: st.calendarEvents,
      status: { connected: false, microsoft: { connected: false }, auto_sync: false },
    };
  }
  if (cleanPath.startsWith("/calendar/events/")) {
    const id = cleanPath.split("/").pop();
    if (method === "DELETE") {
      st.calendarEvents = st.calendarEvents.filter((e) => e.id !== id);
      saveState(st);
      return { deleted: true };
    }
    if (method === "PATCH") {
      st.calendarEvents = st.calendarEvents.map((e) => (e.id === id ? { ...e, ...body } : e));
      saveState(st);
      return st.calendarEvents.find((e) => e.id === id) || {};
    }
  }
  if (cleanPath === "/expenses") {
    if (method === "POST") {
      const item = {
        id: uid(),
        title: body.title || body.merchant || "Expense",
        merchant: body.merchant || body.title || "Expense",
        amount: Number(body.amount || 0),
        category: body.category || "General",
        spent_at: body.spent_at || now,
      };
      st.expenses.unshift(item);
      saveState(st);
      return item;
    }
    const total = st.expenses.reduce((s, e) => s + Number(e.amount || 0), 0);
    const byCat: Record<string, number> = {};
    for (const e of st.expenses) {
      const c = String(e.category || "General");
      byCat[c] = (byCat[c] || 0) + Number(e.amount || 0);
    }
    const categories = Object.entries(byCat)
      .map(([category, amount]) => ({ category, amount }))
      .sort((a, b) => b.amount - a.amount);
    return {
      summary: { total_amount: total, count: st.expenses.length, categories },
      items: st.expenses,
    };
  }
  if (cleanPath.startsWith("/expenses/") && method === "DELETE") {
    const id = cleanPath.split("/").pop();
    st.expenses = st.expenses.filter((e) => e.id !== id);
    saveState(st);
    return { deleted: true };
  }
  if (cleanPath === "/dashboard/summary") {
    const total = st.expenses.reduce((s, e) => s + Number(e.amount || 0), 0);
    const byCat: Record<string, number> = {};
    for (const e of st.expenses) {
      const c = String(e.category || "General");
      byCat[c] = (byCat[c] || 0) + Number(e.amount || 0);
    }
    const categories = Object.entries(byCat)
      .map(([category, amount]) => ({ category, amount }))
      .sort((a, b) => b.amount - a.amount);
    return {
      tasks_open: st.userTasks.filter((t) => t.status !== "done").length,
      reminders_count: st.reminders.length,
      notes_count: st.notes.length,
      expenses_summary: { total_amount: total, count: st.expenses.length, categories },
      calendar_upcoming: st.calendarEvents.slice(0, 5),
      calendar_status: { connected: false, microsoft: { connected: false }, auto_sync: false },
      pending_reminders: st.reminders.slice(0, 5),
    };
  }
  if (cleanPath === "/conversations") return st.conversations;
  if (cleanPath === "/conversations/new" && method === "POST") {
    const c = { id: uid(), title: body.title || "New Chat", created_at: now, updated_at: now, messages: [] };
    st.conversations.unshift(c);
    saveState(st);
    return c;
  }
  if (cleanPath.startsWith("/conversations/")) {
    const id = cleanPath.split("/")[2];
    const c = st.conversations.find((x) => x.id === id) || st.conversations[0];
    if (method === "DELETE") {
      st.conversations = st.conversations.filter((x) => x.id !== id);
      saveState(st);
      return { deleted: true, id };
    }
    return c;
  }
  if (cleanPath === "/voice/command" && method === "POST") {
    const txt = String(body.text || "").trim();
    const conv = st.conversations[0] || defaultState().conversations[0];
    conv.messages = conv.messages || [];
    conv.messages.push({ role: "user", content: txt });
    let reply = `Saved on your phone: "${txt}".`;
    const low = txt.toLowerCase();
    if (low.startsWith("remind") || low.includes("reminder")) {
      st.reminders.unshift({ id: uid(), title: txt, due_at: "", completed: false, created_at: now });
      reply = `Added reminder: "${txt}"`;
    } else if (low.startsWith("note") || low.startsWith("save note")) {
      st.notes.unshift({ id: uid(), title: txt.slice(0, 40), content: txt, created_at: now, updated_at: now });
      reply = `Saved note: "${txt}"`;
    } else if (low.startsWith("task") || low.startsWith("add task") || low.startsWith("todo")) {
      st.userTasks.unshift({ id: uid(), title: txt, status: "todo", priority: "medium", created_at: now });
      reply = `Added task: "${txt}"`;
    } else if (low.includes("time")) {
      reply = `It's ${new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}.`;
    } else {
      reply = `Got it: "${txt}". (Standalone phone mode — pair with your PC anytime in Settings for desktop actions.)`;
    }
    conv.messages.push({ role: "assistant", content: reply });
    st.conversations = [conv, ...st.conversations.filter((x) => x.id !== conv.id)];
    st.history.unshift({
      id: uid(),
      mode: "agent",
      kind: "agent",
      title: txt,
      subtitle: reply,
      raw_text: txt,
      cleaned_text: txt,
      final_text: reply,
      app_name: "MONDAY Phone",
      created_at: now,
    });
    saveState(st);
    return { reply, text: reply, conversation_id: conv.id };
  }
  if (cleanPath === "/notifications") return { items: st.notifications, unread_count: 0, capabilities: {} };
  if (cleanPath === "/history") {
    const qs = path.includes("?") ? new URLSearchParams(path.split("?")[1]) : null;
    const q = (qs?.get("q") || "").trim().toLowerCase();
    const mode = (qs?.get("mode") || "all").toLowerCase();
    const appName = qs?.get("app_name") || "";
    const filtered = st.history.filter((h) => {
      if (mode !== "all" && h.mode !== mode) return false;
      if (appName && appName !== "all" && h.app_name !== appName) return false;
      if (q && !`${h.title} ${h.subtitle || ""}`.toLowerCase().includes(q)) return false;
      return true;
    });
    return { items: filtered, showing: filtered.length, total: st.history.length, apps: ["MONDAY Phone"] };
  }
  if (cleanPath.startsWith("/history/") && method === "DELETE") {
    const id = cleanPath.split("/").pop();
    st.history = st.history.filter((h) => h.id !== id);
    saveState(st);
    return { deleted: true };
  }
  if (cleanPath === "/insights") return { words_dictated: 0, sessions: 0, unlock_threshold: 100, unlocked: false };
  if (cleanPath === "/dictation/rules") return st.dictationRules;
  if (cleanPath === "/dictation/groq-key") return { configured: false };
  if (cleanPath === "/dictation/accuracy-phrases") return [];
  if (cleanPath === "/dictation/cleanup") return { cleaned: String(body.raw_text || "") };
  if (cleanPath === "/ai/tuning") return { examples: [], status: "ready" };
  if (cleanPath === "/system/performance") return { cpu_percent: 0, memory_mb: 0 };
  if (cleanPath === "/devices") return [{ id: "this-phone", name: "This Phone", platform: "android", status: "online", capabilities: ["mobile", "standalone"] }];
  if (cleanPath === "/voices") {
    return [
      { id: "sol", name: "Sol", tone: "Warm", description: "Natural conversational voice", avatar_initials: "S" },
    ];
  }
  if (cleanPath === "/account/google/status") return { signed_in: false };
  if (cleanPath === "/onboarding/status") return { completed: true };
  if (cleanPath === "/apps-hub") return [];
  if (cleanPath === "/tools") return [];
  if (cleanPath === "/tasks") return [];
  if (cleanPath === "/permissions") return [];
  if (cleanPath === "/permissions/requests") return [];
  if (cleanPath === "/solutions") return [];
  if (cleanPath === "/memory") return [];
  if (cleanPath === "/audit") return [];
  if (cleanPath === "/files/workspace") return { workspace_root: "Phone Local", files: [] };
  if (cleanPath === "/apps/installed") return [];
  if (cleanPath === "/apps/knowledge") return [];
  if (cleanPath === "/voice/devices" || cleanPath === "/voice/speakers") return [];
  if (cleanPath === "/voice/diagnostics") return { health_status: "Standalone Phone" };

  return {};
}
