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
from typing import Any, Callable

import httpx

from app.auth.google_signin import (
    CALLBACK_TIMEOUT_SEC,
    GOOGLE_AUTH_URL,
    GOOGLE_TOKEN_URL,
    GoogleSignInService,
    _redact_text,
    generate_pkce_pair,
)
from app.core.cred_store import delete_secret, read_json_secret, read_secret, store_json_secret
from app.core.events import EventBus
from app.db.database import Database, utc_now_iso

GOOGLE_REVOKE_URL = "https://oauth2.googleapis.com/revoke"

IDENTITY_SCOPES: tuple[str, ...] = ("openid", "email", "profile")

# Strict allow-list of Google API scopes permitted across MONDAY.
GOOGLE_APP_SCOPES: dict[str, tuple[str, ...]] = {
    "gmail": (
        "https://www.googleapis.com/auth/gmail.readonly",
        "https://www.googleapis.com/auth/gmail.compose",
        "https://www.googleapis.com/auth/gmail.send",
    ),
    "google_calendar": ("https://www.googleapis.com/auth/calendar.events",),
    "calendar": ("https://www.googleapis.com/auth/calendar.events",),
    "docs": ("https://www.googleapis.com/auth/documents",),
    "google_tasks": ("https://www.googleapis.com/auth/tasks",),
    "drive": ("https://www.googleapis.com/auth/drive.file",),
}

ALLOWED_GOOGLE_SCOPES: frozenset[str] = frozenset(
    scope
    for scopes in (*GOOGLE_APP_SCOPES.values(), IDENTITY_SCOPES)
    for scope in scopes
)

_API_CLOUD_LINKS: dict[str, tuple[str, str]] = {
    "gmail": ("Gmail API", "https://console.cloud.google.com/apis/library/gmail.googleapis.com"),
    "google_calendar": ("Google Calendar API", "https://console.cloud.google.com/apis/library/calendar-json.googleapis.com"),
    "calendar": ("Google Calendar API", "https://console.cloud.google.com/apis/library/calendar-json.googleapis.com"),
    "drive": ("Google Drive API", "https://console.cloud.google.com/apis/library/drive.googleapis.com"),
    "docs": ("Google Docs API", "https://console.cloud.google.com/apis/library/docs.googleapis.com"),
    "google_tasks": ("Google Tasks API", "https://console.cloud.google.com/apis/library/tasks.googleapis.com"),
}


def canonical_google_app_id(app_id: str) -> str:
    aid = (app_id or "").strip().lower()
    return "google_calendar" if aid == "calendar" else aid


def parse_google_api_error(app_id: str, status_code: int, body_text: str) -> tuple[str, str, str]:
    """Return (code, user_friendly_message, console_url) for a Google REST API failure."""
    canon = canonical_google_app_id(app_id)
    api_label, console_url = _API_CLOUD_LINKS.get(canon, ("Google API", "https://console.cloud.google.com/apis/library"))
    raw_msg = body_text[:280]
    reason = ""
    try:
        parsed = json.loads(body_text or "{}")
        err_obj = parsed.get("error") if isinstance(parsed.get("error"), dict) else {}
        if err_obj:
            raw_msg = str(err_obj.get("message") or raw_msg)
            details = err_obj.get("errors") or err_obj.get("details") or []
            if isinstance(details, list):
                for d in details:
                    if isinstance(d, dict) and d.get("reason"):
                        reason = str(d["reason"])
                        break
            if not reason:
                reason = str(err_obj.get("status") or "")
    except Exception:
        pass

    low = f"{reason} {raw_msg}".lower()
    if "invalid_grant" in low or status_code == 401:
        return "reconnect_needed", "Google authorization expired or was revoked. Reconnect needed.", ""
    if "servicedisabled" in low or "service_disabled" in low or "accessnotconfigured" in low or "has not been used in project" in low or "is disabled" in low:
        return "api_disabled", f"Enable the {api_label} in Google Cloud, then test again.", console_url
    if "insufficient" in low or "scope" in low:
        return "missing_scope", f"Permission for {api_label} is missing. Click Allow access and approve the requested permission.", ""
    return f"http_{status_code}", _redact_text(raw_msg) or f"{api_label} returned HTTP {status_code}.", ""


class GoogleAccountService:
    """
    Unified Google account & app OAuth service built on MONDAY's saved Desktop OAuth client.
    - Uses one shared Desktop OAuth client (`GoogleSignInService.get_client_config()`).
    - Supports incremental consent (`include_granted_scopes=true`, `login_hint`).
    - Stores refresh/access tokens per Google `sub` in Windows Credential Manager.
    - Enforces `ALLOWED_GOOGLE_SCOPES` exclusively.
    """

    def __init__(
        self,
        *,
        db: Database,
        event_bus: EventBus,
        signin_service: GoogleSignInService,
        token_exchanger: Callable[[dict[str, str]], dict[str, Any]] | None = None,
        http_requester: Callable[..., httpx.Response] | None = None,
    ) -> None:
        self.db = db
        self.event_bus = event_bus
        self.signin = signin_service
        self._token_exchanger = token_exchanger
        self._http_requester = http_requester
        self._lock = threading.Lock()
        self._server: http.server.HTTPServer | None = None
        self._server_thread: threading.Thread | None = None
        self._timeout_timer: threading.Timer | None = None
        self._flow_status: dict[str, Any] = {"state": "idle", "app_id": "", "error": "", "code": ""}
        self._logs: dict[str, list[dict[str, str]]] = {}
        self._loop: Any = None

    def set_event_loop(self, loop: Any) -> None:
        self._loop = loop

    def _emit_updated(self, app_id: str = "") -> None:
        if self._loop and not self._loop.is_closed():
            try:
                statuses = self.get_all_statuses()
                asyncio.run_coroutine_threadsafe(
                    self.event_bus.emit("google_apps_updated", {"app_id": app_id, "apps": statuses}),
                    self._loop,
                )
                if app_id in ("", "calendar", "google_calendar"):
                    asyncio.run_coroutine_threadsafe(
                        self.event_bus.emit("calendar_status_changed", statuses.get("google_calendar") or {}),
                        self._loop,
                    )
            except Exception:
                pass

    def _app_checks_table_ensure(self) -> None:
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS google_app_checks ("
            "sub TEXT NOT NULL, app_id TEXT NOT NULL, ok INTEGER NOT NULL, "
            "code TEXT DEFAULT '', message TEXT DEFAULT '', console_url TEXT DEFAULT '', "
            "tested_at TEXT NOT NULL, PRIMARY KEY (sub, app_id))"
        )

    def _read_app_test(self, sub: str, app_id: str, bundle: dict[str, Any] | None = None) -> dict[str, Any]:
        canon = canonical_google_app_id(app_id)
        try:
            self._app_checks_table_ensure()
            row = self.db.fetch_one(
                "SELECT ok, code, message, console_url, tested_at FROM google_app_checks WHERE sub = ? AND app_id = ?",
                (sub or "default", canon),
            )
            if row:
                return {
                    "ok": bool(row["ok"]),
                    "code": str(row.get("code") or ""),
                    "message": str(row.get("message") or ""),
                    "console_url": str(row.get("console_url") or ""),
                    "tested_at": str(row.get("tested_at") or ""),
                }
        except Exception:
            pass
        b_tests = (bundle or {}).get("app_tests")
        if isinstance(b_tests, dict) and isinstance(b_tests.get(canon), dict):
            return dict(b_tests[canon])
        return {}

    def _write_app_test(self, sub: str, app_id: str, result: dict[str, Any]) -> None:
        canon = canonical_google_app_id(app_id)
        try:
            self._app_checks_table_ensure()
            self.db.execute(
                "INSERT INTO google_app_checks (sub, app_id, ok, code, message, console_url, tested_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(sub, app_id) DO UPDATE SET "
                "ok=excluded.ok, code=excluded.code, message=excluded.message, console_url=excluded.console_url, tested_at=excluded.tested_at",
                (
                    sub or "default",
                    canon,
                    1 if result.get("ok") else 0,
                    str(result.get("code") or ""),
                    str(result.get("message") or ""),
                    str(result.get("console_url") or ""),
                    str(result.get("tested_at") or utc_now_iso()),
                ),
            )
        except Exception:
            pass

    def _append_log(self, app_id: str, level: str, message: str) -> None:
        canon = canonical_google_app_id(app_id)
        entries = self._logs.setdefault(canon, [])
        entries.append({"ts": utc_now_iso(), "level": level, "message": _redact_text(message)})
        if len(entries) > 40:
            del entries[: len(entries) - 40]

    def get_logs(self, app_id: str) -> list[dict[str, str]]:
        return list(self._logs.get(canonical_google_app_id(app_id), []))

    def _active_sub_and_email(self) -> tuple[str, str]:
        prof = self.db.get_active_account()
        if prof and prof.get("sub"):
            return str(prof["sub"]), str(prof.get("email") or "")
        return "default", ""

    @staticmethod
    def _secret_key(sub: str) -> str:
        safe_sub = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in (sub or "default"))
        return f"google_account/{safe_sub}"

    def _read_bundle(self, sub: str | None = None) -> dict[str, Any]:
        target_sub = sub or self._active_sub_and_email()[0]
        doc = read_json_secret(self._secret_key(target_sub))
        if isinstance(doc, dict) and doc:
            return doc
        if target_sub != "default":
            fallback = read_json_secret(self._secret_key("default"))
            if isinstance(fallback, dict) and fallback:
                return fallback
        return {}

    def _write_bundle(self, sub: str, doc: dict[str, Any], *, email: str = "") -> bool:
        target = sub or "default"
        user_label = email or str(doc.get("email") or target)
        return store_json_secret(self._secret_key(target), doc, username=user_label)

    def _client_creds(self) -> tuple[str, str]:
        cfg = self.signin.get_client_config()
        cid = str(cfg.get("client_id") or "").strip()
        sec = str(read_secret("google_signin/client_secret") or "").strip()
        return cid, sec

    def has_oauth_client(self) -> bool:
        cid, _ = self._client_creds()
        return bool(cid)

    def get_app_status(self, app_id: str) -> dict[str, Any]:
        canon = canonical_google_app_id(app_id)
        required = list(GOOGLE_APP_SCOPES.get(canon, ()))
        sub, email = self._active_sub_and_email()
        cid, _ = self._client_creds()
        bundle = self._read_bundle(sub)
        granted = set(str(s) for s in (bundle.get("granted_scopes") or []) if s)
        bundle_status = str(bundle.get("status") or "")
        bundle_email = str(bundle.get("email") or email or "")
        app_test = self._read_app_test(sub, canon, bundle)

        has_token = bool((bundle.get("refresh_token") or "").strip() or (bundle.get("access_token") or "").strip())
        has_scope = all(sc in granted for sc in required) if required else False
        reconnect_needed = bundle_status == "reconnect_needed" or app_test.get("code") == "reconnect_needed"

        if reconnect_needed:
            state = "reconnect_needed"
            summary = str(app_test.get("message") or bundle.get("last_error") or "Reconnect needed.")
        elif has_token and has_scope:
            if app_test.get("ok") is False:
                state = "error"
                summary = str(app_test.get("message") or "Google API check failed.")
            else:
                state = "connected"
                summary = f"Connected as {bundle_email}" if bundle_email else "Connected"
        elif not cid and not email:
            state = "needs_setup"
            summary = "Allow access after saving your Google Desktop Client ID once."
        elif not cid and email:
            state = "ready_to_allow"
            summary = f"Signed in as {email} — click Allow access"
        else:
            state = "ready_to_allow"
            summary = f"Signed in as {email} — click Allow access" if email else "Click Allow access to connect Google"

        return {
            "app_id": canon,
            "connected": state == "connected",
            "state": state,
            "reconnect_needed": state == "reconnect_needed",
            "email": bundle_email,
            "has_oauth_client": bool(cid),
            "signed_in": bool(email),
            "granted_scopes": sorted(granted),
            "required_scopes": required,
            "summary": summary,
            "console_url": str(app_test.get("console_url") or _API_CLOUD_LINKS.get(canon, ("", ""))[1]),
            "last_tested_at": str(app_test.get("tested_at") or ""),
            "last_test": app_test,
            "logs": self.get_logs(canon),
            "flow": dict(self._flow_status) if self._flow_status.get("app_id") == canon else {"state": "idle"},
        }

    def get_all_statuses(self) -> dict[str, dict[str, Any]]:
        return {
            aid: self.get_app_status(aid)
            for aid in ("gmail", "google_calendar", "drive", "docs", "google_tasks")
        }

    def build_incremental_consent_url(
        self,
        *,
        app_id: str,
        redirect_uri: str,
        state: str,
        code_challenge: str,
        force_consent: bool = False,
    ) -> str:
        canon = canonical_google_app_id(app_id)
        if canon not in GOOGLE_APP_SCOPES:
            raise ValueError(f"Unsupported Google app id: {app_id}")
        cid, _ = self._client_creds()
        if not cid:
            raise RuntimeError("Configure your Google Desktop Client ID in Settings > Account or Connectors first.")
        sub, email = self._active_sub_and_email()
        bundle = self._read_bundle(sub)
        granted = list(dict.fromkeys([*IDENTITY_SCOPES, *(bundle.get("granted_scopes") or []), *GOOGLE_APP_SCOPES[canon]]))
        for sc in granted:
            if sc not in ALLOWED_GOOGLE_SCOPES:
                raise ValueError(f"Scope not in allowed list: {sc}")

        has_refresh = bool((bundle.get("refresh_token") or "").strip())
        params: dict[str, str] = {
            "client_id": cid,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": " ".join(granted),
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "access_type": "offline",
            "include_granted_scopes": "true",
            "state": state,
        }
        if email:
            params["login_hint"] = email
        if force_consent or not has_refresh:
            params["prompt"] = "consent"
        return f"{GOOGLE_AUTH_URL}?{urllib.parse.urlencode(params)}"

    def start_app_consent(self, app_id: str, *, force_consent: bool = False) -> dict[str, Any]:
        canon = canonical_google_app_id(app_id)
        if canon not in GOOGLE_APP_SCOPES:
            return {"started": False, "error": f"Unknown Google app: {app_id}"}
        cid, _ = self._client_creds()
        if not cid:
            msg = "Google Desktop OAuth Client ID is not configured yet. Open Google setup first."
            self._append_log(canon, "error", msg)
            return {"started": False, "error": msg, "needs_client": True}

        with self._lock:
            self._shutdown_locked()
            verifier, challenge = generate_pkce_pair()
            state = secrets.token_urlsafe(24)
            service_ref = self

            class _CallbackHandler(http.server.BaseHTTPRequestHandler):
                def do_GET(self) -> None:
                    parsed = urllib.parse.urlparse(self.path)
                    if parsed.path != "/callback":
                        self.send_error(404)
                        return
                    qs = urllib.parse.parse_qs(parsed.query)
                    recv_state = (qs.get("state") or [""])[0]
                    if not recv_state or not secrets.compare_digest(recv_state.encode(), state.encode()):
                        service_ref._mark_flow_error(canon, "state_mismatch", "Authorization response failed state check.")
                        self._send_html(400, "Authorization did not match this request. Return to MONDAY.")
                        return
                    err = (qs.get("error") or [""])[0]
                    if err:
                        service_ref._mark_flow_error(canon, err, f"Google returned: {err}")
                        self._send_html(400, "Authorization cancelled. Return to MONDAY.")
                        threading.Thread(target=self.server.shutdown, daemon=True).start()
                        return
                    code = (qs.get("code") or [""])[0]
                    redirect_uri = f"http://127.0.0.1:{self.server.server_port}/callback"
                    ok, msg, console_link = service_ref._complete_exchange(
                        app_id=canon,
                        code=code,
                        verifier=verifier,
                        redirect_uri=redirect_uri,
                    )
                    self._send_html(200 if ok else 400, msg, ok=ok, console_link=console_link)
                    threading.Thread(target=self.server.shutdown, daemon=True).start()

                def _send_html(self, status_code: int, message: str, *, ok: bool = False, console_link: str = "") -> None:
                    import html as _html
                    api_port = int(os.getenv("MONDAY_PORT", "8765") or "8765")
                    safe_msg = _html.escape(message or "")
                    enable_btn = (
                        f'<a class="btn secondary" href="{_html.escape(console_link)}" target="_blank" rel="noopener">Enable API in Google Cloud</a>'
                        if console_link
                        else ""
                    )
                    auto_close_js = "setTimeout(function(){ window.close(); }, 2500);" if ok else ""
                    html_doc = f"""<!doctype html><html><head><meta charset="utf-8"><title>MONDAY</title>
<style>
  body{{margin:0;background:#0B0909;color:#F6F1EF;font-family:Segoe UI Variable Text,Inter,system-ui,sans-serif;display:grid;place-items:center;min-height:100vh}}
  .card{{background:#171313;border:1px solid rgba(255,235,230,0.12);border-radius:16px;padding:28px 32px;max-width:440px;width:90%}}
  h2{{margin:0 0 8px;font-size:18px;letter-spacing:.08em;color:{'#3DDC84' if ok else '#FF5A4F'}}}
  p{{margin:0 0 20px;color:#A39A97;line-height:1.5;font-size:14px}}
  .actions{{display:flex;gap:10px;flex-wrap:wrap}}
  .btn{{display:inline-flex;align-items:center;justify-content:center;padding:10px 16px;border-radius:12px;background:#FF5A4F;color:#1A0908;font-weight:600;text-decoration:none;border:0;cursor:pointer;font-size:14px}}
  .btn.secondary{{background:#201A1A;color:#F6F1EF;border:1px solid rgba(255,235,230,0.14)}}
</style></head><body><div class="card"><h2>MONDAY</h2><p>{safe_msg}</p>
<div class="actions"><button class="btn" onclick="fetch('http://127.0.0.1:{api_port}/api/v1/desktop/focus',{{method:'POST'}}).catch(function(){{}}); window.close();">Return to MONDAY</button>{enable_btn}</div>
</div><script>{auto_close_js}</script></body></html>"""
                    body = html_doc.encode("utf-8")
                    self.send_response(status_code)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

                def log_message(self, format: str, *args: Any) -> None:
                    return

            server = http.server.HTTPServer(("127.0.0.1", 0), _CallbackHandler)
            redirect_uri = f"http://127.0.0.1:{server.server_port}/callback"
            auth_url = self.build_incremental_consent_url(
                app_id=canon,
                redirect_uri=redirect_uri,
                state=state,
                code_challenge=challenge,
                force_consent=force_consent,
            )
            self._server = server
            self._flow_status = {"state": "waiting", "app_id": canon, "error": "", "code": ""}
            self._append_log(canon, "info", f"Opening incremental consent for {canon}.")

            def _serve() -> None:
                try:
                    server.serve_forever()
                finally:
                    server.server_close()

            def _on_timeout() -> None:
                with self._lock:
                    if self._flow_status.get("state") == "waiting":
                        self._mark_flow_error(canon, "timeout", "Google authorization timed out after 2 minutes.")
                        self._shutdown_locked()

            timer = threading.Timer(CALLBACK_TIMEOUT_SEC, _on_timeout)
            timer.daemon = True
            timer.start()
            self._timeout_timer = timer
            thread = threading.Thread(target=_serve, daemon=True)
            thread.start()
            self._server_thread = thread
            self._emit_updated(canon)

        if not os.getenv("PYTEST_CURRENT_TEST") and os.getenv("MONDAY_DISABLE_BROWSER_OPEN") != "1":
            webbrowser.open(auth_url)
        return {"started": True, "app_id": canon, "auth_url": auth_url, "redirect_uri": redirect_uri}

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

    def _mark_flow_error(self, app_id: str, code: str, message: str) -> None:
        self._flow_status = {"state": "error", "app_id": app_id, "code": code, "error": _redact_text(message)}
        self._append_log(app_id, "error", message)
        self._emit_updated(app_id)

    def _post_token(self, payload: dict[str, str]) -> tuple[int, dict[str, Any]]:
        if self._token_exchanger:
            return 200, self._token_exchanger(payload)
        resp = httpx.post(GOOGLE_TOKEN_URL, data=payload, timeout=12.0)
        try:
            data = resp.json()
        except Exception:
            data = {"error": resp.text}
        return resp.status_code, data if isinstance(data, dict) else {}

    def _complete_exchange(self, *, app_id: str, code: str, verifier: str, redirect_uri: str) -> tuple[bool, str, str]:
        cid, sec = self._client_creds()
        payload = {
            "code": code,
            "client_id": cid,
            "code_verifier": verifier,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        }
        if sec:
            payload["client_secret"] = sec
        try:
            status_code, tok = self._post_token(payload)
        except Exception as exc:
            self._mark_flow_error(app_id, "network_error", f"Could not reach Google token endpoint: {exc}")
            return False, "Could not reach Google servers. Return to MONDAY.", ""

        if status_code >= 400 or not tok.get("access_token"):
            err_code = str(tok.get("error") or f"http_{status_code}")
            desc = str(tok.get("error_description") or err_code)
            self._mark_flow_error(app_id, err_code, desc)
            return False, f"Authorization failed ({err_code}). Return to MONDAY.", ""

        sub, email = self._active_sub_and_email()
        access_token = str(tok["access_token"])
        refresh_token = str(tok.get("refresh_token") or "").strip()
        expires_in = int(tok.get("expires_in") or 3600)
        granted_list = [s for s in str(tok.get("scope") or "").split() if s in ALLOWED_GOOGLE_SCOPES]
        if not granted_list:
            granted_list = list(GOOGLE_APP_SCOPES.get(app_id, ()))

        bundle = self._read_bundle(sub)
        merged_scopes = list(dict.fromkeys([*(bundle.get("granted_scopes") or []), *granted_list]))
        # Keep Windows Credential Manager bundle compact (tokens + scopes only; non-secret check results live in SQLite).
        new_bundle = {
            "email": email or bundle.get("email") or "",
            "access_token": access_token,
            "refresh_token": refresh_token or str(bundle.get("refresh_token") or ""),
            "expires_at": int(time.time()) + max(60, expires_in),
            "granted_scopes": merged_scopes,
            "status": "connected",
            "last_error": "",
            "updated_at": utc_now_iso(),
        }
        if not self._write_bundle(sub, new_bundle, email=new_bundle["email"]):
            msg = "Could not save Google tokens to Windows Credential Manager."
            self._mark_flow_error(app_id, "cred_write_failed", msg)
            return False, msg, ""

        # Run live verification right after consent
        test_res = self.test_app_sync(app_id)
        nice_name = {
            "gmail": "Gmail",
            "google_calendar": "Calendar",
            "drive": "Google Drive",
            "docs": "Google Docs",
            "google_tasks": "Google Tasks",
        }.get(app_id, app_id)
        if test_res.get("ok"):
            self._flow_status = {"state": "connected", "app_id": app_id, "code": "", "error": ""}
            self._append_log(app_id, "ok", test_res.get("message", "Connected and verified."))
            self.db.execute(
                "UPDATE app_integrations SET connected = 1, updated_at = ? WHERE id IN (?, ?)",
                (utc_now_iso(), app_id, "calendar" if app_id == "google_calendar" else app_id),
            )
            self._emit_updated(app_id)
            return True, f"{nice_name} connected. You can return to MONDAY.", ""

        self._flow_status = {"state": "error", "app_id": app_id, "code": test_res.get("code", "test_failed"), "error": test_res.get("message", "")}
        self._emit_updated(app_id)
        return False, str(test_res.get("message") or "API verification failed. Return to MONDAY."), str(test_res.get("console_url") or "")

    def get_valid_access_token_sync(self, app_id: str | None = None) -> str | None:
        sub, email = self._active_sub_and_email()
        bundle = self._read_bundle(sub)
        if not bundle:
            return None
        if bundle.get("status") == "reconnect_needed":
            return None
        if app_id:
            canon = canonical_google_app_id(app_id)
            req = GOOGLE_APP_SCOPES.get(canon, ())
            granted = set(bundle.get("granted_scopes") or [])
            if req and not all(sc in granted for sc in req):
                return None

        now = time.time()
        access = str(bundle.get("access_token") or "").strip()
        expires_at = float(bundle.get("expires_at") or 0)
        if access and expires_at > now + 60:
            return access

        refresh = str(bundle.get("refresh_token") or "").strip()
        cid, sec = self._client_creds()
        if not refresh or not cid:
            return access or None

        payload: dict[str, str] = {
            "client_id": cid,
            "refresh_token": refresh,
            "grant_type": "refresh_token",
        }
        if sec:
            payload["client_secret"] = sec
        try:
            code, data = self._post_token(payload)
        except Exception as exc:
            self._append_log(app_id or "gmail", "error", f"Token refresh network error: {exc}")
            return None

        if code >= 400 or not data.get("access_token"):
            err = str(data.get("error") or f"http_{code}").lower()
            if "invalid_grant" in err or code in (400, 401):
                bundle["status"] = "reconnect_needed"
                bundle["access_token"] = ""
                bundle["last_error"] = "Google authorization expired or was revoked. Reconnect needed."
                self._write_bundle(sub, bundle, email=email)
                self._append_log(app_id or "gmail", "error", bundle["last_error"])
                self._emit_updated(app_id or "")
            return None

        new_tok = str(data["access_token"])
        bundle["access_token"] = new_tok
        bundle["expires_at"] = int(now) + max(60, int(data.get("expires_in") or 3600))
        bundle["status"] = "connected"
        bundle["last_error"] = ""
        self._write_bundle(sub, bundle, email=email)
        return new_tok

    async def get_valid_access_token(self, app_id: str | None = None) -> str | None:
        return await asyncio.to_thread(self.get_valid_access_token_sync, app_id)

    def _http_get(self, url: str, token: str, params: dict[str, Any] | None = None) -> httpx.Response:
        headers = {"Authorization": f"Bearer {token}"}
        if self._http_requester:
            return self._http_requester("GET", url, headers=headers, params=params, timeout=10.0)
        return httpx.get(url, headers=headers, params=params, timeout=10.0)

    def test_app_sync(self, app_id: str) -> dict[str, Any]:
        canon = canonical_google_app_id(app_id)
        if canon not in GOOGLE_APP_SCOPES:
            return {"ok": False, "code": "unknown_app", "message": f"Unsupported Google app: {app_id}"}

        sub, email = self._active_sub_and_email()
        bundle = self._read_bundle(sub)
        token = self.get_valid_access_token_sync(canon)
        if not token:
            st = self.get_app_status(canon)
            msg = "Reconnect needed." if st["reconnect_needed"] else f"{canon} is not connected yet."
            code = "reconnect_needed" if st["reconnect_needed"] else "not_connected"
            self._append_log(canon, "error", msg)
            return {"ok": False, "code": code, "message": msg}

        result: dict[str, Any]
        try:
            if canon == "gmail":
                resp = self._http_get("https://gmail.googleapis.com/gmail/v1/users/me/profile", token)
                if resp.status_code == 200:
                    data = resp.json() or {}
                    prof_email = str(data.get("emailAddress") or email or "")
                    if prof_email and not bundle.get("email"):
                        bundle["email"] = prof_email
                    result = {"ok": True, "code": "ok", "message": f"Gmail verified ({prof_email or 'connected'})."}
                else:
                    code, msg, url = parse_google_api_error(canon, resp.status_code, resp.text)
                    result = {"ok": False, "code": code, "message": msg, "console_url": url}
            elif canon == "google_calendar":
                resp = self._http_get("https://www.googleapis.com/calendar/v3/users/me/calendarList", token, {"maxResults": 5})
                if resp.status_code == 200:
                    cnt = len((resp.json() or {}).get("items") or [])
                    result = {"ok": True, "code": "ok", "message": f"Google Calendar API verified ({cnt} calendar(s))."}
                else:
                    code, msg, url = parse_google_api_error(canon, resp.status_code, resp.text)
                    result = {"ok": False, "code": code, "message": msg, "console_url": url}
            elif canon == "drive":
                resp = self._http_get("https://www.googleapis.com/drive/v3/about", token, {"fields": "user(emailAddress,displayName)"})
                if resp.status_code == 200:
                    u = (resp.json() or {}).get("user") or {}
                    result = {"ok": True, "code": "ok", "message": f"Google Drive verified ({u.get('emailAddress') or 'ok'})."}
                else:
                    code, msg, url = parse_google_api_error(canon, resp.status_code, resp.text)
                    result = {"ok": False, "code": code, "message": msg, "console_url": url}
            elif canon == "google_tasks":
                resp = self._http_get("https://tasks.googleapis.com/tasks/v1/users/@me/lists", token, {"maxResults": 5})
                if resp.status_code == 200:
                    cnt = len((resp.json() or {}).get("items") or [])
                    result = {"ok": True, "code": "ok", "message": f"Google Tasks verified ({cnt} list(s))."}
                else:
                    code, msg, url = parse_google_api_error(canon, resp.status_code, resp.text)
                    result = {"ok": False, "code": code, "message": msg, "console_url": url}
            else:  # docs — create nothing; probe a harmless read check
                doc_id = "monday-api-healthcheck-nonexistent"
                if "https://www.googleapis.com/auth/drive.file" in set(bundle.get("granted_scopes") or []):
                    dr = self._http_get(
                        "https://www.googleapis.com/drive/v3/files",
                        token,
                        {"q": "mimeType='application/vnd.google-apps.document' and trashed=false", "pageSize": 1, "fields": "files(id)"},
                    )
                    if dr.status_code == 200:
                        files = (dr.json() or {}).get("files") or []
                        if files and files[0].get("id"):
                            doc_id = str(files[0]["id"])
                resp = self._http_get(f"https://docs.googleapis.com/v1/documents/{doc_id}", token, {"fields": "documentId"})
                if resp.status_code in (200, 404):
                    result = {"ok": True, "code": "ok", "message": "Google Docs API is enabled and verified."}
                else:
                    code, msg, url = parse_google_api_error(canon, resp.status_code, resp.text)
                    result = {"ok": False, "code": code, "message": msg, "console_url": url}
        except Exception as exc:
            result = {"ok": False, "code": "network_error", "message": f"Unable to reach Google APIs: {_redact_text(str(exc))}"}

        check_row = {**result, "tested_at": utc_now_iso()}
        self._write_app_test(sub, canon, check_row)
        if result.get("ok"):
            self.db.execute(
                "UPDATE app_integrations SET connected = 1, updated_at = ? WHERE id IN (?, ?)",
                (utc_now_iso(), canon, "calendar" if canon == "google_calendar" else canon),
            )
        if result.get("code") == "reconnect_needed":
            bundle["status"] = "reconnect_needed"
            bundle["last_error"] = result["message"]
            self._write_bundle(sub, bundle, email=str(bundle.get("email") or email))
        self._append_log(canon, "ok" if result.get("ok") else "error", str(result.get("message") or ""))
        self._emit_updated(canon)
        return result

    def get_debug_report(self) -> dict[str, Any]:
        """Diagnostic status per Google app (never returns secret tokens)."""
        sub, email = self._active_sub_and_email()
        bundle = self._read_bundle(sub)
        granted = set(str(s) for s in (bundle.get("granted_scopes") or []) if s)
        token_present = bool((bundle.get("refresh_token") or "").strip() or (bundle.get("access_token") or "").strip())
        apps_report: dict[str, Any] = {}
        for aid in ("gmail", "google_calendar", "drive", "docs", "google_tasks"):
            req = list(GOOGLE_APP_SCOPES.get(aid, ()))
            chk = self._read_app_test(sub, aid, bundle)
            code = str(chk.get("code") or "")
            api_enabled: bool | None = True if chk.get("ok") else (False if code == "api_disabled" else None)
            apps_report[aid] = {
                "scope_granted": bool(req) and all(sc in granted for sc in req),
                "required_scopes": req,
                "token_present": token_present,
                "api_enabled": api_enabled,
                "last_test_result": "ok" if chk.get("ok") else (code or "not_tested"),
                "last_error": "" if chk.get("ok") else str(chk.get("message") or ""),
                "tested_at": str(chk.get("tested_at") or ""),
                "console_url": str(chk.get("console_url") or _API_CLOUD_LINKS.get(aid, ("", ""))[1]),
            }
        return {"email": email or str(bundle.get("email") or ""), "token_present": token_present, "apps": apps_report}

    async def test_app(self, app_id: str) -> dict[str, Any]:
        return await asyncio.to_thread(self.test_app_sync, app_id)

    def disconnect_app_sync(self, app_id: str) -> dict[str, Any]:
        canon = canonical_google_app_id(app_id)
        sub, email = self._active_sub_and_email()
        bundle = self._read_bundle(sub)
        required = set(GOOGLE_APP_SCOPES.get(canon, ()))
        granted = set(bundle.get("granted_scopes") or [])
        remaining = sorted(granted - required)
        bundle["granted_scopes"] = remaining
        app_tests = bundle.get("app_tests") if isinstance(bundle.get("app_tests"), dict) else {}
        app_tests.pop(canon, None)
        bundle["app_tests"] = app_tests

        other_app_scopes = {
            sc
            for k, v in GOOGLE_APP_SCOPES.items()
            if canonical_google_app_id(k) != canon
            for sc in v
        }
        has_remaining_apps = any(sc in other_app_scopes for sc in remaining)

        if not has_remaining_apps:
            tok = str(bundle.get("refresh_token") or bundle.get("access_token") or "").strip()
            if tok:
                try:
                    httpx.post(GOOGLE_REVOKE_URL, data={"token": tok}, timeout=6.0)
                except Exception:
                    pass
            delete_secret(self._secret_key(sub))
            if sub != "default":
                delete_secret(self._secret_key("default"))
        else:
            self._write_bundle(sub, bundle, email=email)

        self.db.execute(
            "UPDATE app_integrations SET connected = 0, updated_at = ? WHERE id IN (?, ?)",
            (utc_now_iso(), canon, "calendar" if canon == "google_calendar" else canon),
        )
        self._append_log(canon, "info", f"Disconnected {canon}.")
        self._emit_updated(canon)
        return self.get_app_status(canon)

    def disconnect_all(self) -> None:
        sub, _ = self._active_sub_and_email()
        for key_sub in {sub, "default"}:
            bundle = read_json_secret(self._secret_key(key_sub)) or {}
            tok = str(bundle.get("refresh_token") or bundle.get("access_token") or "").strip()
            if tok:
                try:
                    httpx.post(GOOGLE_REVOKE_URL, data={"token": tok}, timeout=6.0)
                except Exception:
                    pass
            delete_secret(self._secret_key(key_sub))
        self.db.execute(
            "UPDATE app_integrations SET connected = 0, updated_at = ? WHERE id IN ('gmail','calendar','google_calendar','drive','docs','google_tasks')",
            (utc_now_iso(),),
        )
        self._emit_updated("")
