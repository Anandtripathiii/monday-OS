import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  AlertOctagon,
  Bell,
  Bot,
  Boxes,
  Calendar,
  Check,
  CheckSquare,
  ChevronLeft,
  ChevronRight,
  Clock,
  HelpCircle,
  History,
  Home,
  LayoutDashboard,
  Menu,
  Mic,
  MicOff,
  Minus,
  Moon,
  RotateCcw,
  Search,
  Send,
  Settings,
  Sliders,
  Square,
  StickyNote,
  Sun,
  Trash2,
  User,
  Volume2,
  VolumeX,
  Wallet,
  Wand2,
  X,
} from "lucide-react";
import {
  AudioBands,
  DeviceItem,
  mondayApi,
  NotificationItem,
  PermissionGrantItem,
  PermissionRequestItem,
  SolutionRequestItem,
  TaskItem,
  VoiceSnapshot,
  WS_URL,
} from "./services/api";
import { AIVoiceOrb } from "./components/AIVoiceOrb";
import { TopNotch } from "./features/notch/TopNotch";
import { OnboardingModal } from "./components/OnboardingModal";
import { CompactAssistant } from "./components/CompactAssistant";
import { AnimatedHeading, ToggleSwitch } from "./components/GlassUI";
import { AiTuningPanel, CalendarView, DashboardView, ExpensesView, TasksAndRemindersView } from "./components/PersonalSuiteViews";
import { SidePanel } from "./components/SidePanel";
import {
  AgentSettingsView,
  AppsHubView,
  DictationSettingsView,
  HistorySuiteView,
  InsightsView,
} from "./components/MainSuiteTabs";
import { SettingsSuiteView } from "./components/SettingsSuiteView";
import { PageBoundary } from "./app/PageBoundary";
import { applyMotionAndThemeTokens, prefersReducedMotion } from "./design/motion";

import { Dialog } from "./components/ui/Dialog";
import { SupportCenter } from "./features/support/SupportCenter";
import { Sidebar } from "./components/Sidebar";
import { WindowFrame } from "./components/WindowFrame";
import { useHashNavigation, type NavTab } from "./app/navigation";

export default function App() {
  const mode = useMemo(
    () => new URLSearchParams(window.location.search).get("mode") || "workspace",
    []
  );

  const [tab, setTab] = useHashNavigation();
  const [connected, setConnected] = useState(false);
  const [voice, setVoice] = useState<VoiceSnapshot>({
    voice_state: "disabled",
    mic_muted: false,
    wake_enabled: false,
    self_echo_suppressed: false,
    in_followup_window: false,
    active_conversation_id: null,
    last_transcript: "",
  });
  const [micDaemonRunning, setMicDaemonRunning] = useState(false);
  const [micDeviceName, setMicDeviceName] = useState("");
  const [voiceHealth, setVoiceHealth] = useState("stopped");
  const [micDevices, setMicDevices] = useState<Array<{ index: number; name: string; api: string; is_default: boolean }>>([]);
  const [speakerDevices, setSpeakerDevices] = useState<Array<{ index: number; name: string; api: string; is_default: boolean }>>([]);
  const [micDaemonError, setMicDaemonError] = useState<string | null>(null);
  const [audioLevel, setAudioLevel] = useState(0);
  const [speakingLevel, setSpeakingLevel] = useState(0);
  const [inputBands, setInputBands] = useState<AudioBands>({ low: 0, mid: 0, high: 0, peak: 0 });
  const [speakingBands, setSpeakingBands] = useState<AudioBands>({ low: 0, mid: 0, high: 0, peak: 0 });
  const [partialTranscript, setPartialTranscript] = useState("");
  const [thinkingStep, setThinkingStep] = useState<{ phase: string; title: string; detail: string } | null>(null);
  const [speakingState, setSpeakingState] = useState<{
    active: boolean;
    text: string;
    gender?: "male" | "female";
  }>({ active: false, text: "" });
  const [voicePersona, setVoicePersona] = useState<"female" | "male">("female");

  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [pendingPerms, setPendingPerms] = useState<PermissionRequestItem[]>([]);
  const [pendingSolutions, setPendingSolutions] = useState<SolutionRequestItem[]>([]);
  const [permissions, setPermissions] = useState<PermissionGrantItem[]>([]);
  const [notes, setNotes] = useState<any[]>([]);
  const [reminders, setReminders] = useState<any[]>([]);
  const [filesData, setFilesData] = useState<{ workspace_root: string; files: any[] }>({
    workspace_root: "",
    files: [],
  });
  const [devices, setDevices] = useState<DeviceItem[]>([]);
  const [tools, setTools] = useState<any[]>([]);
  const [installedApps, setInstalledApps] = useState<any[]>([]);
  const [appFilter, setAppFilter] = useState("");
  const [memoryItems, setMemoryItems] = useState<any[]>([]);
  const [memKey, setMemKey] = useState("");
  const [memVal, setMemVal] = useState("");
  const [audit, setAudit] = useState<any[]>([]);
  const [settings, setSettings] = useState<any>({});
  const [diagnostics, setDiagnostics] = useState<any>(null);
  const [settingsSearch, setSettingsSearch] = useState("");
  const [messages, setMessages] = useState<Array<{ role: string; content: string; task_id?: string }>>([]);
  const [commandInput, setCommandInput] = useState("");
  const [wakeTestPhrase, setWakeTestPhrase] = useState("Monday");
  const [wakeProbeInfo, setWakeProbeInfo] = useState<any>(null);
  const [speakerTestInfo, setSpeakerTestInfo] = useState<any>(null);
  const [pairCodeData, setPairCodeData] = useState<any>(null);
  const partialSeqRef = useRef<{ id: string; seq: number }>({ id: "", seq: 0 });
  const seenVoiceFinalsRef = useRef<Set<string>>(new Set());
  const notchSeqRef = useRef(0);
  const [notchReply, setNotchReply] = useState<{ text: string; seq: number }>({ text: "", seq: 0 });
  const [notchError, setNotchError] = useState<{ text: string; seq: number }>({ text: "", seq: 0 });
  const [noteTitle, setNoteTitle] = useState("");
  const [noteBody, setNoteBody] = useState("");
  const [autoLaunch, setAutoLaunch] = useState(false);
  const [showOnboarding, setShowOnboarding] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unreadNotifications, setUnreadNotifications] = useState(0);
  const [notifCapabilities, setNotifCapabilities] = useState<any>(null);
  const [notifFilter, setNotifFilter] = useState<"all" | "unread" | "snoozed">("all");
  const [notifBanner, setNotifBanner] = useState<NotificationItem | null>(null);
  const [notifOrbPulse, setNotifOrbPulse] = useState(false);
  const bannerTimerRef = useRef<number | null>(null);
  const [dashboard, setDashboard] = useState<any>(null);
  const [userTasks, setUserTasks] = useState<any[]>([]);
  const [calendarData, setCalendarData] = useState<{ events: any[]; status: any }>({ events: [], status: {} });
  const [expensesData, setExpensesData] = useState<{ summary: any; items: any[] }>({ summary: {}, items: [] });
  const [aiTuningData, setAiTuningData] = useState<any>(null);
  const [showAdvancedSys, setShowAdvancedSys] = useState(false);
  const [pendingPreview, setPendingPreview] = useState<{ id: string; summary: string; raw_command: string } | null>(null);
  const [previewEdit, setPreviewEdit] = useState<{ id: string; text: string } | null>(null);
  const [previewError, setPreviewError] = useState("");
  const [shortcutTestKeys, setShortcutTestKeys] = useState<Record<string, boolean>>({});
  const [insights, setInsights] = useState<any>(null);
  const [voices, setVoices] = useState<any[]>([]);
  const [googleProfile, setGoogleProfile] = useState<any>(null);
  const [support, setSupport] = useState<"docs" | "feedback" | null>(null);
  const settingsReturn = useRef<NavTab>("home");
  const [settingsSubTab, setSettingsSubTab] = useState<"general" | "appearance" | "account">("general");
  const [tutorialIdx, setTutorialIdx] = useState(0);
  const mainDragMovedRef = useRef(false);

  const latestSettingsVersion = useRef("");
  const refreshInProgress = useRef(false);
  const wsAudioThrottleRef = useRef(0);
  const wsSpeakThrottleRef = useRef(0);
  const applyPrefsLocally = (cfg: Record<string, unknown>) => {
    const version = typeof cfg.updated_at === "string" ? cfg.updated_at : "";
    if (version && latestSettingsVersion.current && version < latestSettingsVersion.current) return;
    if (version) latestSettingsVersion.current = version;
    setSettings((previous: Record<string, unknown>) => ({ ...previous, ...cfg }));
    if (cfg.voice_name === "male" || cfg.voice_name === "female") {
      setVoicePersona(cfg.voice_name);
    }
  };

  const refreshAll = async () => {
    if (refreshInProgress.current) return;
    refreshInProgress.current = true;
    void mondayApi.getSettings().then((cfg) => {
      const version = typeof cfg.updated_at === "string" ? cfg.updated_at : "";
      if (version && latestSettingsVersion.current && version < latestSettingsVersion.current) return;
      applyPrefsLocally(cfg);
      if (cfg.onboarding_completed === 0 && mode === "workspace") setShowOnboarding(true);
    }).catch(() => {});
    if (mode !== "workspace") {
      try {
        const [st, pend] = await Promise.all([
          mondayApi.state(),
          mondayApi.listPendingRequests().catch(() => []),
        ]);
        setConnected(true);
        setVoice(st.voice);
        setMicDaemonRunning(Boolean(st.mic_daemon_running));
        setMicDeviceName(st.mic_device_name || "");
        setVoiceHealth(st.voice_health || (st.mic_daemon_running ? "healthy" : "stopped"));
        setMicDaemonError(st.mic_daemon_error || null);
        setPendingPerms(pend);
        setPendingSolutions(st.pending_solutions || []);
        setNotifications(st.notifications || []);
        setUnreadNotifications(st.unread_notifications || 0);
      } catch {
        setConnected(false);
      } finally {
        refreshInProgress.current = false;
      }
      return;
    }
    try {
      const [st, tks, perms, pend, nts, rems, fls, devs, tls, aud, mems, notifsData, dash, uTasks, cal, exps] = await Promise.all([
        mondayApi.state(),
        mondayApi.listTasks(),
        mondayApi.listPermissions(),
        mondayApi.listPendingRequests(),
        mondayApi.listNotes(),
        mondayApi.listReminders(),
        mondayApi.listWorkspaceFiles(),
        mondayApi.listDevices(),
        mondayApi.listTools(),
        mondayApi.listAudit(),
        mondayApi.listMemory(),
        mondayApi.listNotifications().catch(() => ({ items: [], unread_count: 0, capabilities: null })),
        mondayApi.dashboardSummary().catch(() => null),
        mondayApi.listUserTasks().catch(() => []),
        mondayApi.listCalendarEvents(false).catch(() => ({ events: [], status: {} })),
        mondayApi.listExpenses().catch(() => ({ summary: {}, items: [] })),
      ]);
      setConnected(true);
      setVoice(st.voice);
      setMicDaemonRunning(Boolean(st.mic_daemon_running));
      setMicDeviceName(st.mic_device_name || "");
      setVoiceHealth(st.voice_health || (st.mic_daemon_running ? "healthy" : "stopped"));
      setMicDaemonError(st.mic_daemon_error || null);
      mondayApi.listMicDevices().then(setMicDevices).catch(() => {});
      mondayApi.listSpeakerDevices().then(setSpeakerDevices).catch(() => {});
      mondayApi.voiceDiagnostics().then(setDiagnostics).catch(() => {});
      mondayApi.getInsights().then(setInsights).catch(() => {});
      mondayApi.listVoices().then(setVoices).catch(() => {});
      mondayApi.googleSignInStatus().then(setGoogleProfile).catch(() => {});
      setTasks(tks);
      setPermissions(perms);
      setPendingPerms(pend);
      setPendingSolutions(st.pending_solutions || []);
      setNotes(nts);
      setReminders(rems);
      setFilesData(fls);
      setDevices(devs);
      setTools(tls);
      setAudit(aud);
      setMemoryItems(mems);
      setNotifications(notifsData.items || []);
      setUnreadNotifications(notifsData.unread_count || 0);
      if (notifsData.capabilities) setNotifCapabilities(notifsData.capabilities);
      if (dash) setDashboard(dash);
      setUserTasks(uTasks);
      setCalendarData(cal);
      setExpensesData(exps);
    } catch {
      setConnected(false);
    } finally {
      refreshInProgress.current = false;
    }
  };

  useEffect(() => {
    if (mode === "island" || mode === "sidepanel") {
      document.documentElement.classList.add("island-mode");
    } else {
      document.documentElement.classList.remove("island-mode");
    }
  }, [mode]);

  const [motionPreferenceVersion, setMotionPreferenceVersion] = useState(0);
  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setMotionPreferenceVersion((version) => version + 1);
    const colorScheme = window.matchMedia("(prefers-color-scheme: light)");
    media.addEventListener("change", update);
    colorScheme.addEventListener("change", update);
    return () => {
      media.removeEventListener("change", update);
      colorScheme.removeEventListener("change", update);
    };
  }, []);

  useEffect(() => {
    applyMotionAndThemeTokens(settings);
  }, [settings, motionPreferenceVersion]);

  useEffect(() => {
    refreshAll();
    const retryTimer = window.setInterval(() => {
      if (!connected && !document.hidden) refreshAll();
    }, 3000);
    return () => window.clearInterval(retryTimer);
  }, [connected]);

  useEffect(() => {
    if (mode === "workspace" && tab === "agent" && !aiTuningData) {
      mondayApi.getAiTuning().then(setAiTuningData).catch(() => {});
    }
  }, [mode, tab]);

  useEffect(() => {
    if (tab === "settings" && showAdvancedSys) {
      mondayApi.voiceDiagnostics().then(setDiagnostics).catch(() => {});
      const id = window.setInterval(() => {
        if (!document.hidden) {
          mondayApi.voiceDiagnostics().then(setDiagnostics).catch(() => {});
        }
      }, 3000);
      return () => window.clearInterval(id);
    }
  }, [tab, showAdvancedSys]);

  useEffect(() => {
    (window as any).mondayDesktop?.getAutoLaunch?.().then((val: boolean) => setAutoLaunch(Boolean(val)));
    const offShortcut = (window as any).mondayDesktop?.onShortcutAction?.(async (payload: any) => {
      if (payload?.action === "ptt_activate") {
        await mondayApi.setVoiceState("listening");
      }
    });
    return () => offShortcut?.();
  }, []);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let closedByEffect = false;

    const connectWs = () => {
      if (closedByEffect) return;
      try {
        ws = new WebSocket(WS_URL);
        ws.onmessage = (ev) => {
          const msg = JSON.parse(ev.data);
          if (msg.type === "voice_state_changed" || msg.type === "hello") {
            setVoice(msg.payload);
            if (msg.payload?.voice_state === "standby" || msg.payload?.voice_state === "disabled") {
              setPartialTranscript("");
            }
            if (msg.payload?.voice_state === "error") {
              notchSeqRef.current += 1;
              setNotchError({ text: micDaemonError || "Voice service unavailable.", seq: notchSeqRef.current });
            }
          } else if (msg.type === "audio_level") {
            if (document.hidden) return;
            const nowMs = performance.now();
            if (nowMs - wsAudioThrottleRef.current < 100) return;
            wsAudioThrottleRef.current = nowMs;
            setAudioLevel(msg.payload.level || 0);
            const b = msg.payload.bands;
            if (Array.isArray(b)) {
              setInputBands({ low: b[0] || 0, mid: b[1] || 0, high: b[2] || 0, peak: b[3] || 0 });
            } else if (b && typeof b === "object") {
              setInputBands(b);
            }
          } else if (msg.type === "speaking_level") {
            if (document.hidden && msg.payload.active) return;
            const nowMs = performance.now();
            if (msg.payload.active && nowMs - wsSpeakThrottleRef.current < 100) return;
            wsSpeakThrottleRef.current = nowMs;
            setSpeakingLevel(msg.payload.active ? msg.payload.level || 0 : 0);
            const sb = msg.payload.bands;
            if (msg.payload.active && Array.isArray(sb)) {
              setSpeakingBands({ low: sb[0] || 0, mid: sb[1] || 0, high: sb[2] || 0, peak: sb[3] || 0 });
            } else if (msg.payload.active && sb && typeof sb === "object") {
              setSpeakingBands(sb);
            } else if (!msg.payload.active) {
              setSpeakingBands({ low: 0, mid: 0, high: 0, peak: 0 });
            }
          } else if (msg.type === "voice_partial") {
            const uid = String(msg.payload.utterance_id || "");
            const seq = Number(msg.payload.seq || 0);
            if (!uid || uid !== partialSeqRef.current.id || seq >= partialSeqRef.current.seq) {
              partialSeqRef.current = { id: uid, seq };
              const rawPartial = String(msg.payload.text || "").trim();
              setPartialTranscript(/[\p{L}\p{N}]/u.test(rawPartial) ? rawPartial : "");
            }
          } else if (msg.type === "voice_final") {
            setPartialTranscript("");
            const finalText = String(msg.payload.text || "").trim();
            if (!/[\p{L}\p{N}]/u.test(finalText)) return;
            const uid = String(msg.payload.utterance_id || "");
            if (uid) {
              if (seenVoiceFinalsRef.current.has(uid)) return;
              seenVoiceFinalsRef.current.add(uid);
              if (seenVoiceFinalsRef.current.size > 100) seenVoiceFinalsRef.current.clear();
            }
            setMessages((prev) => [...prev, { role: "user", content: finalText }]);
          } else if (msg.type === "thinking_step") {
            setThinkingStep(msg.payload);
          } else if (msg.type === "speaking_state") {
            setSpeakingState(msg.payload);
            if (!msg.payload.active) setSpeakingLevel(0);
            if (msg.payload.active && msg.payload.text) {
              notchSeqRef.current += 1;
              setNotchReply({ text: String(msg.payload.text), seq: notchSeqRef.current });
            }
            if (msg.payload.gender === "male" || msg.payload.gender === "female") {
              setVoicePersona(msg.payload.gender);
            }
          } else if (msg.type === "solutions_cleared") {
            setPendingSolutions([]);
            setPartialTranscript("");
            setThinkingStep(null);
            mondayApi.listTasks().then(setTasks).catch(() => {});
          } else if (msg.type === "mic_daemon_status") {
            setMicDaemonRunning(Boolean(msg.payload.running));
            if (msg.payload.status) setVoiceHealth(msg.payload.status);
            if (msg.payload.device) setMicDeviceName(msg.payload.device);
            setMicDaemonError(msg.payload.error || null);
          } else if (msg.type === "settings_updated") {
            applyPrefsLocally(msg.payload);
          } else if (msg.type === "google_signin_updated") {
            setGoogleProfile(msg.payload);
            void refreshAll();
          } else if (msg.type === "hotkey_event") {
            window.dispatchEvent(new CustomEvent("monday:notch-hotkey", { detail: msg.payload || {} }));
          } else if (msg.type === "notch_context") {
            (window as any).mondayDesktop?.updateNotchContext?.(msg.payload);
          } else if (msg.type === "island_control") {
            const p = msg.payload || {};
            if (typeof p.top_notch_mode === "string") {
              (window as any).mondayDesktop?.setNotchHidden?.(p.top_notch_mode === "hidden");
            } else if (typeof p.hide_top_notch === "boolean" || typeof p.hide_top_capsule === "boolean") {
              (window as any).mondayDesktop?.setNotchHidden?.(Boolean(p.hide_top_notch ?? p.hide_top_capsule));
            }
            if (typeof p.hide_in_recordings === "boolean") {
              (window as any).mondayDesktop?.setWindowPreferences?.({ hideInRecordings: p.hide_in_recordings });
            }
            if (typeof p.hide_side_handle_when_minimized === "boolean" || typeof p.hide_in_recordings === "boolean") {
              (window as any).mondayDesktop?.setSidePanelOptions?.({
                hiddenWhenMinimized: p.hide_side_handle_when_minimized,
                hideInRecordings: p.hide_in_recordings,
              });
            }
          } else if (msg.type === "app_navigate") {
            const targetTab = String(msg.payload?.tab || "").toLowerCase();
            const sub = String(msg.payload?.settings_subtab || "").toLowerCase();
            if (targetTab === "settings") {
              setTab("settings");
              if (sub === "general" || sub === "appearance" || sub === "account") {
                setSettingsSubTab(sub);
              }
            } else if (targetTab) {
              setTab(targetTab as NavTab);
            }
          } else if (msg.type === "action_preview_requested") {
            setPendingPreview(msg.payload);
          } else if (msg.type === "action_preview_resolved") {
            setPendingPreview((current) => current?.id === msg.payload?.id ? null : current);
          } else if (msg.type === "shortcut_test_keys") {
            setShortcutTestKeys(msg.payload || {});
          } else if (msg.type === "task_updated") {
            setTasks((prev) => {
              const idx = prev.findIndex((t) => t.id === msg.payload.id);
              if (idx >= 0) {
                const copy = [...prev];
                copy[idx] = msg.payload;
                return copy;
              }
              return [msg.payload, ...prev];
            });
            if (msg.payload.state === "failed" && msg.payload.error_message) {
              notchSeqRef.current += 1;
              setNotchError({ text: String(msg.payload.error_message), seq: notchSeqRef.current });
            }
            if (msg.payload.state === "completed") {
              mondayApi.listWorkspaceFiles().then(setFilesData).catch(() => {});
              if (mode === "workspace" && settings.proactive_enabled !== 0) {
                (window as any).mondayDesktop?.notify?.("MONDAY Task Completed", msg.payload.raw_command);
              }
            }
          } else if (msg.type === "permission_requested") {
            setPendingPerms((prev) => [msg.payload, ...prev.filter((p) => p.id !== msg.payload.id)]);
          } else if (msg.type === "solution_requested") {
            setPendingSolutions((prev) => [msg.payload, ...prev.filter((s) => s.id !== msg.payload.id)]);
          } else if (msg.type === "solution_resolved") {
            mondayApi.listSolutions().then(setPendingSolutions).catch(() => {});
          } else if (msg.type === "permission_resolved" || msg.type === "permission_revoked") {
            mondayApi.listPendingRequests().then(setPendingPerms).catch(() => {});
            mondayApi.listPermissions().then(setPermissions).catch(() => {});
          } else if (msg.type === "assistant_message") {
            setPartialTranscript("");
            setThinkingStep(null);
            setMessages((prev) => [...prev, msg.payload]);
            if (msg.payload?.content) {
              const txt = String(msg.payload.content);
              notchSeqRef.current += 1;
              if (/\b(couldn['’]t|could not|unable to|failed to)\b/i.test(txt)) {
                setNotchError({ text: txt, seq: notchSeqRef.current });
              } else {
                setNotchReply({ text: txt, seq: notchSeqRef.current });
              }
            }
            if (!msg.payload?.speak) {
              mondayApi.state().then((s) => s?.voice && setVoice(s.voice)).catch(() => {});
            }
            mondayApi.listNotes().then(setNotes).catch(() => {});
            mondayApi.listReminders().then(setReminders).catch(() => {});
            mondayApi.listMemory().then(setMemoryItems).catch(() => {});
          } else if (msg.type === "device_updated") {
            mondayApi.listDevices().then(setDevices).catch(() => {});
          } else if (msg.type === "notification_received") {
            const p = msg.payload || {};
            if (typeof p.unread_count === "number") setUnreadNotifications(p.unread_count);
            mondayApi.listNotifications().then((d) => {
              setNotifications(d.items || []);
              setUnreadNotifications(d.unread_count || 0);
            }).catch(() => {});
            const policy = p.policy || {};
            if (p.notification && policy.island !== false) {
              setNotifBanner(p.notification);
              if (bannerTimerRef.current) window.clearTimeout(bannerTimerRef.current);
              bannerTimerRef.current = window.setTimeout(() => setNotifBanner(null), 6500);
            }
            if (policy.orb_pulse !== false) {
              setNotifOrbPulse(true);
              window.setTimeout(() => setNotifOrbPulse(false), 3200);
            }
          } else if (msg.type === "notification_updated") {
            mondayApi.listNotifications().then((d) => {
              setNotifications(d.items || []);
              setUnreadNotifications(d.unread_count || 0);
            }).catch(() => {});
          } else if (msg.type === "calendar_updated" || msg.type === "expense_recorded" || msg.type === "user_tasks_updated") {
            mondayApi.dashboardSummary().then(setDashboard).catch(() => {});
            mondayApi.listCalendarEvents(false).then(setCalendarData).catch(() => {});
            mondayApi.listUserTasks().then(setUserTasks).catch(() => {});
            mondayApi.listExpenses().then(setExpensesData).catch(() => {});
          }
        };
        ws.onclose = () => {
          if (!closedByEffect) {
            window.setTimeout(connectWs, 2000);
          }
        };
      } catch {
        window.setTimeout(connectWs, 2000);
      }
    };

    connectWs();
    return () => {
      closedByEffect = true;
      ws?.close();
    };
  }, [mode, settings.proactive_enabled]);

  const sendCommand = async (text: string, source: "text" | "voice" | "island" = "text") => {
    const clean = text.trim();
    if (!clean || !/[\p{L}\p{N}]/u.test(clean)) return;
    setMessages((prev) => [...prev, { role: "user", content: clean }]);
    const result = await mondayApi.sendCommand(clean, source, voice.active_conversation_id);
    if (result.preview) setPendingPreview(result.preview);
    await refreshAll();
  };

  const resolvePreview = async (action: "confirm" | "edit" | "cancel", editedText?: string) => {
    if (!pendingPreview?.id) return;
    const id = pendingPreview.id;
    setPreviewError("");
    try {
      const result = await mondayApi.resolveAgentPreview(id, action, editedText);
      setPendingPreview((current) => current?.id === id || current === null ? result.preview ?? null : current);
      setPreviewEdit(null);
      await refreshAll();
    } catch (error) {
      setPreviewError(error instanceof Error ? error.message : "Could not resolve action preview.");
    }
  };

  const handleSubmitForm = async (e: React.FormEvent) => {
    e.preventDefault();
    const txt = commandInput;
    setCommandInput("");
    await sendCommand(txt, "voice");
  };

  const patchAndApply = async (patch: Record<string, any>) => {
    const updated = await mondayApi.patchSettings(patch);
    applyPrefsLocally(updated);
  };

  const toggleWakeListening = async () => {
    if (voice.wake_enabled) {
      const snap = await mondayApi.setVoiceState("wake_disable");
      setVoice(snap);
      setMicDaemonRunning(false);
    } else {
      const snap = await mondayApi.setVoiceState("wake_enable");
      setVoice(snap);
      setMicDaemonRunning(Boolean((snap as any).mic_daemon_running));
      setMicDaemonError((snap as any).mic_daemon_error || null);
    }
  };

  const changeVoicePersona = async (nextPersona: "female" | "male") => {
    setVoicePersona(nextPersona);
    await patchAndApply({ voice_name: nextPersona });
  };

  const activeTasks = tasks.filter(
    (t) => !["completed", "partially_completed", "failed", "cancelled"].includes(t.state)
  );
  const lastAssistantMsg = [...messages].reverse().find((m) => m.role === "assistant")?.content || "";

  const orbSizePx =
    settings.orb_size === "compact" ? 108 : settings.orb_size === "large" ? 168 : 138;
  const orbConfig = {
    accentColor: getComputedStyle(document.documentElement).getPropertyValue("--accent").trim(),
    orbStyle: (settings.orb_style || "neural") as "neural" | "fluid" | "minimal",
    particleDensity: Number(settings.orb_particle_density ?? 0.75),
    lightingIntensity: Number(settings.orb_lighting_intensity ?? 0.85),
    audioSensitivity: Number(settings.orb_audio_sensitivity ?? 1.0),
    fpsLimit: Number(settings.orb_fps_limit ?? 60),
    performanceMode: (settings.orb_performance_mode || "balanced") as "balanced" | "quality" | "low_power",
    reducedMotion: prefersReducedMotion(settings),
  };

  if (mode === "sidepanel") {
    return (
      <SidePanel
        activeConversationId={voice.active_conversation_id}
        handleStyle={settings.handle_style || "translucent"}
        onSelectConversation={async (cid) => {
          const conv = await mondayApi.getConversation(cid);
          setMessages((conv.messages || []).map((m: any) => ({ role: m.role, content: m.content, task_id: m.task_id })));
        }}
      />
    );
  }

  if (mode === "island" || mode === "notch") {
    const isErrState = voice.voice_state === "error";
    return (
      <TopNotch
        voiceState={voice.voice_state}
        audioLevel={audioLevel}
        speakingLevel={speakingLevel}
        partialTranscript={partialTranscript}
        thinkingText={thinkingStep?.title || ""}
        replyText={speakingState.active && speakingState.text ? speakingState.text : notchReply.text}
        replySeq={notchReply.seq}
        isSpeaking={speakingState.active}
        errorText={isErrState ? (micDaemonError || "Voice service unavailable.") : notchError.text}
        errorSeq={isErrState ? Math.max(1, notchError.seq) : notchError.seq}
        shortcutAgent={String(settings.shortcut_agent || "LeftCtrl+LeftAlt")}
        visibilityMode={
          (settings.top_notch_mode as "hover" | "always" | "hidden") ||
          (Boolean(settings.hide_top_notch ?? settings.hide_top_capsule) ? "hidden" : "hover")
        }
        hasUnread={unreadNotifications > 0}
        hidden={
          settings.top_notch_mode === "hidden" ||
          Boolean(settings.hide_top_notch ?? settings.hide_top_capsule)
        }
        reducedMotion={prefersReducedMotion(settings)}
        preview={pendingPreview}
        solution={pendingSolutions[0] || null}
        onSendCommand={(cmd) => sendCommand(cmd, "island")}
        onResolvePreview={resolvePreview}
        onResolveSolution={async (solId, optId) => {
          await mondayApi.resolveSolution(solId, optId);
          setPendingSolutions((prev) => prev.filter((s) => s.id !== solId));
        }}
      />
    );
  }

  if (mode === "compact") {
    return (
      <CompactAssistant
        voice={voice}
        audioLevel={audioLevel}
        speakingLevel={speakingLevel}
        activeTask={activeTasks[0]}
        lastReply={lastAssistantMsg}
      />
    );
  }

  const wfMode = speakingState.active
    ? "speaking"
    : voice.voice_state === "listening" || voice.voice_state === "wake_word_detected"
      ? "listening"
      : voice.voice_state === "understanding"
        ? "thinking"
        : "idle";
  const wfLevel = speakingState.active ? speakingLevel : wfMode === "listening" ? audioLevel : 0;
  const wfBands = speakingState.active ? speakingBands : wfMode === "listening" ? inputBands : undefined;

  const handleOrbActivate = async () => {
    if (speakingState.active) {
      await mondayApi.setVoiceState("stop_speaking");
      await mondayApi.setVoiceState("listening");
      return;
    }
    if (voice.mic_muted || voice.voice_state === "disabled") {
      await mondayApi.setVoiceState("wake_enable");
      await mondayApi.setVoiceState("listening");
      return;
    }
    if (voice.voice_state === "listening") {
      await mondayApi.setVoiceState("standby");
    } else {
      await mondayApi.setVoiceState("listening");
    }
  };

  const filteredApps = installedApps
    .filter((a) => !appFilter.trim() || a.name.toLowerCase().includes(appFilter.toLowerCase()))
    .slice(0, 40);

  const settingsFilter = settingsSearch.trim().toLowerCase();
  const showSettingGroup = (keywords: string) => !settingsFilter || keywords.includes(settingsFilter);

  const startMainWindowDrag = (e: React.PointerEvent) => {
    if ((e.target as HTMLElement)?.closest("button, input, select, textarea")) return;
    const startX = e.screenX;
    const startY = e.screenY;
    let rafPending = false;
    let dx = 0;
    let dy = 0;
    mainDragMovedRef.current = false;
    const desktopApi = (window as any).mondayDesktop;
    desktopApi?.startMainDrag?.();
    const flush = () => {
      rafPending = false;
      desktopApi?.moveMainDrag?.(dx, dy);
    };
    const onMove = (ev: PointerEvent) => {
      dx = ev.screenX - startX;
      dy = ev.screenY - startY;
      if (Math.hypot(dx, dy) >= 4) mainDragMovedRef.current = true;
      if (!rafPending && (dx !== 0 || dy !== 0)) {
        rafPending = true;
        window.requestAnimationFrame(flush);
      }
    };
    const onUp = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      window.removeEventListener("pointercancel", onUp);
      desktopApi?.endMainDrag?.();
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    window.addEventListener("pointercancel", onUp);
  };

  const userName = String(googleProfile?.profile?.name || settings.first_name || settings.display_name || "Anand");
  const avatarUrl =
    googleProfile?.signed_in && googleProfile?.profile?.has_avatar
      ? mondayApi.accountAvatarUrl(googleProfile.profile.signed_in_at)
      : undefined;
  const hourNow = new Date().getHours();
  const timeGreeting = hourNow < 12 ? "Good morning" : hourNow < 17 ? "Good afternoon" : "Good evening";
  const tutorials = [
    {
      title: "1. Voice Dictation Inside Any Windows App",
      desc: "Hold Left Ctrl + Shift anywhere (WhatsApp, VS Code, Gmail) to speak cleanly with auto punctuation and filler removal.",
      actionLabel: "Open Dictation Settings",
      targetTab: "dictation" as NavTab,
    },
    {
      title: "2. Ask MONDAY Agent Without Losing Focus",
      desc: "Hold Left Ctrl + Alt or say 'Monday' to check Calendar, Emails, Expenses, or control any installed app safely.",
      actionLabel: "Open Agent Settings",
      targetTab: "agent" as NavTab,
    },
    {
      title: "3. Slide-Out Left History Panel",
      desc: "Press Alt + ` from anywhere to cycle recent chats, then release Alt to jump right back in.",
      actionLabel: "Open Side Panel Now",
      targetTab: null,
    },
  ];

  return (
    <div className="app-frame ambient-backdrop">
      <WindowFrame onDrag={startMainWindowDrag} />

      <div className="layout">
        {showOnboarding && (
          <OnboardingModal
            shortcutTestKeys={shortcutTestKeys}
            initialName={userName}
            onComplete={() => {
              setShowOnboarding(false);
              refreshAll();
            }}
          />
        )}
        {support && <SupportCenter initial={support} onClose={() => setSupport(null)} />}

        <Sidebar
          tab={tab}
          name={userName}
          avatarUrl={avatarUrl}
          unread={unreadNotifications}
          onNavigate={setTab}
          onSettings={(section) => {
            settingsReturn.current = tab === "settings" ? "home" : tab;
            setSettingsSubTab(section);
            setTab("settings");
          }}
          onHelp={() => setSupport("docs")}
          onStop={() => {
            setPendingSolutions([]);
            setPartialTranscript("");
            setThinkingStep(null);
            void mondayApi.emergencyStop().then(refreshAll);
          }}
        />
      <div className="main-area">
        <main className="content">
          {pendingPreview && (
            <section className="card" aria-label="Action preview" style={{ marginBottom: 16 }}>
              <h2>Confirm action</h2>
              <p>{pendingPreview.summary}</p>
              {previewEdit?.id === pendingPreview.id && (
                <input className="input" aria-label="Edited command" value={previewEdit.text}
                  onChange={(event) => setPreviewEdit({ id: pendingPreview.id, text: event.target.value })} />
              )}
              <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
                {previewEdit?.id === pendingPreview.id ? (
                  <button className="btn btn-primary" disabled={!previewEdit.text.trim()}
                    onClick={() => resolvePreview("edit", previewEdit.text)}>Review edit</button>
                ) : (
                  <button className="btn btn-primary" onClick={() => resolvePreview("confirm")}>Confirm</button>
                )}
                <button className="btn" onClick={() => setPreviewEdit({ id: pendingPreview.id, text: pendingPreview.raw_command })}>Edit</button>
                <button className="btn" onClick={() => resolvePreview("cancel")}>Cancel</button>
              </div>
              {previewError && <p role="alert">{previewError}</p>}
            </section>
          )}
          {pendingSolutions.length > 0 && (
            <div className="card dialog-enter" style={{ marginBottom: 16, borderColor: "var(--accent)" }}>
              <div style={{ fontWeight: 600, marginBottom: 6, color: "var(--accent)" }}>
                Decision Needed — Choose How to Proceed
              </div>
              {pendingSolutions.map((s) => (
                <div key={s.id} style={{ padding: "8px 0", borderTop: "1px solid var(--border)" }}>
                  <div style={{ fontWeight: 500, fontSize: 14, overflowWrap: "anywhere", whiteSpace: "pre-wrap" }}>{s.problem}</div>
                  {s.why && (
                    <div style={{ fontSize: 12.5, color: "var(--text-secondary)", marginTop: 4 }}>
                      Why: {s.why}
                    </div>
                  )}
                  {s.how && (
                    <div style={{ fontSize: 12.5, color: "var(--text-secondary)", marginTop: 2 }}>
                      How: {s.how}
                    </div>
                  )}
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginTop: 10 }}>
                    {s.solutions.map((opt) => (
                      <button
                        key={opt.id}
                        className="btn btn-primary"
                        onClick={() => mondayApi.resolveSolution(s.id, opt.id)}
                      >
                        {opt.label}
                      </button>
                    ))}
                    <button
                      className="btn btn-danger"
                      onClick={() => mondayApi.resolveSolution(s.id, "cancel")}
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}

          {pendingPerms.length > 0 && (
            <div className="card dialog-enter" style={{ marginBottom: 16, borderColor: "var(--warning)" }}>
              <div style={{ fontWeight: 600, marginBottom: 6, color: "var(--warning)" }}>
                Permission Requested
              </div>
              {pendingPerms.map((p) => (
                <div
                  key={p.id}
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    flexWrap: "wrap",
                    gap: 10,
                    padding: "8px 0",
                    borderTop: "1px solid var(--border)",
                  }}
                >
                  <div style={{ maxWidth: 640 }}>
                    <div style={{ fontWeight: 500, fontSize: 14 }}>
                      {p.capability} ({p.access_level})
                    </div>
                    <div style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                      {p.reason} — Scope: <code>{p.scope}</code>
                    </div>
                    {p.why && (
                      <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 4 }}>
                        Why: {p.why}
                      </div>
                    )}
                    {p.how && (
                      <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 2 }}>
                        How: {p.how}
                      </div>
                    )}
                  </div>
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                    <button className="btn btn-primary" onClick={() => mondayApi.resolvePermission(p.id, "allow_once")}>
                      Allow Once
                    </button>
                    <button className="btn" onClick={() => mondayApi.resolvePermission(p.id, "allow_session")}>
                      Allow Session
                    </button>
                    <button className="btn" onClick={() => mondayApi.resolvePermission(p.id, "always_in_scope")}>
                      Always in Scope
                    </button>
                    <button className="btn btn-danger" onClick={() => mondayApi.resolvePermission(p.id, "deny")}>
                      Deny
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}

          <PageBoundary key={tab} name={tab[0].toUpperCase() + tab.slice(1)}>
          <div className="page-transition" data-page={tab}>
            {tab === "home" && (
              <div style={{ display: "flex", flexDirection: "column", gap: 16, maxWidth: 960, margin: "0 auto" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", flexWrap: "wrap", gap: 10 }}>
                  <div>
                    <h1 className="heading-title" style={{ fontSize: 24, marginTop: 2 }}>
                      {timeGreeting}, {userName}
                    </h1>
                  </div>
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                    <button className="btn" onClick={() => (window as any).mondayDesktop?.toggleSidePanel?.(true)}>
                      Open Side Panel (Alt+`)
                    </button>
                    <button className="btn" onClick={toggleWakeListening}>
                      {voice.wake_enabled ? "Turn off wake listening" : "Enable wake listening"}
                    </button>
                    <button className="btn" onClick={() => setShowOnboarding(true)}>
                      Setup Guide
                    </button>
                  </div>
                </div>

                {/* Both Shortcut Cards */}
                <div className="grid-2">
                  <div className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
                    <div>
                      <div style={{ fontSize: 11.5, color: "var(--accent)", fontWeight: 600 }}>DICTATION SHORTCUT</div>
                      <div style={{ fontSize: 15, fontWeight: 600, marginTop: 3 }}>Type Anywhere with Voice</div>
                      <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 3 }}>
                        Hold <span className="mono">{settings.shortcut_dictation || "LeftCtrl+LeftShift"}</span> or double-tap for hands-free
                      </div>
                    </div>
                    <button className="btn" onClick={() => setTab("dictation")}>Clean-up</button>
                  </div>
                  <div className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
                    <div>
                      <div style={{ fontSize: 11.5, color: "var(--accent)", fontWeight: 600 }}>AGENT SHORTCUT</div>
                      <div style={{ fontSize: 15, fontWeight: 600, marginTop: 3 }}>Ask or Run Desktop Actions</div>
                      <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 3 }}>
                        Hold <span className="mono">{settings.shortcut_agent || "LeftCtrl+LeftAlt"}</span> or say &ldquo;{settings.wake_word || "Monday"}&rdquo;
                      </div>
                    </div>
                    <button className="btn" onClick={() => setTab("agent")}>Voices</button>
                  </div>
                </div>

                <div className="card home-hero">
                  <AIVoiceOrb
                    voiceState={notifOrbPulse ? "notification" : voice.voice_state}
                    audioLevel={wfLevel}
                    audioBands={wfBands}
                    isSpeaking={speakingState.active}
                    voiceGender={voicePersona}
                    size={orbSizePx}
                    notificationPulse={notifOrbPulse}
                    onClick={handleOrbActivate}
                    title={speakingState.active ? "Click to interrupt and listen" : "Click to start or pause listening"}
                    {...orbConfig}
                  />
                  <div key={wfMode} className="status-swap" style={{ maxWidth: 660 }}>
                    <div style={{ fontWeight: 500, fontSize: 16, letterSpacing: "-0.01em", color: "var(--text)" }}>
                      {speakingState.active
                        ? "Speaking — talk or click Orb to interrupt"
                        : wfMode === "listening"
                          ? "Listening..."
                          : wfMode === "thinking"
                            ? "Understanding..."
                            : voice.wake_enabled
                              ? `Ready — say "${settings.wake_word || "Monday"}" or type below`
                              : "Standing by — click Orb or Enable Mic to speak"}
                    </div>
                    {partialTranscript && (
                      <div style={{ fontSize: 14, color: "var(--accent)", marginTop: 6, fontStyle: "italic" }}>
                        "{partialTranscript}"
                      </div>
                    )}
                    {thinkingStep && thinkingStep.phase !== "done" && (
                      <div style={{ fontSize: 12.5, color: "var(--warning)", marginTop: 5 }}>
                        {thinkingStep.title}{thinkingStep.detail ? ` — ${thinkingStep.detail}` : ""}
                      </div>
                    )}
                    {speakingState.active && (
                      <div style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 10, marginTop: 8 }}>
                        <span style={{ fontSize: 13.5, color: "var(--text-secondary)", maxWidth: 540 }}>{speakingState.text}</span>
                        <button className="btn btn-danger" style={{ padding: "4px 10px", fontSize: 11.5 }} onClick={() => mondayApi.setVoiceState("stop_speaking")}>
                          <VolumeX size={13} /> Stop
                        </button>
                      </div>
                    )}
                  </div>

                  <form onSubmit={handleSubmitForm} style={{ display: "flex", gap: 10, width: "100%", maxWidth: 720, marginTop: 4 }}>
                    <input
                      className="input"
                      style={{ borderRadius: 12, padding: "11px 14px" }}
                      placeholder="Ask Monday anything — apps, notifications, notes, files, or screen context..."
                      value={commandInput}
                      onChange={(e) => setCommandInput(e.target.value)}
                    />
                    <button className="btn btn-primary" type="submit" style={{ flexShrink: 0, borderRadius: 12 }}>
                      <Send size={14} /> Send
                    </button>
                    <button
                      className={wfMode === "listening" ? "btn btn-primary" : "btn"}
                      type="button"
                      style={{ flexShrink: 0, borderRadius: 12 }}
                      onClick={handleOrbActivate}
                    >
                      <Mic size={14} /> {wfMode === "listening" ? "Listening" : "Speak"}
                    </button>
                  </form>
                </div>

                  <div className="card" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 8 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <span style={{ fontSize: 11.5, color: "var(--accent)", fontWeight: 600 }}>
                        TUTORIAL ({tutorialIdx + 1}/{tutorials.length})
                      </span>
                      <div style={{ display: "flex", gap: 4 }}>
                        <button className="btn" style={{ padding: "3px 6px" }} onClick={() => setTutorialIdx((i) => (i - 1 + tutorials.length) % tutorials.length)}>
                          <ChevronLeft size={13} />
                        </button>
                        <button className="btn" style={{ padding: "3px 6px" }} onClick={() => setTutorialIdx((i) => (i + 1) % tutorials.length)}>
                          <ChevronRight size={13} />
                        </button>
                      </div>
                    </div>
                    <div>
                      <div style={{ fontSize: 13.5, fontWeight: 600 }}>{tutorials[tutorialIdx].title}</div>
                      <div style={{ fontSize: 11.5, color: "var(--text-secondary)", marginTop: 3 }}>{tutorials[tutorialIdx].desc}</div>
                    </div>
                    <button
                      className="btn"
                      style={{ alignSelf: "flex-start", padding: "5px 10px", fontSize: 12 }}
                      onClick={() => {
                        const t = tutorials[tutorialIdx].targetTab;
                        if (t) setTab(t);
                        else (window as any).mondayDesktop?.toggleSidePanel?.(true);
                      }}
                    >
                      {tutorials[tutorialIdx].actionLabel}
                    </button>
                  </div>

                <div className="grid-3">
                  <div className="card" style={{ padding: "12px 16px", cursor: "pointer" }} onClick={() => setTab("calendar")}>
                    <div style={{ fontSize: 11, color: "var(--text-muted)", textTransform: "uppercase", letterSpacing: "0.06em" }}>Next Event</div>
                    <div style={{ fontSize: 13.5, fontWeight: 600, marginTop: 4, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {calendarData.events[0]?.title || "Calendar clear"}
                    </div>
                  </div>
                  <div className="card" style={{ padding: "12px 16px", cursor: "pointer" }} onClick={() => setTab("tasks")}>
                    <div style={{ fontSize: 11, color: "var(--text-muted)", textTransform: "uppercase", letterSpacing: "0.06em" }}>Tasks & Reminders</div>
                    <div className="mono" style={{ fontSize: 13.5, fontWeight: 600, marginTop: 4 }}>
                      {userTasks.filter((t) => t.status !== "done").length} open • {reminders.filter((r) => r.status === "pending").length} reminders
                    </div>
                  </div>
                  <div className="card" style={{ padding: "12px 16px", cursor: "pointer" }} onClick={() => setTab("expenses")}>
                    <div style={{ fontSize: 11, color: "var(--text-muted)", textTransform: "uppercase", letterSpacing: "0.06em" }}>Month Spend</div>
                    <div className="mono" style={{ fontSize: 13.5, fontWeight: 600, marginTop: 4, color: "var(--accent)" }}>
                      {expensesData.summary?.currency || "INR"} {Number(expensesData.summary?.month_spend || 0).toLocaleString()}
                    </div>
                  </div>
                </div>

                {(activeTasks.length > 0 || unreadNotifications > 0) && (
                  <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
                    {activeTasks[0] && (
                      <div className="card" style={{ flex: 1, minWidth: 260, padding: "12px 16px", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
                        <div>
                          <div style={{ fontSize: 12, color: "var(--warning)", fontWeight: 600 }}>Running</div>
                          <div style={{ fontSize: 13, marginTop: 2 }}>{activeTasks[0].current_step_label || activeTasks[0].raw_command}</div>
                        </div>
                        <button className="btn" style={{ padding: "4px 10px", fontSize: 12 }} onClick={() => mondayApi.cancelTask(activeTasks[0].id)}>Stop</button>
                      </div>
                    )}
                    {unreadNotifications > 0 && (
                      <div className="card" style={{ flex: 1, minWidth: 260, padding: "12px 16px", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
                        <div>
                          <div style={{ fontSize: 12, color: "var(--accent)", fontWeight: 600 }}>Smart Notifications</div>
                          <div style={{ fontSize: 13, marginTop: 2 }}>
                            {unreadNotifications} unread — {notifications[0]?.source_app || "Alert"}{notifications[0]?.sender ? ` (${notifications[0].sender})` : ""}
                          </div>
                        </div>
                        <button className="btn" style={{ padding: "4px 10px", fontSize: 12 }} onClick={() => setTab("notifications")}>Open</button>
                      </div>
                    )}
                  </div>
                )}

                <div className="card" style={{ padding: "16px 20px" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
                    <h3 style={{ margin: 0, fontWeight: 600, fontSize: 15 }}>Conversation</h3>
                    <div style={{ display: "flex", gap: 8 }}>
                      <button
                        className="btn"
                        style={{ padding: "4px 10px", fontSize: 12 }}
                        onClick={() => mondayApi.undoLastAction().then(refreshAll)}
                        title="Undo most recent reversible file organization"
                      >
                        <RotateCcw size={12} /> Undo Last File Action
                      </button>
                    </div>
                  </div>
                  <div style={{ display: "flex", flexDirection: "column", gap: 10, maxHeight: 300, overflowY: "auto" }}>
                    {messages.length === 0 ? (
                      <div style={{ color: "var(--text-muted)", fontSize: 13.5, padding: "6px 0" }}>
                        Calm companion workspace. Click the Orb or say "{settings.wake_word || "Monday"}" followed naturally by your request.
                      </div>
                    ) : (
                      messages.map((m, idx) => (
                        <div
                          key={idx}
                          className="sub-tile"
                          style={{
                            alignSelf: m.role === "user" ? "flex-end" : "flex-start",
                            background: m.role === "user" ? "var(--accent-soft)" : undefined,
                            maxWidth: "82%",
                            fontSize: 13.5,
                            lineHeight: 1.5,
                            overflowWrap: "anywhere",
                            whiteSpace: "pre-wrap",
                          }}
                        >
                          <div style={{ fontSize: 11, fontWeight: 600, color: "var(--text-muted)", marginBottom: 2 }}>
                            {m.role === "user" ? (settings.display_name || "You") : "Monday"}
                          </div>
                          {m.content}
                        </div>
                      ))
                    )}
                  </div>
                </div>
              </div>
            )}

            {tab === "insights" && (
              <InsightsView
                insights={insights}
                onRefresh={() => mondayApi.getInsights().then(setInsights).catch(() => {})}
              />
            )}

            {tab === "history" && (
              <HistorySuiteView
                onRetryCommand={async (cmdText) => {
                  setTab("home");
                  await sendCommand(cmdText, "text");
                }}
              />
            )}

            {tab === "dictation" && (
              <DictationSettingsView prefs={settings} onPatchPrefs={patchAndApply} />
            )}

            {tab === "agent" && (
              <AgentSettingsView
                prefs={settings}
                voices={voices}
                memories={memoryItems}
                onPatchPrefs={patchAndApply}
                onRefresh={refreshAll}
              />
            )}

            {tab === "apps" && <AppsHubView onOpenCalendar={() => setTab("calendar")} onSupport={setSupport} />}

            {tab === "notifications" && (
              <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                <div className="card">
                  <AnimatedHeading
                    title="Smart Notification Center"
                    subtitle="Privacy-first, grouped alerts from supported Windows, device, reminder, and task sources."
                    right={
                      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                        <button className="btn" onClick={() => mondayApi.pollNotifications().then(refreshAll)}>
                          Check Sources
                        </button>
                        <button
                          className="btn btn-primary"
                          onClick={() =>
                            mondayApi.sendTestNotification({
                              source_app: "WhatsApp Preview",
                              sender: "Anand",
                              title: "Test Smart Alert",
                              body_preview: "Preview checking Orb pulse, grouping, and quiet-hours rules.",
                              priority: "high",
                            }).then(refreshAll)
                          }
                        >
                          Send Preview Alert
                        </button>
                        {notifications.length > 0 && (
                          <button className="btn btn-danger" onClick={() => mondayApi.dismissAllNotifications().then(refreshAll)}>
                            Dismiss All
                          </button>
                        )}
                      </div>
                    }
                  />

                  <div style={{ display: "flex", gap: 8, marginBottom: 14, flexWrap: "wrap" }}>
                    {(["all", "unread", "snoozed"] as const).map((f) => (
                      <button
                        key={f}
                        className={notifFilter === f ? "btn btn-primary" : "btn"}
                        style={{ padding: "5px 12px", fontSize: 12.5, textTransform: "capitalize" }}
                        onClick={() => setNotifFilter(f)}
                      >
                        {f} {f === "unread" ? `(${unreadNotifications})` : ""}
                      </button>
                    ))}
                  </div>

                  <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                    {notifications
                      .filter((n) => notifFilter === "all" || n.status === notifFilter)
                      .slice(0, 60)
                      .map((n) => (
                        <div key={n.id} className="sub-tile" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
                          <div style={{ flex: 1, minWidth: 220 }}>
                            <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                              <strong style={{ fontSize: 13.5 }}>{n.source_app}</strong>
                              {n.sender && <span style={{ fontSize: 12.5, color: "var(--accent)" }}>from {n.sender}</span>}
                              {n.group_count > 1 && <span className="badge badge-accent">{n.group_count} grouped</span>}
                              <span className={`badge ${n.priority === "critical" ? "notif-pill-critical" : n.priority === "high" ? "notif-pill-high" : ""}`}>
                                {n.priority}
                              </span>
                              <span className="badge">{n.status}</span>
                              {n.source_kind === "test" && <span className="badge">Preview Test</span>}
                              {Boolean(n.sensitive_redacted) && <span className="badge badge-warn">Sensitive Code Redacted</span>}
                            </div>
                            <div style={{ fontSize: 13.5, marginTop: 4 }}>{n.title}</div>
                            {n.body_preview && (
                              <div style={{ fontSize: 12.5, color: "var(--text-secondary)", marginTop: 2 }}>{n.body_preview}</div>
                            )}
                          </div>
                          <div style={{ display: "flex", gap: 6 }}>
                            {n.status === "unread" && (
                              <button className="btn" onClick={() => mondayApi.markNotificationRead(n.id).then(refreshAll)} title="Mark Read">
                                <Check size={13} /> Read
                              </button>
                            )}
                            <button className="btn" onClick={() => mondayApi.snoozeNotification(n.id, 15).then(refreshAll)} title="Snooze 15 minutes">
                              <Clock size={13} /> 15m
                            </button>
                            <button className="btn btn-danger" onClick={() => mondayApi.dismissNotification(n.id).then(refreshAll)} title="Dismiss">
                              <X size={13} />
                            </button>
                          </div>
                        </div>
                      ))}
                    {notifications.filter((n) => notifFilter === "all" || n.status === notifFilter).length === 0 && (
                      <div style={{ color: "var(--text-muted)", fontSize: 13.5, padding: "8px 0" }}>
                        No {notifFilter === "all" ? "" : notifFilter} notifications right now.
                      </div>
                    )}
                  </div>
                </div>

                {notifCapabilities?.sources && (
                  <div className="card">
                    <h3 style={{ marginTop: 0, fontSize: 15, fontWeight: 600 }}>Windows & Device Source Capabilities</h3>
                    <div className="grid-2">
                      {Object.entries(notifCapabilities.sources).map(([key, info]: [string, any]) => (
                        <div key={key} className="sub-tile">
                          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                            <strong style={{ fontSize: 13 }}>{key.replace(/_/g, " ")}</strong>
                            <span className={`badge ${info.supported ? "badge-accent" : "badge-warn"}`}>
                              {info.status || (info.supported ? "Supported" : "Unavailable")}
                            </span>
                          </div>
                          <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 4 }}>{info.detail}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}

            {tab === "dashboard" && (
              <DashboardView dashboard={dashboard} userTasks={userTasks} onNavigate={setTab} onRefresh={refreshAll} />
            )}

            {tab === "calendar" && (
              <CalendarView events={calendarData.events || []} calStatus={calendarData.status || {}} onRefresh={refreshAll} />
            )}

            {tab === "tasks" && (
              <TasksAndRemindersView userTasks={userTasks} reminders={reminders} onRefresh={refreshAll} />
            )}

            {tab === "expenses" && (
              <ExpensesView expensesData={expensesData} onRefresh={refreshAll} />
            )}

            {tab === "notes" && (
              <div className="grid-2">
                <div className="card">
                  <AnimatedHeading title="Notes" subtitle="Saved locally and searchable anytime by voice." />
                  <div style={{ display: "flex", flexDirection: "column", gap: 8, marginBottom: 14 }}>
                    <input className="input" placeholder="Title" value={noteTitle} onChange={(e) => setNoteTitle(e.target.value)} />
                    <textarea className="input" rows={2} placeholder="Write a note..." value={noteBody} onChange={(e) => setNoteBody(e.target.value)} />
                    <button
                      className="btn btn-primary"
                      onClick={async () => {
                        if (!noteBody.trim()) return;
                        await mondayApi.createNote(noteTitle || "Quick Note", noteBody);
                        setNoteTitle("");
                        setNoteBody("");
                        refreshAll();
                      }}
                    >
                      Save Note
                    </button>
                  </div>
                  <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                    {notes.map((n) => (
                      <div key={n.id} className="sub-tile">
                        <div style={{ display: "flex", justifyContent: "space-between" }}>
                          <strong>{n.title}</strong>
                          <button className="btn" style={{ padding: "4px 8px" }} onClick={() => mondayApi.deleteNote(n.id).then(refreshAll)}>
                            <Trash2 size={13} />
                          </button>
                        </div>
                        <div style={{ fontSize: 13, color: "var(--text-secondary)", marginTop: 4 }}>{n.content}</div>
                      </div>
                    ))}
                  </div>
                </div>
                <div className="card">
                  <AnimatedHeading
                    title="Workspace Documents"
                    subtitle="Reports, spreadsheets, presentations & drafts created for you."
                    right={
                      <button className="btn" onClick={() => mondayApi.undoLastAction().then(refreshAll)}>
                        <RotateCcw size={13} /> Undo Last
                      </button>
                    }
                  />
                  <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                    {filesData.files.map((f) => (
                      <div key={f.path} className="sub-tile" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <div>
                          <div style={{ fontWeight: 500, fontSize: 13.5 }}>{f.relative_path}</div>
                          <div className="mono" style={{ fontSize: 11.5, color: "var(--text-muted)" }}>
                            {Math.max(1, Math.round(f.size_bytes / 1024))} KB
                          </div>
                        </div>
                        <button className="btn" onClick={() => (window as any).mondayDesktop?.openPath?.(f.path)}>
                          Open
                        </button>
                      </div>
                    ))}
                    {filesData.files.length === 0 && (
                      <div style={{ color: "var(--text-muted)", fontSize: 13.5 }}>No files generated yet.</div>
                    )}
                  </div>
                </div>
              </div>
            )}

            {tab === "settings" && (
              <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                <Dialog title="Settings" onClose={() => setTab(settingsReturn.current)}>
                <SettingsSuiteView
                  prefs={settings}
                  initialSubTab={settingsSubTab}
                  micDevices={micDevices}
                  onPatchPrefs={patchAndApply}
                  onRefresh={refreshAll}
                >
                <div className="card" style={{ display: "flex", alignItems: "center", gap: 10, padding: "12px 16px" }}>
                  <Search size={16} color="var(--text-muted)" />
                  <input
                    className="input"
                    style={{ border: "none", background: "transparent", padding: 0 }}
                    placeholder="Search settings (mic, speaker, voice, blur, island, theme, motion, privacy)..."
                    value={settingsSearch}
                    onChange={(e) => setSettingsSearch(e.target.value)}
                  />
                </div>

                <div className="grid-2">
                  {showSettingGroup("mic speaker voice language speed volume wake sensitivity echo noise") && (
                    <div className="card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                      <h3 style={{ marginTop: 0, fontSize: 15, fontWeight: 600 }}>Voice & Audio Devices</h3>
                      <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                        Microphone Input
                        <select
                          className="input"
                          value={micDeviceName}
                          onChange={async (e) => {
                            const found = micDevices.find((d) => d.name === e.target.value);
                            if (found) {
                              const res = await mondayApi.selectMicDevice(found.index);
                              setMicDeviceName(res.active_device || found.name);
                            }
                          }}
                          style={{ marginTop: 4 }}
                        >
                          {micDevices.map((d) => (
                            <option key={d.index} value={d.name}>{d.name} ({d.api})</option>
                          ))}
                        </select>
                      </label>
                      <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                        Output Speaker
                        <select
                          className="input"
                          value={settings.speaker_device || ""}
                          onChange={async (e) => {
                            const found = speakerDevices.find((d) => d.name === e.target.value);
                            await mondayApi.selectSpeakerDevice(found ? found.index : null, e.target.value);
                            setSettings({ ...settings, speaker_device: e.target.value });
                          }}
                          style={{ marginTop: 4 }}
                        >
                          <option value="">System Default Speaker</option>
                          {speakerDevices.map((d) => (
                            <option key={d.index} value={d.name}>{d.name} ({d.api})</option>
                          ))}
                        </select>
                      </label>
                      <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                        Assistant Voice Persona
                        <select
                          className="input"
                          value={voicePersona}
                          onChange={(e) => changeVoicePersona(e.target.value as "female" | "male")}
                          style={{ marginTop: 4 }}
                        >
                          <option value="female">Ava Multilingual (Warm Female)</option>
                          <option value="male">Andrew Multilingual (Warm Male)</option>
                          <option value="neerja">Neerja Expressive (Indian English)</option>
                          <option value="prabhat">Prabhat Neural (Indian English)</option>
                        </select>
                      </label>
                      <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                        Language Mode
                        <select
                          className="input"
                          value={settings.language || "auto"}
                          onChange={(e) => patchAndApply({ language: e.target.value })}
                          style={{ marginTop: 4 }}
                        >
                          <option value="auto">Auto Multilingual (English / Hindi / Hinglish)</option>
                          <option value="en">English</option>
                          <option value="hi">Hindi</option>
                          <option value="hinglish">Hinglish</option>
                        </select>
                      </label>
                      <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                        Speaking Speed ({Number(settings.speaking_rate ?? 1).toFixed(2)}x)
                        <input type="range" min={0.75} max={1.4} step={0.05} value={settings.speaking_rate ?? 1} onChange={(e) => patchAndApply({ speaking_rate: parseFloat(e.target.value) })} style={{ width: "100%" }} />
                      </label>
                      <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                        Voice Volume ({Math.round((settings.voice_volume ?? 1) * 100)}%)
                        <input type="range" min={0.2} max={1.4} step={0.05} value={settings.voice_volume ?? 1} onChange={(e) => patchAndApply({ voice_volume: parseFloat(e.target.value) })} style={{ width: "100%" }} />
                      </label>
                      <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                        Wake Word
                        <input className="input" value={settings.wake_word || "Monday"} onChange={(e) => setSettings({ ...settings, wake_word: e.target.value })} onBlur={() => patchAndApply({ wake_word: settings.wake_word })} style={{ marginTop: 4 }} />
                      </label>
                      <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                        Wake Sensitivity ({settings.wake_sensitivity ?? 0.65})
                        <input type="range" min={0.15} max={0.95} step={0.05} value={settings.wake_sensitivity ?? 0.65} onChange={(e) => patchAndApply({ wake_sensitivity: parseFloat(e.target.value) })} style={{ width: "100%" }} />
                      </label>
                      <ToggleSwitch checked={Boolean(settings.noise_suppression ?? 1)} onChange={(v) => patchAndApply({ noise_suppression: v })} label="Noise suppression & ZCR filter" />
                      <ToggleSwitch checked={Boolean(settings.echo_cancellation ?? 1)} onChange={(v) => patchAndApply({ echo_cancellation: v })} label="Echo cancellation & speaker ducking" />
                      <div style={{ display: "flex", gap: 8 }}>
                        <input className="input" value={wakeTestPhrase} onChange={(e) => setWakeTestPhrase(e.target.value)} />
                        <button className="btn btn-primary" onClick={async () => setWakeProbeInfo(await mondayApi.probeWakeWord(wakeTestPhrase, true))}>
                          Test Wake
                        </button>
                      </div>
                      {wakeProbeInfo && (
                        <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                          Triggered={String(wakeProbeInfo.triggered)} • Confidence={wakeProbeInfo.confidence}
                        </div>
                      )}
                    </div>
                  )}

                  {showSettingGroup("appearance theme glass blur opacity accent color font size animation motion") && (
                    <div className="card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                      <h3 style={{ marginTop: 0, fontSize: 15, fontWeight: 600 }}>Appearance, Glass & Motion</h3>
                      <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                        Theme
                        <select className="input" value={settings.theme || "dark"} onChange={(e) => patchAndApply({ theme: e.target.value })} style={{ marginTop: 4 }}>
                          <option value="dark">Frosted Dark (#101010)</option>
                          <option value="light">Frosted Light</option>
                        </select>
                      </label>
                      <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                        Interface Text Size ({Math.round((settings.font_scale ?? 1) * 100)}%)
                        <input type="range" min={0.85} max={1.25} step={0.05} value={settings.font_scale ?? 1} onChange={(e) => patchAndApply({ font_scale: parseFloat(e.target.value) })} style={{ width: "100%" }} />
                      </label>
                      <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                        Animation Intensity
                        <select className="input" value={settings.animation_intensity || "full"} onChange={(e) => patchAndApply({ animation_intensity: e.target.value })} style={{ marginTop: 4 }}>
                          <option value="full">Full Fluid Motion</option>
                          <option value="subtle">Subtle Motion</option>
                          <option value="reduced">Minimal Transitions</option>
                        </select>
                      </label>
                      <ToggleSwitch checked={Boolean(settings.reduced_motion)} onChange={(v) => patchAndApply({ reduced_motion: v })} label="Reduced motion mode" hint="Minimizes animations for lower-power hardware or accessibility" />
                    </div>
                  )}

                  {/* Legacy Floating Island positioning/sizing replaced by Top Notch at top edge (y=0) */}

                  {showSettingGroup("personalization name style proactive notifications startup onboarding") && (
                    <div className="card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                      <h3 style={{ marginTop: 0, fontSize: 15, fontWeight: 600 }}>Personalization & System</h3>
                      <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                        Preferred form of address
                        <input className="input" value={settings.display_name || ""} onChange={(e) => setSettings({ ...settings, display_name: e.target.value })} onBlur={() => patchAndApply({ display_name: settings.display_name })} style={{ marginTop: 4 }} />
                      </label>
                      <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                        Communication Style
                        <select className="input" value={settings.communication_style || "natural"} onChange={(e) => patchAndApply({ communication_style: e.target.value })} style={{ marginTop: 4 }}>
                          <option value="concise">Concise (short direct answers)</option>
                          <option value="natural">Natural Balanced</option>
                          <option value="detailed">Detailed Explanations</option>
                        </select>
                      </label>
                      <ToggleSwitch checked={Boolean(settings.silent_execution)} onChange={(v) => patchAndApply({ silent_execution: v })} label="Silent execution mode" hint="Mute spoken responses while executing tasks" />
                      <ToggleSwitch checked={Boolean(settings.proactive_enabled ?? 1)} onChange={(v) => patchAndApply({ proactive_enabled: v })} label="Proactive completion & deadline alerts" />
                      <ToggleSwitch
                        checked={autoLaunch}
                        onChange={async (v) => {
                          const res = await (window as any).mondayDesktop?.setAutoLaunch?.(v);
                          setAutoLaunch(Boolean(res));
                        }}
                        label="Launch at Windows startup"
                      />
                      <button className="btn" onClick={() => setShowOnboarding(true)}>
                        Re-open Setup Guide
                      </button>
                    </div>
                  )}

                  {showSettingGroup("orb sphere voice wave particle lighting fps performance quality") && (
                    <div className="card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                      <h3 style={{ marginTop: 0, fontSize: 15, fontWeight: 600 }}>Signature Orb Customization</h3>
                      <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                        Orb Style
                        <select className="input" value={settings.orb_style || "neural"} onChange={(e) => patchAndApply({ orb_style: e.target.value })} style={{ marginTop: 4 }}>
                          <option value="neural">Neural Fluid Sphere</option>
                          <option value="fluid">Organic Glass Wave</option>
                          <option value="minimal">Minimal Quiet Halo</option>
                        </select>
                      </label>
                      <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                        Home Orb Size
                        <select className="input" value={settings.orb_size || "medium"} onChange={(e) => patchAndApply({ orb_size: e.target.value })} style={{ marginTop: 4 }}>
                          <option value="compact">Compact (108px)</option>
                          <option value="medium">Balanced (138px)</option>
                          <option value="large">Immersive (168px)</option>
                        </select>
                      </label>
                      <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                        Audio Reactivity Sensitivity ({Number(settings.orb_audio_sensitivity ?? 1).toFixed(2)}x)
                        <input type="range" min={0.4} max={2.0} step={0.05} value={settings.orb_audio_sensitivity ?? 1} onChange={(e) => patchAndApply({ orb_audio_sensitivity: parseFloat(e.target.value) })} style={{ width: "100%" }} />
                      </label>
                      <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                        Lighting & Rim Intensity ({Math.round((settings.orb_lighting_intensity ?? 0.85) * 100)}%)
                        <input type="range" min={0.3} max={1.4} step={0.05} value={settings.orb_lighting_intensity ?? 0.85} onChange={(e) => patchAndApply({ orb_lighting_intensity: parseFloat(e.target.value) })} style={{ width: "100%" }} />
                      </label>
                      <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                        Particle Field Density ({Math.round((settings.orb_particle_density ?? 0.75) * 100)}%)
                        <input type="range" min={0} max={1.3} step={0.05} value={settings.orb_particle_density ?? 0.75} onChange={(e) => patchAndApply({ orb_particle_density: parseFloat(e.target.value) })} style={{ width: "100%" }} />
                      </label>
                      <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                        Performance & Frame Budget
                        <select className="input" value={settings.orb_performance_mode || "balanced"} onChange={(e) => patchAndApply({ orb_performance_mode: e.target.value, orb_fps_limit: e.target.value === "low_power" ? 30 : 60 })} style={{ marginTop: 4 }}>
                          <option value="balanced">Balanced (up to 60 FPS)</option>
                          <option value="quality">High Clarity</option>
                          <option value="low_power">Low Power (24-30 FPS)</option>
                        </select>
                      </label>
                    </div>
                  )}

                  {showSettingGroup("notifications alerts spoken dnd gaming presentation fullscreen quiet hours privacy") && (
                    <div className="card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                      <h3 style={{ marginTop: 0, fontSize: 15, fontWeight: 600 }}>Smart Notification Controls</h3>
                      <ToggleSwitch checked={Boolean(settings.notifications_enabled ?? 1)} onChange={(v) => patchAndApply({ notifications_enabled: v })} label="Enable Smart Notifications" />
                      <ToggleSwitch checked={Boolean(settings.notif_spoken_enabled ?? 1)} onChange={(v) => patchAndApply({ notif_spoken_enabled: v })} label="Spoken alerts when idle" hint="Deferred automatically while listening or speaking" />
                      <ToggleSwitch checked={Boolean(settings.notif_speak_sender ?? 1)} onChange={(v) => patchAndApply({ notif_speak_sender: v })} label="Announce app & sender name" />
                      <ToggleSwitch checked={Boolean(settings.notif_speak_preview)} onChange={(v) => patchAndApply({ notif_speak_preview: v })} label="Read message preview aloud" hint="OTPs & passwords remain redacted; requires permission" />
                      <ToggleSwitch checked={Boolean(settings.notif_dnd)} onChange={(v) => patchAndApply({ notif_dnd: v })} label="Do Not Disturb" />
                      <ToggleSwitch checked={Boolean(settings.notif_gaming_mode)} onChange={(v) => patchAndApply({ notif_gaming_mode: v })} label="Gaming Mode suppression" />
                      <ToggleSwitch checked={Boolean(settings.notif_presentation_mode)} onChange={(v) => patchAndApply({ notif_presentation_mode: v })} label="Presentation Mode suppression" />
                      <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                        Fullscreen Suppression Policy
                        <select className="input" value={settings.notif_fullscreen_policy || "defer"} onChange={(e) => patchAndApply({ notif_fullscreen_policy: e.target.value })} style={{ marginTop: 4 }}>
                          <option value="defer">Defer spoken alerts while fullscreen</option>
                          <option value="banner_only">Quiet Island banner only</option>
                          <option value="suppress">Suppress all non-critical alerts</option>
                        </select>
                      </label>
                      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                        <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                          Quiet Hours Start
                          <input className="input" placeholder="23:00" value={settings.quiet_hours_start || ""} onChange={(e) => setSettings({ ...settings, quiet_hours_start: e.target.value })} onBlur={() => patchAndApply({ quiet_hours_start: settings.quiet_hours_start })} style={{ marginTop: 4 }} />
                        </label>
                        <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                          Quiet Hours End
                          <input className="input" placeholder="07:00" value={settings.quiet_hours_end || ""} onChange={(e) => setSettings({ ...settings, quiet_hours_end: e.target.value })} onBlur={() => patchAndApply({ quiet_hours_end: settings.quiet_hours_end })} style={{ marginTop: 4 }} />
                        </label>
                      </div>
                      <ToggleSwitch checked={Boolean(settings.notif_island_visible ?? 1)} onChange={(v) => patchAndApply({ notif_island_visible: v })} label="Show notification banner on Island" />
                      <ToggleSwitch checked={Boolean(settings.notif_orb_pulse ?? 1)} onChange={(v) => patchAndApply({ notif_orb_pulse: v })} label="Pulse Orb gently on important alert" />
                    </div>
                  )}
                </div>

                {aiTuningData && <AiTuningPanel tuning={aiTuningData} onReload={refreshAll} />}

                <div className="card">
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <div>
                      <div style={{ fontWeight: 600, fontSize: 14 }}>System Controls (Permissions, Devices & Diagnostics)</div>
                      <div style={{ fontSize: 12, color: "var(--text-muted)" }}>Kept tucked away so your daily workspace stays distraction-free.</div>
                    </div>
                    <button className="btn" onClick={() => setShowAdvancedSys((s) => !s)}>
                      {showAdvancedSys ? "Hide" : "Show"}
                    </button>
                  </div>
                  {showAdvancedSys && (
                    <div className="grid-2" style={{ marginTop: 14 }}>
                      <div className="sub-tile">
                        <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 8 }}>Active Permissions ({permissions.length})</div>
                        {permissions.map((p) => (
                          <div key={p.id} style={{ display: "flex", justifyContent: "space-between", fontSize: 12, padding: "4px 0" }}>
                            <span>{p.capability} ({p.mode})</span>
                            <button className="btn btn-danger" style={{ padding: "2px 7px", fontSize: 11 }} onClick={() => mondayApi.revokePermission(p.id).then(refreshAll)}>Revoke</button>
                          </div>
                        ))}
                        {permissions.length === 0 && <div style={{ fontSize: 12, color: "var(--text-muted)" }}>No persistent grants.</div>}
                      </div>
                      <div className="sub-tile">
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                          <span style={{ fontWeight: 600, fontSize: 13 }}>Audio & Mobile Pairing</span>
                          <button className="btn" style={{ padding: "3px 8px", fontSize: 11 }} onClick={async () => setPairCodeData(await mondayApi.initPairing())}>Pair Phone</button>
                        </div>
                        {pairCodeData && <div className="mono" style={{ fontSize: 15, fontWeight: 700, marginBottom: 6 }}>Code: {pairCodeData.code}</div>}
                        <div className="mono" style={{ fontSize: 11.5, color: "var(--text-secondary)" }}>
                          Health: {diagnostics?.health_status || voiceHealth} • STT: {diagnostics?.last_stt_ms ?? "—"} ms • Plan: {diagnostics?.last_plan_ms ?? "—"} ms
                        </div>
                        <button className="btn" style={{ marginTop: 8, padding: "4px 10px", fontSize: 11.5 }} onClick={async () => setSpeakerTestInfo(await mondayApi.testSpeaker())}>
                          <Volume2 size={12} /> Test Speaker
                        </button>
                        {speakerTestInfo && <div style={{ fontSize: 11.5, marginTop: 4 }}>{speakerTestInfo.backend} ({speakerTestInfo.first_audio_ms ?? "—"} ms)</div>}
                      </div>
                    </div>
                  )}
                </div>
                </SettingsSuiteView>
                </Dialog>
              </div>
            )}
          </div>
          </PageBoundary>
        </main>
      </div>
      </div>
    </div>
  );
}
