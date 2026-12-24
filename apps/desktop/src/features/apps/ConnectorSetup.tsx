import { useEffect, useState } from "react";
import { mondayApi } from "../../services/api";
import { Dialog } from "../../components/ui/Dialog";
import driveLogo from "./marks/drive.png";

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
  const [cliRunning, setCliRunning] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [cliOutput, setCliOutput] = useState("");
  const [clientId, setClientId] = useState("");
  const [clientSecret, setClientSecret] = useState("");
  const [googleClientId, setGoogleClientId] = useState("");
  const [googleClientSecret, setGoogleClientSecret] = useState("");
  const [composioKey, setComposioKey] = useState("");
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
      setStatusMsg(err instanceof Error ? err.message : "Could not load app connection details.");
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
        setStatusMsg("Sign-in timed out. Click Test after finishing in your browser.");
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
      setStatusMsg(tested.message || (tested.ok ? "Connection verified." : "Connection test did not pass."));
      await loadDetail();
      onUpdated?.();
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Failed to save configuration.");
    } finally {
      setBusy(false);
    }
  };

  const handleSaveGoogleClient = async () => {
    if (!googleClientId.trim()) return;
    setBusy(true);
    setStatusMsg("");
    try {
      await mondayApi.saveGoogleSignInConfig({
        client_id: googleClientId.trim(),
        client_secret: googleClientSecret.trim() || undefined,
      });
      setGoogleClientSecret("");
      setStatusMsg("Google Desktop Client ID saved. Now click Allow access.");
      await loadDetail();
      onUpdated?.();
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Failed to save Google client settings.");
    } finally {
      setBusy(false);
    }
  };

  const handleSaveComposioKey = async () => {
    if (!composioKey.trim()) return;
    setBusy(true);
    setStatusMsg("");
    try {
      await mondayApi.saveComposioConfig({ api_key: composioKey.trim() });
      setComposioKey("");
      setStatusMsg("Composio API key saved. Click Connect to authorize in your browser.");
      await loadDetail();
      onUpdated?.();
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Failed to save Composio API key.");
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
        setStatusMsg(res.command ? `Finish login in terminal (${res.command})...` : "Finish approval in your browser...");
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
            {detail?.status_label || "Loading status..."}
          </span>
          {detail?.connected && (
            <button
              className="btn btn-danger"
              disabled={busy}
              onClick={async () => {
                if (!window.confirm(`Disconnect ${name} and remove access?`)) return;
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

        {/* Google Apps Direct Incremental Consent (no Composio screen) */}
        {route === "direct_google" && (
          <>
            <p style={{ margin: 0, fontSize: 13, color: "var(--text-secondary)" }}>
              Uses your Google account to grant {name} access with incremental permissions.
            </p>
            {!detail?.has_oauth_client && (
              <div className="sub-tile" style={{ display: "grid", gap: 8 }}>
                <div style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                  Paste your Google Cloud Desktop OAuth Client ID once to enable one-click Allow access across Gmail, Calendar, Drive, Docs, and Tasks:
                </div>
                <div className="grid-2">
                  <input className="input mono" placeholder="Google Desktop Client ID (.apps.googleusercontent.com)" value={googleClientId} onChange={(e) => setGoogleClientId(e.target.value)} />
                  <input className="input mono" type="password" placeholder="Client Secret (optional for PKCE)" value={googleClientSecret} onChange={(e) => setGoogleClientSecret(e.target.value)} />
                </div>
                <div>
                  <button className="btn" disabled={busy || !googleClientId.trim()} onClick={() => void handleSaveGoogleClient()}>
                    Save Google Client ID
                  </button>
                </div>
              </div>
            )}
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button
                className="btn btn-primary"
                disabled={busy || !detail?.has_oauth_client}
                onClick={() => void handleConnect()}
                title={id === "drive" ? "Allow Google Drive access" : undefined}
              >
                {id === "drive" && <img src={driveLogo} alt="" width={18} height={18} />}
                {detail?.state === "reconnect_needed" ? `Reconnect ${name}` : "Allow access"}
              </button>
              <button className="btn" disabled={busy} onClick={() => void handleTest()}>
                Test
              </button>
              {detail?.console_url && (
                <button className="btn" onClick={() => (window as any).mondayDesktop?.openExternal?.(detail.console_url)}>
                  Enable API in Google Cloud
                </button>
              )}
            </div>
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
                Connect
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

        {/* Managed (Composio) OR Direct PKCE (Slack, Spotify, Notion, Linear, Jira, X, Canvas) */}
        {(route === "composio_or_direct_pkce" || route === "direct_pkce") && (
          <>
            {route === "composio_or_direct_pkce" && (
              <div className="sub-tile" style={{ display: "grid", gap: 10 }}>
                {!detail?.has_composio_key ? (
                  <>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                      <div style={{ fontSize: 13, fontWeight: 600 }}>Quick Managed Setup (Composio)</div>
                      <button
                        className="btn"
                        type="button"
                        onClick={() => (window as any).mondayDesktop?.openExternal?.("https://app.composio.dev/settings")}
                      >
                        Get Composio API key
                      </button>
                    </div>
                    <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                      Composio is a managed OAuth broker that stores only your encrypted access token in Windows Credential Manager and lets MONDAY run approved actions inside {name}.
                    </div>
                    <ol style={{ margin: 0, paddingLeft: 18, fontSize: 12.5, color: "var(--text-secondary)" }}>
                      <li>Click Get Composio API key above (opens <code className="mono">app.composio.dev/settings</code>) and sign in.</li>
                      <li>Create or copy your API key, paste it below, and click Save Key.</li>
                      <li>Click Connect to finish browser sign-in for {name}.</li>
                    </ol>
                    <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                      <input
                        className="input mono"
                        type="password"
                        style={{ flex: 1, minWidth: 220 }}
                        placeholder="Paste Composio API key..."
                        value={composioKey}
                        onChange={(e) => setComposioKey(e.target.value)}
                      />
                      <button className="btn btn-primary" disabled={busy || !composioKey.trim()} onClick={() => void handleSaveComposioKey()}>
                        Save Key
                      </button>
                    </div>
                  </>
                ) : (
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                    <span style={{ fontSize: 12.5 }}>Ready for one-click browser sign-in via Composio.</span>
                    <div style={{ display: "flex", gap: 8 }}>
                      <button className="btn btn-primary" disabled={busy} onClick={() => void handleConnect("composio")}>
                        Connect
                      </button>
                      <button className="btn" disabled={busy} onClick={() => void handleTest()}>
                        Test
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}

            <details open={route === "direct_pkce"}>
              <summary>{route === "composio_or_direct_pkce" ? "Or connect with your own Developer OAuth App" : `${name} OAuth Setup`}</summary>
              <div style={{ display: "grid", gap: 10, marginTop: 10 }}>
                {Array.isArray(detail?.steps) && (
                  <ol style={{ margin: 0, paddingLeft: 18, fontSize: 12.5, color: "var(--text-secondary)" }}>
                    {detail.steps.map((s: string) => <li key={s}>{s}</li>)}
                  </ol>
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
                    Client ID
                    <input className="input mono" value={clientId} onChange={(e) => setClientId(e.target.value)} placeholder="OAuth Client ID" />
                  </label>
                  <label style={{ fontSize: 12.5 }}>
                    Client Secret / Token (Credential Manager)
                    <input className="input mono" type="password" value={clientSecret} onChange={(e) => setClientSecret(e.target.value)} placeholder="Secret or token" />
                  </label>
                </div>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  <button className="btn" disabled={busy} onClick={() => void handleSaveAndTest()}>Save Config</button>
                  <button className="btn btn-primary" disabled={busy || !clientId.trim()} onClick={() => void handleConnect("direct")}>Connect Direct</button>
                  <button className="btn" disabled={busy} onClick={() => void handleTest()}>Test</button>
                </div>
              </div>
            </details>
          </>
        )}

        {/* API Key Providers (Grok Bot, Manus, Circleback, Cue, Ara) */}
        {route === "api_key" && (
          <>
            {detail?.create_url && (
              <div>
                <button className="btn" onClick={() => (window as any).mondayDesktop?.openExternal?.(detail.create_url)}>
                  Get {name} API key
                </button>
              </div>
            )}
            <label style={{ fontSize: 12.5 }}>
              Paste your {name} API key (stored in Windows Credential Manager)
              <input className="input mono" type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} placeholder={detail?.has_key ? "Key stored (paste new key to replace)" : "sk-..."} />
            </label>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button className="btn btn-primary" disabled={busy || !apiKey.trim()} onClick={() => void handleSaveAndTest()}>Save &amp; Test</button>
              <button className="btn" disabled={busy} onClick={() => void handleTest()}>Test</button>
            </div>
          </>
        )}

        {/* CLI (Claude Code & Codex): Check installation, Check sign-in, Log in, Run a test task */}
        {route === "cli" && (
          <>
            <div style={{ fontSize: 13, color: "var(--text-secondary)" }}>
              Verify your local CLI installation, sign-in status, and run a harmless test command. File-editing tasks always ask for confirmation first.
            </div>
            {!detail?.installed && id === "codex" && (
              <div className="sub-tile" style={{ display: "grid", gap: 6, fontSize: 12.5, color: "var(--text-secondary)" }}>
                <strong style={{ color: "var(--text)" }}>How to install Codex CLI</strong>
                <ol style={{ margin: 0, paddingLeft: 18 }}>
                  <li>Install Node.js 18 or newer if not installed yet.</li>
                  <li>Run <code className="mono">npm install -g @openai/codex</code> in Terminal.</li>
                  <li>Click Check again below once installation completes.</li>
                </ol>
              </div>
            )}
            {(detail?.exe_path || detail?.version) && (
              <div className="sub-tile" style={{ fontSize: 12 }}>
                <div><strong>Path:</strong> <span className="mono">{detail.exe_path}</span></div>
                {detail.version && <div><strong>Version:</strong> <span className="mono">{detail.version}</span></div>}
              </div>
            )}
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button
                className="btn"
                disabled={busy}
                onClick={async () => {
                  setBusy(true);
                  setStatusMsg("");
                  try {
                    const r = await mondayApi.checkCliInstall(id);
                    setStatusMsg(r.summary || "Checked installation.");
                    await loadDetail();
                    onUpdated?.();
                  } finally {
                    setBusy(false);
                  }
                }}
              >
                {!detail?.installed ? "Check again" : "Check installation"}
              </button>
              <button
                className="btn"
                disabled={busy}
                onClick={async () => {
                  setBusy(true);
                  setStatusMsg("");
                  try {
                    const r = await mondayApi.checkCliSignin(id);
                    setStatusMsg(r.summary || "Checked sign-in status.");
                    await loadDetail();
                    onUpdated?.();
                  } finally {
                    setBusy(false);
                  }
                }}
              >
                Check sign-in
              </button>
              <button
                className="btn"
                disabled={busy || !detail?.installed}
                onClick={() => void handleConnect()}
              >
                Log in
              </button>
              <button
                className="btn btn-primary"
                disabled={busy || cliRunning || !detail?.installed}
                onClick={async () => {
                  setCliRunning(true);
                  setCliOutput("");
                  setStatusMsg(`Running harmless ${name} test task...`);
                  try {
                    const r = await mondayApi.runCliTestTask(id);
                    setCliOutput(r.output || r.error || "");
                    setStatusMsg(r.ok ? `${name} test task succeeded — ready to use.` : (r.error || "Test task did not succeed."));
                    await loadDetail();
                    onUpdated?.();
                  } finally {
                    setCliRunning(false);
                  }
                }}
              >
                {cliRunning ? "Running test..." : "Run a test task"}
              </button>
              {cliRunning && (
                <button
                  className="btn btn-danger"
                  onClick={() => void mondayApi.stopCliTask(id).then(() => { setCliRunning(false); setStatusMsg("Stopped running task."); })}
                >
                  Stop
                </button>
              )}
            </div>
            {cliOutput && (
              <div className="sub-tile mono" style={{ fontSize: 12, whiteSpace: "pre-wrap" }}>
                <strong>Test output:</strong> {cliOutput}
              </div>
            )}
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
              <div key={i} className="mono" style={{ color: entry.level === "error" ? "var(--danger)" : "var(--text-secondary)" }}>
                [{String(entry.ts || "").slice(11, 19)}] {entry.message}
              </div>
            ))}
          </div>
        )}

        <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
          <button className="btn" onClick={onClose}>Cancel</button>
          <button className="btn btn-primary" onClick={onClose}>Done</button>
        </div>
      </div>
    </Dialog>
  );
}
