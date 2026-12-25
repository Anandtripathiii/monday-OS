import { getRendererBridge } from "./ipc";
import { getPairedPcUrl, handleStandaloneRequest, isStandalonePhoneOrigin } from "./localPhoneStore";

const bridgePort = getRendererBridge()?.backendPort;
const isElectron = Boolean(getRendererBridge());
const port = Number.isInteger(bridgePort) && bridgePort! > 0 && bridgePort! <= 65535 ? bridgePort : 8765;
const pairedPcUrl = getPairedPcUrl();
export const API_BASE = isElectron
  ? `http://127.0.0.1:${port}/api/v1`
  : pairedPcUrl
    ? `${pairedPcUrl.replace(/\/+$/, "")}/api/v1`
    : `${typeof window !== "undefined" ? window.location.origin : `http://127.0.0.1:${port}`}/api/v1`;

export function getDeviceToken(): string {
  try {
    return typeof localStorage !== "undefined" ? localStorage.getItem("monday_device_token") || "" : "";
  } catch {
    return "";
  }
}

export function setDeviceToken(token: string): void {
  try {
    if (typeof localStorage !== "undefined") {
      if (token) localStorage.setItem("monday_device_token", token);
      else localStorage.removeItem("monday_device_token");
    }
  } catch {
    // ignore
  }
}

export function getWsUrl(): string {
  if (isElectron || typeof window === "undefined") {
    return `ws://127.0.0.1:${port}/ws/events`;
  }
  if (isStandalonePhoneOrigin() && !getPairedPcUrl()) {
    return "";
  }
  const baseUrl = getPairedPcUrl() ? new URL(getPairedPcUrl()) : window.location;
  const proto = baseUrl.protocol === "https:" ? "wss:" : "ws:";
  const tok = getDeviceToken();
  return `${proto}//${baseUrl.host}/ws/events${tok ? `?token=${encodeURIComponent(tok)}` : ""}`;
}

export const WS_URL = getWsUrl();

export interface VoiceSnapshot {
  voice_state: string;
  mic_muted: boolean;
  wake_enabled: boolean;
  self_echo_suppressed: boolean;
  in_followup_window: boolean;
  active_conversation_id: string | null;
  last_transcript: string;
}

export interface TaskItem {
  id: string;
  raw_command: string;
  intent: string;
  state: string;
  progress_current: number;
  progress_total: number;
  current_step_label: string;
  result: Record<string, any>;
  verification: Record<string, any>;
  error_message: string;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface PermissionRequestItem {
  id: string;
  task_id: string;
  capability: string;
  scope: string;
  access_level: string;
  reason: string;
  why?: string;
  how?: string;
  status: string;
  created_at: string;
}

export interface SolutionOption {
  id: string;
  label: string;
  tool: string;
  params: Record<string, any>;
}

export interface SolutionRequestItem {
  id: string;
  task_id: string;
  conversation_id: string;
  problem: string;
  why: string;
  how: string;
  solutions: SolutionOption[];
}

export interface PermissionGrantItem {
  id: string;
  capability: string;
  scope: string;
  mode: string;
  access_level: string;
  device_id: string;
  granted_at: string;
}

export interface DeviceItem {
  id: string;
  name: string;
  platform: string;
  capabilities: string[];
  status: string;
  last_seen_at: string;
  paired_at: string;
}

export interface AudioBands {
  low: number;
  mid: number;
  high: number;
  peak: number;
}

export interface NotificationItem {
  id: string;
  source_app: string;
  source_kind: string;
  notif_type: string;
  sender: string;
  title: string;
  body_preview: string;
  sensitive_redacted: number | boolean;
  priority: "critical" | "high" | "normal" | "low";
  group_key: string;
  group_count: number;
  status: "unread" | "read" | "dismissed" | "snoozed";
  announced: number;
  snooze_until: string;
  created_at: string;
  updated_at: string;
  metadata?: Record<string, any>;
}

async function req<T>(path: string, options?: RequestInit): Promise<T> {
  if (isStandalonePhoneOrigin() && !getPairedPcUrl()) {
    return handleStandaloneRequest(path, options) as Promise<T>;
  }
  const tok = getDeviceToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(tok ? { "X-Monday-Device-Token": tok } : {}),
    ...((options?.headers as Record<string, string>) || {}),
  };
  try {
    const res = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
    });
    if (res.status === 401 && typeof window !== "undefined") {
      window.dispatchEvent(new CustomEvent("monday:auth-required"));
    }
    if (!res.ok) {
      const txt = await res.text();
      throw new Error(txt || `HTTP ${res.status}`);
    }
    return res.json() as Promise<T>;
  } catch (err) {
    if (isStandalonePhoneOrigin()) {
      return handleStandaloneRequest(path, options) as Promise<T>;
    }
    throw err;
  }
}

export const mondayApi = {
  health: () => req<any>("/health"),
  state: () => req<any>("/state"),
  setVoiceState: (action: string) =>
    req<VoiceSnapshot>("/voice/state", { method: "POST", body: JSON.stringify({ action }) }),
  probeWakeWord: (transcript_hint: string, vad_speech = true) =>
    req<any>("/voice/wake-word/detect", {
      method: "POST",
      body: JSON.stringify({ transcript_hint, vad_speech }),
    }),
  sendCommand: (
    text: string,
    source: "voice" | "text" | "shortcut" | "island" = "text",
    conversation_id?: string | null
  ) =>
    req<any>("/voice/command", {
      method: "POST",
      body: JSON.stringify({ text, source, conversation_id }),
    }),
  emergencyStop: () => req<any>("/emergency-stop", { method: "POST" }),
  listTasks: () => req<TaskItem[]>("/tasks"),
  pauseTask: (id: string) => req<TaskItem>(`/tasks/${id}/pause`, { method: "POST" }),
  resumeTask: (id: string) => req<TaskItem>(`/tasks/${id}/resume`, { method: "POST" }),
  cancelTask: (id: string) => req<TaskItem>(`/tasks/${id}/cancel`, { method: "POST" }),
  listPermissions: () => req<PermissionGrantItem[]>("/permissions"),
  listPendingRequests: () => req<PermissionRequestItem[]>("/permissions/requests"),
  resolvePermission: (id: string, mode: string) =>
    req<any>(`/permissions/requests/${id}/resolve`, {
      method: "POST",
      body: JSON.stringify({ mode }),
    }),
  listSolutions: () => req<SolutionRequestItem[]>("/solutions"),
  resolveSolution: (id: string, option_id: string) =>
    req<any>(`/solutions/${id}/resolve`, {
      method: "POST",
      body: JSON.stringify({ option_id }),
    }),
  listMicDevices: () => req<Array<{ index: number; name: string; api: string; is_default: boolean }>>("/voice/devices"),
  selectMicDevice: (device_index: number | null) =>
    req<any>("/voice/device", { method: "POST", body: JSON.stringify({ device_index }) }),
  listSpeakerDevices: () => req<Array<{ index: number; name: string; api: string; is_default: boolean }>>("/voice/speakers"),
  selectSpeakerDevice: (device_index: number | null, device_name = "") =>
    req<any>("/voice/speaker", { method: "POST", body: JSON.stringify({ device_index, device_name }) }),
  testSpeaker: () => req<any>("/voice/test-speaker", { method: "POST" }),
  voiceDiagnostics: () => req<any>("/voice/diagnostics"),
  listInstalledApps: (refresh = false) => req<Array<{ name: string; app_id: string; kind: string; running?: boolean; capability_status?: string; publisher?: string }>>(`/apps/installed?refresh=${refresh}`),
  listAppKnowledge: () => req<any[]>("/apps/knowledge"),
  toggleTool: (tool_name: string, enabled: boolean) =>
    req<any>(`/tools/${encodeURIComponent(tool_name)}/toggle`, { method: "POST", body: JSON.stringify({ enabled }) }),
  undoLastAction: () => req<any>("/workspace/undo", { method: "POST" }),
  revokePermission: (id: string) =>
    req<any>(`/permissions/${id}/revoke`, { method: "POST" }),
  listNotes: () => req<any[]>("/notes"),
  createNote: (title: string, content: string) =>
    req<any>("/notes", { method: "POST", body: JSON.stringify({ title, content }) }),
  deleteNote: (id: string) => req<any>(`/notes/${id}`, { method: "DELETE" }),
  listReminders: () => req<any[]>("/reminders"),
  createReminder: (title: string, due_at = "") =>
    req<any>("/reminders", { method: "POST", body: JSON.stringify({ title, due_at }) }),
  listWorkspaceFiles: () => req<{ workspace_root: string; files: any[] }>("/files/workspace"),
  listDevices: () => req<DeviceItem[]>("/devices"),
  getRemoteStatus: () => req<{ port: number; remote_enabled: boolean; lan_urls: string[] }>("/devices/remote-status"),
  initPairing: () => req<any>("/devices/pair/init", { method: "POST" }),
  completePairing: (payload: { code: string; device_name: string; platform: string; capabilities: string[] }) =>
    req<any>("/devices/pair/complete", { method: "POST", body: JSON.stringify(payload) }),
  revokeDevice: (id: string) => req<any>(`/devices/${id}/revoke`, { method: "POST" }),
  listMemory: () => req<any[]>("/memory"),
  saveMemory: (key: string, value: string, category = "preference") =>
    req<any>("/memory", { method: "POST", body: JSON.stringify({ category, key, value }) }),
  updateMemory: (id: string, key: string, value: string) =>
    req<any>(`/memory/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify({ key, value }) }),
  deleteMemory: (id: string) => req<any>(`/memory/${id}`, { method: "DELETE" }),
  listAudit: () => req<any[]>("/audit"),
  listTools: () => req<any[]>("/tools"),
  dashboardSummary: () => req<any>("/dashboard/summary"),
  listUserTasks: () => req<any[]>("/user-tasks"),
  createUserTask: (payload: { title: string; priority?: string; due_at?: string; sync_calendar?: boolean; category?: string }) =>
    req<any>("/user-tasks", { method: "POST", body: JSON.stringify(payload) }),
  updateUserTask: (id: string, payload: Record<string, any>) =>
    req<any>(`/user-tasks/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteUserTask: (id: string) => req<any>(`/user-tasks/${id}`, { method: "DELETE" }),
  toggleReminder: (id: string) => req<any>(`/reminders/${id}/toggle`, { method: "POST" }),
  deleteReminder: (id: string) => req<any>(`/reminders/${id}`, { method: "DELETE" }),
  listCalendarEvents: (upcoming = false) => req<{ events: any[]; status: any }>(`/calendar/events?upcoming=${upcoming}`),
  createCalendarEvent: (payload: { title: string; start_at?: string; end_at?: string; description?: string; location?: string; all_day?: boolean; source?: string }) =>
    req<any>("/calendar/events", { method: "POST", body: JSON.stringify(payload) }),
  updateCalendarEvent: (id: string, payload: { title?: string; start_at?: string; end_at?: string; description?: string; location?: string; all_day?: boolean }) =>
    req<any>(`/calendar/events/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteCalendarEvent: (id: string) => req<any>(`/calendar/events/${id}`, { method: "DELETE" }),
  googleCalendarStatus: () => req<any>("/calendar/google/status"),
  setGoogleCalendarCreds: (payload: Record<string, any>) =>
    req<any>("/calendar/google/credentials", { method: "POST", body: JSON.stringify(payload) }),
  connectGoogleCalendar: () => req<any>("/calendar/google/connect", { method: "POST" }),
  disconnectGoogleCalendar: () => req<any>("/calendar/google/disconnect", { method: "POST" }),
  syncGoogleCalendar: (forceFull = false) => req<any>(`/calendar/google/sync?force_full=${forceFull}`, { method: "POST" }),
  microsoftStatus: () => req<any>("/account/microsoft/status"),
  saveMicrosoftConfig: (client_id: string) => req<any>("/account/microsoft/config", { method: "POST", body: JSON.stringify({ client_id }) }),
  startMicrosoftOAuth: () => req<any>("/account/microsoft/start", { method: "POST" }),
  testMicrosoft: () => req<any>("/account/microsoft/test", { method: "POST" }),
  disconnectMicrosoft: () => req<any>("/account/microsoft/disconnect", { method: "POST" }),
  getComposioConfig: () => req<any>("/connectors/composio"),
  saveComposioConfig: (payload: { api_key?: string; auth_configs?: Record<string, string> }) =>
    req<any>("/connectors/composio", { method: "POST", body: JSON.stringify(payload) }),
  runAllConnectorTests: () => req<any>("/connectors/run-tests", { method: "POST" }),
  getConnectorDetail: (id: string) => req<any>(`/connectors/${encodeURIComponent(id)}`),
  saveConnectorConfig: (id: string, payload: Record<string, any>) =>
    req<any>(`/connectors/${encodeURIComponent(id)}/config`, { method: "POST", body: JSON.stringify(payload) }),
  connectConnector: (id: string, payload?: { mode?: string; force_consent?: boolean }) =>
    req<any>(`/connectors/${encodeURIComponent(id)}/connect`, { method: "POST", body: JSON.stringify(payload || {}) }),
  composioLinkApp: (id: string) => req<any>(`/connectors/${encodeURIComponent(id)}/composio/link`, { method: "POST" }),
  composioStatusApp: (id: string) => req<any>(`/connectors/${encodeURIComponent(id)}/composio/status`),
  testConnector: (id: string) => req<any>(`/connectors/${encodeURIComponent(id)}/test`, { method: "POST" }),
  checkCliInstall: (id: string) => req<any>(`/connectors/${encodeURIComponent(id)}/cli/check-install`, { method: "POST" }),
  checkCliSignin: (id: string) => req<any>(`/connectors/${encodeURIComponent(id)}/cli/check-signin`, { method: "POST" }),
  runCliTestTask: (id: string) => req<any>(`/connectors/${encodeURIComponent(id)}/cli/test-task`, { method: "POST" }),
  stopCliTask: (id: string) => req<any>(`/connectors/${encodeURIComponent(id)}/cli/stop`, { method: "POST" }),
  disconnectConnector: (id: string) => req<any>(`/connectors/${encodeURIComponent(id)}/disconnect`, { method: "POST" }),
  listExpenses: (category?: string) =>
    req<{ summary: any; items: any[] }>(`/expenses${category ? `?category=${encodeURIComponent(category)}` : ""}`),
  createExpense: (payload: { amount: number; merchant: string; currency?: string; tx_type?: string; category?: string; note?: string }) =>
    req<any>("/expenses", { method: "POST", body: JSON.stringify(payload) }),
  parseExpenseMessages: (messages: string[]) =>
    req<any>("/expenses/parse-messages", { method: "POST", body: JSON.stringify({ messages }) }),
  scanGmailExpenses: () => req<any>("/expenses/scan-gmail", { method: "POST" }),
  deleteExpense: (id: string) => req<any>(`/expenses/${id}`, { method: "DELETE" }),
  getAiTuning: () => req<any>("/ai/tuning"),
  addAiTuningExample: (payload: { question: string; ideal_answer: string; style_tag?: string; language?: string }) =>
    req<any>("/ai/tuning/examples", { method: "POST", body: JSON.stringify(payload) }),
  deleteAiTuningExample: (id: string) => req<any>(`/ai/tuning/examples/${id}`, { method: "DELETE" }),
  generateAiTuning: (topic: string, count = 8) =>
    req<any>("/ai/tuning/generate", { method: "POST", body: JSON.stringify({ topic, count }) }),
  trainAiLora: (steps = 8) =>
    req<any>("/ai/tuning/train", { method: "POST", body: JSON.stringify({ steps }) }),
  evaluateAiTuning: () => req<any>("/ai/tuning/evaluate", { method: "POST" }),
  listNotifications: (status?: string) =>
    req<{ items: NotificationItem[]; unread_count: number; capabilities: any }>(
      `/notifications${status ? `?status=${encodeURIComponent(status)}` : ""}`
    ),
  probeNotifications: () => req<any>("/notifications/probe"),
  sendTestNotification: (payload?: Partial<NotificationItem>) =>
    req<NotificationItem>("/notifications/test", { method: "POST", body: JSON.stringify(payload || {}) }),
  pollNotifications: () => req<any>("/notifications/poll", { method: "POST" }),
  markNotificationRead: (id: string) => req<NotificationItem>(`/notifications/${id}/read`, { method: "POST" }),
  dismissNotification: (id: string) => req<NotificationItem>(`/notifications/${id}/dismiss`, { method: "POST" }),
  snoozeNotification: (id: string, minutes = 15) =>
    req<NotificationItem>(`/notifications/${id}/snooze`, { method: "POST", body: JSON.stringify({ minutes }) }),
  dismissAllNotifications: () => req<any>("/notifications/dismiss-all", { method: "POST" }),
  getSettings: () => req<Record<string, unknown>>("/settings", { signal: AbortSignal.timeout(8000) }),
  getSystemPerformance: () => req<any>("/system/performance"),
  patchSettings: (patch: Record<string, any>) =>
    req<any>("/settings", { method: "PATCH", body: JSON.stringify(patch) }),

  // Dictation + Cleanup + Phrase Rules
  dictationCleanup: (payload: { raw_text: string; level?: string; app_name?: string; style?: string }) =>
    req<any>("/dictation/cleanup", { method: "POST", body: JSON.stringify(payload) }),
  commitDictation: (payload: { raw_text: string; level?: string; app_name?: string; style?: string; language?: string; inject_cursor?: boolean; duration_ms?: number }) =>
    req<any>("/dictation/commit", { method: "POST", body: JSON.stringify(payload) }),
  pasteLastDictation: () => req<any>("/dictation/paste-last", { method: "POST" }),
  undoLastDictation: () => req<any>("/dictation/undo-last", { method: "POST" }),
  getGroqKeyStatus: () => req<any>("/dictation/groq-key"),
  saveGroqKey: (payload: { api_key?: string; verify?: boolean; test_only?: boolean }) =>
    req<any>("/dictation/groq-key", { method: "POST", body: JSON.stringify(payload) }),
  deleteGroqKey: () => req<any>("/dictation/groq-key", { method: "DELETE" }),
  transcribeAudio: (payload: { wav_base64: string; app_name?: string; app_title?: string; style?: string }) =>
    req<any>("/dictation/transcribe-audio", { method: "POST", body: JSON.stringify(payload) }),
  getAccuracyPhrases: () => req<Array<{ id: string; lang: string; expected: string }>>("/dictation/accuracy-phrases"),
  evaluateAccuracySample: (payload: { expected: string; actual: string }) =>
    req<{ wer: number; cer: number; expected: string; actual: string }>("/dictation/accuracy-evaluate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listDictationRules: () => req<any[]>("/dictation/rules"),
  addDictationRule: (kind: "spelling" | "phrase", source_text: string, target_text: string) =>
    req<any>("/dictation/rules", { method: "POST", body: JSON.stringify({ kind, source_text, target_text }) }),
  bulkImportDictationRules: (kind: "spelling" | "phrase", items: string[]) =>
    req<any>("/dictation/rules/import", { method: "POST", body: JSON.stringify({ kind, items }) }),
  deleteDictationRule: (id: string) => req<any>(`/dictation/rules/${id}`, { method: "DELETE" }),

  // Insights & Unified History & Conversations
  getInsights: () => req<any>("/insights"),
  listUnifiedHistory: (q = "", app_name = "", mode = "all") =>
    req<{ items: any[]; showing: number; total: number; apps: string[] }>(
      `/history?q=${encodeURIComponent(q)}&app_name=${encodeURIComponent(app_name)}&mode=${encodeURIComponent(mode)}`
    ),
  flagHistoryItem: (id: string, note = "Incorrect transcription") =>
    req<any>(`/history/${id}/flag`, { method: "POST", body: JSON.stringify({ note }) }),
  deleteHistoryItem: (id: string) => req<any>(`/history/${id}`, { method: "DELETE" }),
  listConversations: () => req<any[]>("/conversations"),
  createNewConversation: (title = "New Chat") =>
    req<any>("/conversations/new", { method: "POST", body: JSON.stringify({ title }) }),
  getConversation: (id: string) => req<any>(`/conversations/${id}`),
  renameConversation: (id: string, title: string) =>
    req<any>(`/conversations/${id}`, { method: "PATCH", body: JSON.stringify({ title }) }),
  deleteConversation: (id: string) =>
    req<{ deleted: boolean; id: string }>(`/conversations/${id}`, { method: "DELETE" }),
  openConversationInWorkspace: (id: string) =>
    req<any>(`/conversations/${id}/open`, { method: "POST" }),

  // Apps Hub & Agent Actions & Voices & Tuned Router
  listAppsHub: (category = "all", connected_only = false) =>
    req<any[]>(`/apps-hub?category=${encodeURIComponent(category)}&connected_only=${connected_only}`, { signal: AbortSignal.timeout(8000) }),
  addCustomAppHub: (payload: { name: string; description?: string; docs_url?: string }) =>
    req<any>("/apps-hub/custom", { method: "POST", body: JSON.stringify(payload) }),
  toggleAppHub: (id: string, payload: { is_connected?: boolean; enabled?: boolean }) =>
    req<any>(`/apps-hub/${id}/toggle`, { method: "POST", body: JSON.stringify(payload) }),
  listVoices: () => req<Array<{ id: string; name: string; tone: string; description: string; avatar_initials: string }>>("/voices"),
  resolveAgentPreview: (preview_id: string, action: "confirm" | "edit" | "cancel", edited_text?: string) =>
    req<any>(`/agent/previews/${preview_id}/resolve`, {
      method: "POST",
      body: JSON.stringify({ action, edited_text }),
    }),
  agentRewrite: (payload: { text?: string; instruction?: string; replace_in_place?: boolean }) =>
    req<any>("/agent/actions/rewrite", { method: "POST", body: JSON.stringify(payload) }),
  agentPromptFromIdea: (idea: string) =>
    req<any>("/agent/actions/prompt-from-idea", { method: "POST", body: JSON.stringify({ idea }) }),
  toggleOnboardingShortcutTest: (enabled: boolean) =>
    req<any>("/onboarding/shortcut-test", { method: "POST", body: JSON.stringify({ enabled }) }),
  playOnboardingSound: (kind: "start" | "stop" = "start") =>
    req<any>("/onboarding/sound", { method: "POST", body: JSON.stringify({ kind }) }),
  getOnboardingStatus: () => req<any>("/onboarding/status"),
  getCredentialStatus: () => req<any>("/account/credentials"),
  googleSignInStatus: () => req<any>("/account/google/status"),
  googleSignInConfig: () => req<any>("/account/google/config"),
  saveGoogleSignInConfig: (payload: { client_id?: string; client_secret?: string }) =>
    req<any>("/account/google/config", { method: "POST", body: JSON.stringify(payload) }),
  startGoogleSignIn: () => req<any>("/account/google/start", { method: "POST" }),
  reopenGoogleSignIn: () => req<any>("/account/google/reopen", { method: "POST" }),
  cancelGoogleSignIn: () => req<any>("/account/google/cancel", { method: "POST" }),
  accountAvatarUrl: (rev = "") => `${API_BASE}/account/avatar${rev ? `?v=${encodeURIComponent(rev)}` : ""}`,
  saveCredential: (payload: { provider: string; email?: string; access_token?: string; refresh_token?: string; scope?: string }) =>
    req<any>("/account/credentials", { method: "POST", body: JSON.stringify(payload) }),
  checkUpdates: () => req<any>("/account/check-updates", { method: "POST" }),
  signOutAccount: (disconnect_apps = true) =>
    req<any>("/account/sign-out", { method: "POST", body: JSON.stringify({ disconnect_apps }) }),
  deleteAccount: () => req<any>("/account", { method: "DELETE" }),
  getTunedRouterStatus: () => req<any>("/tuned-router/status"),
  startTunedRouter: (model_size: "4b" | "2b" = "4b") =>
    req<any>("/tuned-router/start", { method: "POST", body: JSON.stringify({ model_size }) }),
  stopTunedRouter: () => req<any>("/tuned-router/stop", { method: "POST" }),
};
