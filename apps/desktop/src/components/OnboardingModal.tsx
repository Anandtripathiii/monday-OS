import React, { useEffect, useMemo, useState } from "react";
import {
  ArrowLeft,
  Check,
  ExternalLink,
  Keyboard,
  Mail,
  Mic,
  Search,
  Sparkles,
  Volume2,
  VolumeX,
} from "lucide-react";
import { mondayApi } from "../services/api";

interface Props {
  onComplete: () => void;
  shortcutTestKeys?: Record<string, boolean>;
  initialName?: string;
}

const ALL_LANGUAGES = [
  { code: "en", label: "English (US / Global)" },
  { code: "en-IN", label: "English (India)" },
  { code: "hi", label: "Hindi (हिन्दी)" },
  { code: "hinglish", label: "Hinglish (Mixed)" },
  { code: "mr", label: "Marathi (मराठी)" },
  { code: "ta", label: "Tamil (தமிழ்)" },
  { code: "te", label: "Telugu (తెలుగు)" },
  { code: "bn", label: "Bengali (বাংলা)" },
  { code: "gu", label: "Gujarati (ગુજરાતી)" },
  { code: "es", label: "Spanish" },
  { code: "fr", label: "French" },
  { code: "de", label: "German" },
  { code: "ja", label: "Japanese" },
];

export const OnboardingModal: React.FC<Props> = ({ onComplete, shortcutTestKeys = {}, initialName = "" }) => {
  const [step, setStep] = useState(1);
  const [mutedIntro, setMutedIntro] = useState(false);
  const [firstName, setFirstName] = useState(initialName || "Anand");
  const [lastName, setLastName] = useState("");
  const [langQuery, setLangQuery] = useState("");
  const [selectedLangs, setSelectedLangs] = useState<string[]>(["en", "hi", "hinglish"]);
  const [primaryLang, setPrimaryLang] = useState("en");
  const [googleEmail, setGoogleEmail] = useState("");
  const [googleSignedIn, setGoogleSignedIn] = useState(false);
  const [micReady, setMicReady] = useState(false);
  const [typingReady, setTypingReady] = useState(true);
  const [screenOptIn, setScreenOptIn] = useState(true);
  const [dictShortcutKey, setDictShortcutKey] = useState("LeftCtrl+LeftShift");
  const [agentShortcutKey, setAgentShortcutKey] = useState("LeftCtrl+LeftAlt");
  const [changingKeys, setChangingKeys] = useState(false);
  const [shortcutConfirmed, setShortcutConfirmed] = useState(false);
  const [agentTestInput, setAgentTestInput] = useState("What is my battery and time right now?");
  const [agentTestReply, setAgentTestReply] = useState("");
  const [mailProvider, setMailProvider] = useState<"gmail" | "outlook" | null>(null);
  const [mailInput, setMailInput] = useState("");
  const [selfEmailDraft, setSelfEmailDraft] = useState("");
  const [chatDemoRaw, setChatDemoRaw] = useState("umm hey team send the notes Tuesday, sorry, Friday at 4");
  const [chatDemoClean, setChatDemoClean] = useState("");
  const [emailDemoRaw, setEmailDemoRaw] = useState("hi, please send the quarterly deck umm by tomorrow evening thanks");
  const [emailDemoClean, setEmailDemoClean] = useState("");
  const [countWpm, setCountWpm] = useState(0);
  const [guidePracticeDone, setGuidePracticeDone] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (step === 1 && !mutedIntro) {
      mondayApi.playOnboardingSound("start").catch(() => {});
    }
    mondayApi.toggleOnboardingShortcutTest(step === 6).catch(() => {});
    return () => {
      if (step === 6) {
        mondayApi.toggleOnboardingShortcutTest(false).catch(() => {});
      }
    };
  }, [step, mutedIntro]);

  useEffect(() => {
    if (step !== 11) return;
    setCountWpm(0);
    let cur = 0;
    const t = window.setInterval(() => {
      cur = Math.min(142, cur + 6);
      setCountWpm(cur);
      if (cur >= 142) window.clearInterval(t);
    }, 30);
    return () => window.clearInterval(t);
  }, [step]);

  const filteredLangs = useMemo(() => {
    const q = langQuery.trim().toLowerCase();
    return q ? ALL_LANGUAGES.filter((l) => l.label.toLowerCase().includes(q) || l.code.toLowerCase().includes(q)) : ALL_LANGUAGES;
  }, [langQuery]);

  const saveProgress = async (nextStep: number, complete = false) => {
    setBusy(true);
    try {
      await mondayApi.patchSettings({
        first_name: firstName.trim() || "User",
        last_name: lastName.trim(),
        display_name: firstName.trim() || "User",
        language: selectedLangs.length > 1 ? "auto" : primaryLang,
        primary_language: primaryLang,
        selected_languages_json: JSON.stringify(selectedLangs),
        action_screen_ask: screenOptIn,
        shortcut_dictation: dictShortcutKey,
        shortcut_agent: agentShortcutKey,
        onboarding_step: nextStep,
        onboarding_completed: complete,
      });
    } finally {
      setBusy(false);
    }
  };

  const handleNext = async () => {
    if (step < 12) {
      const nxt = step + 1;
      await saveProgress(nxt, false);
      setStep(nxt);
    } else {
      await saveProgress(12, true);
      onComplete();
    }
  };

  const handleSkipAll = async () => {
    await saveProgress(12, true);
    onComplete();
  };

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(10, 11, 14, 0.78)",
        backdropFilter: "blur(14px)",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        zIndex: 1000,
        padding: 20,
      }}
    >
      <div className="card dialog-enter" style={{ width: "100%", maxWidth: 610, padding: 24, display: "flex", flexDirection: "column", gap: 16 }}>
        {/* Top Progress Bar */}
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span className="amber-ring-icon" style={{ width: 12, height: 12, display: "inline-block" }} />
              <span className="mono" style={{ fontSize: 11.5, color: "var(--accent)", fontWeight: 600 }}>
                SETUP · STEP {step} OF 12
              </span>
            </div>
            <div style={{ display: "flex", gap: 6 }}>
              {step === 1 && (
                <button
                  className="btn"
                  style={{ padding: "4px 10px", fontSize: 11.5 }}
                  onClick={() => setMutedIntro((m) => !m)}
                >
                  {mutedIntro ? <VolumeX size={12} /> : <Volume2 size={12} />}
                  {mutedIntro ? "Unmute" : "Mute"}
                </button>
              )}
              <button className="btn" style={{ padding: "4px 10px", fontSize: 11.5 }} onClick={handleSkipAll}>
                Skip setup
              </button>
            </div>
          </div>
          <div style={{ height: 4, borderRadius: 99, background: "rgba(255,255,255,0.08)", overflow: "hidden" }}>
            <div
              style={{
                height: "100%",
                width: `${Math.round((step / 12) * 100)}%`,
                background: "var(--accent)",
                transition: "width 200ms ease",
              }}
            />
          </div>
        </div>

        {/* Step 1: Intro */}
        {step === 1 && (
          <div style={{ display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", gap: 14, padding: "14px 6px" }}>
            <div
              className="amber-ring-icon"
              style={{
                width: 68,
                height: 68,
                borderWidth: 5,
                animation: "dotPulse 1.8s ease-in-out infinite",
              }}
            />
            <h2 className="heading-title">Welcome to MONDAY</h2>
            <p style={{ margin: 0, color: "var(--text-secondary)", fontSize: 13.5, maxWidth: 450, lineHeight: 1.55 }}>
              Fast voice dictation inside any Windows app, plus a personal agent that understands Hindi, Hinglish, and English and always asks before risky actions.
            </p>
            <div style={{ display: "flex", gap: 8, marginTop: 4 }}>
              <button className="btn btn-primary" onClick={handleNext}>
                Continue
              </button>
              <button className="btn" onClick={() => setStep(2)}>
                Skip intro
              </button>
            </div>
          </div>
        )}

        {/* Step 2: Name + Greeting */}
        {step === 2 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <h2 className="heading-title">What should MONDAY call you?</h2>
            <p className="heading-sub" style={{ marginTop: 0 }}>
              Hey {firstName || "there"}! Your name personalizes style previews and email drafts.
            </p>
            <div className="grid-2" style={{ gap: 10 }}>
              <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                First name
                <input className="input" value={firstName} onChange={(e) => setFirstName(e.target.value)} style={{ marginTop: 6 }} />
              </label>
              <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                Last name (optional)
                <input className="input" value={lastName} onChange={(e) => setLastName(e.target.value)} style={{ marginTop: 6 }} />
              </label>
            </div>
          </div>
        )}

        {/* Step 3: Searchable Multi-Select Languages */}
        {step === 3 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <h2 className="heading-title">Choose your spoken languages</h2>
            <p className="heading-sub" style={{ marginTop: 0 }}>
              Speak naturally across multiple languages without switching modes. Pick your primary language below.
            </p>
            <div style={{ position: "relative" }}>
              <Search size={14} style={{ position: "absolute", left: 11, top: 11, color: "var(--text-muted)" }} />
              <input
                className="input"
                placeholder="Search languages..."
                value={langQuery}
                onChange={(e) => setLangQuery(e.target.value)}
                style={{ paddingLeft: 32 }}
              />
            </div>
            <div style={{ maxHeight: 190, overflowY: "auto", display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6 }}>
              {filteredLangs.map((lang) => {
                const picked = selectedLangs.includes(lang.code);
                const isPrimary = primaryLang === lang.code;
                return (
                  <div
                    key={lang.code}
                    className="sub-tile"
                    onClick={() =>
                      setSelectedLangs((prev) =>
                        prev.includes(lang.code) ? (prev.length > 1 ? prev.filter((c) => c !== lang.code) : prev) : [...prev, lang.code]
                      )
                    }
                    style={{
                      cursor: "pointer",
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      borderColor: picked ? "var(--accent)" : undefined,
                    }}
                  >
                    <span style={{ fontSize: 12.5 }}>{lang.label}</span>
                    {picked && (
                      <button
                        type="button"
                        className="btn"
                        style={{ padding: "2px 7px", fontSize: 10.5, borderColor: isPrimary ? "var(--accent)" : undefined, color: isPrimary ? "var(--accent)" : undefined }}
                        onClick={(e) => {
                          e.stopPropagation();
                          setPrimaryLang(lang.code);
                        }}
                      >
                        {isPrimary ? "Primary" : "Make primary"}
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* Step 4: Sign in with Google */}
        {step === 4 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <h2 className="heading-title">Sign in with Google</h2>
            <p className="heading-sub" style={{ marginTop: 0 }}>
              Opens your browser to verify your Google account. Credentials are saved strictly inside Windows Credential Manager.
            </p>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button
                className="btn btn-primary"
                onClick={() => (window as any).mondayDesktop?.openExternal?.("https://accounts.google.com")}
              >
                <ExternalLink size={14} />
                Open Google Sign-In in Browser
              </button>
            </div>
            <div style={{ display: "flex", gap: 8, marginTop: 4 }}>
              <input
                className="input"
                placeholder="Confirm signed-in Google email (e.g. anand@gmail.com)"
                value={googleEmail}
                onChange={(e) => setGoogleEmail(e.target.value)}
              />
              <button
                className="btn"
                onClick={async () => {
                  if (!googleEmail.includes("@")) return;
                  await mondayApi.saveCredential({ provider: "google_oauth", email: googleEmail, scope: "openid email" });
                  setGoogleSignedIn(true);
                }}
              >
                {googleSignedIn ? <Check size={14} color="var(--success)" /> : "Save Return"}
              </button>
            </div>
          </div>
        )}

        {/* Step 5: Permissions */}
        {step === 5 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <h2 className="heading-title">Permissions check</h2>
            <p className="heading-sub" style={{ marginTop: 0 }}>
              Verify local permissions so dictation inserts text cleanly and screen help stays optional.
            </p>
            <div className="sub-tile" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div>
                <div style={{ fontSize: 13, fontWeight: 600 }}>Microphone & Local Whisper</div>
                <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>Needed for voice dictation & Monday wake listening</div>
              </div>
              <button
                className={micReady ? "btn" : "btn btn-primary"}
                onClick={async () => {
                  await mondayApi.setVoiceState("wake_enable");
                  setMicReady(true);
                }}
              >
                {micReady ? <><Check size={13} color="var(--success)" /> Ready</> : "Enable Mic"}
              </button>
            </div>
            <div className="sub-tile" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div>
                <div style={{ fontSize: 13, fontWeight: 600 }}>Typing Control (Windows SendInput)</div>
                <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>Injects cleaned dictation at your cursor</div>
              </div>
              <button className="btn" onClick={() => setTypingReady(true)}>
                <Check size={13} color="var(--success)" /> Active
              </button>
            </div>
            <div className="sub-tile" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div>
                <div style={{ fontSize: 13, fontWeight: 600 }}>Screen View (Optional)</div>
                <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>Lets MONDAY inspect active app title & ask about screen</div>
              </div>
              <button className="btn" onClick={() => setScreenOptIn((v) => !v)}>
                {screenOptIn ? <><Check size={13} color="var(--success)" /> Enabled</> : "Off"}
              </button>
            </div>
          </div>
        )}

        {/* Step 6: Shortcut Test */}
        {step === 6 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <h2 className="heading-title">Test your two shortcuts</h2>
            <p className="heading-sub" style={{ marginTop: 0 }}>
              Hold keys on your keyboard — they light up live below when Windows detects them.
            </p>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {[
                { key: "lctrl", label: "Left Ctrl" },
                { key: "lshift", label: "Left Shift" },
                { key: "lalt", label: "Left Alt" },
                { key: "space", label: "Space" },
                { key: "backtick", label: "` (Side Panel)" },
              ].map((k) => {
                const lit = Boolean(shortcutTestKeys[k.key]);
                return (
                  <div
                    key={k.key}
                    className="sub-tile mono"
                    style={{
                      padding: "8px 14px",
                      fontSize: 12.5,
                      borderColor: lit ? "var(--accent)" : undefined,
                      background: lit ? "var(--accent-soft)" : undefined,
                      color: lit ? "var(--accent)" : "var(--text)",
                    }}
                  >
                    <Keyboard size={12} style={{ marginRight: 6 }} />
                    {k.label}
                  </div>
                );
              })}
            </div>
            <div className="sub-tile" style={{ fontSize: 12.5 }}>
              <strong>Dictation:</strong> <span className="mono">{dictShortcutKey}</span> · <strong>Agent:</strong>{" "}
              <span className="mono">{agentShortcutKey}</span>
            </div>
            {changingKeys && (
              <div className="grid-2" style={{ gap: 8 }}>
                <input className="input" value={dictShortcutKey} onChange={(e) => setDictShortcutKey(e.target.value)} />
                <input className="input" value={agentShortcutKey} onChange={(e) => setAgentShortcutKey(e.target.value)} />
              </div>
            )}
            <div style={{ display: "flex", gap: 8 }}>
              <button className="btn btn-primary" onClick={() => setShortcutConfirmed(true)}>
                {shortcutConfirmed ? <><Check size={13} /> Works cleanly</> : "Yes, works"}
              </button>
              <button className="btn" onClick={() => setChangingKeys((v) => !v)}>
                {changingKeys ? "Done changing" : "Change key"}
              </button>
            </div>
          </div>
        )}

        {/* Step 7: Practice simple Agent question */}
        {step === 7 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <h2 className="heading-title">Practice an Agent question</h2>
            <p className="heading-sub" style={{ marginTop: 0 }}>
              Hold <span className="mono">{agentShortcutKey}</span> or run a quick question below.
            </p>
            <div style={{ display: "flex", gap: 8 }}>
              <input className="input" value={agentTestInput} onChange={(e) => setAgentTestInput(e.target.value)} />
              <button
                className="btn btn-primary"
                onClick={async () => {
                  const res = await mondayApi.sendCommand(agentTestInput, "text");
                  setAgentTestReply(res?.reply || "Executed.");
                }}
              >
                Ask
              </button>
            </div>
            {agentTestReply && (
              <div className="sub-tile" style={{ fontSize: 13 }}>
                <strong style={{ color: "var(--accent)" }}>MONDAY:</strong> {agentTestReply}
              </div>
            )}
          </div>
        )}

        {/* Step 8: Connect Gmail or Outlook */}
        {step === 8 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <h2 className="heading-title">Connect Gmail or Outlook</h2>
            <p className="heading-sub" style={{ marginTop: 0 }}>
              Optional: smallest permission scope (drafts & unread headers only). Stored encrypted in Windows Credential Manager.
            </p>
            <div style={{ display: "flex", gap: 8 }}>
              <button className={mailProvider === "gmail" ? "btn btn-primary" : "btn"} onClick={() => setMailProvider("gmail")}>
                <Mail size={13} /> Connect Gmail
              </button>
              <button className={mailProvider === "outlook" ? "btn btn-primary" : "btn"} onClick={() => setMailProvider("outlook")}>
                <Mail size={13} /> Connect Outlook
              </button>
              <button className="btn" onClick={handleNext}>
                Skip for now
              </button>
            </div>
            {mailProvider && (
              <div style={{ display: "flex", gap: 8, marginTop: 4 }}>
                <input
                  className="input"
                  placeholder={`Your ${mailProvider === "gmail" ? "Gmail" : "Outlook"} address`}
                  value={mailInput}
                  onChange={(e) => setMailInput(e.target.value)}
                />
                <button
                  className="btn btn-primary"
                  onClick={async () => {
                    if (!mailInput.includes("@")) return;
                    await mondayApi.saveCredential({
                      provider: mailProvider === "gmail" ? "gmail_oauth" : "outlook_oauth",
                      email: mailInput,
                      scope: "gmail.compose_minimal",
                    });
                    setAgentTestReply(`Connected ${mailProvider} securely via Windows Credential Manager.`);
                  }}
                >
                  Connect
                </button>
              </div>
            )}
          </div>
        )}

        {/* Step 9: Practice short email to self */}
        {step === 9 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <h2 className="heading-title">Practice drafting a quick email to self</h2>
            <p className="heading-sub" style={{ marginTop: 0 }}>
              Test Agent drafting a clean message without sending anything unless confirmed.
            </p>
            <button
              className="btn btn-primary"
              style={{ alignSelf: "flex-start" }}
              onClick={async () => {
                const res = await mondayApi.agentRewrite({
                  text: `Hey ${firstName}, quick reminder to test dictation cleanup and finish setup today.`,
                  instruction: "Format as a short friendly email to myself with a Subject line",
                });
                setSelfEmailDraft(res?.rewritten || `Subject: Quick Note\n\nHey ${firstName}, everything is ready to go.`);
              }}
            >
              <Sparkles size={13} /> Generate Test Email Draft
            </button>
            {selfEmailDraft && (
              <textarea
                className="input"
                rows={4}
                value={selfEmailDraft}
                onChange={(e) => setSelfEmailDraft(e.target.value)}
              />
            )}
          </div>
        )}

        {/* Step 10: Dictation Demo + Fake Chat & Email Practice */}
        {step === 10 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <h2 className="heading-title">Try Dictation Clean-up</h2>
            <p className="heading-sub" style={{ marginTop: 0 }}>
              See how fillers (&ldquo;umm&rdquo;) and self-corrections (&ldquo;Tuesday, sorry, Friday&rdquo;) clean up automatically.
            </p>
            <div className="grid-2" style={{ gap: 10 }}>
              <div className="sub-tile" style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                <div style={{ fontSize: 12, fontWeight: 600 }}>Fake Chat Box (Personal Tone)</div>
                <input className="input" value={chatDemoRaw} onChange={(e) => setChatDemoRaw(e.target.value)} />
                <button
                  className="btn"
                  onClick={async () => {
                    const res = await mondayApi.dictationCleanup({ raw_text: chatDemoRaw, level: "polished", app_name: "WhatsApp" });
                    setChatDemoClean(res.cleaned);
                  }}
                >
                  Clean Chat
                </button>
                {chatDemoClean && <div style={{ fontSize: 12.5, color: "var(--success)" }}>{chatDemoClean}</div>}
              </div>
              <div className="sub-tile" style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                <div style={{ fontSize: 12, fontWeight: 600 }}>Fake Email Box (Formal Tone)</div>
                <input className="input" value={emailDemoRaw} onChange={(e) => setEmailDemoRaw(e.target.value)} />
                <button
                  className="btn"
                  onClick={async () => {
                    const res = await mondayApi.dictationCleanup({ raw_text: emailDemoRaw, level: "polished", app_name: "Gmail" });
                    setEmailDemoClean(res.cleaned);
                  }}
                >
                  Clean Email
                </button>
                {emailDemoClean && <div style={{ fontSize: 12.5, color: "var(--success)" }}>{emailDemoClean}</div>}
              </div>
            </div>
          </div>
        )}

        {/* Step 11: Speaking WPM vs Typing Speed Count-up */}
        {step === 11 && (
          <div style={{ display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", gap: 12, padding: "12px 0" }}>
            <h2 className="heading-title">Voice vs Keyboard Speed</h2>
            <div className="grid-2" style={{ width: "100%", maxWidth: 400, gap: 12 }}>
              <div className="sub-tile">
                <div style={{ fontSize: 11.5, color: "var(--text-muted)" }}>Typical Typing</div>
                <div className="mono" style={{ fontSize: 28, fontWeight: 700, marginTop: 4 }}>42 WPM</div>
              </div>
              <div className="sub-tile" style={{ borderColor: "var(--accent)" }}>
                <div style={{ fontSize: 11.5, color: "var(--accent)" }}>Speaking with MONDAY</div>
                <div className="mono" style={{ fontSize: 28, fontWeight: 700, color: "var(--accent)", marginTop: 4 }}>
                  {countWpm} WPM
                </div>
              </div>
            </div>
            <p className="heading-sub" style={{ margin: 0 }}>~3.4x faster expression without breaking focus.</p>
          </div>
        )}

        {/* Step 12: Interactive Side Panel Guide (gated Next!) */}
        {step === 12 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <h2 className="heading-title">Meet your Side Panel (Left Edge)</h2>
            <div className="sub-tile" style={{ borderColor: "var(--accent)", display: "flex", flexDirection: "column", gap: 8 }}>
              <div style={{ fontSize: 13, fontWeight: 600, color: "var(--accent)" }}>
                Interactive Guide — Try Opening the History Panel
              </div>
              <p style={{ margin: 0, fontSize: 12.5, color: "var(--text-secondary)", lineHeight: 1.5 }}>
                Notice the thin pill handle on the left edge of your screen (or press <span className="mono">Alt+`</span> anytime).
                Run the quick practice check below to unlock <strong>Finish</strong>.
              </p>
              <button
                className="btn"
                style={{ alignSelf: "flex-start" }}
                onClick={async () => {
                  await (window as any).mondayDesktop?.toggleSidePanel?.(true);
                  setGuidePracticeDone(true);
                }}
              >
                <Mic size={13} />
                {guidePracticeDone ? "Practice Task Completed" : "Open Side Panel & Practice"}
              </button>
            </div>
          </div>
        )}

        {/* Footer Nav */}
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", paddingTop: 6, borderTop: "1px solid var(--border)" }}>
          <button className="btn" disabled={step <= 1 || busy} onClick={() => setStep((s) => Math.max(1, s - 1))}>
            <ArrowLeft size={13} />
            Back
          </button>
          <span title={!guidePracticeDone && step === 12 ? "Complete the Side Panel practice task above to finish" : ""}>
            <button
              className="btn btn-primary"
              disabled={busy || (step === 12 && !guidePracticeDone)}
              onClick={handleNext}
            >
              {step === 12 ? "Finish Setup" : "Continue"}
            </button>
          </span>
        </div>
      </div>
    </div>
  );
};
