from __future__ import annotations

import asyncio
import json
import os
import platform
import re
import subprocess
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.core.events import EventBus
from app.db.database import Database, utc_now_iso
from app.state.voice_machine import VoiceState, VoiceStateMachine


_OTP_KEYWORDS_RE = re.compile(
    r"\b(otp|one[- ]time|verification code|verify code|security code|passcode|pin|cvv|2fa|mfa|auth code|login code)\b",
    re.IGNORECASE,
)
_SECRET_ASSIGN_RE = re.compile(
    r"\b(password|passcode|secret|token|api[_ ]?key|bearer|upi pin)\b\s*[:=\-]?\s*([^\s,;]{3,})",
    re.IGNORECASE,
)
_DIGIT_CODE_RE = re.compile(r"\b(?:[A-Z]-)?\d{4,8}\b")
_CARD_LIKE_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")


def redact_sensitive_text(text: str) -> tuple[str, bool]:
    """Redact OTPs, verification codes, passwords, tokens, and card numbers before display or speech."""
    if not text:
        return "", False
    redacted = text
    was_redacted = False

    if _SECRET_ASSIGN_RE.search(redacted):
        redacted = _SECRET_ASSIGN_RE.sub(r"\1: [redacted]", redacted)
        was_redacted = True

    if _CARD_LIKE_RE.search(redacted):
        redacted = _CARD_LIKE_RE.sub("[card redacted]", redacted)
        was_redacted = True

    if _OTP_KEYWORDS_RE.search(redacted) and _DIGIT_CODE_RE.search(redacted):
        redacted = _DIGIT_CODE_RE.sub("[code redacted]", redacted)
        was_redacted = True

    return redacted.strip(), was_redacted


def _parse_json_list(raw: Any) -> list[str]:
    if isinstance(raw, list):
        return [str(x).strip() for x in raw if str(x).strip()]
    try:
        parsed = json.loads(str(raw or "[]"))
        if isinstance(parsed, list):
            return [str(x).strip() for x in parsed if str(x).strip()]
    except Exception:
        pass
    return []


def _in_quiet_hours(now_dt: datetime, start_str: str, end_str: str) -> bool:
    s = (start_str or "").strip()
    e = (end_str or "").strip()
    if not s or not e or ":" not in s or ":" not in e:
        return False
    try:
        sh, sm = [int(x) for x in s.split(":", 1)]
        eh, em = [int(x) for x in e.split(":", 1)]
        cur_m = now_dt.hour * 60 + now_dt.minute
        start_m = sh * 60 + sm
        end_m = eh * 60 + em
        if start_m <= end_m:
            return start_m <= cur_m < end_m
        # Overnight window e.g. 23:00 -> 07:00
        return cur_m >= start_m or cur_m < end_m
    except Exception:
        return False


class NotificationIntelligenceService:
    """
    Unified smart notification ingestion, grouping, priority evaluation,
    privacy filtering, Windows capability probing, and voice-coordinated delivery.
    """

    def __init__(
        self,
        *,
        db: Database,
        event_bus: EventBus,
        voice_machine: VoiceStateMachine,
        speech_service: Any | None = None,
        permission_engine: Any | None = None,
        expense_manager: Any | None = None,
    ) -> None:
        self.db = db
        self.event_bus = event_bus
        self.voice_machine = voice_machine
        self.speech_service = speech_service
        self.permission_engine = permission_engine
        self.expense_manager = expense_manager
        self._watcher_task: asyncio.Task[Any] | None = None
        self._speaker_task: asyncio.Task[Any] | None = None
        self._speech_queue: asyncio.Queue[str] = asyncio.Queue()
        self._seen_downloads: set[str] = set()
        self._last_battery_bucket: int | None = None
        self._seen_window_badges: dict[str, str] = {}
        self._last_probe_result: dict[str, Any] | None = None
        self._probe_ts: float = 0.0
        self._suppress_until_ts: float = 0.0
        self._wakeup_event: asyncio.Event | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._dl_observer: Any = None
        self._pending_downloads: list[Path] = []
        self.main_window_hidden: bool = False

    def _get_prefs(self) -> dict[str, Any]:
        return self.db.fetch_one("SELECT * FROM users_preferences WHERE id = 'default'") or {}

    def notify_schedule_changed(self) -> None:
        if self._wakeup_event is not None:
            self._wakeup_event.set()

    def _start_downloads_observer(self) -> None:
        if os.getenv("PYTEST_CURRENT_TEST") or self._dl_observer is not None:
            return
        dl_dir = Path.home() / "Downloads"
        if not dl_dir.exists():
            return
        try:
            from watchdog.events import FileSystemEventHandler
            from watchdog.observers import Observer

            svc = self

            class _DownloadHandler(FileSystemEventHandler):
                def _queue(self, src_path: str) -> None:
                    p = Path(src_path)
                    if p.name.lower().endswith((".crdownload", ".part", ".tmp")):
                        return
                    if len(svc._pending_downloads) < 100:
                        svc._pending_downloads.append(p)
                    if svc._loop and not svc._loop.is_closed() and svc._wakeup_event is not None:
                        svc._loop.call_soon_threadsafe(svc._wakeup_event.set)

                def on_created(self, event: Any) -> None:
                    if not event.is_directory:
                        self._queue(event.src_path)

                def on_moved(self, event: Any) -> None:
                    if not event.is_directory:
                        self._queue(getattr(event, "dest_path", event.src_path))

            obs = Observer()
            obs.schedule(_DownloadHandler(), str(dl_dir), recursive=False)
            obs.daemon = True
            obs.start()
            self._dl_observer = obs
        except Exception:
            self._dl_observer = None

    def start_watchers(self) -> None:
        try:
            self._loop = asyncio.get_running_loop()
        except RuntimeError:
            self._loop = None
        if self._wakeup_event is None:
            self._wakeup_event = asyncio.Event()
        if self._speaker_task is None or self._speaker_task.done():
            self._speaker_task = asyncio.create_task(self._speech_coordinator_loop())
        if not os.getenv("PYTEST_CURRENT_TEST") and (self._watcher_task is None or self._watcher_task.done()):
            self._seed_initial_downloads()
            self._start_downloads_observer()
            self._watcher_task = asyncio.create_task(self._background_monitor_loop())

    async def stop_watchers(self) -> None:
        for task in (self._watcher_task, self._speaker_task):
            if task and not task.done():
                task.cancel()
        self._watcher_task = None
        self._speaker_task = None
        if self._dl_observer is not None:
            try:
                self._dl_observer.stop()
                self._dl_observer.join(timeout=1.0)
            except Exception:
                pass
            self._dl_observer = None

    def _seed_initial_downloads(self) -> None:
        dl = Path.home() / "Downloads"
        if dl.exists():
            try:
                self._seen_downloads = {p.name for p in dl.iterdir() if p.is_file()}
            except Exception:
                self._seen_downloads = set()

    def probe_capabilities(self, *, refresh: bool = False) -> dict[str, Any]:
        """Truthfully report Windows WinRT listener status and genuinely supported sources."""
        if self._last_probe_result and not refresh and (time.monotonic() - self._probe_ts) < 120.0:
            return self._last_probe_result

        winrt_status = "UnsupportedOS"
        winrt_supported = False
        winrt_detail = "WinRT UserNotificationListener is Windows-only."

        if platform.system() == "Windows":
            if os.getenv("PYTEST_CURRENT_TEST"):
                winrt_status = "DeniedOrUnpackagedInTest"
                winrt_supported = False
                winrt_detail = (
                    "WinRT UserNotificationListener skipped under test harness; unpackaged Win32/Electron apps "
                    "require MSIX package identity + userNotificationListener capability for OS toast bodies."
                )
            else:
                try:
                    ps = (
                        "try { "
                        "[Windows.UI.Notifications.Management.UserNotificationListener, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null; "
                        "$l = [Windows.UI.Notifications.Management.UserNotificationListener]::Current; "
                        "$s = $l.GetAccessStatus(); "
                        "Write-Output $s.ToString() "
                        "} catch { Write-Output ('Error:' + $_.Exception.Message) }"
                    )
                    res = subprocess.run(
                        ["powershell", "-NoProfile", "-Command", ps],
                        capture_output=True,
                        text=True,
                        timeout=4.0,
                    )
                    out = (res.stdout or res.stderr or "").strip()
                    winrt_status = out or "Unknown"
                    winrt_supported = winrt_status == "Allowed"
                    if not winrt_supported:
                        winrt_detail = (
                            f"Windows returned '{winrt_status}'. Unpackaged Win32/Electron desktop builds lack "
                            "MSIX package identity required for OS-wide UserNotificationListener access."
                        )
                    else:
                        winrt_detail = "OS-wide WinRT UserNotificationListener access is Allowed."
                except Exception as exc:
                    winrt_status = "ProbeFailed"
                    winrt_supported = False
                    winrt_detail = f"WinRT probe failed: {exc}"

        report = {
            "checked_at": utc_now_iso(),
            "platform": platform.system(),
            "sources": {
                "winrt_toast_listener": {
                    "supported": winrt_supported,
                    "status": winrt_status,
                    "detail": winrt_detail,
                },
                "task_events": {"supported": True, "status": "Active", "detail": "MONDAY background task completion/failure alerts."},
                "reminders_due": {"supported": True, "status": "Active", "detail": "Pending MONDAY reminders due monitor."},
                "downloads_watcher": {"supported": True, "status": "Active", "detail": f"Monitors {Path.home() / 'Downloads'} for completed files."},
                "windows_system": {"supported": platform.system() == "Windows", "status": "Active" if platform.system() == "Windows" else "Limited", "detail": "Battery & system health alerts."},
                "android_companion": {"supported": True, "status": "Ready", "detail": "Paired Android companion NotificationListener webhook (/api/v1/notifications/ingest)."},
                "preview_test": {"supported": True, "status": "Active", "detail": "User-triggered test/preview notifications explicitly marked as test."},
            },
        }
        self._last_probe_result = report
        self._probe_ts = time.monotonic()
        return report

    def is_fullscreen_active(self) -> bool:
        """Detect whether a foreground non-shell fullscreen app (video/game/presentation) occupies the monitor."""
        if platform.system() != "Windows" or os.getenv("PYTEST_CURRENT_TEST"):
            return False
        try:
            from app.desktop.windows_native import get_foreground_fullscreen_and_monitor
            return bool(get_foreground_fullscreen_and_monitor().get("fullscreen"))
        except Exception:
            return False

    def _compute_priority(
        self,
        *,
        requested_priority: str,
        source_app: str,
        sender: str,
        title: str,
        body: str,
        notif_type: str,
        prefs: dict[str, Any],
    ) -> str:
        req = (requested_priority or "normal").lower()
        if req in ("critical", "high", "low"):
            return req
        text_low = f"{title} {body}".lower()
        imp_apps = {a.lower() for a in _parse_json_list(prefs.get("notif_important_apps_json"))}
        imp_contacts = {c.lower() for c in _parse_json_list(prefs.get("notif_important_contacts_json"))}
        if notif_type in ("battery_critical", "security", "system_error") or any(w in text_low for w in ("urgent", "missed call", "emergency", "low battery")):
            return "high" if notif_type != "battery_critical" else "critical"
        if sender and sender.lower() in imp_contacts:
            return "high"
        if source_app.lower() in imp_apps and notif_type in ("call", "message", "reminder", "meeting"):
            return "high"
        if notif_type in ("download", "promo", "system_info"):
            return "low"
        return "normal"

    def evaluate_delivery(
        self,
        *,
        source_app: str,
        priority: str,
        source_kind: str,
        prefs: dict[str, Any],
        now_dt: datetime | None = None,
    ) -> dict[str, Any]:
        """Decide visual/sound/speech policy honoring mute lists, allowlist, DND, gaming, presentation, quiet hours, and fullscreen."""
        now_local = now_dt or datetime.now()
        enabled = bool(prefs.get("notifications_enabled", 1))
        if not enabled:
            return {"deliver": False, "speak": False, "island": False, "reason": "notifications_disabled"}

        app_low = source_app.strip().lower()
        muted_apps = {a.lower() for a in _parse_json_list(prefs.get("notif_muted_apps_json"))}
        allowed_apps = {a.lower() for a in _parse_json_list(prefs.get("notif_allowed_apps_json"))}
        if app_low in muted_apps:
            return {"deliver": True, "speak": False, "island": False, "reason": "app_muted"}
        if allowed_apps and app_low not in allowed_apps and source_kind != "test":
            return {"deliver": True, "speak": False, "island": False, "reason": "not_in_allowlist"}

        dnd = bool(prefs.get("notif_dnd", 0))
        gaming = bool(prefs.get("notif_gaming_mode", 0))
        presentation = bool(prefs.get("notif_presentation_mode", 0))
        quiet = _in_quiet_hours(now_local, str(prefs.get("quiet_hours_start", "")), str(prefs.get("quiet_hours_end", "")))
        fullscreen = self.is_fullscreen_active()
        fs_policy = str(prefs.get("notif_fullscreen_policy", "defer") or "defer").lower()

        spoken_pref = bool(prefs.get("notif_spoken_enabled", 1))
        island_pref = bool(prefs.get("notif_island_visible", 1))
        orb_pulse_pref = bool(prefs.get("notif_orb_pulse", 1))

        if time.monotonic() < self._suppress_until_ts and priority != "critical":
            return {"deliver": True, "speak": False, "island": island_pref, "orb_pulse": orb_pulse_pref, "reason": "temporary_quiet"}

        if dnd:
            return {"deliver": True, "speak": False, "island": (priority == "critical"), "orb_pulse": False, "reason": "do_not_disturb"}
        if presentation:
            return {"deliver": True, "speak": False, "island": False, "orb_pulse": False, "reason": "presentation_mode"}
        if gaming and priority != "critical":
            return {"deliver": True, "speak": False, "island": False, "orb_pulse": False, "reason": "gaming_mode"}
        if quiet and priority != "critical":
            return {"deliver": True, "speak": False, "island": island_pref and priority == "high", "orb_pulse": orb_pulse_pref, "reason": "quiet_hours"}
        if fullscreen and priority != "critical":
            show_banner = fs_policy == "banner_only" and island_pref
            return {"deliver": True, "speak": False, "island": show_banner, "orb_pulse": False, "reason": f"fullscreen_{fs_policy}"}

        # Low-priority background alerts remain visible without interrupting by voice
        speak_allowed = spoken_pref and priority in ("critical", "high", "normal")
        return {
            "deliver": True,
            "speak": speak_allowed,
            "island": island_pref,
            "orb_pulse": orb_pulse_pref,
            "reason": "allowed",
        }

    def _build_spoken_announcement(self, notif: dict[str, Any], prefs: dict[str, Any]) -> str:
        """Synthesize natural privacy-safe spoken summary without rigid static phrasing."""
        app = notif["source_app"]
        sender = notif.get("sender") or ""
        count = int(notif.get("group_count", 1) or 1)
        kind = notif.get("source_kind", "system")
        ntype = notif.get("notif_type", "info")
        redacted = bool(notif.get("sensitive_redacted"))
        speak_sender = bool(prefs.get("notif_speak_sender", 1))
        speak_preview_pref = bool(prefs.get("notif_speak_preview", 0))

        # Check explicit permission if user wants full message body spoken aloud
        can_speak_preview = False
        if speak_preview_pref and not redacted and self.permission_engine is not None:
            dec = self.permission_engine.check("notifications.speak_details", scope="*", access_level="read", consume_once=False)
            can_speak_preview = dec.allowed
        elif speak_preview_pref and not redacted and self.permission_engine is None:
            can_speak_preview = True

        prefix = "Preview alert: " if kind == "test" else ""
        if ntype == "call":
            who = f" from {sender}" if (sender and speak_sender) else ""
            return f"{prefix}Incoming {app} alert{who}."
        if ntype == "reminder":
            return f"{prefix}Reminder due: {notif.get('title', 'Scheduled item')}."
        if ntype == "download":
            return f"{prefix}Download ready in Downloads: {notif.get('title', 'new file')}."

        if count > 1:
            who = f" from {sender}" if (sender and speak_sender) else ""
            base = f"{prefix}{count} grouped updates on {app}{who}."
        elif sender and speak_sender:
            base = f"{prefix}{app} update from {sender}."
        else:
            title = notif.get("title") or app
            base = f"{prefix}{app}: {title}."

        if redacted:
            return f"{base} Contains a security code or sensitive details kept private."
        if can_speak_preview and notif.get("body_preview"):
            preview = str(notif["body_preview"])[:110].rstrip(". ")
            return f"{base} {preview}."
        return base

    async def ingest_notification(
        self,
        *,
        source_app: str,
        title: str,
        body_preview: str = "",
        sender: str = "",
        source_kind: str = "system",
        notif_type: str = "info",
        priority: str = "normal",
        external_id: str = "",
        metadata: dict[str, Any] | None = None,
        suppress_speech: bool = False,
    ) -> dict[str, Any]:
        """Normalize, redact secrets, group/deduplicate, persist in SQLite, emit event, and queue safe speech."""
        prefs = self._get_prefs()
        clean_title, t_red = redact_sensitive_text(title)
        clean_body, b_red = redact_sensitive_text(body_preview)
        sensitive_redacted = t_red or b_red
        eff_priority = self._compute_priority(
            requested_priority=priority,
            source_app=source_app,
            sender=sender,
            title=clean_title,
            body=clean_body,
            notif_type=notif_type,
            prefs=prefs,
        )
        now_iso = utc_now_iso()
        window_sec = max(15, int(prefs.get("notif_grouping_window_sec", 300) or 300))
        cutoff_iso = (datetime.now(timezone.utc) - timedelta(seconds=window_sec)).isoformat()
        group_key = f"{source_app.strip().lower()}::{(sender or '').strip().lower()}::{notif_type.strip().lower()}"

        # Deduplicate external_id if already present
        if external_id:
            dup = self.db.fetch_one("SELECT * FROM notifications WHERE external_id = ? LIMIT 1", (external_id,))
            if dup:
                return dup

        existing_group = self.db.fetch_one(
            "SELECT * FROM notifications WHERE group_key = ? AND status = 'unread' AND updated_at >= ? ORDER BY updated_at DESC LIMIT 1",
            (group_key, cutoff_iso),
        )

        grouped = False
        if existing_group:
            grouped = True
            new_count = int(existing_group.get("group_count", 1) or 1) + 1
            self.db.execute(
                "UPDATE notifications SET title = ?, body_preview = ?, sensitive_redacted = MAX(sensitive_redacted, ?), priority = ?, group_count = ?, updated_at = ?, metadata_json = ? WHERE id = ?",
                (
                    clean_title,
                    clean_body,
                    int(sensitive_redacted),
                    eff_priority if eff_priority in ("critical", "high") else existing_group.get("priority", eff_priority),
                    new_count,
                    now_iso,
                    json.dumps(metadata or {}),
                    existing_group["id"],
                ),
            )
            nid = existing_group["id"]
        else:
            nid = str(uuid.uuid4())
            self.db.execute(
                "INSERT INTO notifications (id, source_app, source_kind, notif_type, sender, title, body_preview, sensitive_redacted, priority, group_key, group_count, status, announced, snooze_until, metadata_json, external_id, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 'unread', 0, '', ?, ?, ?, ?)",
                (
                    nid,
                    source_app.strip() or "System",
                    source_kind,
                    notif_type,
                    sender.strip(),
                    clean_title or source_app,
                    clean_body,
                    int(sensitive_redacted),
                    eff_priority,
                    group_key,
                    json.dumps(metadata or {}),
                    external_id,
                    now_iso,
                    now_iso,
                ),
            )

        record = self.get_notification(nid) or {}
        policy = self.evaluate_delivery(
            source_app=source_app,
            priority=eff_priority,
            source_kind=source_kind,
            prefs=prefs,
        )
        record["delivery_policy"] = policy
        record["grouped"] = grouped
        self.db.log_audit(
            "notifications",
            "ingest",
            f"{source_app}:{notif_type}",
            policy.get("reason", "allowed"),
            {"id": nid, "priority": eff_priority, "redacted": sensitive_redacted, "grouped": grouped},
        )

        await self.event_bus.emit("notification_received", {
            "notification": record,
            "unread_count": self.unread_count(),
            "policy": policy,
        })

        # Auto-extract expenses from real incoming SMS/bank/UPI notifications when enabled
        if (
            self.expense_manager is not None
            and bool(prefs.get("expense_auto_parse_messages", 1))
            and not sensitive_redacted
            and source_kind != "test"
        ):
            try:
                raw_msg = f"{clean_title}. {clean_body}".strip(". ")
                ex = await self.expense_manager.ingest_message_text(raw_msg, sender=sender or source_app, source="notification")
                if ex:
                    record["parsed_expense"] = ex["expense"]
            except Exception:
                pass

        # Queue spoken announcement only when allowed and not coalesced flood (or every 3rd in a burst)
        should_speak_this = (
            policy.get("speak")
            and not suppress_speech
            and (not grouped or int(record.get("group_count", 1)) % 3 == 0 or eff_priority == "critical")
        )
        if should_speak_this:
            await self._speech_queue.put(nid)

        return record

    async def _speech_coordinator_loop(self) -> None:
        """Speak queued notifications only when MONDAY is not listening/speaking to prevent self-triggering or cutoff."""
        try:
            while True:
                nid = await self._speech_queue.get()
                try:
                    if not self.speech_service:
                        continue
                    record = self.get_notification(nid)
                    if not record or record.get("status") != "unread":
                        continue
                    prefs = self._get_prefs()
                    policy = self.evaluate_delivery(
                        source_app=record["source_app"],
                        priority=record["priority"],
                        source_kind=record["source_kind"],
                        prefs=prefs,
                    )
                    if not policy.get("speak"):
                        continue

                    # Wait briefly if user is actively speaking/listening/executing or TTS is busy
                    waited = 0.0
                    while waited < 25.0:
                        vm_state = self.voice_machine.snapshot().get("state")
                        speaking_now = bool(getattr(self.speech_service, "is_speaking", False))
                        if not speaking_now and vm_state in (VoiceState.STANDBY.value, VoiceState.DISABLED.value):
                            break
                        await asyncio.sleep(0.5)
                        waited += 0.5

                    # Re-check record status after waiting
                    fresh = self.get_notification(nid)
                    if not fresh or fresh.get("status") != "unread":
                        continue
                    vm_now = self.voice_machine.snapshot().get("state")
                    if vm_now in (VoiceState.LISTENING.value, VoiceState.WAKE_WORD_DETECTED.value, VoiceState.UNDERSTANDING.value):
                        # Re-defer once if user started talking again
                        await asyncio.sleep(2.0)
                        continue

                    text = self._build_spoken_announcement(fresh, prefs)
                    self.db.execute("UPDATE notifications SET announced = 1, updated_at = ? WHERE id = ?", (utc_now_iso(), nid))
                    await self.event_bus.emit("notification_announced", {"id": nid, "spoken_text": text})
                    await self.speech_service.speak_local(
                        text,
                        rate=float(prefs.get("speaking_rate", 1.0) or 1.0),
                        volume=float(prefs.get("voice_volume", 1.0) or 1.0),
                        voice_name=str(prefs.get("voice_name", "female") or "female"),
                        return_to_listening=False,
                    )
                except asyncio.CancelledError:
                    raise
                except Exception:
                    pass
        except asyncio.CancelledError:
            pass

    def _compute_next_wait_seconds(self) -> float:
        """Wait until next due reminder/snooze deadline or low-rate housekeeping window (no 15s polling!)."""
        from app.desktop.windows_native import get_battery_status_fast, get_user_idle_seconds

        bat = get_battery_status_fast()
        idle_sec = get_user_idle_seconds()
        # Slow housekeeping to 60s when hidden / idle / battery saver; 30s when active
        base_wait = 60.0 if (self.main_window_hidden or bat.get("battery_saver") or idle_sec > 120.0) else 30.0

        now_dt = datetime.now()
        min_wait = base_wait
        try:
            snoozed = self.db.fetch_all("SELECT snooze_until FROM notifications WHERE status = 'snoozed' AND snooze_until != ''")
            for row in snoozed:
                parsed = datetime.fromisoformat(str(row["snooze_until"]).replace("Z", "+00:00"))
                cmp_now = datetime.now(parsed.tzinfo) if parsed.tzinfo else now_dt
                delta = (parsed - cmp_now).total_seconds()
                min_wait = min(min_wait, max(1.0, delta))
        except Exception:
            pass
        try:
            rems = self.db.fetch_all("SELECT due_at FROM reminders WHERE status = 'pending' AND due_at != ''")
            for row in rems:
                due = str(row.get("due_at") or "").strip()
                if "T" in due or "-" in due:
                    parsed = datetime.fromisoformat(due.replace("Z", "+00:00"))
                    cmp_now = datetime.now(parsed.tzinfo) if parsed.tzinfo else now_dt
                    min_wait = min(min_wait, max(1.0, (parsed - cmp_now).total_seconds()))
                else:
                    for fmt in ("%I:%M %p", "%I %p", "%H:%M"):
                        try:
                            t = datetime.strptime(due.upper(), fmt)
                            tgt = now_dt.replace(hour=t.hour, minute=t.minute, second=0, microsecond=0)
                            delta = (tgt - now_dt).total_seconds()
                            if -5.0 <= delta <= 30.0:
                                min_wait = min(min_wait, max(1.0, delta))
                            break
                        except ValueError:
                            continue
        except Exception:
            pass
        return max(1.0, min(120.0, min_wait))

    async def _background_monitor_loop(self) -> None:
        """Event-driven + deadline-based source monitor (ReadDirectoryChangesW Downloads + due reminders + ctypes battery)."""
        if self._wakeup_event is None:
            self._wakeup_event = asyncio.Event()
        try:
            while True:
                wait_sec = self._compute_next_wait_seconds()
                try:
                    await asyncio.wait_for(self._wakeup_event.wait(), timeout=wait_sec)
                except asyncio.TimeoutError:
                    pass
                self._wakeup_event.clear()
                await self.poll_supported_sources(from_event=True)
        except asyncio.CancelledError:
            pass

    async def poll_supported_sources(self, *, from_event: bool = False) -> list[dict[str, Any]]:
        """Run one scan pass across due reminders, event-queued Downloads, snoozes, and ctypes battery status."""
        emitted: list[dict[str, Any]] = []
        now_dt = datetime.now()
        now_utc_iso = utc_now_iso()

        # 1. Re-awaken snoozed notifications whose snooze_until passed
        due_snoozes = self.db.fetch_all(
            "SELECT * FROM notifications WHERE status = 'snoozed' AND snooze_until != '' AND snooze_until <= ?",
            (now_utc_iso,),
        )
        for row in due_snoozes:
            self.db.execute(
                "UPDATE notifications SET status = 'unread', snooze_until = '', updated_at = ? WHERE id = ?",
                (now_utc_iso, row["id"]),
            )
            fresh = self.get_notification(row["id"])
            if fresh:
                await self.event_bus.emit("notification_received", {"notification": fresh, "unread_count": self.unread_count()})
                emitted.append(fresh)

        # 2. Due reminders (any pending reminder whose due_at matches HH:MM today or ISO <= now)
        rems = self.db.fetch_all("SELECT * FROM reminders WHERE status = 'pending' AND due_at != ''")
        for r in rems:
            due = str(r.get("due_at") or "").strip()
            ext_id = f"rem_due::{r['id']}::{due}"
            if self.db.fetch_one("SELECT id FROM notifications WHERE external_id = ?", (ext_id,)):
                continue
            is_due = False
            try:
                if "T" in due or "-" in due:
                    parsed = datetime.fromisoformat(due.replace("Z", "+00:00"))
                    cmp_now = datetime.now(parsed.tzinfo) if parsed.tzinfo else now_dt
                    is_due = parsed <= cmp_now
                else:
                    # Handle casual times like "5:00 PM" / "17:00"
                    for fmt in ("%I:%M %p", "%I %p", "%H:%M"):
                        try:
                            t = datetime.strptime(due.upper(), fmt)
                            tgt = now_dt.replace(hour=t.hour, minute=t.minute, second=0, microsecond=0)
                            if 0 <= (now_dt - tgt).total_seconds() <= 300:
                                is_due = True
                            break
                        except ValueError:
                            continue
            except Exception:
                pass
            if is_due:
                emitted.append(await self.ingest_notification(
                    source_app="Reminders",
                    source_kind="reminder",
                    notif_type="reminder",
                    title=str(r["title"]),
                    body_preview=f"Scheduled for {due}",
                    priority="high",
                    external_id=ext_id,
                ))

        # 3. Completed downloads: process native watchdog event queue when observer active; scan only on manual poll or fallback
        dl_dir = Path.home() / "Downloads"
        if dl_dir.exists() and not os.getenv("PYTEST_CURRENT_TEST"):
            try:
                candidates: list[Path] = []
                if self._pending_downloads:
                    candidates = list(self._pending_downloads)
                    self._pending_downloads.clear()
                elif not from_event or self._dl_observer is None:
                    candidates = [p for p in dl_dir.iterdir() if p.is_file()]
                for path_obj in candidates:
                    name = path_obj.name
                    if path_obj.exists() and path_obj.is_file() and name not in self._seen_downloads and not name.lower().endswith((".crdownload", ".part", ".tmp")):
                        if len(self._seen_downloads) > 500:
                            self._seen_downloads = set(list(self._seen_downloads)[-250:])
                        self._seen_downloads.add(name)
                        emitted.append(await self.ingest_notification(
                            source_app="Downloads",
                            source_kind="filesystem",
                            notif_type="download",
                            title=name,
                            body_preview=f"Saved to {dl_dir}",
                            priority="low",
                            external_id=f"dl::{name}::{int(path_obj.stat().st_mtime)}",
                        ))
            except Exception:
                pass

        # 4. Pure ctypes Windows battery check (replaces spawning powershell.exe every 15s)
        if platform.system() == "Windows" and not os.getenv("PYTEST_CURRENT_TEST"):
            try:
                from app.desktop.windows_native import get_battery_status_fast
                bat = get_battery_status_fast()
                if bat.get("has_battery"):
                    pct = int(bat.get("percent", 100))
                    discharging = not bool(bat.get("ac_online", True))
                    bucket = 15 if pct <= 15 else (20 if pct <= 20 else 100)
                    if discharging and bucket < 100 and self._last_battery_bucket != bucket:
                        self._last_battery_bucket = bucket
                        emitted.append(await self.ingest_notification(
                            source_app="Windows System",
                            source_kind="system",
                            notif_type="battery_critical" if pct <= 15 else "system",
                            title=f"Battery at {pct}%",
                            body_preview="Plug in your charger soon to avoid sleep or data loss.",
                            priority="critical" if pct <= 15 else "high",
                            external_id=f"battery::{bucket}::{now_dt.strftime('%Y%m%d%H')}",
                        ))
                    elif not discharging or pct > 25:
                        self._last_battery_bucket = 100
            except Exception:
                pass

        return emitted

    def list_notifications(self, *, status: str | None = None, source_app: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        clauses = []
        params: list[Any] = []
        if status:
            clauses.append("status = ?")
            params.append(status)
        else:
            clauses.append("status != 'dismissed'")
        if source_app:
            clauses.append("LOWER(source_app) LIKE ?")
            params.append(f"%{source_app.strip().lower()}%")
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        rows = self.db.fetch_all(
            f"SELECT * FROM notifications {where} ORDER BY CASE priority WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'normal' THEN 2 ELSE 3 END, updated_at DESC LIMIT ?",
            (*params, limit),
        )
        for r in rows:
            try:
                r["metadata"] = json.loads(r.pop("metadata_json") or "{}")
            except Exception:
                r["metadata"] = {}
        return rows

    def get_notification(self, notification_id: str) -> dict[str, Any] | None:
        r = self.db.fetch_one("SELECT * FROM notifications WHERE id = ?", (notification_id,))
        if not r:
            return None
        try:
            r["metadata"] = json.loads(r.pop("metadata_json") or "{}")
        except Exception:
            r["metadata"] = {}
        return r

    def unread_count(self) -> int:
        row = self.db.fetch_one("SELECT COUNT(*) AS cnt FROM notifications WHERE status = 'unread'")
        return int((row or {}).get("cnt", 0) or 0)

    async def mark_read(self, notification_id: str) -> dict[str, Any] | None:
        self.db.execute("UPDATE notifications SET status = 'read', updated_at = ? WHERE id = ?", (utc_now_iso(), notification_id))
        rec = self.get_notification(notification_id)
        await self.event_bus.emit("notification_updated", {"id": notification_id, "status": "read", "unread_count": self.unread_count()})
        return rec

    async def dismiss(self, notification_id: str) -> dict[str, Any] | None:
        self.db.execute("UPDATE notifications SET status = 'dismissed', updated_at = ? WHERE id = ?", (utc_now_iso(), notification_id))
        rec = self.get_notification(notification_id)
        await self.event_bus.emit("notification_updated", {"id": notification_id, "status": "dismissed", "unread_count": self.unread_count()})
        return rec

    async def dismiss_all(self) -> int:
        rows = self.db.fetch_all("SELECT id FROM notifications WHERE status != 'dismissed'")
        self.db.execute("UPDATE notifications SET status = 'dismissed', updated_at = ? WHERE status != 'dismissed'", (utc_now_iso(),))
        await self.event_bus.emit("notification_updated", {"status": "dismissed_all", "unread_count": 0})
        return len(rows)

    async def snooze(self, notification_id: str, minutes: int = 15) -> dict[str, Any] | None:
        until = (datetime.now(timezone.utc) + timedelta(minutes=max(1, minutes))).isoformat()
        self.db.execute(
            "UPDATE notifications SET status = 'snoozed', snooze_until = ?, updated_at = ? WHERE id = ?",
            (until, utc_now_iso(), notification_id),
        )
        rec = self.get_notification(notification_id)
        await self.event_bus.emit("notification_updated", {"id": notification_id, "status": "snoozed", "snooze_until": until, "unread_count": self.unread_count()})
        return rec

    def mute_app(self, app_name: str, *, mute: bool = True) -> list[str]:
        prefs = self._get_prefs()
        cur = _parse_json_list(prefs.get("notif_muted_apps_json"))
        low_map = {a.lower(): a for a in cur}
        target_low = app_name.strip().lower()
        if mute and target_low not in low_map:
            cur.append(app_name.strip())
        elif not mute:
            cur = [a for a in cur if a.lower() != target_low]
        self.db.execute(
            "UPDATE users_preferences SET notif_muted_apps_json = ?, updated_at = ? WHERE id = 'default'",
            (json.dumps(cur), utc_now_iso()),
        )
        return cur

    def quiet_for(self, minutes: int = 30) -> float:
        self._suppress_until_ts = time.monotonic() + max(1, minutes) * 60
        return self._suppress_until_ts

    def summarize(self, *, source_app: str | None = None) -> dict[str, Any]:
        items = self.list_notifications(status="unread", source_app=source_app, limit=25)
        if not items:
            return {"unread_count": 0, "items": [], "summary": "You have no unread notifications right now."}
        parts: list[str] = []
        for it in items[:4]:
            cnt = int(it.get("group_count", 1) or 1)
            who = f" from {it['sender']}" if it.get("sender") else ""
            lbl = f"{it['source_app']}{who}" + (f" ({cnt})" if cnt > 1 else "")
            parts.append(lbl)
        more = f", plus {len(items) - 4} more" if len(items) > 4 else ""
        return {
            "unread_count": len(items),
            "items": items,
            "summary": f"{len(items)} unread alert{'s' if len(items) > 1 else ''}: " + "; ".join(parts) + more + ".",
        }
