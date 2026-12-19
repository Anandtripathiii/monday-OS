import { useState } from "react";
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
  manus: "The developer API and its authentication need to be configured for MONDAY before this service can connect.",
  cue: "The Cue integration and its authentication need to be configured before this service can connect.",
  grok: "A Grok Bot integration needs a service-specific configuration and an adapter.",
  circleback: "A Circleback integration with account authorization is required before meetings can synchronize.",
  ara: "The Ara companion integration and its authorization need to be configured.",
};

export function ConnectorSetup({ id, name, onClose }: { id: string; name: string; onClose: () => void }) {
  const [check, setCheck] = useState<"idle" | "checking" | "found" | "missing" | "unavailable">("idle");
  const cli = id === "codex" || id === "claude_code" ? id : null;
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
        {cli && <button className="btn" disabled={check === "checking"} onClick={checkInstallation}>Check installation</button>}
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
