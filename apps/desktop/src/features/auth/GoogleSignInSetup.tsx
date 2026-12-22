import React, { useEffect, useState } from "react";
import { Check, ExternalLink, KeyRound, Play, ShieldCheck } from "lucide-react";
import { mondayApi } from "../../services/api";
import type { GoogleSignInStatusPayload } from "./GoogleSignInButton";

interface GoogleSignInSetupProps {
  onStatusChanged?: () => Promise<void> | void;
}

export const GoogleSignInSetup: React.FC<GoogleSignInSetupProps> = ({ onStatusChanged }) => {
  const [clientId, setClientId] = useState("");
  const [clientSecret, setClientSecret] = useState("");
  const [hasSecret, setHasSecret] = useState(false);
  const [status, setStatus] = useState<GoogleSignInStatusPayload | null>(null);
  const [saveMsg, setSaveMsg] = useState("");
  const [showGuide, setShowGuide] = useState(true);
  const [busy, setBusy] = useState(false);

  const loadAll = async () => {
    try {
      const [cfg, st] = await Promise.all([
        mondayApi.googleSignInConfig(),
        mondayApi.googleSignInStatus(),
      ]);
      setClientId(String(cfg.client_id || ""));
      setHasSecret(Boolean(cfg.has_client_secret));
      setStatus(st);
    } catch {
      // ignore offline startup
    }
  };

  useEffect(() => {
    void loadAll();
  }, []);

  useEffect(() => {
    if (status?.state !== "waiting") return;
    const t = window.setInterval(() => {
      void mondayApi.googleSignInStatus().then(setStatus).catch(() => {});
    }, 1000);
    return () => window.clearInterval(t);
  }, [status?.state]);

  const saveCreds = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setSaveMsg("");
    try {
      const res = await mondayApi.saveGoogleSignInConfig({
        client_id: clientId.trim(),
        ...(clientSecret.trim() ? { client_secret: clientSecret.trim() } : {}),
      });
      setHasSecret(Boolean(res.has_client_secret));
      setClientSecret("");
      setSaveMsg("Saved Client ID locally and Client Secret to Windows Credential Manager.");
      await loadAll();
      await onStatusChanged?.();
    } catch (err) {
      setSaveMsg(err instanceof Error ? err.message : "Could not save credentials.");
    } finally {
      setBusy(false);
    }
  };

  const runTest = async () => {
    setBusy(true);
    setSaveMsg("");
    try {
      if (clientId.trim() || clientSecret.trim()) {
        await mondayApi.saveGoogleSignInConfig({
          ...(clientId.trim() ? { client_id: clientId.trim() } : {}),
          ...(clientSecret.trim() ? { client_secret: clientSecret.trim() } : {}),
        });
        setClientSecret("");
      }
      await mondayApi.startGoogleSignIn();
      await loadAll();
      await onStatusChanged?.();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card" data-google-setup="true" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
        <div>
          <div style={{ fontSize: 14, fontWeight: 600, display: "flex", alignItems: "center", gap: 6 }}>
            <KeyRound size={15} /> Connectors &gt; Google sign-in
          </div>
          <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
            Desktop app OAuth 2.0 + PKCE (Client ID in <code>connectors/connectors.config.json</code>, Secret in Windows Credential Manager).
          </div>
        </div>
        <button type="button" className="btn" style={{ fontSize: 12 }} onClick={() => setShowGuide((v) => !v)}>
          {showGuide ? "Hide steps" : "Show setup steps"}
        </button>
      </div>

      {showGuide && (
        <div className="sub-tile" style={{ fontSize: 12, lineHeight: 1.55, color: "var(--text-secondary)" }}>
          <strong style={{ color: "var(--text)" }}>Google Cloud Setup Steps (Desktop app):</strong>
          <ol style={{ margin: "6px 0 6px 18px", padding: 0 }}>
            <li>Open <strong>Google Cloud Console</strong> and create a new project.</li>
            <li>Go to <strong>APIs &amp; Services &gt; OAuth consent screen</strong>: choose <strong>External</strong>, set app name <strong>MONDAY</strong>, enter your email for support and developer contact, add only the scopes <code>openid</code>, <code>email</code>, <code>profile</code>, keep status in <strong>Testing</strong>, and add your Google account (and any other test accounts) under <strong>Test users</strong>.</li>
            <li>Go to <strong>Credentials &gt; Create credentials &gt; OAuth client ID</strong>, pick Application type <strong>Desktop app</strong>, create it, and paste the Client ID and Client Secret below.</li>
            <li>While in <strong>Testing</strong> mode, Google displays <em>&ldquo;Google hasn&apos;t verified this app&rdquo;</em> and restricts sign-in to listed Test users (refresh tokens for sensitive scopes expire after 7 days in Testing mode, which does not affect basic sign-in). Publishing later requires full OAuth app verification.</li>
          </ol>
        </div>
      )}

      <form onSubmit={(e) => void saveCreds(e)} style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        <div className="grid-2">
          <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
            Desktop Client ID
            <input
              className="input mono"
              style={{ marginTop: 4 }}
              placeholder="1234567890-abc.apps.googleusercontent.com"
              value={clientId}
              onChange={(e) => setClientId(e.target.value)}
            />
          </label>
          <label style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
            Desktop Client Secret {hasSecret ? "(Saved in Credential Manager)" : "(Not saved)"}
            <input
              type="password"
              className="input mono"
              style={{ marginTop: 4 }}
              placeholder={hasSecret ? "•••••••••••••••• (leave blank to keep)" : "Paste GOCSPX-... secret"}
              value={clientSecret}
              onChange={(e) => setClientSecret(e.target.value)}
            />
          </label>
        </div>

        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            <Check size={13} /> Save credentials
          </button>
          <button type="button" className="btn" disabled={busy || !clientId.trim()} onClick={() => void runTest()}>
            <Play size={13} /> Test
          </button>
          {status?.state === "waiting" && (
            <>
              <button type="button" className="btn" onClick={() => void mondayApi.reopenGoogleSignIn()}>
                <ExternalLink size={13} /> Reopen browser
              </button>
              <button type="button" className="btn" onClick={() => void mondayApi.cancelGoogleSignIn().then(loadAll)}>
                Cancel test
              </button>
            </>
          )}
        </div>
      </form>

      {saveMsg && <div className="badge badge-accent">{saveMsg}</div>}
      {status?.error && <div style={{ fontSize: 12, color: "var(--danger-text)" }}>{status.error}</div>}
      {status?.signed_in && status.profile && (
        <div style={{ fontSize: 12, color: "var(--success)", display: "flex", alignItems: "center", gap: 6 }}>
          <ShieldCheck size={14} /> Verified profile: {status.profile.name} ({status.profile.email})
        </div>
      )}

      {status?.logs && status.logs.length > 0 && (
        <div
          className="sub-tile mono"
          data-google-logs="true"
          style={{ fontSize: 11, maxHeight: 130, overflowY: "auto", display: "flex", flexDirection: "column", gap: 3 }}
        >
          <div style={{ fontWeight: 600, color: "var(--text-secondary)", marginBottom: 2 }}>Live Redacted Flow Log</div>
          {status.logs.map((entry, idx) => (
            <div key={`${entry.ts}:${idx}`} style={{ color: entry.level === "error" ? "var(--danger-text)" : "var(--text-secondary)" }}>
              [{entry.ts.slice(11, 19)}] {entry.level.toUpperCase()}: {entry.message}
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
