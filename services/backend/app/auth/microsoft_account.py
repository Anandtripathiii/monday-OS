from __future__ import annotations

import asyncio
import http.server
import json
import os
import secrets
import threading
import time
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any, Callable

import httpx

from app.auth.google_signin import _redact_text, generate_pkce_pair
from app.core.cred_store import delete_secret, read_json_secret, store_json_secret
from app.core.events import EventBus
from app.db.database import Database, utc_now_iso

MS_AUTH_URL = "https://login.microsoftonline.com/common/oauth2/v2.0/authorize"
MS_TOKEN_URL = "https://login.microsoftonline.com/common/oauth2/v2.0/token"
MS_GRAPH_BASE = "https://graph.microsoft.com/v1.0"
MS_SCOPES: tuple[str, ...] = (
    "User.Read",
    "offline_access",
    "Calendars.ReadWrite",
    "Mail.Read",
    "Mail.Send",
)
CALLBACK_TIMEOUT_SEC = 120


class MicrosoftAccountService:
    """
    Microsoft 365 / Outlook Desktop OAuth 2.0 public client with PKCE (`S256`),
    loopback redirect (`http://localhost:<port>/callback`), Credential Manager tokens,
    and Microsoft Graph Calendar / Mail / Contacts helpers.
    """

    def __init__(
        self,
        *,
        db: Database,
        event_bus: EventBus,
        repo_root: Path,
        token_exchanger: Callable[[dict[str, str]], dict[str, Any]] | None = None,
    ) -> None:
        self.db = db
        self.event_bus = event_bus
        self.repo_root = Path(repo_root)
        self._token_exchanger = token_exchanger
        self._lock = threading.Lock()
        self._server: http.server.HTTPServer | None = None
        self._timeout_timer: threading.Timer | None = None
        self._flow: dict[str, Any] = {"state": "idle", "error": ""}
        self._logs: list[dict[str, str]] = []
        self._loop: Any = None

    def set_event_loop(self, loop: Any) -> None:
        self._loop = loop

    def _emit_updated(self) -> None:
        if self._loop and not self._loop.is_closed():
            try:
                asyncio.run_coroutine_threadsafe(
                    self.event_bus.emit("microsoft_account_updated", self.get_status()),
                    self._loop,
                )
            except Exception:
                pass

    def _log(self, level: str, message: str) -> None:
        self._logs.append({"ts": utc_now_iso(), "level": level, "message": _redact_text(message)})
        if len(self._logs) > 40:
            del self._logs[: len(self._logs) - 40]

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

    def _write_config(self, data: dict[str, Any]) -> None:
        p = self._config_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def get_client_config(self) -> dict[str, Any]:
        cfg = self._read_config()
        ms = cfg.get("microsoft_oauth") if isinstance(cfg.get("microsoft_oauth"), dict) else {}
        cid = str(ms.get("client_id") or "").strip()
        return {
            "client_id": cid,
            "configured": bool(cid),
            "redirect_uri": "http://localhost",
            "scopes": list(MS_SCOPES),
        }

    def save_client_config(self, client_id: str) -> dict[str, Any]:
        cfg = self._read_config()
        ms = cfg.get("microsoft_oauth") if isinstance(cfg.get("microsoft_oauth"), dict) else {}
        ms["client_id"] = client_id.strip()
        cfg["microsoft_oauth"] = ms
        self._write_config(cfg)
        self._log("info", "Saved Microsoft Entra Application (client) ID.")
        self._emit_updated()
        return self.get_client_config()

    def _read_bundle(self) -> dict[str, Any]:
        doc = read_json_secret("microsoft/tokens")
        return doc if isinstance(doc, dict) else {}

    def _write_bundle(self, doc: dict[str, Any]) -> bool:
        return store_json_secret("microsoft/tokens", doc, username=str(doc.get("email") or "microsoft-user"))

    def get_status(self) -> dict[str, Any]:
        cfg = self.get_client_config()
        bundle = self._read_bundle()
        email = str(bundle.get("email") or "")
        status = str(bundle.get("status") or "")
        has_token = bool((bundle.get("refresh_token") or "").strip() or (bundle.get("access_token") or "").strip())
        if not cfg["configured"]:
            state = "needs_setup"
            summary = "Entra Application (client) ID needed."
        elif status == "reconnect_needed":
            state = "reconnect_needed"
            summary = str(bundle.get("last_error") or "Microsoft authorization expired. Reconnect needed.")
        elif has_token:
            state = "connected"
            summary = f"Connected as {email}" if email else "Connected"
        else:
            state = "not_connected"
            summary = "Not connected"
        return {
            "connected": state == "connected",
            "state": state,
            "email": email,
            "name": str(bundle.get("name") or ""),
            "client_id": cfg["client_id"],
            "has_client_id": cfg["configured"],
            "scopes": list(MS_SCOPES),
            "summary": summary,
            "flow": dict(self._flow),
            "logs": list(self._logs),
        }

    def build_auth_url(self, *, redirect_uri: str, state: str, code_challenge: str) -> str:
        cid = self.get_client_config()["client_id"]
        if not cid:
            raise RuntimeError("Enter your Microsoft Entra Application (client) ID first.")
        params = {
            "client_id": cid,
            "response_type": "code",
            "redirect_uri": redirect_uri,
            "response_mode": "query",
            "scope": " ".join(MS_SCOPES),
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "state": state,
        }
        return f"{MS_AUTH_URL}?{urllib.parse.urlencode(params)}"

    def start_oauth_pkce(self) -> dict[str, Any]:
        cid = self.get_client_config()["client_id"]
        if not cid:
            return {"started": False, "error": "Save your Microsoft Entra Application (client) ID first."}
        with self._lock:
            self._shutdown_locked()
            verifier, challenge = generate_pkce_pair()
            state = secrets.token_urlsafe(24)
            svc = self

            class _MsCallback(http.server.BaseHTTPRequestHandler):
                def do_GET(self) -> None:
                    parsed = urllib.parse.urlparse(self.path)
                    if parsed.path != "/callback":
                        self.send_error(404)
                        return
                    qs = urllib.parse.parse_qs(parsed.query)
                    recv = (qs.get("state") or [""])[0]
                    if not recv or not secrets.compare_digest(recv.encode(), state.encode()):
                        svc._flow = {"state": "error", "error": "State mismatch on Microsoft callback."}
                        self._send(400, "Sign-in state mismatch. Return to MONDAY.")
                        return
                    err = (qs.get("error") or [""])[0]
                    if err:
                        desc = (qs.get("error_description") or [err])[0]
                        svc._flow = {"state": "error", "error": _redact_text(desc)}
                        svc._log("error", desc)
                        self._send(400, "Microsoft sign-in cancelled. Return to MONDAY.")
                        threading.Thread(target=self.server.shutdown, daemon=True).start()
                        return
                    code = (qs.get("code") or [""])[0]
                    redirect_uri = f"http://localhost:{self.server.server_port}/callback"
                    ok, msg = svc._complete_exchange(code=code, verifier=verifier, redirect_uri=redirect_uri, client_id=cid)
                    self._send(200 if ok else 400, msg)
                    threading.Thread(target=self.server.shutdown, daemon=True).start()

                def _send(self, code_num: int, msg: str) -> None:
                    body = f"<html><body style='font-family:Segoe UI,sans-serif;padding:32px'><h2>MONDAY</h2><p>{msg}</p></body></html>".encode("utf-8")
                    self.send_response(code_num)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

                def log_message(self, format: str, *args: Any) -> None:
                    return

            server = http.server.HTTPServer(("127.0.0.1", 0), _MsCallback)
            redirect_uri = f"http://localhost:{server.server_port}/callback"
            auth_url = self.build_auth_url(redirect_uri=redirect_uri, state=state, code_challenge=challenge)
            self._server = server
            self._flow = {"state": "waiting", "error": ""}
            self._log("info", "Starting Microsoft 365 PKCE sign-in.")

            def _serve() -> None:
                try:
                    server.serve_forever()
                finally:
                    server.server_close()

            def _on_timeout() -> None:
                with self._lock:
                    if self._flow.get("state") == "waiting":
                        self._flow = {"state": "error", "error": "Microsoft sign-in timed out."}
                        self._log("error", "Microsoft sign-in timed out.")
                        self._shutdown_locked()
                        self._emit_updated()

            timer = threading.Timer(CALLBACK_TIMEOUT_SEC, _on_timeout)
            timer.daemon = True
            timer.start()
            self._timeout_timer = timer
            threading.Thread(target=_serve, daemon=True).start()
            self._emit_updated()

        if not os.getenv("PYTEST_CURRENT_TEST") and os.getenv("MONDAY_DISABLE_BROWSER_OPEN") != "1":
            webbrowser.open(auth_url)
        return {"started": True, "auth_url": auth_url, "redirect_uri": redirect_uri}

    def _shutdown_locked(self) -> None:
        if self._timeout_timer:
            self._timeout_timer.cancel()
            self._timeout_timer = None
        if self._server:
            try:
                self._server.shutdown()
            except Exception:
                pass
            self._server = None

    def _post_token(self, payload: dict[str, str]) -> tuple[int, dict[str, Any]]:
        if self._token_exchanger:
            return 200, self._token_exchanger(payload)
        resp = httpx.post(MS_TOKEN_URL, data=payload, timeout=12.0)
        try:
            data = resp.json()
        except Exception:
            data = {"error": resp.text}
        return resp.status_code, data if isinstance(data, dict) else {}

    def _complete_exchange(self, *, code: str, verifier: str, redirect_uri: str, client_id: str) -> tuple[bool, str]:
        try:
            sc, tok = self._post_token({
                "client_id": client_id,
                "scope": " ".join(MS_SCOPES),
                "code": code,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
                "code_verifier": verifier,
            })
        except Exception as exc:
            self._flow = {"state": "error", "error": f"Network error contacting Microsoft: {_redact_text(str(exc))}"}
            self._emit_updated()
            return False, "Network error contacting Microsoft."

        if sc >= 400 or not tok.get("access_token"):
            msg = str(tok.get("error_description") or tok.get("error") or f"HTTP {sc}")
            self._flow = {"state": "error", "error": _redact_text(msg)}
            self._log("error", msg)
            self._emit_updated()
            return False, "Microsoft authorization failed. Return to MONDAY."

        bundle = {
            "access_token": str(tok["access_token"]),
            "refresh_token": str(tok.get("refresh_token") or ""),
            "expires_at": int(time.time()) + max(60, int(tok.get("expires_in") or 3600)),
            "status": "connected",
            "last_error": "",
            "updated_at": utc_now_iso(),
        }
        self._write_bundle(bundle)
        test_res = self.test_connection_sync()
        if test_res.get("ok"):
            self._flow = {"state": "connected", "error": ""}
            self.db.execute("UPDATE app_integrations SET connected = 1, updated_at = ? WHERE id = 'outlook'", (utc_now_iso(),))
            self._emit_updated()
            return True, "Microsoft Outlook connected. Return to MONDAY."
        self._flow = {"state": "error", "error": test_res.get("message", "Test failed")}
        self._emit_updated()
        return False, str(test_res.get("message") or "Microsoft Graph test failed.")

    def get_valid_access_token_sync(self) -> str | None:
        bundle = self._read_bundle()
        if not bundle or bundle.get("status") == "reconnect_needed":
            return None
        now = time.time()
        access = str(bundle.get("access_token") or "").strip()
        if access and float(bundle.get("expires_at") or 0) > now + 60:
            return access
        refresh = str(bundle.get("refresh_token") or "").strip()
        cid = self.get_client_config()["client_id"]
        if not refresh or not cid:
            return access or None
        try:
            sc, tok = self._post_token({
                "client_id": cid,
                "refresh_token": refresh,
                "grant_type": "refresh_token",
                "scope": " ".join(MS_SCOPES),
            })
        except Exception:
            return None
        if sc >= 400 or not tok.get("access_token"):
            bundle["status"] = "reconnect_needed"
            bundle["access_token"] = ""
            bundle["last_error"] = str(tok.get("error_description") or tok.get("error") or "Reconnect needed.")
            self._write_bundle(bundle)
            self._log("error", bundle["last_error"])
            self._emit_updated()
            return None
        bundle["access_token"] = str(tok["access_token"])
        if tok.get("refresh_token"):
            bundle["refresh_token"] = str(tok["refresh_token"])
        bundle["expires_at"] = int(now) + max(60, int(tok.get("expires_in") or 3600))
        bundle["status"] = "connected"
        bundle["last_error"] = ""
        self._write_bundle(bundle)
        return str(bundle["access_token"])

    def test_connection_sync(self) -> dict[str, Any]:
        token = self.get_valid_access_token_sync()
        if not token:
            return {"ok": False, "code": "not_connected", "message": "Microsoft 365 is not connected."}
        headers = {"Authorization": f"Bearer {token}"}
        try:
            me = httpx.get(f"{MS_GRAPH_BASE}/me", headers=headers, timeout=10.0)
            if me.status_code != 200:
                return {"ok": False, "code": f"http_{me.status_code}", "message": f"Microsoft Graph /me returned HTTP {me.status_code}."}
            u = me.json() or {}
            email = str(u.get("mail") or u.get("userPrincipalName") or "")
            name = str(u.get("displayName") or "")
            bundle = self._read_bundle()
            bundle["email"] = email
            bundle["name"] = name
            self._write_bundle(bundle)

            cal = httpx.get(f"{MS_GRAPH_BASE}/me/calendars?$top=1", headers=headers, timeout=10.0)
            mail = httpx.get(f"{MS_GRAPH_BASE}/me/mailFolders/inbox/messages?$top=1", headers=headers, timeout=10.0)
            if cal.status_code != 200 or mail.status_code != 200:
                return {"ok": False, "code": "missing_permissions", "message": "Sign-in succeeded, but Calendar or Mail Graph permission was rejected."}
            msg = f"Microsoft 365 verified ({email or name or 'ok'}): Profile, Calendar & Mail accessible."
            self._log("ok", msg)
            self.db.execute("UPDATE app_integrations SET connected = 1, updated_at = ? WHERE id = 'outlook'", (utc_now_iso(),))
            self._emit_updated()
            return {"ok": True, "code": "ok", "email": email, "name": name, "message": msg}
        except Exception as exc:
            msg = f"Could not reach Microsoft Graph: {_redact_text(str(exc))}"
            self._log("error", msg)
            return {"ok": False, "code": "network_error", "message": msg}

    async def test_connection(self) -> dict[str, Any]:
        return await asyncio.to_thread(self.test_connection_sync)

    def disconnect(self) -> dict[str, Any]:
        delete_secret("microsoft/tokens")
        self.db.execute("UPDATE app_integrations SET connected = 0, updated_at = ? WHERE id = 'outlook'", (utc_now_iso(),))
        self._flow = {"state": "idle", "error": ""}
        self._log("info", "Disconnected Microsoft Outlook.")
        self._emit_updated()
        return self.get_status()

    async def list_calendar_events(self, days_ahead: int = 30) -> list[dict[str, Any]]:
        token = await asyncio.to_thread(self.get_valid_access_token_sync)
        if not token:
            return []
        headers = {"Authorization": f"Bearer {token}", "Prefer": 'outlook.timezone="UTC"'}
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(f"{MS_GRAPH_BASE}/me/events?$top=50&$orderby=start/dateTime", headers=headers)
            if resp.status_code != 200:
                return []
            items = (resp.json() or {}).get("value") or []
            out = []
            for ev in items:
                st = (ev.get("start") or {}).get("dateTime") or ""
                en = (ev.get("end") or {}).get("dateTime") or st
                loc = ((ev.get("location") or {}).get("displayName") or "")
                out.append({
                    "id": f"ms_{ev.get('id')}",
                    "external_id": ev.get("id"),
                    "title": ev.get("subject") or "Untitled Event",
                    "description": ev.get("bodyPreview") or "",
                    "location": loc,
                    "start_at": st,
                    "end_at": en,
                    "all_day": bool(ev.get("isAllDay")),
                    "source": "outlook",
                    "sync_status": "synced",
                })
            return out

    async def create_calendar_event(self, *, title: str, start_at: str, end_at: str, location: str = "", description: str = "") -> dict[str, Any] | None:
        token = await asyncio.to_thread(self.get_valid_access_token_sync)
        if not token:
            return None
        body = {
            "subject": title,
            "body": {"contentType": "Text", "content": description},
            "start": {"dateTime": start_at, "timeZone": "UTC"},
            "end": {"dateTime": end_at, "timeZone": "UTC"},
            "location": {"displayName": location},
        }
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{MS_GRAPH_BASE}/me/events",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json=body,
            )
            return resp.json() if resp.status_code in (200, 201) else None

    async def list_messages(self, query: str = "", limit: int = 10) -> list[dict[str, Any]]:
        token = await asyncio.to_thread(self.get_valid_access_token_sync)
        if not token:
            return []
        params: dict[str, Any] = {"$top": max(1, min(limit, 25)), "$select": "id,subject,from,receivedDateTime,bodyPreview,isRead"}
        if query:
            params["$search"] = f'"{query}"'
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(f"{MS_GRAPH_BASE}/me/messages", headers={"Authorization": f"Bearer {token}"}, params=params)
            if resp.status_code != 200:
                return []
            return list((resp.json() or {}).get("value") or [])

    async def send_mail(self, *, to_email: str, subject: str, body: str) -> dict[str, Any]:
        token = await asyncio.to_thread(self.get_valid_access_token_sync)
        if not token:
            return {"ok": False, "error": "Microsoft Outlook is not connected."}
        payload = {
            "message": {
                "subject": subject,
                "body": {"contentType": "Text", "content": body},
                "toRecipients": [{"emailAddress": {"address": to_email}}],
            },
            "saveToSentItems": True,
        }
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{MS_GRAPH_BASE}/me/sendMail",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json=payload,
            )
            if resp.status_code in (200, 202):
                return {"ok": True, "to": to_email, "subject": subject}
            return {"ok": False, "error": f"Microsoft Graph sendMail HTTP {resp.status_code}"}
