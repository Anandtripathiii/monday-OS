from __future__ import annotations

import asyncio
import http.server
import json
import os
import secrets
import shutil
import subprocess
import threading
import time
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any

import httpx

from app.auth.google_account import GoogleAccountService, canonical_google_app_id
from app.auth.google_signin import _redact_text, generate_pkce_pair
from app.auth.microsoft_account import MicrosoftAccountService
from app.core.cred_store import delete_secret, read_json_secret, read_secret, store_json_secret, store_secret
from app.core.events import EventBus
from app.db.database import Database, utc_now_iso

COMPOSIO_BASE = "https://backend.composio.dev/api/v3.1"

DIRECT_PKCE_PROVIDERS: dict[str, dict[str, Any]] = {
    "slack": {
        "auth_url": "https://slack.com/oauth/v2/authorize",
        "token_url": "https://slack.com/api/oauth.v2.access",
        "scopes": "channels:read chat:write users:read",
        "test_url": "https://slack.com/api/auth.test",
        "create_url": "https://api.slack.com/apps",
        "steps": [
            "Open Slack API Apps > Create New App > From scratch.",
            "Under OAuth & Permissions, add the Redirect URL shown above.",
            "Add Bot/User scopes (channels:read, chat:write, users:read) and copy Client ID + Client Secret into MONDAY.",
        ],
    },
    "spotify": {
        "auth_url": "https://accounts.spotify.com/authorize",
        "token_url": "https://accounts.spotify.com/api/token",
        "scopes": "user-read-playback-state user-modify-playback-state user-read-currently-playing user-read-email",
        "test_url": "https://api.spotify.com/v1/me",
        "create_url": "https://developer.spotify.com/dashboard",
        "steps": [
            "Open Spotify Developer Dashboard > Create app.",
            "Add the loopback Redirect URI shown above under Redirect URIs.",
            "Paste the Client ID (PKCE works without secret, or paste Client Secret optionally) into MONDAY.",
        ],
    },
    "notion": {
        "auth_url": "https://api.notion.com/v1/oauth/authorize",
        "token_url": "https://api.notion.com/v1/oauth/token",
        "scopes": "",
        "test_url": "https://api.notion.com/v1/users/me",
        "create_url": "https://www.notion.so/profile/integrations",
        "steps": [
            "Open Notion My Integrations > New integration (Public for OAuth, or Internal Integration Token).",
            "Add the Redirect URI shown above, then copy OAuth Client ID + Secret (or paste an Internal Integration Secret under Token).",
        ],
    },
    "linear": {
        "auth_url": "https://linear.app/oauth/authorize",
        "token_url": "https://api.linear.app/oauth/token",
        "scopes": "read,write,issues:create",
        "test_url": "https://api.linear.app/graphql",
        "create_url": "https://linear.app/settings/api",
        "steps": [
            "Open Linear Settings > API > OAuth applications > Create new.",
            "Add the Redirect URI shown above, then copy Client ID + Client Secret into MONDAY.",
        ],
    },
    "jira": {
        "auth_url": "https://auth.atlassian.com/authorize",
        "token_url": "https://auth.atlassian.com/oauth/token",
        "scopes": "read:jira-work write:jira-work read:me offline_access",
        "test_url": "https://api.atlassian.com/oauth/token/accessible-resources",
        "create_url": "https://developer.atlassian.com/console/myapps/",
        "steps": [
            "Open Atlassian Developer Console > Create > OAuth 2.0 integration.",
            "Enable Jira API scopes (read:jira-work, write:jira-work) and add the Redirect URI shown above.",
        ],
    },
    "x": {
        "auth_url": "https://twitter.com/i/oauth2/authorize",
        "token_url": "https://api.twitter.com/2/oauth2/token",
        "scopes": "tweet.read tweet.write users.read offline.access",
        "test_url": "https://api.x.com/2/users/me",
        "create_url": "https://developer.x.com/en/portal/dashboard",
        "steps": [
            "Open X Developer Portal > Project & App > User authentication settings (OAuth 2.0).",
            "Select Native App, add the Redirect URI shown above, then paste Client ID into MONDAY.",
        ],
    },
    "canvas": {
        "auth_url": "",
        "token_url": "",
        "scopes": "url:GET|/api/v1/courses url:GET|/api/v1/users/self/todo",
        "test_url": "",
        "create_url": "https://canvas.instructure.com/doc/api/file.oauth.html",
        "steps": [
            "Enter your institution Canvas base URL (e.g. https://canvas.instructure.com).",
            "Either paste a Canvas Personal Access Token (Account > Settings > + New Access Token) or your OAuth Developer Key Client ID + Secret.",
        ],
    },
}

MANAGED_COMPOSIO_SLUGS: dict[str, str] = {
    "slack": "slack",
    "spotify": "spotify",
    "notion": "notion",
    "linear": "linear",
    "jira": "jira",
    "x": "twitter",
    "outlook": "outlook",
}


class ConnectorHubService:
    """Unified live status, setup, OAuth/API-key/CLI/local connection and test service for all MONDAY Apps."""

    def __init__(
        self,
        *,
        db: Database,
        event_bus: EventBus,
        repo_root: Path,
        google_account: GoogleAccountService,
        microsoft_account: MicrosoftAccountService,
    ) -> None:
        self.db = db
        self.event_bus = event_bus
        self.repo_root = Path(repo_root)
        self.google_account = google_account
        self.microsoft_account = microsoft_account
        self._logs: dict[str, list[dict[str, str]]] = {}
        self._active_pkce: dict[str, Any] = {}
        self._cli_procs: dict[str, Any] = {}
        self._loop: Any = None

    def set_event_loop(self, loop: Any) -> None:
        self._loop = loop

    def _log(self, app_id: str, level: str, msg: str) -> None:
        entries = self._logs.setdefault(app_id, [])
        entries.append({"ts": utc_now_iso(), "level": level, "message": _redact_text(msg)})
        if len(entries) > 40:
            del entries[: len(entries) - 40]

    def _config_path(self) -> Path:
        env_path = os.getenv("MONDAY_CONNECTORS_CONFIG")
        if env_path:
            return Path(env_path)
        return self.repo_root / "connectors" / "connectors.config.json"

    def _read_config(self) -> dict[str, Any]:
        p = self._config_path()
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except Exception:
                pass
        return {}

    def _write_config(self, cfg: dict[str, Any]) -> None:
        p = self._config_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(cfg, indent=2), encoding="utf-8")

    # ---- Composio API Key & toolkit discovery ----
    def get_composio_status(self) -> dict[str, Any]:
        key = (read_secret("composio/project") or "").strip()
        cfg = self._read_config()
        comp_cfg = cfg.get("composio") if isinstance(cfg.get("composio"), dict) else {}
        return {
            "has_key": bool(key),
            "auth_configs": comp_cfg.get("auth_configs") if isinstance(comp_cfg.get("auth_configs"), dict) else {},
            "create_url": "https://app.composio.dev/settings",
            "pricing_note": "Composio offers a free developer tier (20k tool calls/month); paid tiers scale with higher execution volume.",
            "steps": [
                "Open https://app.composio.dev and create a free account.",
                "Go to Project Settings > API Keys and create/copy a project API key.",
                "Paste the key here (saved securely in Windows Credential Manager).",
            ],
        }

    def save_composio_key(self, api_key: str, *, auth_configs: dict[str, str] | None = None) -> dict[str, Any]:
        if api_key is not None:
            k = api_key.strip()
            if k:
                store_secret("composio/project", k, username="composio")
            else:
                delete_secret("composio/project")
        if auth_configs is not None:
            cfg = self._read_config()
            comp = cfg.get("composio") if isinstance(cfg.get("composio"), dict) else {}
            existing_ac = comp.get("auth_configs") if isinstance(comp.get("auth_configs"), dict) else {}
            for app_k, ac_val in auth_configs.items():
                if ac_val and ac_val.strip():
                    existing_ac[app_k] = ac_val.strip()
            comp["auth_configs"] = existing_ac
            cfg["composio"] = comp
            self._write_config(cfg)
        return self.get_composio_status()

    def _resolve_composio_auth_config(self, app_id: str) -> str:
        env_val = (os.getenv(f"MONDAY_COMPOSIO_{app_id.upper()}_AUTH_CONFIG") or "").strip()
        if env_val:
            return env_val
        cfg = self._read_config()
        comp = cfg.get("composio") if isinstance(cfg.get("composio"), dict) else {}
        ac_map = comp.get("auth_configs") if isinstance(comp.get("auth_configs"), dict) else {}
        if ac_map.get(app_id):
            return str(ac_map[app_id]).strip()
        key = (read_secret("composio/project") or "").strip()
        slug = MANAGED_COMPOSIO_SLUGS.get(app_id)
        if key and slug:
            try:
                r = httpx.get(
                    f"{COMPOSIO_BASE}/auth_configs",
                    headers={"x-api-key": key},
                    params={"toolkit_slug": slug, "limit": 5},
                    timeout=8.0,
                )
                if r.status_code == 200:
                    items = (r.json() or {}).get("items") or []
                    if items and items[0].get("id"):
                        ac_id = str(items[0]["id"])
                        ac_map[app_id] = ac_id
                        comp["auth_configs"] = ac_map
                        cfg["composio"] = comp
                        self._write_config(cfg)
                        return ac_id
            except Exception:
                pass
        return ""

    def start_composio_link(self, app_id: str) -> dict[str, Any]:
        key = (read_secret("composio/project") or "").strip()
        if not key:
            return {"ok": False, "error": "Save your Composio API key in Settings > Advanced > Connectors first."}
        ac_id = self._resolve_composio_auth_config(app_id)
        if not ac_id:
            return {
                "ok": False,
                "error": f"No Composio Auth Config found for {app_id}. Enable the toolkit in app.composio.dev > Auth Configs or paste its Auth Config ID.",
            }
        prof = self.db.get_active_account()
        user_id = str((prof or {}).get("sub") or read_secret("composio/user") or "default")
        body: dict[str, Any] = {"auth_config_id": ac_id, "user_id": user_id}
        if prof and prof.get("email") and app_id in ("gmail", "calendar", "drive", "docs", "google_tasks"):
            body["login_hint"] = str(prof["email"])
        try:
            resp = httpx.post(f"{COMPOSIO_BASE}/connected_accounts/link", headers={"x-api-key": key}, json=body, timeout=10.0)
            if resp.status_code >= 400:
                self._log(app_id, "error", f"Composio link HTTP {resp.status_code}: {resp.text[:160]}")
                return {"ok": False, "error": f"Composio returned HTTP {resp.status_code}."}
            data = resp.json() or {}
            url = str(data.get("redirect_url") or "")
            acc_id = str(data.get("connected_account_id") or "")
            if not url or not acc_id:
                return {"ok": False, "error": "Composio returned an incomplete Connect Link response."}
            store_secret(f"composio/account/{app_id}", acc_id, username=user_id)
            self._log(app_id, "info", f"Opened Composio Connect Link for {app_id}.")
            if not os.getenv("PYTEST_CURRENT_TEST") and os.getenv("MONDAY_DISABLE_BROWSER_OPEN") != "1":
                webbrowser.open(url)
            return {"ok": True, "status": "pending", "redirect_url": url, "connected_account_id": acc_id}
        except Exception as exc:
            msg = f"Unable to reach Composio: {_redact_text(str(exc))}"
            self._log(app_id, "error", msg)
            return {"ok": False, "error": msg}

    def check_composio_status(self, app_id: str) -> dict[str, Any]:
        key = (read_secret("composio/project") or "").strip()
        acc_id = (read_secret(f"composio/account/{app_id}") or "").strip()
        if not key:
            return {"status": "needs_key", "connected": False, "summary": "Composio API key missing"}
        if not acc_id:
            return {"status": "not_started", "connected": False, "summary": "Not connected"}
        try:
            resp = httpx.get(f"{COMPOSIO_BASE}/connected_accounts/{acc_id}", headers={"x-api-key": key}, timeout=8.0)
            if resp.status_code >= 400:
                return {"status": "error", "connected": False, "summary": f"Composio HTTP {resp.status_code}"}
            data = resp.json() or {}
            st = str(data.get("status") or "").upper()
            meta = data.get("member") or data.get("data") or {}
            label = str((meta.get("email") or meta.get("name") or acc_id) if isinstance(meta, dict) else acc_id)
            if st == "ACTIVE" and not data.get("is_disabled"):
                self.db.execute("UPDATE app_integrations SET connected = 1, updated_at = ? WHERE id = ?", (utc_now_iso(), app_id))
                self._log(app_id, "ok", f"Composio connected as {label}.")
                return {"status": "active", "connected": True, "account_label": label, "summary": f"Connected as {label}"}
            if st in ("INITIALIZING", "INITIATED"):
                return {"status": "pending", "connected": False, "summary": "Waiting for browser authorization"}
            return {"status": "retryable", "connected": False, "summary": f"Composio status: {st or 'inactive'}"}
        except Exception as exc:
            return {"status": "error", "connected": False, "summary": _redact_text(str(exc))}

    # ---- Direct PKCE + API keys + Obsidian + CLI ----
    def _save_direct_app_config(self, app_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        cfg = self._read_config()
        direct = cfg.get("direct_apps") if isinstance(cfg.get("direct_apps"), dict) else {}
        entry = direct.get(app_id) if isinstance(direct.get(app_id), dict) else {}
        for k in ("client_id", "base_url"):
            if k in payload and payload[k] is not None:
                entry[k] = str(payload[k]).strip()
        direct[app_id] = entry
        cfg["direct_apps"] = direct
        self._write_config(cfg)
        if payload.get("client_secret"):
            store_secret(f"{app_id}/client_secret", str(payload["client_secret"]).strip(), username=app_id)
        if payload.get("access_token"):
            tok_doc = read_json_secret(f"{app_id}/tokens") or {}
            tok_doc["access_token"] = str(payload["access_token"]).strip()
            tok_doc["updated_at"] = utc_now_iso()
            store_json_secret(f"{app_id}/tokens", tok_doc, username=app_id)
            self.db.execute("UPDATE app_integrations SET connected = 1, updated_at = ? WHERE id = ?", (utc_now_iso(), app_id))
        self._log(app_id, "info", f"Saved {app_id} configuration.")
        return self.get_connector_detail(app_id)

    def start_direct_pkce(self, app_id: str) -> dict[str, Any]:
        spec = DIRECT_PKCE_PROVIDERS.get(app_id)
        if not spec:
            return {"started": False, "error": f"Direct PKCE is not configured for {app_id}."}
        cfg = self._read_config().get("direct_apps", {}).get(app_id, {})
        cid = str(cfg.get("client_id") or "").strip()
        csec = str(read_secret(f"{app_id}/client_secret") or "").strip()
        base_url = str(cfg.get("base_url") or "https://canvas.instructure.com").rstrip("/")
        if not cid:
            return {"started": False, "error": f"Save {app_id} Client ID first."}

        auth_url_base = f"{base_url}/login/oauth2/auth" if app_id == "canvas" else spec["auth_url"]
        token_url = f"{base_url}/login/oauth2/token" if app_id == "canvas" else spec["token_url"]
        verifier, challenge = generate_pkce_pair()
        state = secrets.token_urlsafe(20)
        svc = self

        class _DirectCb(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                parsed = urllib.parse.urlparse(self.path)
                if parsed.path != "/callback":
                    self.send_error(404)
                    return
                qs = urllib.parse.parse_qs(parsed.query)
                if (qs.get("state") or [""])[0] != state or "error" in qs:
                    self._reply(400, "Authorization cancelled or invalid state. Return to MONDAY.")
                    svc._log(app_id, "error", "OAuth callback failed or was denied.")
                    threading.Thread(target=self.server.shutdown, daemon=True).start()
                    return
                code = (qs.get("code") or [""])[0]
                redir = f"http://127.0.0.1:{self.server.server_port}/callback"
                ok = svc._exchange_direct_code(app_id=app_id, token_url=token_url, code=code, verifier=verifier, redirect_uri=redir, client_id=cid, client_secret=csec)
                self._reply(200 if ok else 400, "Connected. Return to MONDAY." if ok else "Token exchange failed. Return to MONDAY.")
                threading.Thread(target=self.server.shutdown, daemon=True).start()

            def _reply(self, code_num: int, msg: str) -> None:
                body = msg.encode("utf-8")
                self.send_response(code_num)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args: Any) -> None:
                return

        server = http.server.HTTPServer(("127.0.0.1", 0), _DirectCb)
        redirect_uri = f"http://127.0.0.1:{server.server_port}/callback"
        params = {
            "client_id": cid,
            "response_type": "code",
            "redirect_uri": redirect_uri,
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        if spec["scopes"]:
            params["scope"] = spec["scopes"]
        url = f"{auth_url_base}?{urllib.parse.urlencode(params)}"
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self._log(app_id, "info", f"Started direct PKCE OAuth for {app_id}.")
        if not os.getenv("PYTEST_CURRENT_TEST") and os.getenv("MONDAY_DISABLE_BROWSER_OPEN") != "1":
            webbrowser.open(url)
        return {"started": True, "auth_url": url, "redirect_uri": redirect_uri}

    def _exchange_direct_code(self, *, app_id: str, token_url: str, code: str, verifier: str, redirect_uri: str, client_id: str, client_secret: str) -> bool:
        try:
            payload = {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
                "client_id": client_id,
                "code_verifier": verifier,
            }
            if client_secret:
                payload["client_secret"] = client_secret
            resp = httpx.post(token_url, data=payload, timeout=12.0)
            data = resp.json() if resp.status_code < 500 else {}
            tok = str(data.get("access_token") or "")
            if not tok:
                self._log(app_id, "error", f"Token exchange failed (HTTP {resp.status_code}).")
                return False
            store_json_secret(
                f"{app_id}/tokens",
                {
                    "access_token": tok,
                    "refresh_token": str(data.get("refresh_token") or ""),
                    "expires_at": int(time.time()) + int(data.get("expires_in") or 3600),
                    "updated_at": utc_now_iso(),
                },
                username=app_id,
            )
            self.db.execute("UPDATE app_integrations SET connected = 1, updated_at = ? WHERE id = ?", (utc_now_iso(), app_id))
            self._log(app_id, "ok", f"{app_id} authorized via PKCE.")
            return True
        except Exception as exc:
            self._log(app_id, "error", f"Token exchange error: {_redact_text(str(exc))}")
            return False

    def check_cli_installation(self, app_id: str) -> dict[str, Any]:
        exe = "claude" if app_id == "claude_code" else "codex"
        bin_path = shutil.which(exe)
        if not bin_path:
            return {
                "installed": False,
                "version": "",
                "exe_path": "",
                "summary": f"{exe} CLI is not installed on your PATH.",
            }
        version_text = ""
        try:
            proc = subprocess.run(
                [bin_path, "--version"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=5.0,
            )
            version_text = (proc.stdout or proc.stderr or "").strip().splitlines()[0] if (proc.stdout or proc.stderr) else ""
        except Exception as exc:
            version_text = ""
            self._log(app_id, "info", f"Version check note: {_redact_text(str(exc))}")
        summary = f"Installed ({version_text or 'version detected'}) at {bin_path}"
        self._log(app_id, "ok", summary)
        return {
            "installed": True,
            "version": version_text,
            "exe_path": bin_path,
            "summary": summary,
        }

    def check_cli_signin(self, app_id: str) -> dict[str, Any]:
        exe = "claude" if app_id == "claude_code" else "codex"
        inst = self.check_cli_installation(app_id)
        if not inst["installed"]:
            return {
                "installed": False,
                "logged_in": False,
                "state": "needs_setup",
                "summary": inst["summary"],
                "exe_path": "",
                "version": "",
            }
        bin_path = inst["exe_path"]
        args = [bin_path, "auth", "status", "--text"] if exe == "claude" else [bin_path, "login", "status"]
        try:
            proc = subprocess.run(
                args,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=8.0,
            )
            out = (proc.stdout or proc.stderr or "").strip()
            low = out.lower()
            logged_in = proc.returncode == 0 and (
                "logged in" in low or "authenticated" in low or "active" in low or "signed in" in low or "not logged" not in low
            )
            if "not logged" in low or "unauthenticated" in low or "login required" in low or "logged out" in low:
                logged_in = False
            if logged_in:
                self.db.execute("UPDATE app_integrations SET connected = 1, updated_at = ? WHERE id = ?", (utc_now_iso(), app_id))
                summary = f"Signed in ({out.splitlines()[0][:100]})" if out else f"{exe} is signed in and ready"
                self._log(app_id, "ok", summary)
                return {
                    "installed": True,
                    "logged_in": True,
                    "state": "connected",
                    "summary": summary,
                    "exe_path": bin_path,
                    "version": inst["version"],
                    "detail": out[:300],
                }
            summary = f"{exe} is installed, but not signed in yet. Click Log in."
            self._log(app_id, "info", summary)
            return {
                "installed": True,
                "logged_in": False,
                "state": "needs_setup",
                "summary": summary,
                "exe_path": bin_path,
                "version": inst["version"],
                "detail": out[:300],
            }
        except Exception as exc:
            summary = f"Installed at {bin_path}; sign-in check could not complete ({_redact_text(str(exc))})"
            self._log(app_id, "error", summary)
            return {
                "installed": True,
                "logged_in": False,
                "state": "needs_setup",
                "summary": summary,
                "exe_path": bin_path,
                "version": inst["version"],
            }

    def _check_cli(self, app_id: str) -> dict[str, Any]:
        return self.check_cli_signin(app_id)

    def start_cli_login(self, app_id: str) -> dict[str, Any]:
        exe = "claude" if app_id == "claude_code" else "codex"
        bin_path = shutil.which(exe)
        if not bin_path:
            return {"started": False, "error": f"Install {exe} CLI first so it is on your Windows PATH."}
        cmd = f"{exe} auth login" if exe == "claude" else f"{exe} login"
        if not os.getenv("PYTEST_CURRENT_TEST") and os.getenv("MONDAY_DISABLE_BROWSER_OPEN") != "1":
            subprocess.Popen(["cmd", "/c", "start", "", "cmd", "/k", cmd], shell=False)
        self._log(app_id, "info", f"Launched terminal login `{cmd}`.")
        return {"started": True, "command": cmd}

    async def run_cli_prompt(self, app_id: str, prompt: str, *, timeout_sec: int = 90) -> dict[str, Any]:
        exe = "claude" if app_id == "claude_code" else "codex"
        bin_path = shutil.which(exe)
        if not bin_path:
            return {"ok": False, "error": f"{exe} CLI is not installed."}
        args = [bin_path, "-p", prompt] if exe == "claude" else [bin_path, "exec", prompt]
        await self.event_bus.emit("cli_task_progress", {"app_id": app_id, "status": "running", "line": f"Running {exe} task..."})
        try:
            proc = await asyncio.create_subprocess_exec(
                *args,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            self._cli_procs[app_id] = proc
            stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout_sec)
            self._cli_procs.pop(app_id, None)
            out = (stdout_b or b"").decode("utf-8", errors="ignore").strip()
            err = (stderr_b or b"").decode("utf-8", errors="ignore").strip()
            ok = proc.returncode == 0 and bool(out or not err)
            if ok:
                self.db.execute("UPDATE app_integrations SET connected = 1, updated_at = ? WHERE id = ?", (utc_now_iso(), app_id))
            self._log(app_id, "ok" if ok else "error", (out or err or f"Exit {proc.returncode}")[:200])
            await self.event_bus.emit("cli_task_progress", {"app_id": app_id, "status": "completed" if ok else "error", "line": (out or err)[:200]})
            return {"ok": ok, "returncode": proc.returncode, "output": out[:4000], "error": err[:1000]}
        except asyncio.TimeoutError:
            proc = self._cli_procs.pop(app_id, None)
            if proc:
                proc.kill()
            msg = f"{exe} timed out after {timeout_sec}s."
            self._log(app_id, "error", msg)
            return {"ok": False, "error": msg}

    async def run_cli_test_task(self, app_id: str) -> dict[str, Any]:
        return await self.run_cli_prompt(app_id, "Answer with only the number: what is 2+2?", timeout_sec=35)

    def stop_cli_prompt(self, app_id: str) -> dict[str, Any]:
        proc = self._cli_procs.pop(app_id, None)
        if proc:
            try:
                proc.kill()
                self._log(app_id, "info", f"Stopped running {app_id} task.")
                return {"stopped": True}
            except Exception:
                pass
        return {"stopped": False}

    def _check_obsidian(self) -> dict[str, Any]:
        pref = self.db.fetch_one("SELECT obsidian_vault_path FROM users_preferences WHERE id = 'default'") or {}
        vault = str(pref.get("obsidian_vault_path") or "").strip()
        if not vault:
            return {"state": "needs_setup", "connected": False, "vault_path": "", "note_count": 0, "summary": "Select your local Obsidian vault folder."}
        vp = Path(vault)
        if not vp.exists() or not vp.is_dir():
            return {"state": "error", "connected": False, "vault_path": vault, "note_count": 0, "summary": f"Folder not found: {vault}"}
        md_count = sum(1 for _ in vp.rglob("*.md"))
        self.db.execute("UPDATE app_integrations SET connected = 1, updated_at = ? WHERE id = 'obsidian'", (utc_now_iso(),))
        return {"state": "connected", "connected": True, "vault_path": str(vp), "note_count": md_count, "summary": f"Vault connected ({md_count} Markdown note(s))"}

    def save_obsidian_vault(self, vault_path: str) -> dict[str, Any]:
        vp = vault_path.strip()
        self.db.execute("UPDATE users_preferences SET obsidian_vault_path = ?, updated_at = ? WHERE id = 'default'", (vp, utc_now_iso()))
        res = self._check_obsidian()
        self._log("obsidian", "ok" if res["connected"] else "error", res["summary"])
        return self.get_connector_detail("obsidian")

    # ---- Unified Detail & Test API ----
    def _api_key_secret_name(self, app_id: str) -> str:
        return "manus/api-key" if app_id == "manus" else f"{app_id}/api_key"

    def save_api_key(self, app_id: str, api_key: str) -> dict[str, Any]:
        sec_key = self._api_key_secret_name(app_id)
        k = api_key.strip()
        if k:
            store_secret(sec_key, k, username=app_id)
            self._log(app_id, "info", f"Saved {app_id} key in Windows Credential Manager.")
        else:
            delete_secret(sec_key)
            self.db.execute("UPDATE app_integrations SET connected = 0, updated_at = ? WHERE id = ?", (utc_now_iso(), app_id))
            self._log(app_id, "info", f"Removed {app_id} key.")
        return self.test_connector_sync(app_id)

    def test_connector_sync(self, app_id: str) -> dict[str, Any]:
        aid = (app_id or "").strip().lower()
        if aid in ("gmail", "calendar", "google_calendar", "drive", "docs", "google_tasks"):
            return self.google_account.test_app_sync(canonical_google_app_id(aid))
        if aid == "outlook":
            ms = self.microsoft_account.test_connection_sync()
            if ms.get("ok"):
                return ms
            comp = self.check_composio_status("outlook")
            return comp if comp.get("connected") else {"ok": False, **ms}
        if aid == "obsidian":
            obs = self._check_obsidian()
            self._log("obsidian", "ok" if obs["connected"] else "error", obs["summary"])
            return {"ok": obs["connected"], "message": obs["summary"], **obs}
        if aid in ("claude_code", "codex"):
            st = self._check_cli(aid)
            self._log(aid, "ok" if st["logged_in"] else "info", st["summary"])
            return {"ok": bool(st["logged_in"]), "message": st["summary"], **st}
        if aid == "grok":
            key = (read_secret("grok/api_key") or "").strip()
            if not key:
                return {"ok": False, "code": "needs_key", "message": "Paste your xAI Grok API key first (console.x.ai)."}
            try:
                r = httpx.get("https://api.x.ai/v1/models", headers={"Authorization": f"Bearer {key}"}, timeout=8.0)
                if r.status_code == 200:
                    self.db.execute("UPDATE app_integrations SET connected = 1, updated_at = ? WHERE id = 'grok'", (utc_now_iso(),))
                    self._log("grok", "ok", "xAI Grok API verified.")
                    return {"ok": True, "message": "xAI Grok API verified."}
                self.db.execute("UPDATE app_integrations SET connected = 0, updated_at = ? WHERE id = 'grok'", (utc_now_iso(),))
                msg = f"xAI rejected API key (HTTP {r.status_code})."
                self._log("grok", "error", msg)
                return {"ok": False, "message": msg}
            except Exception as exc:
                return {"ok": False, "message": _redact_text(str(exc))}
        if aid == "manus":
            key = (read_secret("manus/api-key") or "").strip()
            if not key:
                return {"ok": False, "code": "needs_key", "message": "Paste your Manus API key first."}
            try:
                r = httpx.get("https://api.manus.ai/v2/user.me", headers={"x-manus-api-key": key}, timeout=8.0)
                if r.status_code == 200 and (r.json() or {}).get("ok") is True:
                    self.db.execute("UPDATE app_integrations SET connected = 1, updated_at = ? WHERE id = 'manus'", (utc_now_iso(),))
                    self._log("manus", "ok", "Manus API key verified.")
                    return {"ok": True, "message": "Manus API key verified."}
                self.db.execute("UPDATE app_integrations SET connected = 0, updated_at = ? WHERE id = 'manus'", (utc_now_iso(),))
                msg = f"Manus API returned HTTP {r.status_code}."
                self._log("manus", "error", msg)
                return {"ok": False, "message": msg}
            except Exception as exc:
                return {"ok": False, "message": _redact_text(str(exc))}
        if aid in ("circleback", "cue", "ara"):
            key = (read_secret(f"{aid}/api_key") or "").strip()
            if aid in ("cue", "ara"):
                msg = f"{aid.capitalize()} has no public REST API documented for desktop polling; webhook/private developer key {'saved' if key else 'not configured'}."
                self._log(aid, "info", msg)
                return {"ok": False, "code": "no_public_api", "message": msg}
            if not key:
                return {"ok": False, "code": "needs_key", "message": "Paste your Circleback API/webhook key (app.circleback.ai)."}
            self.db.execute("UPDATE app_integrations SET connected = 1, updated_at = ? WHERE id = 'circleback'", (utc_now_iso(),))
            self._log("circleback", "ok", "Circleback webhook/API credential saved (receives webhook meetings & tasks).")
            return {"ok": True, "message": "Circleback key saved and active."}

        # Direct PKCE OR Composio apps (slack, spotify, notion, linear, jira, x, canvas)
        comp = self.check_composio_status(aid) if aid in MANAGED_COMPOSIO_SLUGS else None
        if comp and comp.get("connected"):
            return {"ok": True, "message": comp["summary"], **comp}
        tok = read_json_secret(f"{aid}/tokens") or {}
        access = str(tok.get("access_token") or "").strip()
        spec = DIRECT_PKCE_PROVIDERS.get(aid)
        if access and spec:
            test_url = spec["test_url"]
            if aid == "canvas":
                base_url = str(self._read_config().get("direct_apps", {}).get("canvas", {}).get("base_url") or "").rstrip("/")
                test_url = f"{base_url}/api/v1/users/self" if base_url else ""
            if not test_url:
                return {"ok": False, "message": "Canvas institution URL required before testing."}
            try:
                if aid == "linear":
                    r = httpx.post(test_url, headers={"Authorization": f"Bearer {access}"}, json={"query": "{ viewer { id name } }"}, timeout=8.0)
                else:
                    hdrs = {"Authorization": f"Bearer {access}"}
                    if aid == "notion":
                        hdrs["Notion-Version"] = "2022-06-28"
                    r = httpx.get(test_url, headers=hdrs, timeout=8.0)
                ok_resp = r.status_code == 200 and (r.json().get("ok", True) if aid == "slack" else True)
                if ok_resp:
                    self.db.execute("UPDATE app_integrations SET connected = 1, updated_at = ? WHERE id = ?", (utc_now_iso(), aid))
                    self._log(aid, "ok", f"{aid} API test passed.")
                    return {"ok": True, "message": f"{aid} live API check succeeded."}
                self.db.execute("UPDATE app_integrations SET connected = 0, updated_at = ? WHERE id = ?", (utc_now_iso(), aid))
                msg = f"{aid} API check returned HTTP {r.status_code}."
                self._log(aid, "error", msg)
                return {"ok": False, "message": msg}
            except Exception as exc:
                return {"ok": False, "message": _redact_text(str(exc))}

        return {"ok": False, "code": "needs_setup", "message": f"{aid} is not connected yet."}

    def disconnect_connector(self, app_id: str) -> dict[str, Any]:
        aid = (app_id or "").strip().lower()
        if aid in ("gmail", "calendar", "google_calendar", "drive", "docs", "google_tasks"):
            self.google_account.disconnect_app_sync(canonical_google_app_id(aid))
        elif aid == "outlook":
            self.microsoft_account.disconnect()
        elif aid == "obsidian":
            self.db.execute("UPDATE users_preferences SET obsidian_vault_path = '', updated_at = ? WHERE id = 'default'", (utc_now_iso(),))
            self.db.execute("UPDATE app_integrations SET connected = 0, updated_at = ? WHERE id = 'obsidian'", (utc_now_iso(),))
        else:
            delete_secret(f"{aid}/tokens")
            delete_secret(f"{aid}/api_key")
            delete_secret("manus/api-key") if aid == "manus" else None
            delete_secret(f"composio/account/{aid}")
            self.db.execute("UPDATE app_integrations SET connected = 0, updated_at = ? WHERE id = ?", (utc_now_iso(), aid))
        self._log(aid, "info", f"Disconnected {aid}.")
        return self.get_connector_detail(aid)

    def get_connector_detail(self, app_id: str) -> dict[str, Any]:
        aid = (app_id or "").strip().lower()
        row = self.db.fetch_one("SELECT * FROM app_integrations WHERE id = ?", (aid,)) or {"id": aid, "name": aid.title(), "description": ""}
        if aid in ("gmail", "calendar", "google_calendar", "drive", "docs", "google_tasks"):
            g = self.google_account.get_app_status(canonical_google_app_id(aid))
            return {
                "id": aid,
                "name": row.get("name", aid),
                "route": "direct_google",
                "connected": g["connected"],
                "state": g["state"],
                "status_label": g["summary"],
                "email": g["email"],
                "has_oauth_client": g["has_oauth_client"],
                "console_url": g["console_url"],
                "required_scopes": g["required_scopes"],
                "logs": g["logs"],
            }
        if aid == "outlook":
            ms = self.microsoft_account.get_status()
            comp = self.check_composio_status("outlook") if self.get_composio_status()["has_key"] else None
            connected = bool(ms["connected"] or (comp and comp.get("connected")))
            return {
                "id": "outlook",
                "name": row.get("name", "Microsoft Outlook"),
                "route": "direct_microsoft_or_composio",
                "connected": connected,
                "state": ms["state"] if ms["connected"] else ("connected" if connected else ms["state"]),
                "status_label": comp["summary"] if (comp and comp.get("connected")) else ms["summary"],
                "client_id": ms["client_id"],
                "redirect_uri": "http://localhost",
                "scopes": ms["scopes"],
                "composio": comp,
                "has_composio_key": self.get_composio_status()["has_key"],
                "steps": [
                    "Microsoft Entra admin center > App registrations > New registration.",
                    'Supported account types: "Accounts in any organizational directory and personal Microsoft accounts".',
                    'Platform: "Mobile and desktop applications" with redirect URI http://localhost.',
                    "API permissions: User.Read, offline_access, Calendars.ReadWrite, Mail.Read, Mail.Send.",
                    "Copy Application (client) ID into MONDAY and click Save + Connect Outlook.",
                ],
                "logs": ms["logs"] + self._logs.get("outlook", []),
            }
        if aid == "obsidian":
            obs = self._check_obsidian()
            return {"id": "obsidian", "name": "Obsidian", "route": "local_folder", "status_label": obs["summary"], **obs, "logs": self._logs.get("obsidian", [])}
        if aid in ("claude_code", "codex"):
            cli = self._check_cli(aid)
            return {"id": aid, "name": row.get("name", aid), "route": "cli", "connected": cli["logged_in"], "status_label": cli["summary"], **cli, "logs": self._logs.get(aid, [])}
        if aid in ("grok", "manus", "circleback", "cue", "ara"):
            sec_key = self._api_key_secret_name(aid)
            has_key = bool((read_secret(sec_key) or "").strip())
            urls = {
                "grok": "https://console.x.ai",
                "manus": "https://manus.im/app",
                "circleback": "https://app.circleback.ai",
                "cue": "",
                "ara": "",
            }
            if aid in ("cue", "ara"):
                st = "no_public_api"
                lbl = "No public consumer API yet" if not has_key else "Private key stored (no public REST endpoint)"
            else:
                st = "connected" if (has_key and bool(row.get("connected"))) else ("needs_key" if not has_key else "needs_test")
                lbl = "Key verified" if st == "connected" else ("Needs API key" if not has_key else "Key saved — click Test")
            return {
                "id": aid,
                "name": row.get("name", aid),
                "route": "api_key",
                "connected": st == "connected",
                "state": st,
                "has_key": has_key,
                "create_url": urls[aid],
                "status_label": lbl,
                "logs": self._logs.get(aid, []),
            }
        if aid in DIRECT_PKCE_PROVIDERS:
            spec = DIRECT_PKCE_PROVIDERS[aid]
            direct_cfg = self._read_config().get("direct_apps", {}).get(aid, {})
            tok = read_json_secret(f"{aid}/tokens") or {}
            comp = self.check_composio_status(aid) if aid in MANAGED_COMPOSIO_SLUGS else None
            has_direct_tok = bool((tok.get("access_token") or "").strip())
            connected = bool((comp and comp.get("connected")) or (has_direct_tok and bool(row.get("connected"))))
            state = "connected" if connected else ("pending" if comp and comp.get("status") == "pending" else "needs_setup")
            status_label = comp["summary"] if (comp and comp.get("connected")) else ("Connected" if connected else "Needs setup")
            return {
                "id": aid,
                "name": row.get("name", aid),
                "route": "composio_or_direct_pkce" if aid in MANAGED_COMPOSIO_SLUGS else "direct_pkce",
                "connected": connected,
                "state": state,
                "status_label": status_label,
                "client_id": str(direct_cfg.get("client_id") or ""),
                "base_url": str(direct_cfg.get("base_url") or ""),
                "redirect_uri": "http://127.0.0.1/callback",
                "create_url": spec["create_url"],
                "steps": spec["steps"],
                "has_composio_key": self.get_composio_status()["has_key"],
                "composio": comp,
                "logs": self._logs.get(aid, []),
            }
        return {
            "id": aid,
            "name": row.get("name", aid),
            "route": "custom",
            "connected": bool(row.get("connected")),
            "state": "connected" if row.get("connected") else "needs_setup",
            "status_label": "Configured" if row.get("connected") else "Needs setup",
            "logs": self._logs.get(aid, []),
        }

    def list_apps_live(self, category: str = "all", connected_only: bool = False) -> list[dict[str, Any]]:
        rows = self.db.fetch_all("SELECT * FROM app_integrations ORDER BY category DESC, connected DESC, name ASC")
        out: list[dict[str, Any]] = []
        for r in rows:
            if category in ("official", "custom") and r.get("category") != category:
                continue
            detail = self.get_connector_detail(r["id"])
            is_conn = bool(detail.get("connected"))
            if connected_only and not is_conn:
                continue
            out.append({
                **r,
                "connected": int(is_conn),
                "is_connected": is_conn,
                "state": detail.get("state", "needs_setup"),
                "status_label": detail.get("status_label", "Needs setup"),
                "route": detail.get("route", "custom"),
                "enabled": bool(r.get("enabled", 1)),
                "beta": bool(r.get("beta")),
                "coming_soon": bool(r.get("coming_soon")),
            })
        return out

    def run_all_tests_sync(self) -> dict[str, Any]:
        rows = self.db.fetch_all("SELECT id, name FROM app_integrations ORDER BY name ASC")
        results: list[dict[str, Any]] = []
        for r in rows:
            aid = r["id"]
            res = self.test_connector_sync(aid)
            results.append({"id": aid, "name": r["name"], **res})
        passed = sum(1 for item in results if item.get("ok"))
        return {"total": len(results), "passed": passed, "results": results, "tested_at": utc_now_iso()}
