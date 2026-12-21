from __future__ import annotations

import asyncio
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from app.auth.google_account import GoogleAccountService, parse_google_api_error
from app.core.events import EventBus
from app.db.database import Database, utc_now_iso

GOOGLE_CAL_BASE = "https://www.googleapis.com/calendar/v3"


def _normalize_iso(dt_str: str, default_offset_hours: int = 0) -> str:
    s = (dt_str or "").strip()
    if s:
        try:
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
    Unified Calendar engine backed by SQLite + `GoogleAccountService` (Google Calendar v3 `syncToken`)
    + optional `MicrosoftAccountService` (Outlook Graph Calendar) + explicit `Local calendar` source.
    """

    def __init__(
        self,
        *,
        db: Database,
        event_bus: EventBus,
        google_account: GoogleAccountService | None = None,
        microsoft_account: Any | None = None,
    ) -> None:
        self.db = db
        self.event_bus = event_bus
        self.google_account = google_account
        self.microsoft_account = microsoft_account

    def attach_services(self, *, google_account: GoogleAccountService | None = None, microsoft_account: Any | None = None) -> None:
        if google_account is not None:
            self.google_account = google_account
        if microsoft_account is not None:
            self.microsoft_account = microsoft_account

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
        g_st = self.google_account.get_app_status("google_calendar") if self.google_account else {
            "connected": False,
            "state": "not_connected",
            "reconnect_needed": False,
            "email": "",
            "has_oauth_client": False,
            "signed_in": False,
            "summary": "Not connected",
            "logs": [],
            "flow": {"state": "idle"},
        }
        ms_st = self.microsoft_account.get_status() if self.microsoft_account else {
            "connected": False,
            "state": "not_connected",
            "email": "",
            "has_client_id": False,
            "summary": "Not connected",
            "logs": [],
        }
        pref_source = str(p.get("calendar_default_source") or "auto")
        if pref_source not in ("auto", "google", "outlook", "local"):
            pref_source = "auto"
        active_source = (
            pref_source
            if pref_source in ("local",)
            else ("google" if g_st.get("connected") else ("outlook" if ms_st.get("connected") else "local"))
        )
        if pref_source == "google" and g_st.get("connected"):
            active_source = "google"
        elif pref_source == "outlook" and ms_st.get("connected"):
            active_source = "outlook"

        return {
            "connected": bool(g_st.get("connected")),
            "state": g_st.get("state", "not_connected"),
            "reconnect_needed": bool(g_st.get("reconnect_needed")),
            "email": str(g_st.get("email") or ""),
            "has_oauth_client": bool(g_st.get("has_oauth_client")),
            "signed_in": bool(g_st.get("signed_in")),
            "summary": str(g_st.get("summary") or "Not connected"),
            "console_url": str(g_st.get("console_url") or ""),
            "auto_sync": bool(p.get("google_cal_auto_sync", 1)),
            "last_sync": p.get("google_cal_last_sync") or "",
            "has_sync_token": bool((p.get("google_cal_sync_token") or "").strip()),
            "pending_push_count": int((pending_row or {}).get("cnt", 0) or 0),
            "total_events": int((total_row or {}).get("cnt", 0) or 0),
            "oauth_flow": g_st.get("flow") or {"state": "idle"},
            "logs": g_st.get("logs") or [],
            "default_source": pref_source,
            "active_source": active_source,
            "microsoft": ms_st,
        }

    def configure_credentials(
        self,
        *,
        client_id: str | None = None,
        client_secret: str | None = None,
        default_source: str | None = None,
        access_token: str | None = None,
        refresh_token: str | None = None,
        email: str | None = None,
        **_: Any,
    ) -> dict[str, Any]:
        if (client_id is not None or client_secret is not None) and self.google_account:
            self.google_account.signin.save_client_config(client_id=client_id, client_secret=client_secret)
        if default_source in ("auto", "google", "outlook", "local"):
            self._update_cal_prefs({"calendar_default_source": default_source})
        if self.google_account and ((access_token and access_token.strip()) or (refresh_token and refresh_token.strip())):
            sub, active_email = self.google_account._active_sub_and_email()
            bundle = self.google_account._read_bundle(sub)
            granted = list(dict.fromkeys([*(bundle.get("granted_scopes") or []), "https://www.googleapis.com/auth/calendar.events"]))
            new_bundle = {
                **bundle,
                "email": (email or bundle.get("email") or active_email or "").strip(),
                "access_token": (access_token or bundle.get("access_token") or "").strip(),
                "refresh_token": (refresh_token or bundle.get("refresh_token") or "").strip(),
                "expires_at": int(time.time()) + 3600,
                "granted_scopes": granted,
                "status": "connected",
            }
            self.google_account._write_bundle(sub, new_bundle, email=new_bundle["email"])
        return self.get_status()

    def disconnect(self) -> dict[str, Any]:
        if self.google_account:
            self.google_account.disconnect_app_sync("google_calendar")
        self._update_cal_prefs({
            "google_cal_connected": 0,
            "google_cal_email": "",
            "google_cal_sync_token": "",
        })
        return self.get_status()

    async def start_oauth_pkce_flow(self) -> dict[str, Any]:
        if not self.google_account:
            return {"started": False, "reason": "Google account service is unavailable."}
        res = await asyncio.to_thread(self.google_account.start_app_consent, "google_calendar")
        if not res.get("started"):
            return {"started": False, "reason": str(res.get("error") or "Could not start Google authorization."), **res}
        return res

    async def _get_valid_access_token(self) -> str | None:
        if not self.google_account:
            return None
        return await self.google_account.get_valid_access_token("google_calendar")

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
                _code, friendly, _url = parse_google_api_error("google_calendar", resp.status_code, resp.text)
                return None, friendly
        except Exception as exc:
            return None, str(exc)

    async def create_event(
        self,
        *,
        title: str,
        start_at: str = "",
        end_at: str = "",
        description: str = "",
        location: str = "",
        all_day: bool = False,
        reminder_minutes: int = 15,
        source: str = "auto",
    ) -> dict[str, Any]:
        eid = str(uuid.uuid4())
        now = utc_now_iso()
        start_iso = _normalize_iso(start_at, default_offset_hours=1)
        if end_at:
            end_iso = _normalize_iso(end_at, default_offset_hours=2)
        else:
            try:
                end_iso = (datetime.fromisoformat(start_iso) + timedelta(hours=1)).isoformat()
            except Exception:
                end_iso = _normalize_iso("", default_offset_hours=2)

        st = self.get_status()
        target_source = source if source in ("google", "outlook", "local") else st.get("active_source", "local")
        google_event_id = ""
        calendar_id = target_source if target_source != "google" else "primary"
        sync_status = "local_only" if target_source == "local" else "pending_push"
        push_error: str | None = None

        if target_source == "google":
            token = await self._get_valid_access_token()
            if token:
                gid, err = await self._push_event_to_google(
                    {"title": title.strip() or "Untitled Event", "description": description, "location": location, "start_at": start_iso, "end_at": end_iso, "all_day": all_day},
                    token,
                )
                if gid:
                    google_event_id = gid
                    sync_status = "synced"
                else:
                    push_error = err
        elif target_source == "outlook" and self.microsoft_account:
            created_ms = await self.microsoft_account.create_calendar_event(
                title=title.strip() or "Untitled Event",
                start_at=start_iso,
                end_at=end_iso,
                location=location,
                description=description,
            )
            if created_ms and created_ms.get("id"):
                google_event_id = f"ms:{created_ms['id']}"
                sync_status = "synced"
            else:
                push_error = "Could not push to Outlook Calendar; saved locally."

        self.db.execute(
            """
            INSERT INTO calendar_events
            (id, google_event_id, calendar_id, title, description, location, start_at, end_at, all_day, reminder_minutes, source, sync_status, last_synced_at, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                eid,
                google_event_id,
                calendar_id,
                title.strip() or "Untitled Event",
                description.strip(),
                location.strip(),
                start_iso,
                end_iso,
                1 if all_day else 0,
                int(reminder_minutes),
                target_source,
                sync_status,
                now if sync_status == "synced" else "",
                now,
                now,
            ),
        )
        ev = self.get_event(eid) or {}
        await self.event_bus.emit("calendar_updated", {"event": ev, "action": "created", "error": push_error})
        return {**ev, "google_push_error": push_error}

    async def update_event(
        self,
        eid: str,
        *,
        title: str | None = None,
        start_at: str | None = None,
        end_at: str | None = None,
        description: str | None = None,
        location: str | None = None,
        all_day: bool | None = None,
    ) -> dict[str, Any]:
        existing = self.get_event(eid)
        if not existing:
            return {"updated": False, "error": "Event not found"}

        new_title = title.strip() if title is not None else existing["title"]
        new_start = _normalize_iso(start_at) if start_at is not None else existing["start_at"]
        if end_at is not None:
            new_end = _normalize_iso(end_at)
        elif start_at is not None:
            try:
                old_dur = datetime.fromisoformat(existing["end_at"]) - datetime.fromisoformat(existing["start_at"])
                if old_dur.total_seconds() <= 0:
                    old_dur = timedelta(hours=1)
                new_end = (datetime.fromisoformat(new_start) + old_dur).isoformat()
            except Exception:
                new_end = existing["end_at"]
        else:
            new_end = existing["end_at"]
        new_desc = description.strip() if description is not None else existing.get("description", "")
        new_loc = location.strip() if location is not None else existing.get("location", "")
        new_all_day = (1 if all_day else 0) if all_day is not None else int(existing.get("all_day", 0))
        now = utc_now_iso()

        updated_payload = {
            **existing,
            "title": new_title,
            "description": new_desc,
            "location": new_loc,
            "start_at": new_start,
            "end_at": new_end,
            "all_day": new_all_day,
        }
        sync_status = existing.get("sync_status", "local_only")
        push_error: str | None = None

        gid = str(existing.get("google_event_id") or "").strip()
        if existing.get("source") == "google":
            token = await self._get_valid_access_token()
            if token:
                new_gid, err = await self._push_event_to_google(updated_payload, token)
                if new_gid:
                    gid = new_gid
                    sync_status = "synced"
                else:
                    sync_status = "pending_push"
                    push_error = err
            else:
                sync_status = "pending_push"
        elif existing.get("source") == "outlook" and gid.startswith("ms:") and self.microsoft_account:
            token = await asyncio.to_thread(self.microsoft_account.get_valid_access_token_sync)
            if token:
                ms_id = gid[3:]
                try:
                    async with httpx.AsyncClient(timeout=10.0) as client:
                        resp = await client.patch(
                            f"https://graph.microsoft.com/v1.0/me/events/{ms_id}",
                            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                            json={
                                "subject": new_title,
                                "location": {"displayName": new_loc},
                                "body": {"contentType": "Text", "content": new_desc},
                                "start": {"dateTime": new_start, "timeZone": "UTC"},
                                "end": {"dateTime": new_end, "timeZone": "UTC"},
                            },
                        )
                        if resp.status_code not in (200, 204):
                            push_error = f"Outlook update HTTP {resp.status_code}"
                except Exception as exc:
                    push_error = str(exc)

        self.db.execute(
            """
            UPDATE calendar_events
            SET title = ?, description = ?, location = ?, start_at = ?, end_at = ?, all_day = ?,
                google_event_id = ?, sync_status = ?, last_synced_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                new_title,
                new_desc,
                new_loc,
                new_start,
                new_end,
                new_all_day,
                gid,
                sync_status,
                now if sync_status == "synced" else existing.get("last_synced_at", ""),
                now,
                eid,
            ),
        )
        ev = self.get_event(eid) or {}
        await self.event_bus.emit("calendar_updated", {"event": ev, "action": "updated", "error": push_error})
        return {"updated": True, **ev, "google_push_error": push_error}

    async def delete_event(self, eid: str) -> dict[str, Any]:
        ev = self.get_event(eid)
        if not ev:
            return {"deleted": False}
        gid = str(ev.get("google_event_id") or "").strip()
        if ev.get("source") == "google" and gid:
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
        elif ev.get("source") == "outlook" and gid.startswith("ms:") and self.microsoft_account:
            token = await asyncio.to_thread(self.microsoft_account.get_valid_access_token_sync)
            if token:
                try:
                    async with httpx.AsyncClient(timeout=8.0) as client:
                        await client.delete(
                            f"https://graph.microsoft.com/v1.0/me/events/{gid[3:]}",
                            headers={"Authorization": f"Bearer {token}"},
                        )
                except Exception:
                    pass
        self.db.execute("DELETE FROM calendar_events WHERE id = ?", (eid,))
        await self.event_bus.emit("calendar_updated", {"id": eid, "action": "deleted"})
        return {"deleted": True, "id": eid}

    def _upsert_google_item(self, item: dict[str, Any]) -> str:
        gid = str(item.get("id") or "")
        if not gid:
            return "ignored"
        if item.get("status") == "cancelled":
            self.db.execute("DELETE FROM calendar_events WHERE google_event_id = ?", (gid,))
            return "deleted"
        st = item.get("start") or {}
        en = item.get("end") or {}
        now = utc_now_iso()
        all_day = 1 if st.get("date") else 0
        s_iso = st.get("dateTime") or (f"{st.get('date')}T00:00:00" if st.get("date") else now)
        e_iso = en.get("dateTime") or (f"{en.get('date')}T23:59:59" if en.get("date") else s_iso)
        existing = self.db.fetch_one("SELECT id FROM calendar_events WHERE google_event_id = ?", (gid,))
        if existing:
            self.db.execute(
                """
                UPDATE calendar_events
                SET title = ?, description = ?, location = ?, start_at = ?, end_at = ?, all_day = ?,
                    source = 'google', sync_status = 'synced', last_synced_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    item.get("summary") or "Untitled Event",
                    item.get("description") or "",
                    item.get("location") or "",
                    s_iso,
                    e_iso,
                    all_day,
                    now,
                    now,
                    existing["id"],
                ),
            )
        else:
            self.db.execute(
                """
                INSERT INTO calendar_events
                (id, google_event_id, calendar_id, title, description, location, start_at, end_at, all_day, reminder_minutes, source, sync_status, last_synced_at, created_at, updated_at)
                VALUES (?, ?, 'primary', ?, ?, ?, ?, ?, ?, 15, 'google', 'synced', ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    gid,
                    item.get("summary") or "Untitled Event",
                    item.get("description") or "",
                    item.get("location") or "",
                    s_iso,
                    e_iso,
                    all_day,
                    now,
                    now,
                    now,
                ),
            )
        return "upserted"

    async def sync_now(self, *, force_full: bool = False) -> dict[str, Any]:
        token = await self._get_valid_access_token()
        ms_connected = bool(self.microsoft_account and self.microsoft_account.get_status().get("connected"))
        if not token and not ms_connected:
            return {"ok": False, "pushed": 0, "pulled": 0, "error": "No calendar account connected."}

        pushed = 0
        pulled = 0
        removed = 0
        errors: list[str] = []
        mode = "full"

        if token:
            # 1. Push pending Google events (keep pure 'local' events untouched as local_only)
            pending = self.db.fetch_all(
                "SELECT * FROM calendar_events WHERE sync_status = 'pending_push' AND source = 'google' ORDER BY start_at ASC"
            )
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

            # 2. Pull changes via syncToken incremental sync (or full range on first run / 410)
            p = self._prefs()
            sync_token = "" if force_full else str(p.get("google_cal_sync_token") or "").strip()
            try:
                async with httpx.AsyncClient(timeout=12.0) as client:
                    use_incremental = bool(sync_token)
                    for attempt in range(2):
                        params: dict[str, Any]
                        if use_incremental and sync_token:
                            mode = "incremental_sync_token"
                            params = {"syncToken": sync_token, "maxResults": 250}
                        else:
                            mode = "full"
                            t_min = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
                            t_max = (datetime.now(timezone.utc) + timedelta(days=90)).isoformat()
                            params = {"timeMin": t_min, "timeMax": t_max, "singleEvents": "true", "maxResults": 250}

                        page_token = ""
                        next_sync_token = ""
                        reset_needed = False
                        while True:
                            req_params = {**params}
                            if page_token:
                                req_params["pageToken"] = page_token
                            resp = await client.get(
                                f"{GOOGLE_CAL_BASE}/calendars/primary/events",
                                headers={"Authorization": f"Bearer {token}"},
                                params=req_params,
                            )
                            if resp.status_code == 410 and use_incremental:
                                sync_token = ""
                                use_incremental = False
                                reset_needed = True
                                self._update_cal_prefs({"google_cal_sync_token": ""})
                                break
                            if resp.status_code != 200:
                                _code, friendly, _url = parse_google_api_error("google_calendar", resp.status_code, resp.text)
                                errors.append(friendly)
                                break
                            payload = resp.json() or {}
                            for item in payload.get("items") or []:
                                res_kind = self._upsert_google_item(item)
                                if res_kind == "deleted":
                                    removed += 1
                                elif res_kind == "upserted":
                                    pulled += 1
                            page_token = str(payload.get("nextPageToken") or "")
                            if payload.get("nextSyncToken"):
                                next_sync_token = str(payload["nextSyncToken"])
                            if not page_token:
                                break
                        if next_sync_token:
                            self._update_cal_prefs({"google_cal_sync_token": next_sync_token})
                        if not reset_needed:
                            break
            except Exception as exc:
                errors.append(str(exc))

        if ms_connected and self.microsoft_account:
            try:
                ms_events = await self.microsoft_account.list_calendar_events()
                now = utc_now_iso()
                for mev in ms_events:
                    ms_gid = f"ms:{mev['external_id']}"
                    existing = self.db.fetch_one("SELECT id FROM calendar_events WHERE google_event_id = ?", (ms_gid,))
                    if existing:
                        self.db.execute(
                            "UPDATE calendar_events SET title = ?, description = ?, location = ?, start_at = ?, end_at = ?, all_day = ?, sync_status = 'synced', last_synced_at = ?, updated_at = ? WHERE id = ?",
                            (mev["title"], mev["description"], mev["location"], mev["start_at"], mev["end_at"], 1 if mev["all_day"] else 0, now, now, existing["id"]),
                        )
                    else:
                        self.db.execute(
                            "INSERT INTO calendar_events (id, google_event_id, calendar_id, title, description, location, start_at, end_at, all_day, reminder_minutes, source, sync_status, last_synced_at, created_at, updated_at) VALUES (?, ?, 'outlook', ?, ?, ?, ?, ?, ?, 15, 'outlook', 'synced', ?, ?, ?)",
                            (str(uuid.uuid4()), ms_gid, mev["title"], mev["description"], mev["location"], mev["start_at"], mev["end_at"], 1 if mev["all_day"] else 0, now, now, now),
                        )
                    pulled += 1
            except Exception as exc:
                errors.append(f"Outlook sync: {exc}")

        self._update_cal_prefs({"google_cal_last_sync": utc_now_iso()})
        await self.event_bus.emit("calendar_updated", {"action": "synced", "pushed": pushed, "pulled": pulled, "removed": removed, "mode": mode})
        return {"ok": len(errors) == 0, "pushed": pushed, "pulled": pulled, "removed": removed, "mode": mode, "errors": errors}

    def list_events(self, *, upcoming_only: bool = False, limit: int = 200) -> list[dict[str, Any]]:
        if upcoming_only:
            cutoff = (datetime.now().astimezone() - timedelta(hours=4)).isoformat()
            return self.db.fetch_all(
                "SELECT * FROM calendar_events WHERE end_at >= ? ORDER BY start_at ASC LIMIT ?",
                (cutoff, limit),
            )
        return self.db.fetch_all("SELECT * FROM calendar_events ORDER BY start_at ASC LIMIT ?", (limit,))

    def get_event(self, eid: str) -> dict[str, Any] | None:
        return self.db.fetch_one("SELECT * FROM calendar_events WHERE id = ?", (eid,))
