from __future__ import annotations

import asyncio
import base64
import email.message
from pathlib import Path
from typing import Any

import httpx

from app.auth.google_account import GoogleAccountService, parse_google_api_error
from app.auth.microsoft_account import MicrosoftAccountService
from app.core.cred_store import read_secret
from app.core.events import EventBus
from app.db.database import Database, utc_now_iso
from app.integrations.connector_hub import ConnectorHubService
from app.tools.registry import ExecutionContext, ToolDefinition

GMAIL_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"
DRIVE_BASE = "https://www.googleapis.com/drive/v3"
DOCS_BASE = "https://docs.googleapis.com/v1"
TASKS_BASE = "https://tasks.googleapis.com/tasks/v1"


def build_connector_tools(
    *,
    db: Database,
    event_bus: EventBus,
    google_account: GoogleAccountService,
    microsoft_account: MicrosoftAccountService,
    connector_hub: ConnectorHubService,
) -> list[ToolDefinition]:
    # ---------------- Gmail ----------------
    async def gmail_tool(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        action = str(params.get("action") or "list").lower().strip()
        token = await google_account.get_valid_access_token("gmail")
        if not token:
            return {"ok": False, "error": "Gmail is not connected. Allow Gmail access on the Apps page first."}
        headers = {"Authorization": f"Bearer {token}"}
        async with httpx.AsyncClient(timeout=12.0) as client:
            if action in ("list", "read", "search"):
                q = str(params.get("query") or "")
                max_res = max(1, min(int(params.get("limit") or 8), 20))
                r = await client.get(f"{GMAIL_BASE}/messages", headers=headers, params={"q": q, "maxResults": max_res})
                if r.status_code != 200:
                    _c, msg, _u = parse_google_api_error("gmail", r.status_code, r.text)
                    return {"ok": False, "error": msg}
                msgs = []
                for item in (r.json() or {}).get("messages") or []:
                    mr = await client.get(
                        f"{GMAIL_BASE}/messages/{item['id']}",
                        headers=headers,
                        params={"format": "metadata", "metadataHeaders": ["Subject", "From", "Date"]},
                    )
                    if mr.status_code == 200:
                        md = mr.json() or {}
                        hdrs = {h.get("name", ""): h.get("value", "") for h in ((md.get("payload") or {}).get("headers") or [])}
                        msgs.append({
                            "id": item["id"],
                            "from": hdrs.get("From", ""),
                            "subject": hdrs.get("Subject", ""),
                            "date": hdrs.get("Date", ""),
                            "snippet": md.get("snippet", ""),
                        })
                return {"ok": True, "action": action, "messages": msgs}

            if action in ("draft", "compose", "send"):
                to_addr = str(params.get("to") or "").strip()
                subject = str(params.get("subject") or "").strip()
                body = str(params.get("body") or "").strip()
                if not to_addr or "@" not in to_addr:
                    return {"ok": False, "needs_clarification": True, "error": "Please provide the recipient's email address."}
                if not body:
                    return {"ok": False, "needs_clarification": True, "error": "Please tell me what the email should say."}
                mime = email.message.EmailMessage()
                mime["To"] = to_addr
                mime["Subject"] = subject or "(no subject)"
                mime.set_content(body)
                raw = base64.urlsafe_b64encode(mime.as_bytes()).decode("ascii")
                if action == "send":
                    resp = await client.post(f"{GMAIL_BASE}/messages/send", headers=headers, json={"raw": raw})
                    if resp.status_code in (200, 201):
                        return {"ok": True, "action": "send", "id": (resp.json() or {}).get("id"), "to": to_addr, "subject": subject}
                    _c, msg, _u = parse_google_api_error("gmail", resp.status_code, resp.text)
                    return {"ok": False, "error": msg}
                resp = await client.post(f"{GMAIL_BASE}/drafts", headers=headers, json={"message": {"raw": raw}})
                if resp.status_code in (200, 201):
                    return {"ok": True, "action": "draft", "id": (resp.json() or {}).get("id"), "to": to_addr}
                _c, msg, _u = parse_google_api_error("gmail", resp.status_code, resp.text)
                return {"ok": False, "error": msg}
        return {"ok": False, "error": f"Unsupported Gmail action: {action}"}

    # ---------------- Google Drive & Docs ----------------
    async def drive_docs_tool(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        action = str(params.get("action") or "list").lower().strip()
        if action == "read_doc":
            doc_id = str(params.get("document_id") or "").strip()
            if not doc_id:
                return {"ok": False, "error": "Provide a Google Docs document_id."}
            tok = await google_account.get_valid_access_token("docs")
            if not tok:
                return {"ok": False, "error": "Google Docs is not connected."}
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.get(f"{DOCS_BASE}/documents/{doc_id}", headers={"Authorization": f"Bearer {tok}"})
                if r.status_code != 200:
                    _c, msg, _u = parse_google_api_error("docs", r.status_code, r.text)
                    return {"ok": False, "error": msg}
                data = r.json() or {}
                return {"ok": True, "title": data.get("title", ""), "document_id": doc_id}

        tok = await google_account.get_valid_access_token("drive")
        if not tok:
            return {"ok": False, "error": "Google Drive is not connected."}
        headers = {"Authorization": f"Bearer {tok}"}
        async with httpx.AsyncClient(timeout=12.0) as client:
            if action in ("list", "search"):
                q = "trashed=false"
                query = str(params.get("query") or "").strip().replace("'", "")
                if query:
                    q += f" and name contains '{query}'"
                r = await client.get(f"{DRIVE_BASE}/files", headers=headers, params={"q": q, "pageSize": 15, "fields": "files(id,name,mimeType,modifiedTime)"})
                if r.status_code != 200:
                    _c, msg, _u = parse_google_api_error("drive", r.status_code, r.text)
                    return {"ok": False, "error": msg}
                return {"ok": True, "files": (r.json() or {}).get("files") or []}
        return {"ok": False, "error": f"Unsupported Drive/Docs action: {action}"}

    # ---------------- Google Tasks ----------------
    async def google_tasks_tool(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        action = str(params.get("action") or "list").lower().strip()
        tok = await google_account.get_valid_access_token("google_tasks")
        if not tok:
            return {"ok": False, "error": "Google Tasks is not connected."}
        headers = {"Authorization": f"Bearer {tok}"}
        async with httpx.AsyncClient(timeout=10.0) as client:
            if action == "create":
                title = str(params.get("title") or "").strip()
                if not title:
                    return {"ok": False, "error": "Task title is required."}
                body: dict[str, Any] = {"title": title}
                if params.get("due"):
                    body["due"] = str(params["due"])
                r = await client.post(f"{TASKS_BASE}/lists/@me/tasks", headers=headers, json=body)
                if r.status_code in (200, 201):
                    return {"ok": True, "action": "create", "task": r.json()}
                _c, msg, _u = parse_google_api_error("google_tasks", r.status_code, r.text)
                return {"ok": False, "error": msg}
            r = await client.get(f"{TASKS_BASE}/lists/@me/tasks", headers=headers, params={"maxResults": 20})
            if r.status_code != 200:
                _c, msg, _u = parse_google_api_error("google_tasks", r.status_code, r.text)
                return {"ok": False, "error": msg}
            return {"ok": True, "action": "list", "tasks": (r.json() or {}).get("items") or []}

    # ---------------- Microsoft Outlook ----------------
    async def outlook_tool(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        action = str(params.get("action") or "list_mail").lower().strip()
        if not microsoft_account.get_status().get("connected"):
            return {"ok": False, "error": "Microsoft Outlook is not connected yet."}
        if action in ("list_mail", "search_mail", "read_mail"):
            msgs = await microsoft_account.list_messages(str(params.get("query") or ""), int(params.get("limit") or 10))
            return {"ok": True, "action": action, "messages": msgs}
        if action in ("list_calendar", "calendar"):
            evs = await microsoft_account.list_calendar_events()
            return {"ok": True, "action": action, "events": evs}
        if action in ("send_mail", "send"):
            to_addr = str(params.get("to") or "").strip()
            subject = str(params.get("subject") or "").strip()
            body = str(params.get("body") or "").strip()
            if not to_addr or "@" not in to_addr:
                return {"ok": False, "needs_clarification": True, "error": "Provide a valid recipient email address."}
            if not body:
                return {"ok": False, "needs_clarification": True, "error": "Provide the email message text."}
            return await microsoft_account.send_mail(to_email=to_addr, subject=subject or "(no subject)", body=body)
        return {"ok": False, "error": f"Unsupported Outlook action: {action}"}

    # ---------------- Obsidian Local Vault ----------------
    async def obsidian_tool(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        action = str(params.get("action") or "list").lower().strip()
        pref = db.fetch_one("SELECT obsidian_vault_path FROM users_preferences WHERE id = 'default'") or {}
        vault = str(pref.get("obsidian_vault_path") or "").strip()
        if not vault or not Path(vault).is_dir():
            return {"ok": False, "error": "Obsidian vault folder is not configured on the Apps page."}
        root = Path(vault).resolve()
        if action in ("list", "search"):
            q = str(params.get("query") or "").lower().strip()
            hits = []
            for p in root.rglob("*.md"):
                rel = str(p.relative_to(root))
                if not q or q in rel.lower() or q in p.read_text(encoding="utf-8", errors="ignore").lower():
                    hits.append(rel)
                if len(hits) >= 25:
                    break
            return {"ok": True, "notes": hits}
        if action == "read":
            rel = str(params.get("note") or "").strip()
            target = (root / rel).resolve()
            if not str(target).startswith(str(root)) or not target.is_file():
                return {"ok": False, "error": "Obsidian note not found."}
            return {"ok": True, "note": rel, "content": target.read_text(encoding="utf-8", errors="ignore")[:8000]}
        if action in ("write", "append"):
            title = str(params.get("title") or "MONDAY Note").strip().replace("/", "-")
            if not title.endswith(".md"):
                title += ".md"
            target = (root / title).resolve()
            if not str(target).startswith(str(root)):
                return {"ok": False, "error": "Invalid note path."}
            content = str(params.get("content") or "")
            if action == "append" and target.exists():
                target.write_text(target.read_text(encoding="utf-8", errors="ignore") + "\n" + content, encoding="utf-8")
            else:
                target.write_text(content, encoding="utf-8")
            return {"ok": True, "path": str(target)}
        return {"ok": False, "error": f"Unsupported Obsidian action: {action}"}

    # ---------------- Coding CLI (Claude Code / Codex) ----------------
    async def coding_cli_tool(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        cli_id = str(params.get("cli") or "claude_code").lower().strip()
        if cli_id in ("claude", "claude-code"):
            cli_id = "claude_code"
        prompt = str(params.get("prompt") or "").strip()
        if not prompt:
            return {"ok": False, "error": "Provide a coding prompt for the CLI."}
        return await connector_hub.run_cli_prompt(cli_id, prompt, timeout_sec=int(params.get("timeout_sec") or 90))

    # ---------------- Grok xAI ----------------
    async def grok_tool(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        key = (read_secret("grok/api_key") or "").strip()
        if not key:
            return {"ok": False, "error": "Grok API key is not configured on the Apps page."}
        prompt = str(params.get("prompt") or "").strip()
        if not prompt:
            return {"ok": False, "error": "Prompt is empty."}
        async with httpx.AsyncClient(timeout=20.0) as client:
            r = await client.post(
                "https://api.x.ai/v1/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json={"model": "grok-2-latest", "messages": [{"role": "user", "content": prompt}]},
            )
            if r.status_code != 200:
                return {"ok": False, "error": f"Grok API returned HTTP {r.status_code}."}
            data = r.json() or {}
            msg = (((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "")
            return {"ok": True, "reply": msg}

    async def verify_ok(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        return {"verified": bool(result.get("ok", True)), **result}

    return [
        ToolDefinition(
            name="connectors.gmail",
            category="connectors",
            description="Read, search, draft, or send emails via connected Gmail (send always requires confirmation).",
            supported_operations=["list", "read", "search", "draft", "send"],
            keywords=["gmail", "email", "mail", "inbox", "send email", "draft email"],
            input_schema={"type": "object", "properties": {"action": {"type": "string"}, "query": {"type": "string"}, "to": {"type": "string"}, "subject": {"type": "string"}, "body": {"type": "string"}}},
            output_schema={"type": "object"},
            required_permissions=[],
            supported_platforms=["windows"],
            risk_level="medium",
            timeout_sec=15,
            cancellation_behavior="instant",
            verification_method="Verify Gmail REST response",
            retry_policy={"max_retries": 0},
            handler=gmail_tool,
            verifier=verify_ok,
        ),
        ToolDefinition(
            name="connectors.drive_docs",
            category="connectors",
            description="List/search files in connected Google Drive and read Google Docs documents.",
            supported_operations=["list", "search", "read_doc"],
            keywords=["google drive", "drive", "google docs", "docs", "document"],
            input_schema={"type": "object", "properties": {"action": {"type": "string"}, "query": {"type": "string"}, "document_id": {"type": "string"}}},
            output_schema={"type": "object"},
            required_permissions=[],
            supported_platforms=["windows"],
            risk_level="low",
            timeout_sec=15,
            cancellation_behavior="instant",
            verification_method="Verify Drive/Docs REST response",
            retry_policy={"max_retries": 0},
            handler=drive_docs_tool,
            verifier=verify_ok,
        ),
        ToolDefinition(
            name="connectors.google_tasks",
            category="connectors",
            description="List or create tasks in connected Google Tasks.",
            supported_operations=["list", "create"],
            keywords=["google tasks", "gtasks"],
            input_schema={"type": "object", "properties": {"action": {"type": "string"}, "title": {"type": "string"}, "due": {"type": "string"}}},
            output_schema={"type": "object"},
            required_permissions=[],
            supported_platforms=["windows"],
            risk_level="low",
            timeout_sec=12,
            cancellation_behavior="instant",
            verification_method="Verify Google Tasks API response",
            retry_policy={"max_retries": 0},
            handler=google_tasks_tool,
            verifier=verify_ok,
        ),
        ToolDefinition(
            name="connectors.outlook",
            category="connectors",
            description="Read Microsoft Outlook inbox, calendar, or send email via Microsoft Graph (send requires confirmation).",
            supported_operations=["list_mail", "list_calendar", "send_mail"],
            keywords=["outlook", "microsoft 365", "office mail", "outlook calendar"],
            input_schema={"type": "object", "properties": {"action": {"type": "string"}, "query": {"type": "string"}, "to": {"type": "string"}, "subject": {"type": "string"}, "body": {"type": "string"}}},
            output_schema={"type": "object"},
            required_permissions=[],
            supported_platforms=["windows"],
            risk_level="medium",
            timeout_sec=15,
            cancellation_behavior="instant",
            verification_method="Verify Microsoft Graph response",
            retry_policy={"max_retries": 0},
            handler=outlook_tool,
            verifier=verify_ok,
        ),
        ToolDefinition(
            name="connectors.obsidian",
            category="connectors",
            description="Search, read, or write entries inside your Obsidian vault folder.",
            supported_operations=["list", "search", "read", "write", "append"],
            keywords=["obsidian", "obsidian vault"],
            input_schema={"type": "object", "properties": {"action": {"type": "string"}, "query": {"type": "string"}, "note": {"type": "string"}, "title": {"type": "string"}, "content": {"type": "string"}}},
            output_schema={"type": "object"},
            required_permissions=[],
            supported_platforms=["windows"],
            risk_level="medium",
            timeout_sec=12,
            cancellation_behavior="instant",
            verification_method="Verify Obsidian vault entry",
            retry_policy={"max_retries": 0},
            handler=obsidian_tool,
            verifier=verify_ok,
        ),
        ToolDefinition(
            name="connectors.coding_cli",
            category="connectors",
            description="Run a non-interactive task in Claude Code or Codex CLI (requires confirmation).",
            supported_operations=["run"],
            keywords=["ask claude", "ask codex", "claude code", "codex"],
            input_schema={"type": "object", "properties": {"cli": {"type": "string"}, "prompt": {"type": "string"}}},
            output_schema={"type": "object"},
            required_permissions=["desktop.exec"],
            supported_platforms=["windows"],
            risk_level="high",
            timeout_sec=95,
            cancellation_behavior="kill_process",
            verification_method="Verify CLI exit code",
            retry_policy={"max_retries": 0},
            handler=coding_cli_tool,
            verifier=verify_ok,
        ),
        ToolDefinition(
            name="connectors.grok",
            category="connectors",
            description="Query xAI Grok API using the user's configured Grok key.",
            supported_operations=["ask"],
            keywords=["ask grok", "grok", "xai"],
            input_schema={"type": "object", "properties": {"prompt": {"type": "string"}}},
            output_schema={"type": "object"},
            required_permissions=[],
            supported_platforms=["windows"],
            risk_level="low",
            timeout_sec=25,
            cancellation_behavior="instant",
            verification_method="Verify Grok API reply",
            retry_policy={"max_retries": 0},
            handler=grok_tool,
            verifier=verify_ok,
        ),
    ]
