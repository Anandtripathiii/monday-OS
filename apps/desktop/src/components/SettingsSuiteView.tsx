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
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [accountMsg, setAccountMsg] = useState("");
  const [routerStatus, setRouterStatus] = useState<any>(null);
  const [credStatus, setCredStatus] = useState<any>(null);

  useEffect(() => {
    setSubTab(initialSubTab);
  }, [initialSubTab]);

  useEffect(() => {
    mondayApi.getTunedRouterStatus().then(setRouterStatus).catch(() => {});
    mondayApi.getCredentialStatus().then(setCredStatus).catch(() => {});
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
        {subTab === "advanced" && children}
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
              { key: "start_in_background", label: "Start minimized in background", desc: "Keep tray & top capsule ready without opening main window" },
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

          {/* 4 Visibility Switches */}
          <div className="card" style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            <div style={{ fontSize: 14, fontWeight: 600, marginBottom: 4 }}>Capsule & Screen Visibility Switches</div>
            {[
              { key: "pill_only_while_dictating", label: "Show capsule only while listening/speaking", desc: "Hide idle top pill between tasks" },
              { key: "hide_side_handle_when_minimized", label: "Hide left side handle when minimized", desc: "Click-through left edge while Alt+` still wakes it" },
              { key: "hide_top_capsule", label: "Hide top voice capsule completely", desc: "Use main window or tray shortcuts only" },
              {
                key: "hide_in_recordings",
                label: "Hide MONDAY overlays during screen recordings & shares",
                desc: "Uses Windows content protection (WDA_EXCLUDEFROMCAPTURE)",
                extra: (v: boolean) => (window as any).mondayDesktop?.setWindowPreferences?.({ hideInRecordings: v }),
              },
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

          {/* Fine-Tuned Local AI Router (4B vs 2B QLoRA) */}
          <div className="card" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div>
                <div style={{ fontSize: 14, fontWeight: 600 }}>Fine-Tuned Local QLoRA Command Engine</div>
                <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                  RTX 4050 6 GB · faster-whisper base on CPU int8 (0 GB VRAM) + QLoRA 4B (3.83 GB) or 2B (3.79 GB)
                </div>
              </div>
              <span className={routerStatus?.running ? "badge badge-accent" : "badge"}>
                {routerStatus?.running ? `Warm (${routerStatus.active_size?.toUpperCase()})` : "On-Demand Cold"}
              </span>
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button
                className="btn btn-primary"
                onClick={async () => {
                  const s = await mondayApi.startTunedRouter((prefs?.tuned_model_size as any) || "4b");
                  setRouterStatus(s);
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
                <button className="btn btn-danger" onClick={() => mondayApi.stopTunedRouter().then(setRouterStatus)}>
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
                { id: "dark", title: "Dark (Default)", bg: "#0F1012", panel: "#17191D", text: "#F4F5F7" },
                { id: "light", title: "Light", bg: "#F5F5F2", panel: "#FFFFFF", text: "#111214" },
                { id: "auto", title: "Auto (System)", bg: "linear-gradient(135deg, #0F1012 50%, #F5F5F2 50%)", panel: "#17191D", text: "#F4F5F7" },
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
                      <div style={{ width: 10, height: 10, borderRadius: "50%", border: "2px solid #F59E0B" }} />
                      <div style={{ flex: 1, height: 10, borderRadius: 4, background: th.panel }} />
                    </div>
                    <div style={{ fontSize: 13, fontWeight: 600, color: active ? "var(--accent)" : "var(--text)" }}>{th.title}</div>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div style={{ fontSize: 14, fontWeight: 600 }}>Voice Capsule & Left Side Handle Surface</div>
            <div className="grid-2">
              <div className="sub-tile" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span>Top Voice Capsule Surface</span>
                <div style={{ display: "flex", gap: 6 }}>
                  {(["translucent", "solid"] as const).map((s) => (
                    <button key={s} className={(prefs?.capsule_style || "translucent") === s ? "btn btn-primary" : "btn"} style={{ padding: "4px 10px", fontSize: 12 }} onClick={() => onPatchPrefs({ capsule_style: s })}>
                      {s.charAt(0).toUpperCase() + s.slice(1)}
                    </button>
                  ))}
                </div>
              </div>
              <div className="sub-tile" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span>Left Side Handle Surface</span>
                <div style={{ display: "flex", gap: 6 }}>
                  {(["translucent", "solid"] as const).map((s) => (
                    <button key={s} className={(prefs?.handle_style || "translucent") === s ? "btn btn-primary" : "btn"} style={{ padding: "4px 10px", fontSize: 12 }} onClick={() => onPatchPrefs({ handle_style: s })}>
                      {s.charAt(0).toUpperCase() + s.slice(1)}
                    </button>
                  ))}
                </div>
              </div>
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
              <span style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>Capsule Dock Preset:</span>
              {["top", "bottom", "left", "right"].map((pos) => (
                <button
                  key={pos}
                  className={(prefs?.island_position || "top") === pos ? "btn btn-primary" : "btn"}
                  style={{ padding: "4px 10px", fontSize: 12 }}
                  onClick={() => {
                    onPatchPrefs({ island_position: pos });
                    (window as any).mondayDesktop?.setIslandPositionPreset?.(pos, prefs?.island_size || "medium");
                  }}
                >
                  {pos.toUpperCase()}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}

      {subTab === "account" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div className="card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div style={{ fontSize: 14, fontWeight: 600 }}>Profile & Version</div>
              <span className="mono badge">MONDAY v0.1.0</span>
            </div>
            <div className="grid-3">
              <input className="input" placeholder="First Name" value={firstName} onChange={(e) => setFirstName(e.target.value)} />
              <input className="input" placeholder="Last Name" value={lastName} onChange={(e) => setLastName(e.target.value)} />
              <input className="input" placeholder="Account Email" value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button
                className="btn btn-primary"
                onClick={async () => {
                  await onPatchPrefs({ first_name: firstName, last_name: lastName, display_name: firstName, account_email: email });
                  setAccountMsg("Profile details updated.");
                }}
              >
                <Check size={13} /> Save Profile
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
                Auth Storage: <strong style={{ color: "var(--text)" }}>{credStatus.storage}</strong> · Google: {credStatus.google_signed_in ? credStatus.google_email : "Not signed in"} · Gmail: {credStatus.gmail_connected ? credStatus.gmail_email : "Off"} · Outlook: {credStatus.outlook_connected ? credStatus.outlook_email : "Off"}
              </div>
            )}
            {updateInfo && (
              <div className="sub-tile" style={{ fontSize: 12.5 }}>
                <strong>v{updateInfo.latest_version}:</strong> {updateInfo.update_available ? "Update ready" : "You are on the latest local build."} ({updateInfo.checked_at?.slice(0, 16)})
              </div>
            )}
            {showWhatsNew && (
              <div className="sub-tile" style={{ fontSize: 12.5 }}>
                <strong>What&apos;s New in v0.1.0:</strong> Top Voice Capsule, Left-Edge Alt+` Side Panel, Self-Correction Clean-up, and Fine-Tuned 4B/2B QLoRA Routing.
              </div>
            )}
            {accountMsg && <div className="badge badge-accent">{accountMsg}</div>}
          </div>

          <div className="card" style={{ display: "flex", gap: 10, alignItems: "center", justifyContent: "space-between", flexWrap: "wrap" }}>
            <div>
              <div style={{ fontSize: 14, fontWeight: 600 }}>Session & Account Data</div>
              <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>Sign out wipes stored Credential Manager tokens. Delete removes all local chats & history.</div>
            </div>
            <div style={{ display: "flex", gap: 8 }}>
              <button
                className="btn"
                onClick={async () => {
                  await mondayApi.signOutAccount();
                  await onRefresh();
                  setAccountMsg("Signed out and cleared Credential Manager tokens.");
                }}
              >
                <LogOut size={13} /> Sign out
              </button>
              {!confirmDelete ? (
                <button className="btn btn-danger" onClick={() => setConfirmDelete(true)}>
                  <Trash2 size={13} /> Delete account
                </button>
              ) : (
                <button
                  className="btn btn-danger"
                  onClick={async () => {
                    await mondayApi.deleteAccount();
                    setConfirmDelete(false);
                    await onRefresh();
                    setAccountMsg("Local account data and stored tokens wiped cleanly.");
                  }}
                >
                  <AlertTriangle size={13} /> Confirm Wipe All Data
                </button>
              )}
            </div>
          </div>
        </div>
      )}
      </div>
    </div>
  );
};
