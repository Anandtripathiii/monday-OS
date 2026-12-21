import driveLogo from "./marks/drive.png";
import { useEffect, useState } from "react";
import { mondayApi } from "../../services/api";
import { Dialog } from "../../components/ui/Dialog";

export function ConnectorSetup({
  id,
  name,
  onClose,
  onUpdated,
}: {
  id: string;
  name: string;
  onClose: () => void;
  onUpdated?: () => void;
}) {
  const [detail, setDetail] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [clientId, setClientId] = useState("");
  const [clientSecret, setClientSecret] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [vaultPath, setVaultPath] = useState("");
  const [pollUntil, setPollUntil] = useState(0);

  const loadDetail = async () => {
    try {
      const d = await mondayApi.getConnectorDetail(id);
      setDetail(d);
      if (d.client_id && !clientId) setClientId(String(d.client_id));
      if (d.base_url && !baseUrl) setBaseUrl(String(d.base_url));
      if (d.vault_path && !vaultPath) setVaultPath(String(d.vault_path));
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Could not load connector details.");
    }
  };

  useEffect(() => {
    void loadDetail();
  }, [id]);

  useEffect(() => {
    if (!pollUntil) return;
    let cancelled = false;
    const t = window.setInterval(async () => {
      if (Date.now() > pollUntil) {
        setPollUntil(0);
        setStatusMsg("Sign-in timed out. Click Test after completing browser consent.");
        return;
      }
      try {
        const d = await mondayApi.getConnectorDetail(id);
        if (cancelled) return;
        setDetail(d);
        if (d.connected) {
          setPollUntil(0);
          setStatusMsg(d.status_label || "Connected and verified.");
          onUpdated?.();
        }
      } catch {
        // retry next tick
      }
    }, 2000);
    return () => {
      cancelled = true;
      window.clearInterval(t);
    };
  }, [id, pollUntil]);

  const route = detail?.route || "custom";

  const handleCopy = async (txt: string) => {
    try {
      await navigator.clipboard.writeText(txt);
      setStatusMsg(`Copied: ${txt}`);
    } catch {
      setStatusMsg(txt);
    }
  };

  const handleSaveAndTest = async () => {
    setBusy(true);
    setStatusMsg("");
    try {
      const payload: Record<string, any> = {};
      if (route === "local_folder") payload.vault_path = vaultPath;
      else if (route === "api_key") payload.api_key = apiKey;
      else {
        if (clientId.trim()) payload.client_id = clientId.trim();
        if (clientSecret.trim()) payload.client_secret = clientSecret.trim();
        if (baseUrl.trim()) payload.base_url = baseUrl.trim();
      }
      const saved = await mondayApi.saveConnectorConfig(id, payload);
      setDetail(saved);
      setClientSecret("");
      setApiKey("");
      const tested = await mondayApi.testConnector(id);
      setStatusMsg(tested.message || (tested.ok ? "Test passed." : "Test did not pass."));
      await loadDetail();
      onUpdated?.();
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Failed to save configuration.");
    } finally {
      setBusy(false);
    }
  };

  const handleTest = async () => {
    setBusy(true);
    setStatusMsg("");
    try {
      const res = await mondayApi.testConnector(id);
      setStatusMsg(res.message || (res.ok ? "Verified." : "Verification failed."));
      await loadDetail();
      onUpdated?.();
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Verification error.");
    } finally {
      setBusy(false);
    }
  };

  const handleConnect = async (mode?: string) => {
    setBusy(true);
    setStatusMsg("");
    try {
      const res = await mondayApi.connectConnector(id, {
        mode,
        force_consent: Boolean(detail?.state === "reconnect_needed"),
      });
      if (res.started || res.ok) {
        setPollUntil(Date.now() + 120_000);
        setStatusMsg(res.command ? `Finish login in terminal (${res.command})...` : "Finish consent in your browser...");
      } else {
        setStatusMsg(res.error || "Could not start connection.");
      }
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Failed to start authorization.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog title={`${name} setup`} onClose={onClose}>
      <div className="support-stack">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          <span className={`badge ${detail?.connected ? "badge-accent" : ""}`}>
            {detail?.status_label || "Checking..."}
          </span>
          {detail?.connected && (
            <button
              className="btn btn-danger"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                await mondayApi.disconnectConnector(id);
                await loadDetail();
                onUpdated?.();
                setStatusMsg(`Disconnected ${name}.`);
                setBusy(false);
              }}
            >
              Disconnect
            </button>
          )}
        </div>

        {/* Google Apps Direct Incremental Consent */}
        {route === "direct_google" && (
          <>
            <p style={{ margin: 0, fontSize: 13, color: "var(--text-secondary)" }}>
              Uses your saved MONDAY Desktop Google OAuth client and signed-in Google account with incremental scope consent.
            </p>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button
                className="btn btn-primary"
                disabled={busy || !detail?.has_oauth_client}
                onClick={() => void handleConnect()}
                title={id === "drive" ? "Connect to Google Drive" : undefined}
              >
                {id === "drive" ? (
                  <>
                    <img src={driveLogo} alt="" width={18} height={18} />
                    {detail?.state === "reconnect_needed" ? "Reconnect Google Drive" : "Allow Google Drive access"}
                  </>
                ) : detail?.state === "reconnect_needed" ? (
                  `Reconnect ${name}`
                ) : (
                  `Allow ${name} access`
                )}
              </button>
              <button className="btn" disabled={busy} onClick={() => void handleTest()}>
                Test connection
              </button>
              {detail?.console_url && (
                <button className="btn" onClick={() => (window as any).mondayDesktop?.openExternal?.(detail.console_url)}>
                  Enable API in Google Cloud
                </button>
              )}
            </div>
            {!detail?.has_oauth_client && (
              <div style={{ fontSize: 12.5, color: "var(--warning)" }}>
                Save your Google Desktop Client ID once under Settings &gt; Advanced.
              </div>
            )}
          </>
        )}

        {/* Microsoft Outlook PKCE + Entra Developer Setup */}
        {route === "direct_microsoft_or_composio" && (
          <>
            {Array.isArray(detail?.steps) && (
              <ol style={{ margin: 0, paddingLeft: 18, fontSize: 12.5, color: "var(--text-secondary)" }}>
                {detail.steps.map((s: string) => <li key={s}>{s}</li>)}
              </ol>
            )}
            <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
              <code className="mono" style={{ fontSize: 12 }}>Redirect URI: {detail?.redirect_uri || "http://localhost"}</code>
              <button className="btn" onClick={() => void handleCopy(detail?.redirect_uri || "http://localhost")}>Copy URI</button>
            </div>
            <label style={{ fontSize: 12.5 }}>
              Application (client) ID
              <input className="input mono" value={clientId} onChange={(e) => setClientId(e.target.value)} placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx" />
            </label>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button className="btn" disabled={busy || !clientId.trim()} onClick={() => void handleSaveAndTest()}>Save ID</button>
              <button className="btn btn-primary" disabled={busy || !(clientId.trim() || detail?.client_id)} onClick={() => void handleConnect("microsoft")}>
                Sign in with Microsoft
              </button>
              {detail?.has_composio_key && (
                <button className="btn" disabled={busy} onClick={() => void handleConnect("composio")}>
                  Connect with Composio
                </button>
              )}
              <button className="btn" disabled={busy} onClick={() => void handleTest()}>Test</button>
            </div>
          </>
        )}

        {/* Composio OR Direct PKCE (Slack, Spotify, Notion, Linear, Jira, X, Canvas) */}
        {(route === "composio_or_direct_pkce" || route === "direct_pkce") && (
          <>
            {Array.isArray(detail?.steps) && (
              <ol style={{ margin: 0, paddingLeft: 18, fontSize: 12.5, color: "var(--text-secondary)" }}>
                {detail.steps.map((s: string) => <li key={s}>{s}</li>)}
              </ol>
            )}
            {route === "composio_or_direct_pkce" && (
              <div className="sub-tile" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                <span style={{ fontSize: 12.5 }}>
                  {detail?.has_composio_key
                    ? "Managed route ready (Composio key configured)."
                    : "Save your Composio API key in Settings > Advanced > Connectors for one-click managed OAuth."}
                </span>
                {detail?.has_composio_key && (
                  <button className="btn btn-primary" disabled={busy} onClick={() => void handleConnect("composio")}>
                    Connect with Composio
                  </button>
                )}
              </div>
            )}
            <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
              <code className="mono" style={{ fontSize: 12 }}>Redirect URI: {detail?.redirect_uri || "http://127.0.0.1/callback"}</code>
              <button className="btn" onClick={() => void handleCopy(detail?.redirect_uri || "http://127.0.0.1/callback")}>Copy URI</button>
              {detail?.create_url && (
                <button className="btn" onClick={() => (window as any).mondayDesktop?.openExternal?.(detail.create_url)}>Developer Console</button>
              )}
            </div>
            {id === "canvas" && (
              <label style={{ fontSize: 12.5 }}>
                Canvas Base URL
                <input className="input" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} placeholder="https://canvas.instructure.com" />
              </label>
            )}
            <div className="grid-2">
              <label style={{ fontSize: 12.5 }}>
                Direct OAuth Client ID
                <input className="input mono" value={clientId} onChange={(e) => setClientId(e.target.value)} placeholder="OAuth Client ID" />
              </label>
              <label style={{ fontSize: 12.5 }}>
                Client Secret / Token (saved in Credential Manager)
                <input className="input mono" type="password" value={clientSecret} onChange={(e) => setClientSecret(e.target.value)} placeholder="Secret" />
              </label>
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button className="btn" disabled={busy} onClick={() => void handleSaveAndTest()}>Save Config</button>
              <button className="btn btn-primary" disabled={busy || !clientId.trim()} onClick={() => void handleConnect("direct")}>Connect Direct PKCE</button>
              <button className="btn" disabled={busy} onClick={() => void handleTest()}>Test</button>
            </div>
          </>
        )}

        {/* API Key Providers (Grok, Manus, Circleback, Cue, Ara) */}
        {route === "api_key" && (
          <>
            {detail?.create_url && (
              <div>
                <button className="btn" onClick={() => (window as any).mondayDesktop?.openExternal?.(detail.create_url)}>
                  Create {name} API key
                </button>
              </div>
            )}
            <label style={{ fontSize: 12.5 }}>
              Paste your {name} API key (stored in Windows Credential Manager)
              <input className="input mono" type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} placeholder={detail?.has_key ? "Key already stored (paste new key to replace)" : "sk-..."} />
            </label>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button className="btn btn-primary" disabled={busy || !apiKey.trim()} onClick={() => void handleSaveAndTest()}>Save &amp; Test</button>
              <button className="btn" disabled={busy} onClick={() => void handleTest()}>Test existing key</button>
            </div>
          </>
        )}

        {/* CLI (Claude Code & Codex) */}
        {route === "cli" && (
          <>
            <div style={{ fontSize: 13, color: "var(--text-secondary)" }}>
              Detects local CLI binary, checks authentication, launches login terminal, and executes coding tasks with Confirm / Cancel before workspace writes.
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button className="btn" disabled={busy} onClick={() => void handleTest()}>Check install &amp; sign-in</button>
              <button className="btn btn-primary" disabled={busy || !detail?.installed} onClick={() => void handleConnect()}>Log in in terminal</button>
            </div>
          </>
        )}

        {/* Obsidian Local Vault */}
        {route === "local_folder" && (
          <>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <input className="input mono" style={{ flex: 1, minWidth: 220 }} value={vaultPath} onChange={(e) => setVaultPath(e.target.value)} placeholder="C:\Users\...\Documents\MyVault" />
              <button
                className="btn"
                onClick={async () => {
                  const picked = await (window as any).mondayDesktop?.pickDirectory?.();
                  if (picked) setVaultPath(picked);
                }}
              >
                Choose Vault Folder
              </button>
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button className="btn btn-primary" disabled={busy || !vaultPath.trim()} onClick={() => void handleSaveAndTest()}>Save &amp; Verify Vault</button>
              <button className="btn" disabled={busy} onClick={() => void handleTest()}>Test Vault</button>
            </div>
          </>
        )}

        {statusMsg && <p role="status" className="badge badge-accent">{statusMsg}</p>}

        {/* Redacted Live Log */}
        {Array.isArray(detail?.logs) && detail.logs.length > 0 && (
          <div className="sub-tile" style={{ maxHeight: 140, overflowY: "auto", fontSize: 11.5 }}>
            <div style={{ fontWeight: 600, marginBottom: 4 }}>Live Connection Log</div>
            {detail.logs.slice(-8).map((entry: any, i: number) => (
              <div key={i} className="mono" style={{ color: entry.level === "error" ? "#FCA5A5" : "var(--text-secondary)" }}>
                [{String(entry.ts || "").slice(11, 19)}] {entry.message}
              </div>
            ))}
          </div>
        )}

        <button className="btn" onClick={onClose}>Done</button>
      </div>
    </Dialog>
  );
}
