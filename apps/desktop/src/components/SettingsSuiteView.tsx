import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  Award,
  Check,
  Download,
  LogOut,
  Palette,
  RefreshCw,
  Shield,
  Sliders,
  Trash2,
  User,
} from "lucide-react";
import { MicCheck } from "../features/settings/MicCheck";
import { GoogleSignInControl } from "../features/auth/GoogleSignInButton";
import { GoogleSignInSetup } from "../features/auth/GoogleSignInSetup";
import { mondayApi } from "../services/api";
import { AnimatedHeading, ToggleSwitch } from "./GlassUI";

interface Props {
  prefs: any;
  initialSubTab?: "general" | "appearance" | "account";
  micDevices: Array<{ index: number; name: string; api: string; is_default: boolean }>;
  onPatchPrefs: (patch: Record<string, any>) => Promise<void>;
  onRefresh: () => Promise<void>;
  children?: React.ReactNode;
}

export const SettingsSuiteView: React.FC<Props> = ({
  prefs,
  initialSubTab = "general",
  micDevices,
  onPatchPrefs,
  onRefresh,
  children,
}) => {
  const [subTab, setSubTab] = useState<"general" | "appearance" | "account" | "advanced">(initialSubTab);
  const [firstName, setFirstName] = useState(String(prefs?.first_name || "Anand"));
  const [lastName, setLastName] = useState(String(prefs?.last_name || ""));
  const [email, setEmail] = useState(String(prefs?.account_email || ""));
  const [updateInfo, setUpdateInfo] = useState<any | null>(null);
  const [showWhatsNew, setShowWhatsNew] = useState(false);
  const [confirmSignOut, setConfirmSignOut] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deletePhrase, setDeletePhrase] = useState("");
  const [accountMsg, setAccountMsg] = useState("");
  const [composioCfg, setComposioCfg] = useState<any>(null);
  const [composioKey, setComposioKey] = useState("");
  const [composioMsg, setComposioMsg] = useState("");
  const [testRunOut, setTestRunOut] = useState<any>(null);
  const [runningTests, setRunningTests] = useState(false);
  const [routerStatus, setRouterStatus] = useState<any>(null);
  const [credStatus, setCredStatus] = useState<any>(null);
  const [googleStatus, setGoogleStatus] = useState<any>(null);
  const [perfInfo, setPerfInfo] = useState<any>(null);
  const [sidePanelNote, setSidePanelNote] = useState("");

  useEffect(() => {
    setSubTab(initialSubTab);
  }, [initialSubTab]);

  useEffect(() => {
    setFirstName(String(prefs?.first_name || "Anand"));
    setLastName(String(prefs?.last_name || ""));
    setEmail(String(prefs?.account_email || ""));
  }, [prefs?.first_name, prefs?.last_name, prefs?.account_email]);

  const reloadAuthStatus = () => {
    mondayApi.getCredentialStatus().then(setCredStatus).catch(() => {});
    mondayApi.googleSignInStatus().then(setGoogleStatus).catch(() => {});
    mondayApi.getSystemPerformance().then(setPerfInfo).catch(() => {});
    mondayApi.getComposioConfig().then(setComposioCfg).catch(() => {});
  };

  useEffect(() => {
    mondayApi.getTunedRouterStatus().then(setRouterStatus).catch(() => {});
    reloadAuthStatus();
  }, []);

  return (
    <div className="settings-layout">
      <nav className="settings-nav" aria-label="Settings sections">
        {([
          { id: "general", label: "General", icon: Sliders },
          { id: "appearance", label: "Appearance", icon: Palette },
          { id: "account", label: "Account", icon: User },
          { id: "advanced", label: "Advanced", icon: Shield },
        ] as const).map(({ id, label, icon: Icon }) => (
          <button key={id} className={`nav-btn ${id === subTab ? "active" : ""}`}
            aria-current={id === subTab ? "page" : undefined} onClick={() => setSubTab(id)}>
            <Icon size={16} /> {label}
          </button>
        ))}
      </nav>
      <div className="settings-body">
        {subTab === "advanced" && (
          <>
            <GoogleSignInSetup onStatusChanged={async () => { reloadAuthStatus(); await onRefresh(); }} />
            <div className="card" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                <div>
                  <div style={{ fontSize: 14, fontWeight: 600 }}>Connectors (Composio &amp; Diagnostics)</div>
                  <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                    {composioCfg?.pricing_note || "Composio API key powers managed OAuth for Slack, Notion, Linear, Jira, Spotify, and X."}
                  </div>
                </div>
                <span className={`badge ${composioCfg?.has_key ? "badge-accent" : ""}`}>
                  {composioCfg?.has_key ? "Composio Key Saved" : "No Composio Key"}
                </span>
              </div>
              <ol style={{ margin: 0, paddingLeft: 18, fontSize: 12, color: "var(--text-secondary)" }}>
                {(composioCfg?.steps || [
                  "Create a free account at app.composio.dev and copy a Project API Key.",
                  "Paste it below to store securely in Windows Credential Manager.",
                ]).map((s: string) => <li key={s}>{s}</li>)}
              </ol>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <input
                  className="input mono"
                  type="password"
                  style={{ flex: 1, minWidth: 220 }}
                  placeholder={composioCfg?.has_key ? "Composio key saved (paste to update)" : "Paste Composio project API key..."}
                  value={composioKey}
                  onChange={(e) => setComposioKey(e.target.value)}
                />
                <button
                  className="btn btn-primary"
                  onClick={async () => {
                    const res = await mondayApi.saveComposioConfig({ api_key: composioKey });
                    setComposioCfg(res);
                    setComposioKey("");
                    setComposioMsg(res.has_key ? "Saved Composio key to Windows Credential Manager." : "Cleared Composio key.");
                  }}
                >
                  Save Key
                </button>
                <button
                  className="btn"
                  onClick={() => (window as any).mondayDesktop?.openExternal?.("https://app.composio.dev/settings")}
                >
                  Open Composio
                </button>
              </div>
              {composioMsg && <div className="badge badge-accent">{composioMsg}</div>}

              <div style={{ borderTop: "1px solid var(--border)", paddingTop: 10, display: "flex", flexDirection: "column", gap: 8 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <div style={{ fontSize: 13, fontWeight: 600 }}>Connector Live Tests (Read-Only)</div>
                  <button
                    className="btn"
                    disabled={runningTests}
                    onClick={async () => {
                      setRunningTests(true);
                      try {
                        const res = await mondayApi.runAllConnectorTests();
                        setTestRunOut(res);
                      } finally {
                        setRunningTests(false);
                      }
                    }}
                  >
                    <RefreshCw size={13} /> {runningTests ? "Running tests..." : "Run all tests"}
                  </button>
                </div>
                {testRunOut && (
                  <div className="sub-tile" style={{ display: "flex", flexDirection: "column", gap: 6, maxHeight: 240, overflowY: "auto" }}>
                    <div style={{ fontSize: 12, fontWeight: 600 }}>
                      Passed {testRunOut.passed} of {testRunOut.total} connector check(s)
                    </div>
                    {(testRunOut.results || []).map((r: any) => (
                      <div key={r.id} style={{ display: "flex", justifyContent: "space-between", gap: 8, fontSize: 12 }}>
                        <span style={{ fontWeight: 500 }}>{r.name}</span>
                        <span style={{ color: r.ok ? "var(--success)" : "var(--text-secondary)" }}>
                          {r.ok ? "Pass" : "Unconnected"} — {r.message}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
            {children}
          </>
        )}
      {subTab === "general" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div className="card" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ fontSize: 14, fontWeight: 600 }}>Shortcuts & Audio Devices</div>
            <div className="grid-2">
              <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                Dictation Hold Shortcut
                <input
                  className="input mono"
                  style={{ marginTop: 4 }}
                  value={prefs?.shortcut_dictation || "LeftCtrl+LeftShift"}
                  onChange={(e) => onPatchPrefs({ shortcut_dictation: e.target.value })}
                />
              </label>
              <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                Agent Hold Shortcut
                <input
                  className="input mono"
                  style={{ marginTop: 4 }}
                  value={prefs?.shortcut_agent || "LeftCtrl+LeftAlt"}
                  onChange={(e) => onPatchPrefs({ shortcut_agent: e.target.value })}
                />
              </label>
              <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                Microphone Input Device
                <select
                  className="input"
                  style={{ marginTop: 4 }}
                  value={typeof prefs?.mic_device_index === "number" && prefs.mic_device_index >= 0 ? prefs.mic_device_index : "auto"}
                  onChange={async (event) => {
                    await mondayApi.selectMicDevice(event.target.value === "auto" ? null : Number(event.target.value));
                    await onRefresh();
                  }}
                >
                  <option value="auto">System Default Microphone</option>
                  {micDevices.map((d) => (
                    <option key={d.index} value={d.index}>{d.name}</option>
                  ))}
                </select>
              </label>
              <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                Language Mode
                <select
                  className="input"
                  style={{ marginTop: 4 }}
                  value={prefs?.language || "auto"}
                  onChange={(e) => onPatchPrefs({ language: e.target.value })}
                >
                  <option value="auto">Multilingual (English + Hindi + Hinglish)</option>
                  <option value="en">English Only</option>
                  <option value="hi">Hindi (हिन्दी)</option>
                  <option value="hinglish">Hinglish</option>
                </select>
              </label>
            </div>
          </div>

          <MicCheck />
          <div className="card" style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            <div style={{ fontSize: 14, fontWeight: 600, marginBottom: 4 }}>Behavior & Privacy</div>
            {[
              {
                key: "launch_at_login",
                label: "Launch at Windows login",
                desc: "Start MONDAY automatically when Windows boots",
                extra: (v: boolean) => (window as any).mondayDesktop?.setAutoLaunch?.(v),
              },
              { key: "start_in_background", label: "Start minimized in background", desc: "Keep tray & top notch ready without opening the main window" },
              {
                key: "close_to_tray",
                label: "Close window hides to system tray",
                desc: "Closing the main window keeps MONDAY active in tray",
                extra: (v: boolean) => (window as any).mondayDesktop?.setWindowPreferences?.({ closeToTray: v }),
              },
              { key: "shortcut_handsfree_doubletap", label: "Hands-free double-tap", desc: "Double-tap Dictation or Agent shortcut to lock hands-free" },
              { key: "shortcut_handsfree_space", label: "Ctrl+Shift+Space hands-free toggle", desc: "Toggle hands-free dictation anytime" },
              { key: "interaction_sounds", label: "Start & stop chime sounds", desc: "Subtle acoustic click on activation and release" },
              { key: "duck_media_volume", label: "Duck music & media volume while speaking", desc: "Lowers background audio during dictation, then restores" },
              { key: "context_awareness", label: "Active app context awareness", desc: "Match cleanup tone to the foreground window" },
              { key: "private_mode", label: "Private Mode (Save Nothing)", desc: "Skip saving dictations, messages, or history rows to disk" },
              { key: "creator_mode", label: "Creator Mode badge", desc: "Show the MONDAY badge on the voice overlay" },
            ].map((row) => (
              <div key={row.key} style={{ borderBottom: "1px solid var(--border)" }}>
                <ToggleSwitch
                  label={row.label}
                  hint={row.desc}
                  checked={Boolean(prefs?.[row.key])}
                  onChange={async (v) => {
                    await onPatchPrefs({ [row.key]: v });
                    row.extra?.(v);
                  }}
                />
              </div>
            ))}
          </div>

          {/* Top Notch & Screen Visibility Switches */}
          <div className="card" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <div style={{ fontSize: 14, fontWeight: 600 }}>Top Notch &amp; Screen Visibility</div>
            <div className="toggle-row" style={{ cursor: "default", borderBottom: "1px solid var(--border)" }}>
              <div style={{ flex: 1 }}>
                <div style={{ fontSize: 13.5, fontWeight: 500, color: "var(--text)" }}>Top notch</div>
                <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 2 }}>
                  Default &ldquo;Reveal on hover&rdquo; rests as a compact 120×10 top bump and drops down when hovered or triggered.
                </div>
              </div>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                {(
                  [
                    { id: "hover", label: "Reveal on hover" },
                    { id: "always", label: "Always revealed" },
                    { id: "hidden", label: "Hidden" },
                  ] as const
                ).map((opt) => {
                  const curMode = String(
                    prefs?.top_notch_mode ||
                      (Boolean(prefs?.hide_top_notch ?? prefs?.hide_top_capsule) ? "hidden" : "hover")
                  );
                  return (
                    <button
                      key={opt.id}
                      type="button"
                      className={curMode === opt.id ? "btn btn-primary" : "btn"}
                      style={{ padding: "5px 10px", fontSize: 12 }}
                      onClick={async () => {
                        const isHidden = opt.id === "hidden";
                        await onPatchPrefs({ top_notch_mode: opt.id, hide_top_notch: isHidden });
                        (window as any).mondayDesktop?.setNotchHidden?.(isHidden);
                      }}
                    >
                      {opt.label}
                    </button>
                  );
                })}
              </div>
            </div>
            <div style={{ borderBottom: "1px solid var(--border)" }}>
              <ToggleSwitch
                label="Hide MONDAY overlays during screen recordings & shares"
                hint="Uses Windows content protection (WDA_EXCLUDEFROMCAPTURE)"
                checked={Boolean(prefs?.hide_in_recordings)}
                onChange={async (v) => {
                  await onPatchPrefs({ hide_in_recordings: v });
                  (window as any).mondayDesktop?.setWindowPreferences?.({ hideInRecordings: v });
                }}
              />
            </div>

            {/* Left Side Panel Controls */}
            <div className="toggle-row" style={{ cursor: "default", borderBottom: "1px solid var(--border)" }}>
              <div style={{ flex: 1 }}>
                <div style={{ fontSize: 13.5, fontWeight: 500, color: "var(--text)" }}>Side panel handle</div>
                <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 2 }}>
                  Compact left-edge handle for quick conversation history and <span className="mono">{prefs?.shortcut_sidepanel || "Alt+`"}</span> switching.
                  {prefs?.side_panel_hidden_until && Date.parse(prefs.side_panel_hidden_until) > Date.now()
                    ? ` Snoozed until ${new Date(prefs.side_panel_hidden_until).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })}.`
                    : ""}
                </div>
              </div>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                {(
                  [
                    { id: "show", label: "Show" },
                    { id: "hidden", label: "Hidden" },
                  ] as const
                ).map((opt) => {
                  const snoozed = Boolean(prefs?.side_panel_hidden_until && Date.parse(prefs.side_panel_hidden_until) > Date.now());
                  const curVis = snoozed || prefs?.side_panel_visibility === "hidden" ? "hidden" : "show";
                  return (
                    <button
                      key={opt.id}
                      type="button"
                      className={curVis === opt.id ? "btn btn-primary" : "btn"}
                      style={{ padding: "5px 10px", fontSize: 12 }}
                      onClick={async () => {
                        await onPatchPrefs({ side_panel_visibility: opt.id, side_panel_hidden_until: "" });
                        (window as any).mondayDesktop?.notifySidePanelHideSchedule?.({
                          visibility: opt.id,
                          hiddenUntil: "",
                          shortcut: prefs?.shortcut_sidepanel || "Alt+`",
                        });
                      }}
                    >
                      {opt.label}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="grid-2" style={{ paddingTop: 6, alignItems: "end" }}>
              <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                Side panel shortcut
                <input
                  className="input mono"
                  style={{ marginTop: 4 }}
                  value={prefs?.shortcut_sidepanel || "Alt+`"}
                  onChange={(e) => onPatchPrefs({ shortcut_sidepanel: e.target.value })}
                />
              </label>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                <button
                  type="button"
                  className="btn"
                  onClick={async () => {
                    await onPatchPrefs({ side_panel_positions_json: "{}" });
                    setSidePanelNote("Handle position reset to center.");
                    window.setTimeout(() => setSidePanelNote(""), 2500);
                  }}
                >
                  Reset position
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={async () => {
                    await onPatchPrefs({ side_panel_tips_dismissed: false });
                    setSidePanelNote("Side panel tips re-enabled.");
                    window.setTimeout(() => setSidePanelNote(""), 2500);
                  }}
                >
                  Show tips again
                </button>
                {sidePanelNote && <span className="badge badge-accent">{sidePanelNote}</span>}
              </div>
            </div>
          </div>

          {/* Performance Mode & Fine-Tuned Local AI Router (4B vs 2B QLoRA) */}
          <div className="card" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
              <div>
                <div style={{ fontSize: 14, fontWeight: 600 }}>Performance Mode &amp; Local AI Models</div>
                <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                  Fast keeps speech &amp; router loaded · Balanced (default) unloads after 15 min idle · Light unloads after 2 min idle
                </div>
              </div>
              <span className={routerStatus?.running ? "badge badge-accent" : "badge"}>
                {routerStatus?.running ? `Warm (${routerStatus.active_size?.toUpperCase()})` : "On-Demand Cold"}
              </span>
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
              {([
                { id: "fast", label: "Fast" },
                { id: "balanced", label: "Balanced (Default)" },
                { id: "light", label: "Light" },
              ] as const).map((pm) => {
                const active = (prefs?.performance_mode || "balanced") === pm.id;
                return (
                  <button
                    key={pm.id}
                    className={active ? "btn btn-primary" : "btn"}
                    onClick={async () => {
                      await onPatchPrefs({ performance_mode: pm.id });
                      reloadAuthStatus();
                    }}
                  >
                    {pm.label}
                  </button>
                );
              })}
            </div>
            {perfInfo?.models && (
              <div style={{ fontSize: 11.5, color: "var(--text-secondary)" }}>
                Speech (Whisper): {perfInfo.models.speech_whisper?.loaded ? "Loaded" : "Unloaded"}
                {typeof perfInfo.models.speech_whisper?.last_reload_sec === "number"
                  ? ` (last load ${perfInfo.models.speech_whisper.last_reload_sec.toFixed(2)}s)`
                  : ""}
                {" · "}
                Router (QLoRA): {perfInfo.models.tuned_router?.loaded ? "Loaded" : "Unloaded"}
                {typeof perfInfo.models.tuned_router?.last_reload_sec === "number"
                  ? ` (last load ${perfInfo.models.tuned_router.last_reload_sec.toFixed(2)}s)`
                  : ""}
              </div>
            )}
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button
                className="btn btn-primary"
                onClick={async () => {
                  const s = await mondayApi.startTunedRouter((prefs?.tuned_model_size as any) || "4b");
                  setRouterStatus(s);
                  reloadAuthStatus();
                }}
              >
                Warm {(prefs?.tuned_model_size || "4b").toUpperCase()} Worker
              </button>
              <button
                className="btn"
                onClick={() => onPatchPrefs({ tuned_model_size: prefs?.tuned_model_size === "2b" ? "4b" : "2b" })}
              >
                Model Size: {(prefs?.tuned_model_size || "4b").toUpperCase()}
              </button>
              {routerStatus?.running && (
                <button className="btn btn-danger" onClick={() => mondayApi.stopTunedRouter().then((s) => { setRouterStatus(s); reloadAuthStatus(); })}>
                  Unload Worker
                </button>
              )}
            </div>
          </div>
        </div>
      )}


      {subTab === "appearance" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div className="card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div style={{ fontSize: 14, fontWeight: 600 }}>Theme Mode (With Mini Previews)</div>
            <div className="grid-3">
              {[
                {
                  id: "dark",
                  title: "Dark (Default)",
                  bg: "var(--preview-dark-bg)",
                  panel: "var(--preview-dark-panel)",
                  text: "var(--text)",
                },
                {
                  id: "light",
                  title: "Light",
                  bg: "var(--preview-light-bg)",
                  panel: "var(--preview-light-panel)",
                  text: "var(--text)",
                },
                {
                  id: "auto",
                  title: "Auto (System)",
                  bg: "linear-gradient(135deg, var(--preview-dark-bg) 50%, var(--preview-light-bg) 50%)",
                  panel: "var(--preview-dark-panel)",
                  text: "var(--text)",
                },
              ].map((th) => {
                const active = (prefs?.theme || "dark") === th.id;
                return (
                  <button
                    key={th.id}
                    className="sub-tile"
                    onClick={() => onPatchPrefs({ theme: th.id })}
                    style={{
                      cursor: "pointer",
                      textAlign: "left",
                      borderColor: active ? "var(--accent)" : undefined,
                      display: "flex",
                      flexDirection: "column",
                      gap: 8,
                    }}
                  >
                    <div style={{ height: 54, borderRadius: 8, background: th.bg, border: "1px solid var(--border)", padding: 8, display: "flex", gap: 6, alignItems: "center" }}>
                      <div style={{ width: 10, height: 10, borderRadius: "50%", border: "2px solid var(--accent)" }} />
                      <div style={{ flex: 1, height: 10, borderRadius: 4, background: th.panel }} />
                    </div>
                    <div style={{ fontSize: 13, fontWeight: 600, color: active ? "var(--accent)" : "var(--text)" }}>{th.title}</div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {subTab === "account" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div className="card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div style={{ fontSize: 14, fontWeight: 600 }}>MONDAY Account &amp; Google Sign-In</div>
              <span className="mono badge">MONDAY v0.1.0</span>
            </div>

            {googleStatus?.signed_in && googleStatus?.profile ? (
              <div className="sub-tile" data-account-profile="true" style={{ display: "flex", alignItems: "center", gap: 12 }}>
                {googleStatus.profile.has_avatar ? (
                  <img
                    src={mondayApi.accountAvatarUrl(googleStatus.profile.signed_in_at)}
                    alt={googleStatus.profile.name}
                    width={42}
                    height={42}
                    style={{ borderRadius: "50%", objectFit: "cover", flexShrink: 0 }}
                  />
                ) : (
                  <div style={{ width: 42, height: 42, borderRadius: "50%", background: "var(--hover)", display: "grid", placeItems: "center", fontWeight: 600 }}>
                    {(googleStatus.profile.name || "M").slice(0, 1).toUpperCase()}
                  </div>
                )}
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontSize: 14, fontWeight: 600 }}>{googleStatus.profile.name}</div>
                  <div style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>{googleStatus.profile.email}</div>
                  <div style={{ fontSize: 11.5, color: "var(--text-muted)" }}>Signed in with Google · profile isolated on this PC</div>
                </div>
              </div>
            ) : (
              <GoogleSignInControl
                onOpenSetup={() => setSubTab("advanced")}
                onSignedIn={async () => {
                  reloadAuthStatus();
                  await onRefresh();
                }}
              />
            )}

            <div className="grid-2">
              <input className="input" placeholder="First Name" value={firstName} onChange={(e) => setFirstName(e.target.value)} />
              <input className="input" placeholder="Last Name" value={lastName} onChange={(e) => setLastName(e.target.value)} />
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button
                className="btn btn-primary"
                onClick={async () => {
                  await onPatchPrefs({ first_name: firstName, last_name: lastName, display_name: firstName });
                  setAccountMsg("Profile details updated.");
                }}
              >
                <Check size={13} /> Save Display Name
              </button>
              <button className="btn" onClick={() => setShowWhatsNew((s) => !s)}>
                What&apos;s New
              </button>
              <button
                className="btn"
                onClick={async () => {
                  const res = await mondayApi.checkUpdates();
                  setUpdateInfo(res);
                }}
              >
                <Download size={13} /> Check Updates
              </button>
            </div>
            {credStatus && (
              <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                Auth Storage: <strong style={{ color: "var(--text)" }}>{credStatus.storage}</strong> · Google Account: {credStatus.google_signed_in ? credStatus.google_email : "Not signed in"} · Gmail: {credStatus.gmail_connected ? credStatus.gmail_email : "Off"} · Outlook: {credStatus.outlook_connected ? credStatus.outlook_email : "Off"}
              </div>
            )}
            {updateInfo && (
              <div className="sub-tile" style={{ fontSize: 12.5 }}>
                <strong>v{updateInfo.latest_version}:</strong> {updateInfo.update_available ? "Update ready" : "You are on the latest local build."} ({updateInfo.checked_at?.slice(0, 16)})
              </div>
            )}
            {showWhatsNew && (
              <div className="sub-tile" style={{ fontSize: 12.5 }}>
                <strong>What&apos;s New in v0.1.0:</strong> Hover-Reveal Top Notch, Unified Google/Microsoft Sign-In (PKCE), Quick History Panel (Alt+`), Dictation Cleanup, and Fine-Tuned Local Routing.
              </div>
            )}
            {accountMsg && <div className="badge badge-accent">{accountMsg}</div>}
          </div>

          <div className="card" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ display: "flex", gap: 10, alignItems: "center", justifyContent: "space-between", flexWrap: "wrap" }}>
              <div>
                <div style={{ fontSize: 14, fontWeight: 600 }}>Session &amp; Account Data</div>
                <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>Sign out keeps or disconnects app connectors cleanly. Delete wipes all local chats &amp; profile data.</div>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <button className="btn" onClick={() => setConfirmSignOut((v) => !v)}>
                  <LogOut size={13} /> Sign out
                </button>
                <button className="btn btn-danger" onClick={() => { setConfirmDelete((v) => !v); setDeletePhrase(""); }}>
                  <Trash2 size={13} /> Delete account
                </button>
              </div>
            </div>

            {confirmSignOut && (
              <div className="sub-tile" data-signout-prompt="true" style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, flexWrap: "wrap" }}>
                <span style={{ fontSize: 12.5, fontWeight: 500 }}>Sign out and disconnect apps?</span>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  <button
                    className="btn btn-danger"
                    onClick={async () => {
                      await mondayApi.signOutAccount(true);
                      setConfirmSignOut(false);
                      reloadAuthStatus();
                      await onRefresh();
                      setAccountMsg("Signed out and disconnected app tokens.");
                    }}
                  >
                    Yes, disconnect apps
                  </button>
                  <button
                    className="btn"
                    onClick={async () => {
                      await mondayApi.signOutAccount(false);
                      setConfirmSignOut(false);
                      reloadAuthStatus();
                      await onRefresh();
                      setAccountMsg("Signed out cleanly (app connections preserved).");
                    }}
                  >
                    No, only sign out
                  </button>
                  <button className="btn" onClick={() => setConfirmSignOut(false)}>Cancel</button>
                </div>
              </div>
            )}

            {confirmDelete && (
              <div className="sub-tile" data-delete-prompt="true" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                <span style={{ fontSize: 12.5, color: "var(--danger-text)" }}>
                  Type <strong>DELETE</strong> below to remove all local chats, history, settings, and tokens for this account.
                </span>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  <input
                    className="input mono"
                    style={{ maxWidth: 200 }}
                    placeholder="Type DELETE"
                    value={deletePhrase}
                    onChange={(e) => setDeletePhrase(e.target.value)}
                  />
                  <button
                    className="btn btn-danger"
                    disabled={deletePhrase.trim() !== "DELETE"}
                    onClick={async () => {
                      await mondayApi.deleteAccount();
                      setConfirmDelete(false);
                      setDeletePhrase("");
                      reloadAuthStatus();
                      await onRefresh();
                      setAccountMsg("Local account data and stored tokens wiped cleanly.");
                    }}
                  >
                    <AlertTriangle size={13} /> Confirm Wipe All Data
                  </button>
                  <button className="btn" onClick={() => { setConfirmDelete(false); setDeletePhrase(""); }}>
                    Cancel
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
      </div>
    </div>
  );
};
