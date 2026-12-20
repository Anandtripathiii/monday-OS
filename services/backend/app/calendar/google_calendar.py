from __future__ import annotations

import base64
import hashlib
import http.server
import os
import secrets
import threading
import urllib.parse
import uuid
import webbrowser
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from app.core.events import EventBus
from app.db.database import Database, utc_now_iso


GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_CAL_BASE = "https://www.googleapis.com/calendar/v3"
CALENDAR_SCOPES = "https://www.googleapis.com/auth/calendar.events https://www.googleapis.com/auth/userinfo.email"


def _normalize_iso(dt_str: str, default_offset_hours: int = 0) -> str:
    s = (dt_str or "").strip()
    if s:
        try:
            # Handle YYYY-MM-DD HH:MM or full ISO
            if len(s) == 10 and s.count("-") == 2:
                return f"{s}T09:00:00+05:30"
            parsed = datetime.fromisoformat(s.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                local_tz = datetime.now().astimezone().tzinfo or timezone.utc
                parsed = parsed.replace(tzinfo=local_tz)
            return parsed.isoformat()
        except Exception:
            pass
    base = datetime.now().astimezone().replace(second=0, microsecond=0) + timedelta(hours=default_offset_hours)
    return base.isoformat()


class GoogleCalendarSyncService:
    """
    Two-way Calendar engine backed by SQLite + Google Calendar v3 REST API.
    - Adding/editing/deleting events in MONDAY immediately mirrors to Google Calendar when connected.
    - Works offline with pending_push state so offline additions push automatically on next sync.
    """

    def __init__(self, *, db: Database, event_bus: EventBus) -> None:
        self.db = db
        self.event_bus = event_bus
        self._oauth_server_thread: threading.Thread | None = None
        self._oauth_status: dict[str, Any] = {"state": "idle", "error": ""}

    def _prefs(self) -> dict[str, Any]:
        return self.db.fetch_one("SELECT * FROM users_preferences WHERE id = 'default'") or {}

    def _update_cal_prefs(self, patch: dict[str, Any]) -> None:
        if not patch:
            return
        fields = [f"{k} = ?" for k in patch] + ["updated_at = ?"]
        vals = [int(v) if isinstance(v, bool) else v for v in patch.values()] + [utc_now_iso()]
        self.db.execute(f"UPDATE users_preferences SET {', '.join(fields)} WHERE id = 'default'", tuple(vals))

    def get_status(self) -> dict[str, Any]:
        p = self._prefs()
        pending_row = self.db.fetch_one("SELECT COUNT(*) AS cnt FROM calendar_events WHERE sync_status = 'pending_push'")
        total_row = self.db.fetch_one("SELECT COUNT(*) AS cnt FROM calendar_events")
        has_client_id = bool((os.getenv("MONDAY_GOOGLE_DESKTOP_CLIENT_ID") or p.get("google_cal_client_id") or "").strip())
        connected = bool(p.get("google_cal_connected")) and bool(
            (p.get("google_cal_refresh_token") or "").strip() or (p.get("google_cal_access_token") or "").strip()
        )
        return {
            "connected": connected,
            "email": p.get("google_cal_email") or "",
            "has_oauth_client": has_client_id,
            "auto_sync": bool(p.get("google_cal_auto_sync", 1)),
            "last_sync": p.get("google_cal_last_sync") or "",
            "pending_push_count": int((pending_row or {}).get("cnt", 0) or 0),
            "total_events": int((total_row or {}).get("cnt", 0) or 0),
            "oauth_flow": self._oauth_status,
        }

    def configure_credentials(
        self,
        *,
        client_id: str | None = None,
        client_secret: str | None = None,
        refresh_token: str | None = None,
        access_token: str | None = None,
        email: str | None = None,
    ) -> dict[str, Any]:
        patch: dict[str, Any] = {}
        if client_id is not None:
            patch["google_cal_client_id"] = client_id.strip()
        if client_secret is not None:
            patch["google_cal_client_secret"] = client_secret.strip()
        if refresh_token is not None:
            patch["google_cal_refresh_token"] = refresh_token.strip()
        if access_token is not None:
            patch["google_cal_access_token"] = access_token.strip()
        if email is not None:
            patch["google_cal_email"] = email.strip()
        if (refresh_token and refresh_token.strip()) or (access_token and access_token.strip()):
            patch["google_cal_connected"] = 1
        self._update_cal_prefs(patch)
        return self.get_status()

    def disconnect(self) -> dict[str, Any]:
        self._update_cal_prefs({
            "google_cal_access_token": "",
            "google_cal_refresh_token": "",
            "google_cal_connected": 0,
            "google_cal_email": "",
        })
        self._oauth_status = {"state": "disconnected", "error": ""}
        return self.get_status()

    async def start_oauth_pkce_flow(self) -> dict[str, Any]:
        """Launch standard desktop OAuth2 PKCE consent flow with localhost loopback callback."""
        p = self._prefs()
        client_id = str(os.getenv("MONDAY_GOOGLE_DESKTOP_CLIENT_ID") or p.get("google_cal_client_id") or "").strip()
        client_secret = str(p.get("google_cal_client_secret") or "").strip()
        if not client_id:
            return {
                "started": False,
                "reason": "Google sign-in requires a MONDAY desktop OAuth client. Configure MONDAY_GOOGLE_DESKTOP_CLIENT_ID before starting the app.",
            }

        if self._oauth_server_thread and self._oauth_server_thread.is_alive():
            return {"started": False, "reason": "A Google authorization attempt is already open."}

        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).decode("ascii").rstrip("=")
        state = secrets.token_urlsafe(16)
        service_ref = self

        class _CallbackHandler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                parsed = urllib.parse.urlparse(self.path)
                qs = urllib.parse.parse_qs(parsed.query)
                received_state = (qs.get("state") or [""])[0]
                if parsed.path != "/callback" or not secrets.compare_digest(received_state.encode(), state.encode()):
                    self.send_error(400, "Invalid OAuth callback.")
                    return

                code = (qs.get("code") or [""])[0]
                if code and "error" not in qs and service_ref._oauth_status["state"] == "waiting_consent":
                    service_ref._exchange_code_sync(
                        code=code,
                        verifier=verifier,
                        redirect_uri=f"http://127.0.0.1:{self.server.server_port}/callback",
                        client_id=client_id,
                        client_secret=client_secret,
                    )
                else:
                    service_ref._oauth_status = {"state": "error", "error": "Google authorization was cancelled."}
                connected = service_ref._oauth_status["state"] == "connected"
                self.send_response(200 if connected else 400)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.end_headers()
                self.wfile.write(b"Google Calendar authorized. Return to MONDAY." if connected else
                                 b"Google Calendar authorization failed. Return to MONDAY to retry.")
                threading.Thread(target=self.server.shutdown, daemon=True).start()

            def log_message(self, format: str, *args: Any) -> None:
                return

        server = http.server.HTTPServer(("127.0.0.1", 0), _CallbackHandler)
        redirect_uri = f"http://127.0.0.1:{server.server_port}/callback"
        params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": CALENDAR_SCOPES,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
        }
        signed_in_email = str(p.get("account_email") or "").strip()
        if signed_in_email:
            params["login_hint"] = signed_in_email
        auth_url = f"{GOOGLE_AUTH_URL}?{urllib.parse.urlencode(params)}"
        self._oauth_status = {"state": "waiting_consent", "error": ""}

        def _serve() -> None:
            timer = threading.Timer(180, server.shutdown)
            timer.daemon = True
            timer.start()
            try:
                server.serve_forever()
            finally:
                timer.cancel()
                server.server_close()
                if self._oauth_status["state"] == "waiting_consent":
                    self._oauth_status = {"state": "error", "error": "Google authorization timed out."}

        self._oauth_server_thread = threading.Thread(target=_serve, daemon=True)
        self._oauth_server_thread.start()
        if not os.getenv("PYTEST_CURRENT_TEST"):
            webbrowser.open(auth_url)
        return {"started": True, "auth_url": auth_url, "redirect_uri": redirect_uri}

    def _exchange_code_sync(self, *, code: str, verifier: str, redirect_uri: str, client_id: str, client_secret: str) -> None:
        try:
            payload = {
                "code": code,
                "client_id": client_id,
                "code_verifier": verifier,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            }
            if client_secret:
                payload["client_secret"] = client_secret
            resp = httpx.post(GOOGLE_TOKEN_URL, data=payload, timeout=12.0)
            data = resp.json()
            if resp.status_code == 200 and data.get("access_token"):
                email = ""
                try:
                    ui = httpx.get(
                        "https://www.googleapis.com/oauth2/v2/userinfo",
                        headers={"Authorization": f"Bearer {data['access_token']}"},
                        timeout=6.0,
                    )
                    if ui.status_code == 200:
                        email = str((ui.json() or {}).get("email") or "")
                except Exception:
                    pass
                self.configure_credentials(
                    access_token=data.get("access_token"),
                    refresh_token=data.get("refresh_token") or None,
                    email=email or None,
                )
                self._oauth_status = {"state": "connected", "error": ""}
            else:
                self._oauth_status = {"state": "error", "error": data.get("error_description") or data.get("error") or f"HTTP {resp.status_code}"}
        except Exception as exc:
            self._oauth_status = {"state": "error", "error": str(exc)}

    async def _get_valid_access_token(self) -> str | None:
        p = self._prefs()
        access = str(p.get("google_cal_access_token") or "").strip()
        refresh = str(p.get("google_cal_refresh_token") or "").strip()
        client_id = str(os.getenv("MONDAY_GOOGLE_DESKTOP_CLIENT_ID") or p.get("google_cal_client_id") or "").strip()
        client_secret = str(p.get("google_cal_client_secret") or "").strip()
        if not bool(p.get("google_cal_connected")):
            return None
        if refresh and client_id:
            try:
                async with httpx.AsyncClient(timeout=8.0) as client:
                    payload = {
                        "client_id": client_id,
                        "refresh_token": refresh,
                        "grant_type": "refresh_token",
                    }
                    if client_secret:
                        payload["client_secret"] = client_secret
                    res = await client.post(GOOGLE_TOKEN_URL, data=payload)
                    if res.status_code == 200:
                        tok = (res.json() or {}).get("access_token")
                        if tok:
                            self._update_cal_prefs({"google_cal_access_token": tok})
                            return str(tok)
            except Exception:
                pass
        return access or None

    async def _push_event_to_google(self, ev: dict[str, Any], token: str) -> tuple[str | None, str | None]:
        body: dict[str, Any] = {
            "summary": ev["title"],
            "description": ev.get("description") or "",
            "location": ev.get("location") or "",
        }
        if ev.get("all_day"):
            body["start"] = {"date": ev["start_at"][:10]}
            body["end"] = {"date": ev["end_at"][:10]}
        else:
            body["start"] = {"dateTime": ev["start_at"]}
            body["end"] = {"dateTime": ev["end_at"]}

        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                gid = str(ev.get("google_event_id") or "").strip()
                if gid:
                    resp = await client.patch(f"{GOOGLE_CAL_BASE}/calendars/primary/events/{gid}", headers=headers, json=body)
                else:
                    resp = await client.post(f"{GOOGLE_CAL_BASE}/calendars/primary/events", headers=headers, json=body)
                if resp.status_code in (200, 201):
                    data = resp.json()
                    return str(data.get("id") or gid), None
                return None, f"Google Calendar API HTTP {resp.status_code}: {resp.text[:160]}"
        except Exception as exc:
            return None, str(exc)

    async def create_event(
        self,
        *,
        title: str,
        start_at: str,
        end_at: str = "",
        description: str = "",
        location: str = "",
        all_day: bool = False,
        reminder_minutes: int = 15,
    ) -> dict[str, Any]:
        clean_title = (title or "").strip()
        if not clean_title:
            raise ValueError("Calendar event title cannot be empty")
        start_iso = _normalize_iso(start_at, 0)
        if end_at:
            end_iso = _normalize_iso(end_at, 1)
        else:
            try:
                end_iso = (datetime.fromisoformat(start_iso) + timedelta(hours=1)).isoformat()
            except Exception:
                end_iso = _normalize_iso("", 1)

        eid = str(uuid.uuid4())
        now = utc_now_iso()
        p = self._prefs()
        connected = bool(p.get("google_cal_connected"))
        sync_status = "pending_push" if connected else "local_only"

        self.db.execute(
            """
            INSERT INTO calendar_events
            (id, google_event_id, calendar_id, title, description, location, start_at, end_at, all_day, reminder_minutes, source, sync_status, last_synced_at, created_at, updated_at)
            VALUES (?, '', 'primary', ?, ?, ?, ?, ?, ?, ?, 'local', ?, '', ?, ?)
            """,
            (eid, clean_title, description.strip(), location.strip(), start_iso, end_iso, int(all_day), int(reminder_minutes), sync_status, now, now),
        )
        ev = self.get_event(eid) or {}

        # Push immediately to Google Calendar if connected
        push_error = None
        if connected:
            token = await self._get_valid_access_token()
            if token:
                gid, err = await self._push_event_to_google(ev, token)
                if gid:
                    self.db.execute(
                        "UPDATE calendar_events SET google_event_id = ?, sync_status = 'synced', last_synced_at = ?, updated_at = ? WHERE id = ?",
                        (gid, utc_now_iso(), utc_now_iso(), eid),
                    )
                    ev = self.get_event(eid) or ev
                elif err:
                    push_error = err

        await self.event_bus.emit("calendar_updated", {"event": ev, "action": "created", "error": push_error})
        return {**ev, "google_push_error": push_error}

    async def delete_event(self, eid: str) -> dict[str, Any]:
        ev = self.get_event(eid)
        if not ev:
            return {"deleted": False}
        gid = str(ev.get("google_event_id") or "").strip()
        if gid:
            token = await self._get_valid_access_token()
            if token:
                try:
                    async with httpx.AsyncClient(timeout=8.0) as client:
                        await client.delete(
                            f"{GOOGLE_CAL_BASE}/calendars/primary/events/{gid}",
                            headers={"Authorization": f"Bearer {token}"},
                        )
                except Exception:
                    pass
        self.db.execute("DELETE FROM calendar_events WHERE id = ?", (eid,))
        await self.event_bus.emit("calendar_updated", {"id": eid, "action": "deleted"})
        return {"deleted": True, "id": eid}

    async def sync_now(self) -> dict[str, Any]:
        token = await self._get_valid_access_token()
        if not token:
            return {"ok": False, "pushed": 0, "pulled": 0, "error": "Google Calendar is not connected yet."}

        pushed = 0
        pulled = 0
        errors: list[str] = []

        # 1. Push pending local events to Google Calendar
        pending = self.db.fetch_all("SELECT * FROM calendar_events WHERE sync_status IN ('pending_push', 'local_only') ORDER BY start_at ASC")
        for ev in pending:
            gid, err = await self._push_event_to_google(ev, token)
            if gid:
                self.db.execute(
                    "UPDATE calendar_events SET google_event_id = ?, sync_status = 'synced', last_synced_at = ?, updated_at = ? WHERE id = ?",
                    (gid, utc_now_iso(), utc_now_iso(), ev["id"]),
                )
                pushed += 1
            elif err:
                errors.append(err)

        # 2. Pull upcoming Google Calendar events into local store
        try:
            t_min = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
            t_max = (datetime.now(timezone.utc) + timedelta(days=45)).isoformat()
            async with httpx.AsyncClient(timeout=12.0) as client:
                resp = await client.get(
                    f"{GOOGLE_CAL_BASE}/calendars/primary/events",
                    headers={"Authorization": f"Bearer {token}"},
                    params={"timeMin": t_min, "timeMax": t_max, "singleEvents": "true", "orderBy": "startTime", "maxResults": 80},
                )
                if resp.status_code == 200:
                    items = (resp.json() or {}).get("items") or []
                    now = utc_now_iso()
                    for item in items:
                        gid = str(item.get("id") or "")
                        if not gid or item.get("status") == "cancelled":
                            continue
                        st = item.get("start") or {}
                        en = item.get("end") or {}
                        all_day = 1 if st.get("date") else 0
                        s_iso = st.get("dateTime") or (f"{st.get('date')}T00:00:00" if st.get("date") else now)
                        e_iso = en.get("dateTime") or (f"{en.get('date')}T23:59:59" if en.get("date") else s_iso)
                        existing = self.db.fetch_one("SELECT id FROM calendar_events WHERE google_event_id = ?", (gid,))
                        if existing:
                            self.db.execute(
                                "UPDATE calendar_events SET title = ?, description = ?, location = ?, start_at = ?, end_at = ?, all_day = ?, sync_status = 'synced', last_synced_at = ?, updated_at = ? WHERE id = ?",
                                (item.get("summary") or "Untitled Event", item.get("description") or "", item.get("location") or "", s_iso, e_iso, all_day, now, now, existing["id"]),
                            )
                        else:
                            self.db.execute(
                                "INSERT INTO calendar_events (id, google_event_id, calendar_id, title, description, location, start_at, end_at, all_day, reminder_minutes, source, sync_status, last_synced_at, created_at, updated_at) VALUES (?, ?, 'primary', ?, ?, ?, ?, ?, ?, 15, 'google', 'synced', ?, ?, ?)",
                                (str(uuid.uuid4()), gid, item.get("summary") or "Untitled Event", item.get("description") or "", item.get("location") or "", s_iso, e_iso, all_day, now, now, now),
                            )
                        pulled += 1
                else:
                    errors.append(f"Pull HTTP {resp.status_code}")
        except Exception as exc:
            errors.append(str(exc))

        self._update_cal_prefs({"google_cal_last_sync": utc_now_iso()})
        await self.event_bus.emit("calendar_updated", {"action": "synced", "pushed": pushed, "pulled": pulled})
        return {"ok": len(errors) == 0, "pushed": pushed, "pulled": pulled, "errors": errors}

    def list_events(self, *, upcoming_only: bool = False, limit: int = 100) -> list[dict[str, Any]]:
        if upcoming_only:
            cutoff = (datetime.now().astimezone() - timedelta(hours=4)).isoformat()
            return self.db.fetch_all(
                "SELECT * FROM calendar_events WHERE end_at >= ? ORDER BY start_at ASC LIMIT ?",
                (cutoff, limit),
            )
        return self.db.fetch_all("SELECT * FROM calendar_events ORDER BY start_at ASC LIMIT ?", (limit,))

    def get_event(self, eid: str) -> dict[str, Any] | None:
        return self.db.fetch_one("SELECT * FROM calendar_events WHERE id = ?", (eid,))
