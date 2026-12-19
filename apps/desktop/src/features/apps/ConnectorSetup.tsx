import driveLogo from "./marks/drive.png";
import { useEffect, useState } from "react";
import { getRendererBridge } from "../../services/ipc";
import { Dialog } from "../../components/ui/Dialog";

const setup: Record<string, string> = {
  gmail: "Enable Gmail API in the MONDAY Google Cloud project and add only a test user to the consent screen. The Gmail adapter and scope approval are required before sign-in.",
  docs: "Enable Google Docs API in the MONDAY project. The Docs adapter and its consent scope must be configured before sign-in.",
  drive: "Enable Google Drive API in the MONDAY project. Configure the Drive adapter to ask only for the needed file permissions.",
  google_tasks: "Enable the Google Tasks API and configure its consent screen scopes. A Tasks adapter is required.",
  outlook: "Register MONDAY as a desktop application in Microsoft Entra and configure delegated Microsoft Graph scopes for the test mailbox. A Graph adapter is required.",
  slack: "Create a Slack app in a test workspace. Register the authorization callback and the channel-read or chat-write permissions needed by the Slack adapter.",
  spotify: "Register a development app, its exact loopback redirect, and a test account. Playback also requires an eligible Spotify account and a playback adapter.",
  notion: "Authorize the Notion integration or MCP client for the pages MONDAY should access. The Notion adapter is required.",
  linear: "Register a Linear OAuth application in a test workspace and configure its callback and issue scopes. A Linear adapter is required.",
  jira: "Create an Atlassian OAuth (3LO) app, add its callback and Jira API scopes, and use a development site. A Jira adapter is required.",
  x: "Create a developer app with user authentication and configure the X API permissions for the endpoints you intend to use. An X adapter is required.",
  canvas: "Ask your Canvas administrator for the school's Canvas address and an OAuth developer key scoped to courses and assignments. A Canvas adapter is required.",
  obsidian: "The connector needs a local vault picker and scoped Markdown file access. No online account is needed.",
  claude_code: "Install and sign in to the official Claude Code CLI. MONDAY's task and progress adapter still needs to be connected.",
  codex: "Install and sign in to the official Codex CLI. MONDAY's task and progress adapter still needs to be connected.",
  manus: "Create a key in Manus Developers and save it as a generic credential named MONDAY/manus/api-key in Windows Credential Manager.",
  cue: "The Cue provider for this catalog entry still needs to be identified before MONDAY can offer a supported sign-in flow.",
  grok: "A Grok Bot integration needs a service-specific configuration and an adapter.",
  circleback: "A Circleback integration with account authorization is required before meetings can synchronize.",
  ara: "The Ara companion integration and its authorization need to be configured.",
};

const managedApps = new Set([
  "gmail", "google_calendar", "drive", "docs", "google_tasks", "outlook",
  "slack", "spotify", "notion", "linear", "jira", "x",
]);

const managedMessages: Record<string, string> = {
  active: "Composio reports an active account. MONDAY actions for this integration are still unavailable.",
  pending: "Waiting for sign-in in your browser.",
  retryable: "The previous sign-in failed or expired. Select Connect with Composio to try again.",
  not_started: "No managed sign-in has started.",
  key_verified: "Manus verified the API key. MONDAY task execution is still unavailable.",
  unavailable: "Composio reports that this account is unavailable.",
};

export function ConnectorSetup({ id, name, onClose }: { id: string; name: string; onClose: () => void }) {
  const [check, setCheck] = useState<"idle" | "checking" | "found" | "missing" | "unavailable">("idle");
  const [managedMessage, setManagedMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [pollUntil, setPollUntil] = useState(0);
  const managed = managedApps.has(id);

  async function checkManaged(action: "link" | "status") {
    setBusy(true);
    try {
      const result = await getRendererBridge()?.managedConnection?.(id, action);
      setManagedMessage(result?.message ?? managedMessages[result?.status ?? ""] ?? "Setup is unavailable.");
      if (result?.status === "pending") setPollUntil(Date.now() + 120_000);
    } catch {
      setManagedMessage("Setup is unavailable.");
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    if (!pollUntil) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      if (Date.now() >= pollUntil) {
        setPollUntil(0);
        setManagedMessage("Sign-in timed out. Use Check status after finishing in your browser.");
        return;
      }
      let result;
      try {
        result = await getRendererBridge()?.managedConnection?.(id, "status");
      } catch {
        result = undefined;
      }
      if (cancelled) return;
      if (result?.status === "pending") {
        timer = setTimeout(poll, 2500);
        return;
      }
      setPollUntil(0);
      setManagedMessage(result?.message ?? managedMessages[result?.status ?? ""] ?? "Setup is unavailable.");
    }
    timer = setTimeout(poll, 2500);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [id, pollUntil]);

  const cli = id === "codex" || id === "claude_code" ? id : null;
  const [cliAuth, setCliAuth] = useState<"idle" | "checking" | "signed_in" | "unconfirmed" | "missing" | "unavailable">("idle");

  async function checkAuthentication() {
    if (!cli) return;
    setCliAuth("checking");
    try {
      setCliAuth(await getRendererBridge()?.checkCodingCliAuth?.(cli) ?? "unavailable");
    } catch {
      setCliAuth("unavailable");
    }
  }

  async function checkInstallation() {
    if (!cli) return;
    setCheck("checking");
    try {
      setCheck(await getRendererBridge()?.checkCodingCli?.(cli) ?? "unavailable");
    } catch {
      setCheck("unavailable");
    }
  }

  return (
    <Dialog title={`${name} setup`} onClose={onClose}>
      <div className="support-stack">
        <p>{setup[id] ?? "This saved entry needs an MCP or API adapter before MONDAY can connect to it."}</p>
        {managed && <>
          <p>Managed sign-in uses the system browser. Composio handles the provider credentials and connection requests.</p>
          <div className="button-row">
            <button className="btn" disabled={busy || !!pollUntil} onClick={() => void checkManaged("link")} title={id === "drive" ? "Connect to Google Drive" : undefined}>{id === "drive" ? <><img src={driveLogo} alt="" width={20} height={20} />Connect to Google Drive</> : "Connect with Composio"}</button>
            <button className="btn" disabled={busy || !!pollUntil} onClick={() => void checkManaged("status")}>Check status</button>
          </div>
          {managedMessage && <p role="status" data-managed-status>{managedMessage}</p>}
        </>}
        {id === "manus" && <>
          <button className="btn" disabled={busy} onClick={() => void checkManaged("status")}>Verify Manus API key</button>
          {managedMessage && <p role="status" data-managed-status>{managedMessage}</p>}
        </>}
        {cli && <button className="btn" disabled={check === "checking"} onClick={checkInstallation}>Check installation</button>}
        {cli && <button className="btn" disabled={cliAuth === "checking"} onClick={() => void checkAuthentication()}>Check sign-in</button>}
        {cliAuth !== "idle" && <p role="status" data-cli-auth={cliAuth}>{{
          checking: "Checking sign-in…",
          signed_in: "The CLI reports an active sign-in.",
          unconfirmed: "Sign-in was not confirmed. Sign in from the CLI and check again.",
          missing: "A native CLI executable was not found on the Windows PATH.",
          unavailable: "The sign-in check could not complete.",
        }[cliAuth]}</p>}
        {check !== "idle" && <p role="status" data-cli-status={check}>{{
          checking: "Checking the Windows PATH…",
          found: "Executable found on PATH. Sign-in status has not been checked.",
          missing: "Executable missing from PATH. Install it and restart MONDAY.",
          unavailable: "Windows PATH could not be checked.",
        }[check]}</p>}
        <button className="btn" onClick={onClose}>Done</button>
      </div>
    </Dialog>
  );
}
