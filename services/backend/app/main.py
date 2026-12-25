from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from app.ai.gateway import AIGateway
from app.ai.orchestrator import Orchestrator
from app.ai.trainer import LoRAFineTuner
from app.ai.tuned_router import TunedCommandRouter
from app.ai.tuner import HumanTuningEngine
from app.api.managed_connections import router as managed_connections_router
from app.auth import GoogleAccountService, GoogleSignInService, MicrosoftAccountService
from app.auth.google_account import canonical_google_app_id
from app.calendar import GoogleCalendarSyncService
from app.integrations.connector_hub import ConnectorHubService
from app.core.config import Settings, get_settings
from app.core.cred_store import delete_secret, read_json_secret, read_secret, store_json_secret, store_secret, wipe_all_known_secrets
from app.core.events import EventBus
from app.db.database import Database, utc_now_iso
from app.desktop.windows_native import (
    GlobalShortcutMonitor,
    MediaVolumeDucker,
    capture_external_foreground_hwnd,
    capture_selected_text,
    get_active_foreground_app,
    get_foreground_fullscreen_and_monitor,
    inject_text_at_cursor,
    undo_last_dictation,
)
from app.devices.manager import DeviceManager
from app.finance import ExpenseManager
from app.notifications import NotificationIntelligenceService
from app.permissions.engine import PermissionEngine, PermissionMode
from app.state.task_machine import TaskManager, TaskState
from app.state.voice_machine import VoiceState, VoiceStateMachine
from app.tools.desktop_tool import build_desktop_tools
from app.tools.document_tool import build_document_tools
from app.tools.filesystem_tool import build_filesystem_tools
from app.tools.monday_control_tools import build_monday_control_tools
from app.tools.notes_reminders_tool import build_notes_reminders_tools
from app.tools.notification_tools import build_notification_tools
from app.tools.connector_tools import build_connector_tools
from app.tools.personal_suite_tools import build_personal_suite_tools
from app.tools.registry import ToolRegistry
from app.tools.spreadsheet_tool import build_spreadsheet_tool
from app.tools.universal_control_tool import build_universal_control_tool, discover_all_apps, inspect_any_window
from app.tools.windows_uia_tool import build_windows_uia_tools
from app.voice.dictation_cleanup import clean_dictation_text, infer_app_category
from app.voice.dictation_pipeline import DictationPipeline
from app.voice.speech_io import SpeechService, list_output_devices
from app.voice.wake_word import LocalWakeWordEngine
from app.voice.windows_voice_daemon import WindowsVoiceListenerDaemon, list_input_devices


class CommandRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)
    source: str = "text"
    conversation_id: str | None = None
    target_device_id: str = "local-desktop"
    idempotency_key: str | None = None
    wait_for_completion: bool = False


class VoiceStateRequest(BaseModel):
    action: str  # standby | listening | disabled | mute | unmute | wake_enable | wake_disable | end_conversation | stop_speaking


class WakeProbeRequest(BaseModel):
    transcript_hint: str = ""
    pcm16_base64: str = ""
    vad_speech: bool = True


class PermissionResolveRequest(BaseModel):
    mode: PermissionMode


class PermissionGrantRequest(BaseModel):
    capability: str
    scope: str = "*"
    mode: PermissionMode
    access_level: str = "write"
    device_id: str = "local-desktop"


class NoteCreateRequest(BaseModel):
    title: str = "Quick Note"
    content: str = Field(..., min_length=1)
    tags: list[str] = Field(default_factory=list)


class ReminderCreateRequest(BaseModel):
    title: str = Field(..., min_length=1)
    due_at: str = ""


class PairCompleteRequest(BaseModel):
    code: str
    device_name: str
    platform: str
    capabilities: list[str] = Field(default_factory=list)


class LanDiscoveryResponder:
    """Zero-dependency UDP responder so the phone app finds MONDAY on Wi-Fi without typing an IP."""

    def __init__(self, http_port: int, udp_port: int = 18766) -> None:
        self.http_port = http_port
        self.udp_port = udp_port
        self._stop = False
        self._sock: Any = None
        self._thread: Any = None
        self.bound_port = udp_port

    def start(self) -> None:
        import socket
        import threading

        if self._thread is not None:
            return
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.settimeout(0.4)
            sock.bind(("0.0.0.0", self.udp_port))
            self.bound_port = sock.getsockname()[1]
            self._sock = sock
        except Exception:
            return

        def _loop() -> None:
            payload = json.dumps({"app": "MONDAY", "port": self.http_port, "version": "0.1.0"}).encode("utf-8")
            while not self._stop and self._sock is not None:
                try:
                    data, addr = self._sock.recvfrom(256)
                    if data.strip() == b"MONDAY_DISCOVER":
                        self._sock.sendto(payload, addr)
                except socket.timeout:
                    continue
                except Exception:
                    break

        self._thread = threading.Thread(target=_loop, name="monday-udp-discover", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop = True
        if self._sock is not None:
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None
        self._thread = None


class SettingsPatchRequest(BaseModel):
    display_name: str | None = None
    role_profile: str | None = None
    language: str | None = None
    theme: str | None = None
    concise_mode: bool | None = None
    silent_execution: bool | None = None
    voice_name: str | None = None
    speaking_rate: float | None = None
    voice_volume: float | None = None
    speaker_device: str | None = None
    communication_style: str | None = None
    stt_provider: str | None = None
    tts_provider: str | None = None
    noise_suppression: bool | None = None
    echo_cancellation: bool | None = None
    barge_in_sensitivity: float | None = None
    vad_sensitivity: float | None = None
    wake_word: str | None = None
    wake_sensitivity: float | None = None
    wake_enabled: bool | None = None
    mic_muted: bool | None = None
    conversation_timeout_sec: int | None = None
    retain_voice_history: bool | None = None
    onboarding_completed: bool | None = None
    accent_color: str | None = None
    glass_opacity: float | None = None
    blur_intensity: int | None = None
    font_scale: float | None = None
    island_size: str | None = None
    island_position: str | None = None
    island_auto_hide: bool | None = None
    island_always_on_top: bool | None = None
    island_click_through: bool | None = None
    animation_intensity: str | None = None
    reduced_motion: bool | None = None
    proactive_enabled: bool | None = None
    quiet_hours_start: str | None = None
    quiet_hours_end: str | None = None
    notifications_enabled: bool | None = None
    notif_spoken_enabled: bool | None = None
    notif_speak_sender: bool | None = None
    notif_speak_preview: bool | None = None
    notif_allowed_apps_json: str | None = None
    notif_muted_apps_json: str | None = None
    notif_important_apps_json: str | None = None
    notif_important_contacts_json: str | None = None
    notif_grouping_window_sec: int | None = None
    notif_dnd: bool | None = None
    notif_gaming_mode: bool | None = None
    notif_presentation_mode: bool | None = None
    notif_fullscreen_policy: str | None = None
    notif_sound_enabled: bool | None = None
    notif_island_visible: bool | None = None
    notif_orb_pulse: bool | None = None
    orb_size: str | None = None
    orb_style: str | None = None
    orb_particle_density: float | None = None
    orb_lighting_intensity: float | None = None
    orb_audio_sensitivity: float | None = None
    orb_fps_limit: int | None = None
    orb_performance_mode: str | None = None
    google_cal_auto_sync: bool | None = None
    expense_auto_parse_messages: bool | None = None
    ai_human_tuning_enabled: bool | None = None
    ai_temperature: float | None = None
    first_name: str | None = None
    last_name: str | None = None
    account_email: str | None = None
    typing_wpm: int | None = None
    referral_code: str | None = None
    selected_languages_json: str | None = None
    primary_language: str | None = None
    shortcut_agent: str | None = None
    shortcut_dictation: str | None = None
    shortcut_handsfree_doubletap: bool | None = None
    shortcut_handsfree_space: bool | None = None
    shortcut_paste_last: str | None = None
    shortcut_sidepanel: str | None = None
    launch_at_login: bool | None = None
    start_in_background: bool | None = None
    close_to_tray: bool | None = None
    interaction_sounds: bool | None = None
    duck_media_volume: bool | None = None
    context_awareness: bool | None = None
    private_mode: bool | None = None
    creator_mode: bool | None = None
    pill_only_while_dictating: bool | None = None
    hide_side_handle_when_minimized: bool | None = None
    hide_top_capsule: bool | None = None
    hide_top_notch: bool | None = None
    hide_in_recordings: bool | None = None
    capsule_style: str | None = None
    handle_style: str | None = None
    dictation_cleanup_level: str | None = None
    dictation_style_personal: str | None = None
    dictation_style_work: str | None = None
    dictation_style_email: str | None = None
    dictation_style_other: str | None = None
    dictation_app_pins_json: str | None = None
    voice_speed: str | None = None
    spoken_replies_enabled: bool | None = None
    action_screen_ask: bool | None = None
    action_circle_prompt: bool | None = None
    action_rewrite_selection: bool | None = None
    action_reminders: bool | None = None
    action_media_volume: bool | None = None
    action_app_launch: bool | None = None
    feature_tuned_router: bool | None = None
    tuned_model_size: str | None = None
    subscription_plan: str | None = None
    subscription_billing: str | None = None
    team_name: str | None = None
    team_members_json: str | None = None
    team_shared_words_json: str | None = None
    onboarding_step: int | None = None
    performance_mode: str | None = None
    calendar_default_source: str | None = None
    obsidian_vault_path: str | None = None
    top_notch_mode: str | None = None
    side_panel_visibility: str | None = None
    side_panel_hidden_until: str | None = None
    side_panel_positions_json: str | None = None
    side_panel_tips_dismissed: bool | None = None
    side_panel_locked: bool | None = None
    dictation_provider: str | None = None
    dictation_groq_model: str | None = None
    dictation_groq_consent: bool | None = None
    dictation_hindi_script: str | None = None
    dictation_private_apps_json: str | None = None
    dictation_keep_recordings: bool | None = None
    dictation_noise_suppression: bool | None = None


class UserTaskCreateRequest(BaseModel):
    title: str = Field(..., min_length=1)
    notes: str = ""
    category: str = "general"
    priority: str = "medium"
    due_at: str = ""
    sync_calendar: bool = False


class CalendarEventCreateRequest(BaseModel):
    title: str = Field(..., min_length=1)
    start_at: str = ""
    end_at: str = ""
    description: str = ""
    location: str = ""
    all_day: bool = False
    reminder_minutes: int = 15
    source: str = "auto"


class CalendarEventUpdateRequest(BaseModel):
    title: str | None = None
    start_at: str | None = None
    end_at: str | None = None
    description: str | None = None
    location: str | None = None
    all_day: bool | None = None


class GoogleCalCredentialsRequest(BaseModel):
    client_id: str | None = None
    client_secret: str | None = None
    default_source: str | None = None
    refresh_token: str | None = None
    access_token: str | None = None
    email: str | None = None


class ExpenseCreateRequest(BaseModel):
    amount: float = Field(..., gt=0)
    currency: str = "INR"
    tx_type: str = "debit"
    merchant: str = Field(..., min_length=1)
    category: str = ""
    account_hint: str = ""
    note: str = ""
    spent_at: str = ""


class ExpenseParseRequest(BaseModel):
    messages: list[str] = Field(default_factory=list)


class TuningExampleRequest(BaseModel):
    question: str = Field(..., min_length=1)
    ideal_answer: str = Field(..., min_length=1)
    style_tag: str = "human"
    language: str = "auto"


class TuningGenerateRequest(BaseModel):
    topic: str = "daily life & productivity"
    count: int = 8


class NotificationIngestRequest(BaseModel):
    source_app: str = "System"
    source_kind: str = "companion"
    notif_type: str = "message"
    sender: str = ""
    title: str
    body_preview: str = ""
    priority: str = "normal"
    external_id: str = ""
    suppress_speech: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)


class MemoryCreateRequest(BaseModel):
    category: str = "preference"
    key: str
    value: str


def create_app(custom_settings: Settings | None = None) -> FastAPI:
    settings = custom_settings or get_settings()
    db = Database(settings.db_path)
    event_bus = EventBus()
    voice_machine = VoiceStateMachine(event_bus)
    task_manager = TaskManager(db, event_bus)
    permission_engine = PermissionEngine(db, event_bus, task_manager)
    device_manager = DeviceManager(db, event_bus)
    ai_gateway = AIGateway(provider=settings.ai_provider, model=settings.ai_model)

    prefs = db.fetch_one("SELECT * FROM users_preferences WHERE id = 'default'") or {}
    voice_machine._wake_enabled = bool(prefs.get("wake_enabled", 0))
    voice_machine._mic_muted = bool(prefs.get("mic_muted", 0))
    voice_machine._state = (
        VoiceState.STANDBY
        if (voice_machine._wake_enabled and not voice_machine._mic_muted)
        else VoiceState.DISABLED
    )

    wake_engine = LocalWakeWordEngine(
        voice_machine,
        wake_word=str(prefs.get("wake_word", settings.default_wake_word)),
        alternative_words=list(settings.brand.get("alternativeWakeWords", ["Monday", "Ok Monday"])),
        sensitivity=float(prefs.get("wake_sensitivity", 0.65)),
    )
    speech_service = SpeechService(voice_machine, event_bus=event_bus)
    google_signin = GoogleSignInService(db=db, event_bus=event_bus, repo_root=settings.repo_root)
    google_account = GoogleAccountService(db=db, event_bus=event_bus, signin_service=google_signin)
    microsoft_account = MicrosoftAccountService(db=db, event_bus=event_bus, repo_root=settings.repo_root)
    calendar_service = GoogleCalendarSyncService(
        db=db,
        event_bus=event_bus,
        google_account=google_account,
        microsoft_account=microsoft_account,
    )
    connector_hub = ConnectorHubService(
        db=db,
        event_bus=event_bus,
        repo_root=settings.repo_root,
        google_account=google_account,
        microsoft_account=microsoft_account,
    )
    expense_manager = ExpenseManager(db=db, event_bus=event_bus)
    tuning_engine = HumanTuningEngine(db=db)
    lora_trainer = LoRAFineTuner(settings.db_path.parent / "adapters")
    tuned_router = TunedCommandRouter(settings.repo_root)
    ducker = MediaVolumeDucker()
    hotkey_monitor = GlobalShortcutMonitor(event_bus)
    notif_service = NotificationIntelligenceService(
        db=db,
        event_bus=event_bus,
        voice_machine=voice_machine,
        speech_service=speech_service,
        permission_engine=permission_engine,
        expense_manager=expense_manager,
    )

    registry = ToolRegistry()
    registry.register(build_spreadsheet_tool())
    for tool in build_document_tools():
        registry.register(tool)
    for tool in build_filesystem_tools():
        registry.register(tool)
    for tool in build_notes_reminders_tools(db):
        registry.register(tool)
    for tool in build_desktop_tools(event_bus=event_bus, google_account=google_account):
        registry.register(tool)
    registry.register(build_universal_control_tool(db))
    for tool in build_windows_uia_tools():
        registry.register(tool)
    for tool in build_notification_tools(db=db, event_bus=event_bus, notif_service=notif_service, permission_engine=permission_engine):
        registry.register(tool)
    for tool in build_personal_suite_tools(db=db, event_bus=event_bus, calendar_service=calendar_service, expense_manager=expense_manager):
        registry.register(tool)
    for tool in build_connector_tools(
        db=db,
        event_bus=event_bus,
        google_account=google_account,
        microsoft_account=microsoft_account,
        connector_hub=connector_hub,
    ):
        registry.register(tool)

    orchestrator = Orchestrator(
        settings=settings,
        db=db,
        event_bus=event_bus,
        voice_machine=voice_machine,
        task_manager=task_manager,
        permission_engine=permission_engine,
        tool_registry=registry,
        ai_gateway=ai_gateway,
        speech_service=speech_service,
        notif_service=notif_service,
        tuning_engine=tuning_engine,
        tuned_router=tuned_router,
    )

    _recent_utt_ids: set[str] = set()
    _last_utt_norm: tuple[str, float] = ("", 0.0)

    async def handle_live_mic_utterance(text: str, confidence: float, meta: dict[str, Any] | None = None) -> None:
        nonlocal _last_utt_norm
        import re
        import time

        if voice_machine.mic_muted:
            return
        meta = meta or {}
        utt_id = str(meta.get("utterance_id") or "")
        if utt_id and utt_id in _recent_utt_ids:
            return
        if utt_id:
            _recent_utt_ids.add(utt_id)
            if len(_recent_utt_ids) > 120:
                _recent_utt_ids.clear()

        norm = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\u0900-\u097f\s]", " ", text.lower())).strip()
        ignored_noise = {"hmm", "uh", "um", "ah", "er", "mm", "mhm", "huh"}
        word_count = len(norm.split())
        if not norm or norm in ignored_noise:
            orchestrator.record_diagnostic(utt_id or "mic", "voice.empty_or_unclear_ignored", {"raw_len": len(text or "")})
            if voice_machine.state == VoiceState.UNDERSTANDING:
                await voice_machine.transition(
                    VoiceState.STANDBY if not voice_machine.mic_muted else VoiceState.DISABLED,
                    reason="Ignored unclear input",
                )
            return
        now = time.monotonic()
        if norm and norm == _last_utt_norm[0] and (now - _last_utt_norm[1]) < 2.0:
            orchestrator.record_diagnostic(utt_id or "mic", "voice.dedup_dropped", {"len": len(norm)})
            return
        _last_utt_norm = (norm, now)

        state = voice_machine.state
        if state == VoiceState.STANDBY and voice_machine.wake_enabled and not voice_machine.in_followup_window:
            if confidence < 0.42:
                orchestrator.record_diagnostic(utt_id or "mic", "voice.low_conf_ambient_ignored", {"confidence": confidence})
                return
            probe = wake_engine.score_transcript_fragment(text, vad_speech=True)
            if not probe.triggered:
                orchestrator.record_diagnostic(utt_id or "mic", "voice.standby_no_wake", {"confidence": confidence})
                return
            await event_bus.emit("voice_final", {"text": text, "confidence": confidence, **meta})
            await voice_machine.transition(VoiceState.WAKE_WORD_DETECTED, reason=f"Detected '{probe.matched_phrase}'", transcript=text)
            await orchestrator.handle_command(text, source="voice")
            return

        if state in (VoiceState.LISTENING, VoiceState.UNDERSTANDING, VoiceState.WAKE_WORD_DETECTED) or voice_machine.in_followup_window:
            if word_count == 0 or (confidence < 0.40 and word_count < 2):
                orchestrator.record_diagnostic(utt_id or "mic", "voice.low_conf_unclear_ignored", {"confidence": confidence})
                return
            await event_bus.emit("voice_final", {"text": text, "confidence": confidence, **meta})
            await orchestrator.handle_command(text, source="voice")

    voice_daemon = WindowsVoiceListenerDaemon(
        event_bus,
        voice_machine,
        handle_live_mic_utterance,
        speech_service=speech_service,
    )
    preferred_mic = int(prefs.get("mic_device_index", -1) or 0)
    voice_daemon.preferred_device_index = preferred_mic if preferred_mic >= 0 else None
    voice_daemon.language_mode = str(prefs.get("language") or "auto")
    voice_daemon.noise_suppression = bool(prefs.get("noise_suppression", 1))
    voice_daemon.echo_cancellation = bool(prefs.get("echo_cancellation", 1))
    voice_daemon.vad_sensitivity = float(prefs.get("vad_sensitivity", 0.60) or 0.60)
    voice_daemon.barge_in_sensitivity = float(prefs.get("barge_in_sensitivity", 0.65) or 0.65)
    speech_service.tts_provider = str(prefs.get("tts_provider") or "edge_tts")

    for ctrl_tool in build_monday_control_tools(
        db=db,
        event_bus=event_bus,
        voice_machine=voice_machine,
        speech_service=speech_service,
        wake_engine=wake_engine,
        voice_daemon=voice_daemon,
        task_manager_ref=lambda: task_manager,
    ):
        registry.register(ctrl_tool)

    app = FastAPI(title="MONDAY Core Backend", version="0.2.0")
    app.include_router(managed_connections_router)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def _is_local_client(host: str | None) -> bool:
        return (host or "") in ("127.0.0.1", "::1", "localhost", "testclient", "")

    def _get_lan_urls(port: int) -> list[str]:
        import socket
        ips: list[str] = []
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.2)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            if ip and not ip.startswith("127."):
                ips.append(ip)
        except Exception:
            pass
        try:
            for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
                ip = info[4][0]
                if ip and not ip.startswith("127.") and ip not in ips:
                    ips.append(ip)
        except Exception:
            pass
        return [f"http://{ip}:{port}" for ip in ips]

    @app.middleware("http")
    async def remote_device_auth_middleware(request: Request, call_next: Any) -> Any:
        client_host = request.client.host if request.client else ""
        if _is_local_client(client_host):
            return await call_next(request)
        path = request.url.path or ""
        if not path.startswith("/api/") or path in ("/api/v1/health", "/api/v1/devices/pair/complete"):
            return await call_next(request)
        if request.method == "OPTIONS":
            return await call_next(request)
        tok = request.headers.get("x-monday-device-token") or ""
        if not tok:
            auth = request.headers.get("authorization") or ""
            if auth.lower().startswith("bearer "):
                tok = auth[7:].strip()
        if not device_manager.verify_token(tok):
            return JSONResponse({"detail": "Device pairing required"}, status_code=401)
        return await call_next(request)

    @app.middleware("http")
    async def live_sync_broadcast_middleware(request: Request, call_next: Any) -> Any:
        response = await call_next(request)
        if request.method in ("POST", "PATCH", "PUT", "DELETE") and response.status_code < 400:
            p = request.url.path or ""
            for prefix in ("/api/v1/notes", "/api/v1/reminders", "/api/v1/calendar", "/api/v1/user-tasks", "/api/v1/expenses"):
                if p.startswith(prefix):
                    await event_bus.emit("data_updated", {"path": p})
                    break
        return response

    def _play_sound(kind: str = "start") -> None:
        if os.getenv("PYTEST_CURRENT_TEST"):
            return
        cur_p = db.fetch_one("SELECT interaction_sounds FROM users_preferences WHERE id = 'default'") or {}
        if not bool(cur_p.get("interaction_sounds", 1)):
            return
        try:
            import winsound
            freq = 640 if kind == "start" else 440
            winsound.Beep(freq, 65)
        except Exception:
            pass

    dictation_pipeline = DictationPipeline(db, voice_daemon=voice_daemon, event_bus=event_bus)
    _dictation_target = {"hwnd": 0, "app_name": "Desktop", "app_title": ""}

    async def _on_hotkey_action(action: str, detail: dict[str, Any]) -> None:
        cur_p = db.fetch_one("SELECT * FROM users_preferences WHERE id = 'default'") or {}
        if action == "dictation_start":
            _dictation_target["hwnd"] = capture_external_foreground_hwnd()
            fg = get_active_foreground_app()
            _dictation_target["app_name"] = str(fg.get("app") or "Desktop")
            _dictation_target["app_title"] = str(fg.get("title") or "")
            _play_sound("start")
            if bool(cur_p.get("duck_media_volume", 1)):
                ducker.duck(0.30)
            await voice_daemon.start()
            voice_daemon.begin_dictation_capture()
            await voice_machine.begin_active_listening(reason="Dictation hotkey")
            await event_bus.emit("dictation_state", {"active": True, "mode": detail.get("mode", "hold")})
        elif action == "dictation_stop":
            pcm_i16, sr, rec_ms = voice_daemon.finish_dictation_capture()
            _play_sound("stop")
            ducker.restore()
            if voice_machine.state == VoiceState.LISTENING:
                await voice_machine.transition(
                    VoiceState.STANDBY if voice_machine.wake_enabled else VoiceState.DISABLED,
                    reason="Dictation hotkey released",
                )
            await event_bus.emit("dictation_state", {"active": False})
            cat, style = _resolve_style_for_app(_dictation_target["app_name"], cur_p)
            spellings, phrases = _load_dictation_rules(cur_p)
            pipe_res = dictation_pipeline.run_audio_pipeline(
                pcm_i16,
                sample_rate=sr,
                prefs=cur_p,
                app_name=_dictation_target["app_name"],
                app_title=_dictation_target["app_title"],
                style=style,
                spellings=spellings,
                phrases=phrases,
                vocabulary=[s[1] for s in spellings],
                record_ms=rec_ms,
            )
            if pipe_res.get("skipped") or not str(pipe_res.get("formatted_text") or "").strip():
                await event_bus.emit("dictation_done", {"skipped": True, "timings": pipe_res.get("timings", {})})
                return
            final_text = str(pipe_res["formatted_text"])
            t_ins = time.monotonic()
            inject_res = inject_text_at_cursor(final_text, target_hwnd=int(_dictation_target.get("hwnd") or 0))
            ins_ms = round((time.monotonic() - t_ins) * 1000.0, 1)
            timings = dict(pipe_res.get("timings") or {})
            timings["insert_ms"] = ins_ms
            timings["total_ms"] = round(float(timings.get("total_ms", 0.0)) + ins_ms, 1)
            if not bool(cur_p.get("private_mode", 0)):
                now = utc_now_iso()
                wc = len(final_text.split())
                dur_ms = int(pipe_res.get("duration_ms") or max(400, wc * 380))
                db.execute(
                    """
                    INSERT INTO dictation_history
                    (id, mode, target_app, app_category, raw_text, clean_text, formatted_text, provider, model_used, timings_json, cleanup_level, style, words_count, wpm, duration_ms, injected, flagged_wrong, flag_note, created_at)
                    VALUES (?, 'dictation', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, '', ?)
                    """,
                    (
                        str(pipe_res["id"]),
                        _dictation_target["app_name"],
                        cat,
                        str(pipe_res["raw_text"]),
                        str(pipe_res["cleaned_text"]),
                        final_text,
                        str(pipe_res["provider_used"]),
                        str(pipe_res["model_used"]),
                        json.dumps(timings),
                        str(pipe_res["level"]),
                        style,
                        wc,
                        round(wc / max(dur_ms / 60000.0, 0.01), 1),
                        dur_ms,
                        int(bool(inject_res.get("injected"))),
                        now,
                    ),
                )
            await event_bus.emit("dictation_done", {
                "id": pipe_res.get("id"),
                "skipped": False,
                "raw_text": pipe_res.get("raw_text"),
                "cleaned_text": pipe_res.get("cleaned_text"),
                "formatted_text": final_text,
                "provider_used": pipe_res.get("provider_used"),
                "model_used": pipe_res.get("model_used"),
                "timings": timings,
                "inject": inject_res,
            })
        elif action == "agent_start":
            _play_sound("start")
            if bool(cur_p.get("duck_media_volume", 1)):
                ducker.duck(0.30)
            await voice_machine.begin_active_listening(reason="Agent hotkey")
            await voice_daemon.start()
        elif action == "agent_stop":
            _play_sound("stop")
            ducker.restore()
            if voice_machine.state == VoiceState.LISTENING:
                await voice_machine.transition(
                    VoiceState.STANDBY if voice_machine.wake_enabled else VoiceState.DISABLED,
                    reason="Hotkey released",
                )
        elif action == "paste_last_dictation":
            row = db.fetch_one("SELECT formatted_text, clean_text FROM dictation_history ORDER BY created_at DESC LIMIT 1")
            txt = str((row or {}).get("formatted_text") or (row or {}).get("clean_text") or "")
            if txt:
                inject_text_at_cursor(txt)
                await event_bus.emit("dictation_pasted", {"text": txt, "source": "hotkey"})

    hotkey_monitor.on_hotkey_action = _on_hotkey_action
    hotkey_monitor.handsfree_doubletap_enabled = bool(prefs.get("shortcut_handsfree_doubletap", 1))
    hotkey_monitor.handsfree_space_enabled = bool(prefs.get("shortcut_handsfree_space", 1))
    hotkey_monitor.set_shortcuts(str(prefs.get("shortcut_agent") or "LeftCtrl+LeftAlt"), str(prefs.get("shortcut_dictation") or "LeftCtrl+LeftShift"))

    @app.on_event("startup")
    async def on_startup() -> None:
        import asyncio
        import logging
        from logging.handlers import RotatingFileHandler

        log_dir = settings.workspace_root / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        rot = RotatingFileHandler(log_dir / "monday-backend.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
        rot.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        root_logger = logging.getLogger("monday")
        if not root_logger.handlers:
            root_logger.addHandler(rot)
            root_logger.setLevel(logging.INFO)

        loop = asyncio.get_running_loop()
        google_signin.set_event_loop(loop)
        google_account.set_event_loop(loop)
        microsoft_account.set_event_loop(loop)
        connector_hub.set_event_loop(loop)
        orchestrator.start_watchers()
        notif_service.start_watchers()

        perf_mode = str(prefs.get("performance_mode") or "balanced").lower()
        if perf_mode not in ("fast", "balanced", "light"):
            perf_mode = "balanced"
        registry.semantic_index.auto_neural_warmup = (perf_mode == "fast")
        tuning_engine.allow_neural = (perf_mode == "fast")

        if not os.getenv("PYTEST_CURRENT_TEST"):
            hotkey_monitor.set_shortcuts(
                str(prefs.get("shortcut_agent") or "LeftCtrl+LeftAlt"),
                str(prefs.get("shortcut_dictation") or "LeftCtrl+LeftShift"),
                sidepanel_shortcut=str(prefs.get("shortcut_sidepanel") or "Alt+`"),
            )
            hotkey_monitor.start(asyncio.get_running_loop())
            if perf_mode == "fast":
                registry.semantic_index.start_background_warmup(list(registry._tools.values()))
                if bool(prefs.get("feature_tuned_router", 1)):
                    asyncio.create_task(tuned_router.start(model_size=str(prefs.get("tuned_model_size") or "4b")))

            known_apps = db.fetch_all("SELECT app_name FROM app_knowledge ORDER BY success_count DESC LIMIT 16")
            voice_daemon.set_vocab_hints(
                [str(r["app_name"]) for r in known_apps if r.get("app_name")],
                display_name=str(prefs.get("display_name") or ""),
            )

            async def _idle_model_unloader() -> None:
                try:
                    while True:
                        await asyncio.sleep(30.0)
                        cur_p = db.fetch_one("SELECT performance_mode FROM users_preferences WHERE id = 'default'") or {}
                        mode = str(cur_p.get("performance_mode") or "balanced").lower()
                        timeout_sec = 900.0 if mode == "balanced" else (120.0 if mode == "light" else 0.0)
                        if timeout_sec <= 0.0:
                            continue
                        vm_state = voice_machine.state
                        if vm_state in (VoiceState.LISTENING, VoiceState.WAKE_WORD_DETECTED, VoiceState.UNDERSTANDING, VoiceState.SPEAKING):
                            continue
                        last_act = max(orchestrator.last_activity_ts, getattr(voice_daemon, "_last_final_ts", 0.0) or 0.0)
                        if (time.monotonic() - last_act) >= timeout_sec:
                            if tuned_router.status().get("running"):
                                await tuned_router.stop()
                            voice_daemon.unload_model()
                            registry.semantic_index.unload()
                            tuning_engine.unload()
                            ai_gateway.local_llm.unload()
                except asyncio.CancelledError:
                    pass

            app.state._idle_unloader_task = asyncio.create_task(_idle_model_unloader())

            async def _calendar_auto_sync() -> None:
                try:
                    while True:
                        await asyncio.sleep(300.0)
                        if app.state.monday.get("main_window_hidden"):
                            continue
                        st = calendar_service.get_status()
                        if st.get("auto_sync") and (st.get("connected") or (st.get("microsoft") or {}).get("connected")):
                            await calendar_service.sync_now()
                except asyncio.CancelledError:
                    pass

            app.state._cal_sync_task = asyncio.create_task(_calendar_auto_sync())

        if voice_machine.wake_enabled and not voice_machine.mic_muted and not os.getenv("PYTEST_CURRENT_TEST"):
            await voice_daemon.start()

        if os.getenv("MONDAY_REMOTE_ACCESS", "1") != "0" and not os.getenv("PYTEST_CURRENT_TEST"):
            disc = LanDiscoveryResponder(http_port=int(os.getenv("MONDAY_PORT", "8765")), udp_port=18766)
            disc.start()
            app.state._lan_discovery = disc

    @app.on_event("shutdown")
    async def on_shutdown() -> None:
        disc = getattr(app.state, "_lan_discovery", None)
        if disc is not None:
            disc.stop()
        unloader = getattr(app.state, "_idle_unloader_task", None)
        if unloader and not unloader.done():
            unloader.cancel()
        cal_task = getattr(app.state, "_cal_sync_task", None)
        if cal_task and not cal_task.done():
            cal_task.cancel()
        google_signin._stop_server_and_timer()
        google_account._shutdown_locked()
        microsoft_account._shutdown_locked()
        ducker.restore()
        hotkey_monitor.stop()
        await tuned_router.stop()
        await notif_service.stop_watchers()
        await orchestrator.stop_watchers()
        await voice_daemon.stop()
        await speech_service.stop_speaking()

    app.state.monday = {
        "settings": settings,
        "db": db,
        "event_bus": event_bus,
        "voice_machine": voice_machine,
        "task_manager": task_manager,
        "permission_engine": permission_engine,
        "tool_registry": registry,
        "orchestrator": orchestrator,
        "wake_engine": wake_engine,
        "device_manager": device_manager,
        "speech_service": speech_service,
        "voice_daemon": voice_daemon,
        "notif_service": notif_service,
        "google_signin": google_signin,
        "calendar_service": calendar_service,
        "expense_manager": expense_manager,
        "tuning_engine": tuning_engine,
        "lora_trainer": lora_trainer,
        "tuned_router": tuned_router,
        "hotkey_monitor": hotkey_monitor,
        "ducker": ducker,
    }

    @app.get("/api/v1/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "project": settings.project_name,
            "assistant": settings.assistant_name,
            "tagline": settings.brand.get("primaryTagline"),
            "workspace_root": str(settings.workspace_root),
            "voice": voice_machine.snapshot(),
            "mic_daemon_running": voice_daemon.is_running,
        }

    @app.get("/api/v1/state")
    def get_state() -> dict[str, Any]:
        return {
            "voice": voice_machine.snapshot(),
            "mic_daemon_running": voice_daemon.is_running,
            "mic_device_name": voice_daemon.active_device_name,
            "mic_daemon_error": voice_daemon.last_error,
            "voice_health": voice_daemon.health_status,
            "active_tasks": task_manager.active_tasks(),
            "pending_permissions": permission_engine.list_pending_requests(),
            "pending_solutions": list(orchestrator.pending_solutions.values()),
            "devices": device_manager.list_devices(),
            "reminders": db.fetch_all("SELECT * FROM reminders ORDER BY created_at DESC LIMIT 10"),
            "unread_notifications": notif_service.unread_count(),
            "notifications": notif_service.list_notifications(limit=12),
        }

    @app.get("/api/v1/voice/devices")
    def get_mic_devices() -> list[dict[str, Any]]:
        return list_input_devices()

    @app.get("/api/v1/voice/speakers")
    def get_speaker_devices() -> list[dict[str, Any]]:
        return list_output_devices()

    @app.post("/api/v1/voice/device")
    async def select_mic_device(payload: dict[str, Any]) -> dict[str, Any]:
        idx = payload.get("device_index")
        if idx is not None and (type(idx) is not int or not any(device["index"] == idx for device in list_input_devices())):
            raise HTTPException(400, "The selected microphone is unavailable.")
        db.execute("UPDATE users_preferences SET mic_device_index = ?, updated_at = ? WHERE id = 'default'",
                   (idx if idx is not None else -1, utc_now_iso()))
        voice_daemon.preferred_device_index = idx
        if voice_daemon.is_running and not voice_machine.mic_muted:
            await voice_daemon.stop()
            await voice_daemon.start()
        return {"ok": True, "active_device": voice_daemon.active_device_name, "device_index": idx}

    @app.post("/api/v1/voice/speaker")
    def select_speaker_device(payload: dict[str, Any]) -> dict[str, Any]:
        idx = payload.get("device_index")
        speech_service.preferred_speaker_index = int(idx) if idx is not None else None
        name = str(payload.get("device_name") or "")
        db.execute("UPDATE users_preferences SET speaker_device = ?, updated_at = ? WHERE id = 'default'", (name, utc_now_iso()))
        return {"ok": True, "speaker_device": name}

    @app.post("/api/v1/voice/test-speaker")
    async def test_speaker_output() -> dict[str, Any]:
        p = get_prefs()
        res = await speech_service.speak_local(
            "Audio check complete. MONDAY speaker output is active and ready.",
            rate=float(p.get("speaking_rate", 1.0)),
            volume=float(p.get("voice_volume", 1.0) or 1.0),
            voice_name=str(p.get("voice_name", "female")),
            return_to_listening=False,
        )
        return {**res, "first_audio_ms": speech_service.last_tts_first_audio_ms}

    @app.get("/api/v1/voice/diagnostics")
    def get_voice_diagnostics() -> dict[str, Any]:
        return {
            **voice_daemon.get_diagnostics(),
            **orchestrator.get_latency_metrics(),
            "input_devices": list_input_devices(),
            "output_devices": list_output_devices(),
            "tts_provider": speech_service.tts_provider,
            "local_llm_ready": ai_gateway.local_llm.is_ready,
            "voice_state": voice_machine.snapshot(),
        }

    @app.get("/api/v1/desktop/notch-context")
    def get_notch_context() -> dict[str, Any]:
        return get_foreground_fullscreen_and_monitor()

    @app.post("/api/v1/desktop/window-visibility")
    def set_window_visibility(payload: dict[str, Any]) -> dict[str, Any]:
        hidden = bool(payload.get("main_window_hidden", False))
        notif_service.main_window_hidden = hidden
        return {"ok": True, "main_window_hidden": hidden}

    @app.get("/api/v1/system/performance")
    def get_system_performance() -> dict[str, Any]:
        cur_p = db.fetch_one("SELECT performance_mode, feature_tuned_router, tuned_model_size FROM users_preferences WHERE id = 'default'") or {}
        mode = str(cur_p.get("performance_mode") or "balanced").lower()
        timeout_sec = 900 if mode == "balanced" else (120 if mode == "light" else 0)
        return {
            "performance_mode": mode,
            "idle_unload_sec": timeout_sec,
            "models": {
                "speech_whisper": {
                    "loaded": voice_daemon.is_model_loaded,
                    "was_unloaded": voice_daemon.model_was_unloaded,
                    "last_reload_sec": voice_daemon.last_model_load_sec,
                },
                "tuned_router": {
                    "loaded": bool(tuned_router.status().get("running")),
                    "was_unloaded": tuned_router.was_unloaded,
                    "last_reload_sec": tuned_router.last_load_sec,
                },
                "semantic_index": {
                    "loaded": registry.semantic_index.is_loaded,
                    "was_unloaded": registry.semantic_index.was_unloaded,
                    "last_reload_sec": registry.semantic_index.last_load_sec,
                },
                "local_llm": {
                    "loaded": ai_gateway.local_llm.is_ready,
                    "was_unloaded": ai_gateway.local_llm.was_unloaded,
                    "last_reload_sec": ai_gateway.local_llm.last_load_sec,
                },
            },
        }

    @app.get("/api/v1/apps/installed")
    async def list_installed_apps(refresh: bool = False) -> list[dict[str, Any]]:
        apps = await discover_all_apps(force_refresh=refresh)
        known = {k["app_name"].lower(): k for k in db.fetch_all("SELECT * FROM app_knowledge")}
        out: list[dict[str, Any]] = []
        for a in apps:
            k = known.get(a["name"].lower())
            if k:
                out.append({**a, "capability_status": k["capability_status"], "success_count": k["success_count"], "last_verified_at": k["last_verified_at"]})
            else:
                out.append(a)
        return out

    @app.get("/api/v1/apps/knowledge")
    def list_app_knowledge() -> list[dict[str, Any]]:
        return db.fetch_all("SELECT * FROM app_knowledge ORDER BY success_count DESC, updated_at DESC LIMIT 100")

    @app.post("/api/v1/tools/{tool_name}/toggle")
    def toggle_tool_enabled(tool_name: str, payload: dict[str, Any]) -> dict[str, Any]:
        enabled = bool(payload.get("enabled", True))
        if not registry.set_enabled(tool_name, enabled):
            raise HTTPException(status_code=404, detail=f"Tool '{tool_name}' not found")
        return {"tool": tool_name, "enabled": enabled}

    @app.post("/api/v1/workspace/undo")
    async def run_workspace_undo() -> dict[str, Any]:
        return await orchestrator.handle_command("undo last file action", source="text", wait_for_completion=True)

    @app.get("/api/v1/windows")
    async def list_open_windows(app_filter: str = "") -> dict[str, Any]:
        return await inspect_any_window(app_filter)

    @app.get("/api/v1/solutions")
    def list_solutions() -> list[dict[str, Any]]:
        return list(orchestrator.pending_solutions.values())

    @app.post("/api/v1/solutions/{solution_id}/resolve")
    async def resolve_solution_endpoint(solution_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        option_id = str(payload.get("option_id", ""))
        if option_id == "cancel":
            return await orchestrator.dismiss_solution(solution_id)
        try:
            return await orchestrator.resolve_solution(solution_id, option_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc))

    @app.post("/api/v1/voice/state")
    async def set_voice_state(req: VoiceStateRequest) -> dict[str, Any]:
        act = req.action.lower()
        if act == "wake_enable":
            db.execute("UPDATE users_preferences SET wake_enabled = 1, mic_muted = 0, updated_at = ? WHERE id = 'default'", (utc_now_iso(),))
            await voice_machine.set_mic_muted(False)
            snap = await voice_machine.set_wake_enabled(True)
            started = await voice_daemon.start()
            snap["mic_daemon_running"] = started
            snap["mic_daemon_error"] = voice_daemon.last_error
            return snap
        if act == "wake_disable":
            db.execute("UPDATE users_preferences SET wake_enabled = 0, updated_at = ? WHERE id = 'default'", (utc_now_iso(),))
            await voice_daemon.stop()
            return await voice_machine.set_wake_enabled(False)
        if act == "mute":
            db.execute("UPDATE users_preferences SET mic_muted = 1, updated_at = ? WHERE id = 'default'", (utc_now_iso(),))
            await voice_daemon.stop()
            return await voice_machine.set_mic_muted(True)
        if act == "unmute":
            db.execute("UPDATE users_preferences SET mic_muted = 0, updated_at = ? WHERE id = 'default'", (utc_now_iso(),))
            snap = await voice_machine.set_mic_muted(False)
            if voice_machine.wake_enabled:
                await voice_daemon.start()
            return snap
        if act == "listening":
            await speech_service.stop_speaking()
            await voice_machine.set_mic_muted(False)
            await voice_daemon.start()
            snap = await voice_machine.transition(VoiceState.LISTENING, reason="Push-to-talk / Island activation")
            snap["mic_daemon_running"] = voice_daemon.is_running
            return snap
        if act == "stop_speaking":
            await speech_service.stop_speaking()
            next_st = VoiceState.STANDBY if (voice_machine.wake_enabled and not voice_machine.mic_muted) else VoiceState.DISABLED
            return await voice_machine.transition(next_st, reason="Speech interrupted by user")
        if act == "standby":
            return await voice_machine.transition(VoiceState.STANDBY, reason="Standby")
        if act == "disabled":
            await voice_daemon.stop()
            return await voice_machine.transition(VoiceState.DISABLED, reason="Disabled")
        if act == "end_conversation":
            return await voice_machine.end_conversation_to_standby()
        raise HTTPException(status_code=400, detail=f"Unsupported voice action: {req.action}")

    @app.post("/api/v1/voice/wake-word/detect")
    async def detect_wake_word(req: WakeProbeRequest) -> dict[str, Any]:
        if req.pcm16_base64:
            pcm = base64.b64decode(req.pcm16_base64)
            probe = wake_engine.process_pcm_frame(pcm, transcript_hint=req.transcript_hint)
        else:
            probe = wake_engine.score_transcript_fragment(req.transcript_hint, vad_speech=req.vad_speech)

        data = wake_engine.to_dict(probe)
        if probe.triggered:
            await voice_machine.transition(VoiceState.WAKE_WORD_DETECTED, reason=f"Detected '{probe.matched_phrase}'")
            await voice_machine.transition(VoiceState.LISTENING, reason="Ready for command")
        await event_bus.emit("wake_probe", data)
        return data

    @app.post("/api/v1/voice/command")
    async def run_command(req: CommandRequest) -> dict[str, Any]:
        return await orchestrator.handle_command(
            req.text,
            source=req.source,
            conversation_id=req.conversation_id,
            target_device_id=req.target_device_id,
            idempotency_key=req.idempotency_key,
            wait_for_completion=req.wait_for_completion,
        )

    @app.post("/api/v1/voice/speak")
    async def speak(payload: dict[str, Any]) -> dict[str, Any]:
        text = str(payload.get("text", "")).strip()
        if not text:
            raise HTTPException(status_code=400, detail="Text required")
        prefs_row = db.fetch_one("SELECT speaking_rate, voice_name FROM users_preferences WHERE id = 'default'") or {}
        return await speech_service.speak_local(
            text,
            rate=float(prefs_row.get("speaking_rate", 1.0)),
            voice_name=str(payload.get("voice_name") or prefs_row.get("voice_name", "female")),
        )

    @app.post("/api/v1/emergency-stop")
    async def emergency_stop() -> dict[str, Any]:
        stop_res = await orchestrator.emergency_stop_all()
        await voice_daemon.stop()
        await voice_machine.set_wake_enabled(False)
        await event_bus.emit("mic_daemon_status", {"running": False, "status": "stopped_by_user"})
        return {"stopped": True, **stop_res}

    @app.get("/api/v1/tasks")
    def list_tasks(state: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        return task_manager.list_tasks(limit=limit, state=state)

    @app.get("/api/v1/tasks/{task_id}")
    def get_task(task_id: str) -> dict[str, Any]:
        task = task_manager.get_task(task_id)
        if not task:
            raise HTTPException(status_code=404, detail="Task not found")
        return task

    @app.post("/api/v1/tasks/{task_id}/pause")
    async def pause_task(task_id: str) -> dict[str, Any]:
        try:
            return await task_manager.pause_task(task_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Task not found")

    @app.post("/api/v1/tasks/{task_id}/resume")
    async def resume_task(task_id: str) -> dict[str, Any]:
        try:
            return await task_manager.resume_task(task_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Task not found")

    @app.post("/api/v1/tasks/{task_id}/cancel")
    async def cancel_task(task_id: str) -> dict[str, Any]:
        try:
            return await task_manager.cancel_task(task_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Task not found")

    @app.get("/api/v1/permissions")
    def list_permissions() -> list[dict[str, Any]]:
        return permission_engine.list_permissions()

    @app.get("/api/v1/permissions/requests")
    def list_permission_requests() -> list[dict[str, Any]]:
        return permission_engine.list_pending_requests()

    @app.post("/api/v1/permissions/grant")
    def grant_permission(req: PermissionGrantRequest) -> dict[str, Any]:
        return permission_engine.grant(
            capability=req.capability,
            scope=req.scope,
            mode=req.mode,
            access_level=req.access_level,
            device_id=req.device_id,
        )

    @app.post("/api/v1/permissions/requests/{request_id}/resolve")
    async def resolve_permission(request_id: str, req: PermissionResolveRequest) -> dict[str, Any]:
        try:
            return await permission_engine.resolve_request(request_id, req.mode)
        except KeyError:
            raise HTTPException(status_code=404, detail="Permission request not found")

    @app.post("/api/v1/permissions/{permission_id}/revoke")
    async def revoke_permission(permission_id: str) -> dict[str, Any]:
        return await permission_engine.revoke(permission_id)

    @app.get("/api/v1/tools")
    def list_tools() -> list[dict[str, Any]]:
        return registry.list_tools()

    @app.get("/api/v1/notes")
    def list_notes() -> list[dict[str, Any]]:
        rows = db.fetch_all("SELECT * FROM notes ORDER BY updated_at DESC")
        for r in rows:
            r["tags"] = json.loads(r.pop("tags_json") or "[]")
        return rows

    @app.post("/api/v1/notes")
    def create_note(req: NoteCreateRequest) -> dict[str, Any]:
        nid = str(uuid.uuid4())
        now = utc_now_iso()
        db.execute(
            "INSERT INTO notes (id, title, content, tags_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (nid, req.title, req.content, json.dumps(req.tags), now, now),
        )
        return {"id": nid, "title": req.title, "content": req.content, "tags": req.tags, "created_at": now}

    @app.delete("/api/v1/notes/{note_id}")
    def delete_note(note_id: str) -> dict[str, Any]:
        db.execute("DELETE FROM notes WHERE id = ?", (note_id,))
        return {"deleted": True, "id": note_id}

    @app.get("/api/v1/reminders")
    def list_reminders() -> list[dict[str, Any]]:
        return db.fetch_all("SELECT * FROM reminders ORDER BY created_at DESC")

    @app.get("/api/v1/notifications")
    def list_notifications_endpoint(status: str | None = None, source_app: str | None = None, limit: int = 50) -> dict[str, Any]:
        return {
            "items": notif_service.list_notifications(status=status, source_app=source_app, limit=limit),
            "unread_count": notif_service.unread_count(),
            "capabilities": notif_service.probe_capabilities(),
        }

    @app.get("/api/v1/notifications/probe")
    def probe_notifications_endpoint() -> dict[str, Any]:
        return notif_service.probe_capabilities(refresh=True)

    @app.post("/api/v1/notifications/test")
    async def create_test_notification(payload: dict[str, Any] | None = None) -> dict[str, Any]:
        p = payload or {}
        return await notif_service.ingest_notification(
            source_app=str(p.get("source_app") or "WhatsApp Preview"),
            source_kind="test",
            notif_type=str(p.get("notif_type") or "message"),
            sender=str(p.get("sender") or "Anand"),
            title=str(p.get("title") or "Test Smart Notification"),
            body_preview=str(p.get("body_preview") or "Preview alert verifying Island pulse, Orb glow, and quiet delivery."),
            priority=str(p.get("priority") or "high"),
            suppress_speech=bool(p.get("suppress_speech", False)),
            metadata={"test": True},
        )

    @app.post("/api/v1/notifications/ingest")
    async def ingest_notification_endpoint(req: NotificationIngestRequest) -> dict[str, Any]:
        return await notif_service.ingest_notification(
            source_app=req.source_app,
            source_kind=req.source_kind,
            notif_type=req.notif_type,
            sender=req.sender,
            title=req.title,
            body_preview=req.body_preview,
            priority=req.priority,
            external_id=req.external_id,
            metadata=req.metadata,
            suppress_speech=req.suppress_speech,
        )

    @app.post("/api/v1/notifications/poll")
    async def poll_notifications_endpoint() -> dict[str, Any]:
        emitted = await notif_service.poll_supported_sources()
        return {"emitted": emitted, "unread_count": notif_service.unread_count()}

    @app.post("/api/v1/notifications/dismiss-all")
    async def dismiss_all_notifications_endpoint() -> dict[str, Any]:
        cnt = await notif_service.dismiss_all()
        return {"dismissed_count": cnt, "unread_count": 0}

    @app.post("/api/v1/notifications/{notification_id}/read")
    async def read_notification_endpoint(notification_id: str) -> dict[str, Any]:
        rec = await notif_service.mark_read(notification_id)
        if not rec:
            raise HTTPException(status_code=404, detail="Notification not found")
        return rec

    @app.post("/api/v1/notifications/{notification_id}/dismiss")
    async def dismiss_notification_endpoint(notification_id: str) -> dict[str, Any]:
        rec = await notif_service.dismiss(notification_id)
        if not rec:
            raise HTTPException(status_code=404, detail="Notification not found")
        return rec

    @app.post("/api/v1/notifications/{notification_id}/snooze")
    async def snooze_notification_endpoint(notification_id: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        mins = int((payload or {}).get("minutes") or 15)
        rec = await notif_service.snooze(notification_id, minutes=mins)
        if not rec:
            raise HTTPException(status_code=404, detail="Notification not found")
        notif_service.notify_schedule_changed()
        return rec

    @app.post("/api/v1/reminders")
    def create_reminder(req: ReminderCreateRequest) -> dict[str, Any]:
        rid = str(uuid.uuid4())
        now = utc_now_iso()
        db.execute(
            "INSERT INTO reminders (id, title, due_at, status, created_at) VALUES (?, ?, ?, 'pending', ?)",
            (rid, req.title, req.due_at, now),
        )
        notif_service.notify_schedule_changed()
        return {"id": rid, "title": req.title, "due_at": req.due_at, "status": "pending"}

    @app.post("/api/v1/reminders/{reminder_id}/toggle")
    def toggle_reminder(reminder_id: str) -> dict[str, Any]:
        cur = db.fetch_one("SELECT * FROM reminders WHERE id = ?", (reminder_id,))
        if not cur:
            raise HTTPException(status_code=404, detail="Reminder not found")
        nxt = "completed" if cur["status"] == "pending" else "pending"
        db.execute("UPDATE reminders SET status = ? WHERE id = ?", (nxt, reminder_id))
        return db.fetch_one("SELECT * FROM reminders WHERE id = ?", (reminder_id,)) or {}

    @app.delete("/api/v1/reminders/{reminder_id}")
    def delete_reminder(reminder_id: str) -> dict[str, Any]:
        db.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))
        return {"deleted": True, "id": reminder_id}

    @app.get("/api/v1/dashboard/summary")
    def get_dashboard_summary() -> dict[str, Any]:
        cal_upcoming = calendar_service.list_events(upcoming_only=True, limit=8)
        open_tasks = db.fetch_all("SELECT * FROM user_tasks WHERE status != 'done' ORDER BY created_at DESC LIMIT 12")
        done_tasks = db.fetch_one("SELECT COUNT(*) AS cnt FROM user_tasks WHERE status = 'done'")
        rems = db.fetch_all("SELECT * FROM reminders WHERE status = 'pending' ORDER BY created_at DESC LIMIT 8")
        exp_sum = expense_manager.summary()
        recent_exp = expense_manager.list_expenses(limit=6)
        return {
            "calendar_upcoming": cal_upcoming,
            "calendar_status": calendar_service.get_status(),
            "open_tasks": open_tasks,
            "completed_tasks_count": int((done_tasks or {}).get("cnt", 0) or 0),
            "pending_reminders": rems,
            "expenses_summary": exp_sum,
            "recent_expenses": recent_exp,
            "unread_notifications": notif_service.unread_count(),
            "tuning_count": len(tuning_engine.list_examples(500)),
            "adapter_ready": lora_trainer.adapter_path.exists(),
        }

    @app.get("/api/v1/user-tasks")
    def list_user_tasks() -> list[dict[str, Any]]:
        return db.fetch_all("SELECT * FROM user_tasks ORDER BY CASE status WHEN 'todo' THEN 0 WHEN 'in_progress' THEN 1 ELSE 2 END, created_at DESC LIMIT 100")

    @app.post("/api/v1/user-tasks")
    async def create_user_task(req: UserTaskCreateRequest) -> dict[str, Any]:
        tid = str(uuid.uuid4())
        now = utc_now_iso()
        cal_ev_id = ""
        if req.due_at and req.sync_calendar:
            ev = await calendar_service.create_event(title=f"Task: {req.title}", start_at=req.due_at)
            cal_ev_id = ev.get("id", "")
        db.execute(
            "INSERT INTO user_tasks (id, title, notes, category, priority, status, due_at, calendar_event_id, created_at, updated_at) VALUES (?, ?, ?, ?, ?, 'todo', ?, ?, ?, ?)",
            (tid, req.title, req.notes, req.category, req.priority, req.due_at, cal_ev_id, now, now),
        )
        row = db.fetch_one("SELECT * FROM user_tasks WHERE id = ?", (tid,)) or {}
        await event_bus.emit("user_tasks_updated", {"task": row})
        return row

    @app.patch("/api/v1/user-tasks/{task_id}")
    async def update_user_task(task_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        cur = db.fetch_one("SELECT * FROM user_tasks WHERE id = ?", (task_id,))
        if not cur:
            raise HTTPException(status_code=404, detail="Task not found")
        allowed = {k: payload[k] for k in ("title", "notes", "category", "priority", "status", "due_at") if k in payload}
        if allowed:
            fields = [f"{k} = ?" for k in allowed] + ["updated_at = ?"]
            vals = list(allowed.values()) + [utc_now_iso(), task_id]
            db.execute(f"UPDATE user_tasks SET {', '.join(fields)} WHERE id = ?", tuple(vals))
        row = db.fetch_one("SELECT * FROM user_tasks WHERE id = ?", (task_id,)) or {}
        await event_bus.emit("user_tasks_updated", {"task": row})
        return row

    @app.delete("/api/v1/user-tasks/{task_id}")
    async def delete_user_task(task_id: str) -> dict[str, Any]:
        db.execute("DELETE FROM user_tasks WHERE id = ?", (task_id,))
        await event_bus.emit("user_tasks_updated", {"deleted": task_id})
        return {"deleted": True, "id": task_id}

    @app.get("/api/v1/calendar/events")
    def list_calendar_events(upcoming: bool = False) -> dict[str, Any]:
        return {
            "events": calendar_service.list_events(upcoming_only=upcoming),
            "status": calendar_service.get_status(),
        }

    @app.post("/api/v1/calendar/events")
    async def create_calendar_event(req: CalendarEventCreateRequest) -> dict[str, Any]:
        return await calendar_service.create_event(
            title=req.title,
            start_at=req.start_at,
            end_at=req.end_at,
            description=req.description,
            location=req.location,
            all_day=req.all_day,
            reminder_minutes=req.reminder_minutes,
            source=req.source,
        )

    @app.patch("/api/v1/calendar/events/{event_id}")
    async def update_calendar_event(event_id: str, req: CalendarEventUpdateRequest) -> dict[str, Any]:
        return await calendar_service.update_event(
            event_id,
            title=req.title,
            start_at=req.start_at,
            end_at=req.end_at,
            description=req.description,
            location=req.location,
            all_day=req.all_day,
        )

    @app.delete("/api/v1/calendar/events/{event_id}")
    async def delete_calendar_event(event_id: str) -> dict[str, Any]:
        return await calendar_service.delete_event(event_id)

    @app.get("/api/v1/calendar/google/status")
    def google_calendar_status() -> dict[str, Any]:
        return calendar_service.get_status()

    @app.post("/api/v1/calendar/google/credentials")
    def set_google_calendar_credentials(req: GoogleCalCredentialsRequest) -> dict[str, Any]:
        return calendar_service.configure_credentials(
            client_id=req.client_id,
            client_secret=req.client_secret,
            default_source=req.default_source,
            refresh_token=req.refresh_token,
            access_token=req.access_token,
            email=req.email,
        )

    @app.post("/api/v1/calendar/google/connect")
    async def connect_google_calendar() -> dict[str, Any]:
        return await calendar_service.start_oauth_pkce_flow()

    @app.post("/api/v1/calendar/google/disconnect")
    def disconnect_google_calendar() -> dict[str, Any]:
        return calendar_service.disconnect()

    @app.post("/api/v1/calendar/google/sync")
    async def sync_google_calendar(force_full: bool = False) -> dict[str, Any]:
        return await calendar_service.sync_now(force_full=force_full)

    @app.post("/api/v1/account/microsoft/config")
    def save_microsoft_config(payload: dict[str, Any]) -> dict[str, Any]:
        return microsoft_account.save_client_config(str(payload.get("client_id") or ""))

    @app.get("/api/v1/account/microsoft/status")
    def get_microsoft_status() -> dict[str, Any]:
        return microsoft_account.get_status()

    @app.post("/api/v1/account/microsoft/start")
    def start_microsoft_oauth() -> dict[str, Any]:
        return microsoft_account.start_oauth_pkce()

    @app.post("/api/v1/account/microsoft/test")
    async def test_microsoft_connection() -> dict[str, Any]:
        return await microsoft_account.test_connection()

    @app.post("/api/v1/account/microsoft/disconnect")
    def disconnect_microsoft() -> dict[str, Any]:
        return microsoft_account.disconnect()

    @app.get("/api/v1/expenses")
    def list_expenses_endpoint(category: str | None = None) -> dict[str, Any]:
        return {
            "summary": expense_manager.summary(),
            "items": expense_manager.list_expenses(category=category),
        }

    @app.post("/api/v1/expenses")
    async def create_expense_endpoint(req: ExpenseCreateRequest) -> dict[str, Any]:
        row, created = await expense_manager.record_expense(
            amount=req.amount,
            currency=req.currency,
            tx_type=req.tx_type,
            merchant=req.merchant,
            category=req.category,
            account_hint=req.account_hint,
            note=req.note,
            spent_at=req.spent_at,
            source="manual",
        )
        return {"expense": row, "created": created, "summary": expense_manager.summary()}

    @app.post("/api/v1/expenses/parse-messages")
    async def parse_expense_messages_endpoint(req: ExpenseParseRequest) -> dict[str, Any]:
        parsed_items = []
        imported = 0
        for raw in req.messages:
            res = await expense_manager.ingest_message_text(raw, source="message")
            if res:
                parsed_items.append(res["expense"])
                if res.get("created"):
                    imported += 1
        return {"imported": imported, "matched": len(parsed_items), "items": parsed_items, "summary": expense_manager.summary()}

    @app.post("/api/v1/expenses/scan-gmail")
    async def scan_gmail_expenses_endpoint() -> dict[str, Any]:
        res = await expense_manager.scan_gmail_receipts(google_account=google_account)
        return {**res, "summary": expense_manager.summary()}

    @app.delete("/api/v1/expenses/{expense_id}")
    def delete_expense_endpoint(expense_id: str) -> dict[str, Any]:
        expense_manager.delete_expense(expense_id)
        return {"deleted": True, "id": expense_id, "summary": expense_manager.summary()}

    @app.get("/api/v1/ai/tuning")
    def get_ai_tuning() -> dict[str, Any]:
        return {
            "examples": tuning_engine.list_examples(200),
            "benchmark": tuning_engine.evaluate_tuning_benchmark(),
            "adapter_exists": lora_trainer.adapter_path.exists(),
            "adapter_path": str(lora_trainer.adapter_path),
        }

    @app.post("/api/v1/ai/tuning/examples")
    def add_ai_tuning_example(req: TuningExampleRequest) -> dict[str, Any]:
        ex = tuning_engine.add_example(
            question=req.question,
            ideal_answer=req.ideal_answer,
            style_tag=req.style_tag,
            language=req.language,
            source="user",
        )
        return {"example": ex, "benchmark": tuning_engine.evaluate_tuning_benchmark()}

    @app.delete("/api/v1/ai/tuning/examples/{example_id}")
    def delete_ai_tuning_example(example_id: str) -> dict[str, Any]:
        tuning_engine.delete_example(example_id)
        return {"deleted": True, "id": example_id}

    @app.post("/api/v1/ai/tuning/generate")
    def generate_ai_tuning_examples(req: TuningGenerateRequest) -> dict[str, Any]:
        added = tuning_engine.generate_qa_batch(topic=req.topic, count=req.count)
        return {"added_count": len(added), "added": added, "benchmark": tuning_engine.evaluate_tuning_benchmark()}

    @app.post("/api/v1/ai/tuning/train")
    async def train_ai_lora(payload: dict[str, Any] | None = None) -> dict[str, Any]:
        import asyncio
        steps = int((payload or {}).get("steps") or 10)
        examples = tuning_engine.list_examples(120)
        res = await asyncio.to_thread(lora_trainer.train_on_qa_pairs, examples, max_steps=max(4, min(32, steps)))
        return res

    @app.post("/api/v1/ai/tuning/evaluate")
    def evaluate_ai_tuning() -> dict[str, Any]:
        return tuning_engine.evaluate_tuning_benchmark()

    @app.get("/api/v1/files/workspace")
    def list_workspace_files() -> dict[str, Any]:
        root = settings.workspace_root
        files = []
        if root.exists():
            for item in sorted(root.rglob("*")):
                if item.is_file():
                    files.append({
                        "name": item.name,
                        "path": str(item),
                        "relative_path": str(item.relative_to(root)),
                        "size_bytes": item.stat().st_size,
                        "extension": item.suffix.lower(),
                    })
        return {"workspace_root": str(root), "files": files[:200]}

    @app.get("/api/v1/devices")
    def list_devices() -> list[dict[str, Any]]:
        return device_manager.list_devices()

    @app.get("/api/v1/devices/remote-status")
    def get_remote_status() -> dict[str, Any]:
        port = int(os.getenv("MONDAY_PORT", "8765"))
        return {
            "port": port,
            "remote_enabled": os.getenv("MONDAY_REMOTE_ACCESS", "1") != "0",
            "lan_urls": _get_lan_urls(port),
        }

    @app.post("/api/v1/devices/pair/init")
    def init_device_pair() -> dict[str, Any]:
        port = int(os.getenv("MONDAY_PORT", "8765"))
        res = device_manager.init_pairing()
        res["pair_urls"] = [f"{u}/?pair={res['code']}" for u in _get_lan_urls(port)]
        return res

    @app.post("/api/v1/devices/pair/complete")
    async def complete_device_pair(req: PairCompleteRequest) -> dict[str, Any]:
        try:
            return await device_manager.complete_pairing(
                code=req.code,
                device_name=req.device_name,
                platform=req.platform,
                capabilities=req.capabilities,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/v1/devices/{device_id}/revoke")
    async def revoke_device(device_id: str) -> dict[str, Any]:
        try:
            return await device_manager.revoke_device(device_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.get("/api/v1/devices/{device_id}/pending")
    def list_device_pending_tasks(device_id: str) -> list[dict[str, Any]]:
        waiting = task_manager.list_tasks(state="waiting_for_device", limit=50)
        return [t for t in waiting if t.get("target_device_id") == device_id]

    @app.post("/api/v1/devices/{device_id}/tasks/{task_id}/ack")
    async def ack_device_task(device_id: str, task_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        task = task_manager.get_task(task_id)
        if not task or task.get("target_device_id") != device_id:
            raise HTTPException(status_code=404, detail="Device task not found")
        ok = bool(payload.get("ok", True))
        note = str(payload.get("message") or ("Completed on paired device" if ok else "Failed on paired device"))
        return await task_manager.update_task(
            task_id,
            state=TaskState.COMPLETED if ok else TaskState.FAILED,
            progress_current=1,
            progress_total=1,
            step_label=note,
            result=payload,
        )

    @app.get("/api/v1/conversations")
    def list_conversations() -> list[dict[str, Any]]:
        convs = db.fetch_all("SELECT * FROM conversations ORDER BY updated_at DESC LIMIT 30")
        for c in convs:
            c["messages"] = db.fetch_all(
                "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at ASC",
                (c["id"],),
            )
        return convs

    @app.get("/api/v1/memory")
    def list_memory() -> list[dict[str, Any]]:
        return db.fetch_all("SELECT * FROM memory_items ORDER BY updated_at DESC")

    def validated_memory(req: MemoryCreateRequest) -> tuple[str, str]:
        key, value = req.key.strip(), req.value.strip()
        if not key or not value:
            raise HTTPException(400, "Memory requires a name and value.")
        sensitive_label = r"\b(?:password|passcode|pin|secret|token|(?:api|private) key|(?:card|passport|identity|id|aadhaar|pan|ssn) (?:number|no|id)|aadhaar|passport|ssn)\b"
        if re.search(sensitive_label, f"{key} {value}", re.IGNORECASE) or re.search(r"(?:\d[ -]?){9,}", value):
            raise HTTPException(400, "Passwords, payment and identification details cannot be saved in memories.")
        return key, value

    @app.patch("/api/v1/memory/{memory_id}")
    def update_memory(memory_id: str, req: MemoryCreateRequest) -> dict[str, Any]:
        key, value = validated_memory(req)
        with db.connection() as conn:
            row = conn.execute(
                "UPDATE memory_items SET key = ?, value = ?, updated_at = ? WHERE id = ? AND editable = 1 "
                "RETURNING id, category, key, value",
                (key, value, utc_now_iso(), memory_id),
            ).fetchone()
            if row is None:
                raise HTTPException(404, "Editable memory not found.")
            return dict(row)

    @app.post("/api/v1/memory")
    def save_memory(req: MemoryCreateRequest) -> dict[str, Any]:
        key, value = validated_memory(req)
        mid = str(uuid.uuid4())
        now = utc_now_iso()
        db.execute(
            "INSERT INTO memory_items (id, category, key, value, editable, created_at, updated_at) VALUES (?, ?, ?, ?, 1, ?, ?)",
            (mid, req.category, key, value, now, now),
        )
        return {"id": mid, "category": req.category, "key": key, "value": value}

    @app.delete("/api/v1/memory/{memory_id}")
    def delete_memory(memory_id: str) -> dict[str, Any]:
        db.execute("DELETE FROM memory_items WHERE id = ?", (memory_id,))
        return {"deleted": True, "id": memory_id}

    @app.get("/api/v1/audit")
    def list_audit(limit: int = 100) -> list[dict[str, Any]]:
        return db.fetch_all("SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,))

    @app.get("/api/v1/diagnostics/events")
    def list_diagnostics_events(limit: int = 80) -> dict[str, Any]:
        return {
            "events": orchestrator.get_diagnostics_events(limit=limit),
            "voice": voice_daemon.get_diagnostics(),
            "latency": orchestrator.get_latency_metrics(),
            "pending_solutions_count": len(orchestrator.pending_solutions),
            "pending_permissions_count": len(permission_engine.list_pending_requests()),
        }

    @app.get("/api/v1/diagnostics/export")
    def export_diagnostics_bundle() -> dict[str, Any]:
        return {
            "exported_at": utc_now_iso(),
            "voice": voice_daemon.get_diagnostics(),
            "latency": orchestrator.get_latency_metrics(),
            "recent_events": orchestrator.get_diagnostics_events(limit=150),
            "recent_audit": db.fetch_all("SELECT id, timestamp, actor, action, resource, decision FROM audit_logs ORDER BY id DESC LIMIT 40"),
            "registered_tools_count": len(registry.list_tools()),
        }

    @app.get("/api/v1/settings")
    def get_prefs() -> dict[str, Any]:
        row = db.fetch_one("SELECT * FROM users_preferences WHERE id = 'default'") or {}
        for secret_key in ("google_cal_client_secret", "google_cal_access_token", "google_cal_refresh_token"):
            row.pop(secret_key, None)
        row["brand"] = settings.brand
        return row

    @app.patch("/api/v1/settings")
    async def update_prefs(req: SettingsPatchRequest) -> dict[str, Any]:
        updates = req.model_dump(exclude_none=True)
        if not updates:
            return get_prefs()
        if "top_notch_mode" in updates:
            mode = str(updates["top_notch_mode"] or "hover").strip().lower()
            if mode not in ("hover", "always", "hidden"):
                mode = "hover"
            updates["top_notch_mode"] = mode
            hidden_flag = mode == "hidden"
            updates["hide_top_notch"] = hidden_flag
            updates["hide_top_capsule"] = hidden_flag
        elif "hide_top_notch" in updates or "hide_top_capsule" in updates:
            hidden_flag = bool(updates.get("hide_top_notch", updates.get("hide_top_capsule")))
            updates["hide_top_notch"] = hidden_flag
            updates["hide_top_capsule"] = hidden_flag
            if hidden_flag:
                updates["top_notch_mode"] = "hidden"
            else:
                cur_row = db.fetch_one("SELECT top_notch_mode FROM users_preferences WHERE id = 'default'") or {}
                if str(cur_row.get("top_notch_mode") or "hover").lower() == "hidden":
                    updates["top_notch_mode"] = "hover"
        fields = []
        vals: list[Any] = []
        for k, v in updates.items():
            fields.append(f"{k} = ?")
            vals.append(int(v) if isinstance(v, bool) else v)
        fields.append("updated_at = ?")
        vals.append(utc_now_iso())
        db.execute(f"UPDATE users_preferences SET {', '.join(fields)} WHERE id = 'default'", tuple(vals))

        if "wake_enabled" in updates:
            await voice_machine.set_wake_enabled(bool(updates["wake_enabled"]))
            if updates["wake_enabled"]:
                await voice_daemon.start()
            else:
                await voice_daemon.stop()
        if "mic_muted" in updates:
            await voice_machine.set_mic_muted(bool(updates["mic_muted"]))
        if "wake_word" in updates:
            wake_engine.wake_word = str(updates["wake_word"])
        if "wake_sensitivity" in updates:
            wake_engine.sensitivity = float(updates["wake_sensitivity"])
        if "language" in updates:
            voice_daemon.language_mode = str(updates["language"])
        if "noise_suppression" in updates:
            voice_daemon.noise_suppression = bool(updates["noise_suppression"])
        if "echo_cancellation" in updates:
            voice_daemon.echo_cancellation = bool(updates["echo_cancellation"])
        if "vad_sensitivity" in updates:
            voice_daemon.vad_sensitivity = float(updates["vad_sensitivity"])
        if "barge_in_sensitivity" in updates:
            voice_daemon.barge_in_sensitivity = float(updates["barge_in_sensitivity"])
        if "tts_provider" in updates:
            speech_service.tts_provider = str(updates["tts_provider"])
        if "shortcut_handsfree_doubletap" in updates:
            hotkey_monitor.handsfree_doubletap_enabled = bool(updates["shortcut_handsfree_doubletap"])
        if "shortcut_handsfree_space" in updates:
            hotkey_monitor.handsfree_space_enabled = bool(updates["shortcut_handsfree_space"])
        if "shortcut_agent" in updates or "shortcut_dictation" in updates or "shortcut_sidepanel" in updates:
            cur_sc = db.fetch_one("SELECT shortcut_agent, shortcut_dictation, shortcut_sidepanel FROM users_preferences WHERE id = 'default'") or {}
            hotkey_monitor.set_shortcuts(
                str(cur_sc.get("shortcut_agent") or "LeftCtrl+LeftAlt"),
                str(cur_sc.get("shortcut_dictation") or "LeftCtrl+LeftShift"),
                sidepanel_shortcut=str(cur_sc.get("shortcut_sidepanel") or "Alt+`"),
            )
        if "performance_mode" in updates:
            pm = str(updates["performance_mode"] or "balanced").lower()
            if pm not in ("fast", "balanced", "light"):
                pm = "balanced"
            registry.semantic_index.auto_neural_warmup = (pm == "fast")
            tuning_engine.allow_neural = (pm == "fast")
            if pm == "fast":
                cur_m = db.fetch_one("SELECT feature_tuned_router, tuned_model_size FROM users_preferences WHERE id = 'default'") or {}
                registry.semantic_index.start_background_warmup(list(registry._tools.values()))
                if bool(cur_m.get("feature_tuned_router", 1)) and not os.getenv("PYTEST_CURRENT_TEST"):
                    import asyncio
                    asyncio.create_task(tuned_router.start(model_size=str(cur_m.get("tuned_model_size") or "4b")))
            elif pm == "light":
                await tuned_router.stop()
                voice_daemon.unload_model()
                registry.semantic_index.unload()
                tuning_engine.unload()
                ai_gateway.local_llm.unload()

        full_prefs = get_prefs()
        await event_bus.emit("settings_updated", full_prefs)
        if any(
            k.startswith("island_")
            or k in (
                "top_notch_mode",
                "hide_top_notch",
                "hide_top_capsule",
                "hide_side_handle_when_minimized",
                "pill_only_while_dictating",
                "hide_in_recordings",
                "capsule_style",
                "handle_style",
                "side_panel_visibility",
                "side_panel_hidden_until",
                "side_panel_positions_json",
                "side_panel_tips_dismissed",
                "side_panel_locked",
                "shortcut_sidepanel",
                "theme",
                "accent_color",
            )
            for k in updates
        ):
            await event_bus.emit("island_control", {
                "position": full_prefs.get("island_position"),
                "size": full_prefs.get("island_size"),
                "auto_hide": bool(full_prefs.get("island_auto_hide")),
                "always_on_top": bool(full_prefs.get("island_always_on_top", 1)),
                "click_through": bool(full_prefs.get("island_click_through")),
                "top_notch_mode": full_prefs.get("top_notch_mode", "hover"),
                "hide_top_notch": bool(full_prefs.get("hide_top_notch", full_prefs.get("hide_top_capsule", 0))),
                "hide_top_capsule": bool(full_prefs.get("hide_top_notch", full_prefs.get("hide_top_capsule", 0))),
                "hide_side_handle_when_minimized": bool(full_prefs.get("hide_side_handle_when_minimized", 0)),
                "side_panel_visibility": full_prefs.get("side_panel_visibility", "show"),
                "side_panel_hidden_until": full_prefs.get("side_panel_hidden_until", ""),
                "side_panel_positions_json": full_prefs.get("side_panel_positions_json", "{}"),
                "side_panel_tips_dismissed": bool(full_prefs.get("side_panel_tips_dismissed", 0)),
                "side_panel_locked": bool(full_prefs.get("side_panel_locked", 0)),
                "shortcut_sidepanel": full_prefs.get("shortcut_sidepanel", "Alt+`"),
                "pill_only_while_dictating": bool(full_prefs.get("pill_only_while_dictating", 0)),
                "hide_in_recordings": bool(full_prefs.get("hide_in_recordings", 0)),
                "capsule_style": full_prefs.get("capsule_style", "translucent"),
                "handle_style": full_prefs.get("handle_style", "translucent"),
            })
        return full_prefs

    def _load_dictation_rules(prefs_row: dict[str, Any] | None = None) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
        rows = db.fetch_all("SELECT kind, source_text, target_text FROM dictation_rules ORDER BY created_at ASC")
        spellings: list[tuple[str, str]] = []
        phrases: list[tuple[str, str]] = []
        for nm_col in ("first_name", "last_name", "display_name"):
            nm = str((prefs_row or {}).get(nm_col) or "").strip()
            if len(nm) >= 2:
                spellings.append((nm.lower(), nm))
        for r in rows:
            pair = (str(r["source_text"]), str(r["target_text"]))
            if r["kind"] in ("phrase", "replacement"):
                phrases.append(pair)
            else:
                spellings.append(pair)
        return spellings, phrases

    def _resolve_style_for_app(app_name: str, prefs_row: dict[str, Any], override_style: str | None = None) -> tuple[str, str]:
        if override_style:
            return infer_app_category(app_name), override_style
        try:
            pins = json.loads(str(prefs_row.get("dictation_app_pins_json") or "{}"))
        except Exception:
            pins = {}
        low = (app_name or "").strip().lower()
        cat = str(pins.get(low) or pins.get(app_name or "") or infer_app_category(app_name))
        style_map = {
            "personal_chat": str(prefs_row.get("dictation_style_personal") or "casual"),
            "work_chat": str(prefs_row.get("dictation_style_work") or "formal"),
            "email": str(prefs_row.get("dictation_style_email") or "formal"),
            "other": str(prefs_row.get("dictation_style_other") or "casual"),
        }
        return cat, style_map.get(cat, "casual")

    @app.post("/api/v1/dictation/cleanup")
    def preview_dictation_cleanup(payload: dict[str, Any]) -> dict[str, Any]:
        p = get_prefs()
        raw_text = str(payload.get("raw_text") or "")
        level = str(payload.get("level") or p.get("dictation_cleanup_level") or "light")
        app_name = str(payload.get("app_name") or "Desktop")
        cat, style = _resolve_style_for_app(app_name, p, payload.get("style"))
        spellings, phrases = _load_dictation_rules(p)
        res = clean_dictation_text(
            raw_text,
            level=level,
            style=style,
            custom_spellings=spellings,
            phrase_replacements=phrases,
        )
        return {**res, "app_name": app_name, "category": cat}

    @app.post("/api/v1/dictation/commit")
    async def commit_dictation(payload: dict[str, Any]) -> dict[str, Any]:
        t0 = time.monotonic()
        p = get_prefs()
        raw_text = str(payload.get("raw_text") or "").strip()
        if not raw_text:
            raise HTTPException(status_code=400, detail="raw_text cannot be empty")
        fg = get_active_foreground_app() if bool(p.get("context_awareness", 1)) else {"app": "Desktop", "title": ""}
        app_name = str(payload.get("app_name") or fg.get("app") or "Desktop")
        app_title = str(payload.get("app_title") or fg.get("title") or "")
        level = str(payload.get("level") or p.get("dictation_cleanup_level") or "light")
        cat, style = _resolve_style_for_app(app_name, p, payload.get("style"))
        spellings, phrases = _load_dictation_rules(p)
        res = dictation_pipeline.run_text_steps(
            raw_text,
            prefs=p,
            app_name=app_name,
            app_title=app_title,
            style_override=style,
            level_override=level,
            spellings=spellings,
            phrases=phrases,
        )
        cleaned = str(res["cleaned_text"])
        formatted = str(res["formatted_text"])
        word_count = len(formatted.split())
        duration_ms = int(payload.get("duration_ms") or max(800, word_count * 420))
        inject = bool(payload.get("inject_cursor", False))
        t_ins = time.monotonic()
        inject_res = inject_text_at_cursor(formatted) if inject else {"ok": True, "injected": False}
        ins_ms = round((time.monotonic() - t_ins) * 1000.0, 1) if inject else 0.0
        total_ms = round((time.monotonic() - t0) * 1000.0, 1)
        timings = {
            "record_ms": float(payload.get("record_ms") or 0.0),
            "transcribe_ms": float(payload.get("transcribe_ms") or 0.0),
            "clean_ms": res["clean_ms"],
            "format_ms": res["format_ms"],
            "insert_ms": ins_ms,
            "total_ms": total_ms,
            "cleanup_path": res["cleanup_path"],
        }

        item_id = str(uuid.uuid4())
        now = utc_now_iso()
        wpm_est = round(word_count / max(duration_ms / 60000.0, 0.01), 1)
        if not bool(p.get("private_mode", 0)):
            db.execute(
                """
                INSERT INTO dictation_history
                (id, mode, target_app, app_category, raw_text, clean_text, formatted_text, provider, model_used, timings_json, cleanup_level, style, words_count, wpm, duration_ms, injected, flagged_wrong, flag_note, created_at)
                VALUES (?, 'dictation', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, '', ?)
                """,
                (
                    item_id,
                    app_name,
                    cat,
                    raw_text,
                    cleaned,
                    formatted,
                    "local" if res["private_blocked"] else str(p.get("dictation_provider") or "local"),
                    str(payload.get("model_used") or ""),
                    json.dumps(timings),
                    level,
                    style,
                    word_count,
                    wpm_est,
                    duration_ms,
                    int(bool(inject_res.get("injected"))),
                    now,
                ),
            )
            db.execute(
                "UPDATE usage_counters SET dictation_words = dictation_words + ?, dictation_sessions = dictation_sessions + 1, updated_at = ? WHERE id = 'weekly'",
                (word_count, now),
            )
        ducker.restore()
        if not bool(p.get("private_mode", 0)):
            await event_bus.emit("dictation_committed", {
                "id": item_id,
                "app_name": app_name,
                "app_title": app_title,
                "raw_text": raw_text,
                "cleaned_text": cleaned,
                "formatted_text": formatted,
                "timings": timings,
                "word_count": word_count,
                "inject": inject_res,
                "process_ms": total_ms,
            })
        return {
            "id": item_id,
            "raw_text": raw_text,
            "cleaned_text": cleaned,
            "formatted_text": formatted,
            "timings": timings,
            "app_name": app_name,
            "category": cat,
            "style": style,
            "level": level,
            "word_count": word_count,
            "process_ms": total_ms,
            "inject": inject_res,
        }

    @app.post("/api/v1/dictation/paste-last")
    def paste_last_dictation() -> dict[str, Any]:
        row = db.fetch_one("SELECT id, formatted_text, clean_text, target_app FROM dictation_history ORDER BY created_at DESC LIMIT 1")
        if not row:
            return {"ok": False, "reason": "No recent dictation saved"}
        txt = str(row.get("formatted_text") or row.get("clean_text") or "")
        res = inject_text_at_cursor(txt)
        return {**res, "id": row["id"], "text": txt}

    @app.post("/api/v1/dictation/undo-last")
    def api_undo_last_dictation() -> dict[str, Any]:
        return undo_last_dictation(int(_dictation_target.get("hwnd") or 0))

    @app.get("/api/v1/dictation/groq-key")
    def get_groq_key_status() -> dict[str, Any]:
        return {"has_key": bool(read_secret("groq_api_key"))}

    @app.post("/api/v1/dictation/groq-key")
    def save_or_test_groq_key(payload: dict[str, Any]) -> dict[str, Any]:
        import httpx
        key_in = str(payload.get("api_key") or "").strip()
        if key_in and not payload.get("test_only"):
            if not store_secret("groq_api_key", key_in):
                raise HTTPException(status_code=500, detail="Could not store Groq key in Windows Credential Manager.")
        active_key = key_in or read_secret("groq_api_key")
        if not active_key:
            return {"has_key": False, "ok": False, "message": "No Groq API key saved yet."}
        if payload.get("verify", True):
            try:
                with httpx.Client(timeout=4.0) as client:
                    r = client.get("https://api.groq.com/openai/v1/models", headers={"Authorization": f"Bearer {active_key}"})
                r.raise_for_status()
                models = [m.get("id") for m in (r.json().get("data") or []) if m.get("id")]
                return {"has_key": True, "ok": True, "message": f"Groq connected ({len(models)} models accessible)."}
            except Exception as exc:
                return {"has_key": bool(read_secret("groq_api_key")), "ok": False, "message": f"Groq verification failed ({exc.__class__.__name__})."}
        return {"has_key": True, "ok": True, "message": "Saved Groq API key in Windows Credential Manager."}

    @app.delete("/api/v1/dictation/groq-key")
    def remove_groq_key() -> dict[str, Any]:
        delete_secret("groq_api_key")
        return {"has_key": False, "deleted": True}

    @app.post("/api/v1/dictation/transcribe-audio")
    def transcribe_audio_payload(payload: dict[str, Any]) -> dict[str, Any]:
        import io
        import wave
        import numpy as np
        b64 = str(payload.get("wav_base64") or "").strip()
        if not b64:
            raise HTTPException(status_code=400, detail="wav_base64 is required")
        raw_bytes = base64.b64decode(b64)
        with wave.open(io.BytesIO(raw_bytes), "rb") as wf:
            sr = wf.getframerate()
            ch = wf.getnchannels()
            pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
            if ch > 1:
                pcm = pcm.reshape(-1, ch).mean(axis=1).astype(np.int16)
        p = get_prefs()
        app_name = str(payload.get("app_name") or "Notes")
        cat, style = _resolve_style_for_app(app_name, p, payload.get("style"))
        spellings, phrases = _load_dictation_rules(p)
        return dictation_pipeline.run_audio_pipeline(
            pcm,
            sample_rate=sr,
            prefs=p,
            app_name=app_name,
            app_title=str(payload.get("app_title") or ""),
            style=style,
            spellings=spellings,
            phrases=phrases,
            vocabulary=[s[1] for s in spellings],
        )

    _ACCURACY_PHRASES = [
        {"id": f"p{idx:02d}", "lang": lang, "expected": text}
        for idx, (lang, text) in enumerate([
            ("en", "Please open Chrome and check my calendar for tomorrow morning."),
            ("en", "Send the quarterly budget report to Priya before five thirty PM."),
            ("en", "Wait Tuesday sorry Thursday afternoon works much better for the review."),
            ("en", "Create a new note called architecture roadmap with three bullet points."),
            ("hi", "Kal subah das baje team ke saath meeting rakhte hain."),
            ("hi", "Bhai aaj shaam ko gym jaane se pehle grocery le aana."),
            ("hinglish", "Arre Anand yaar Brave mein Google Docs kholo aur draft save karo."),
            ("hinglish", "Monday please mere Gmail check karo koi urgent mail aaya kya."),
            ("en", "John at gmail dot com will send twenty thousand rupees tomorrow."),
            ("en", "In VS Code rename snake case user name to camel case user ID."),
        ] * 4, 1)
    ]

    @app.get("/api/v1/dictation/accuracy-phrases")
    def get_accuracy_phrases() -> list[dict[str, str]]:
        return _ACCURACY_PHRASES

    @app.post("/api/v1/dictation/accuracy-evaluate")
    def evaluate_accuracy_sample(payload: dict[str, Any]) -> dict[str, Any]:
        exp = re.sub(r"\s+", " ", str(payload.get("expected") or "")).strip()
        hyp = re.sub(r"\s+", " ", str(payload.get("actual") or "")).strip()

        def _lev(a: list[str] | str, b: list[str] | str) -> int:
            dp = list(range(len(b) + 1))
            for i, ca in enumerate(a, 1):
                ndp = [i] + [0] * len(b)
                for j, cb in enumerate(b, 1):
                    ndp[j] = min(dp[j] + 1, ndp[j - 1] + 1, dp[j - 1] + (0 if ca == cb else 1))
                dp = ndp
            return dp[-1]

        ew = exp.lower().split()
        hw = hyp.lower().split()
        wer = round(_lev(ew, hw) / max(1, len(ew)), 4)
        cer = round(_lev(exp.lower(), hyp.lower()) / max(1, len(exp)), 4)
        return {"wer": wer, "cer": cer, "expected": exp, "actual": hyp}

    @app.get("/api/v1/dictation/rules")
    def list_dictation_rules() -> list[dict[str, Any]]:
        return db.fetch_all("SELECT * FROM dictation_rules ORDER BY kind ASC, source_text ASC")

    @app.post("/api/v1/dictation/rules")
    def add_dictation_rule(payload: dict[str, Any]) -> dict[str, Any]:
        kind = "phrase" if str(payload.get("kind") or "spelling") == "phrase" else "spelling"
        src = str(payload.get("source_text") or "").strip()
        dst = str(payload.get("target_text") or "").strip()
        if not src or not dst:
            raise HTTPException(status_code=400, detail="source_text and target_text are required")
        db.execute("DELETE FROM dictation_rules WHERE LOWER(source_text) = LOWER(?)", (src,))
        rid = str(uuid.uuid4())
        now = utc_now_iso()
        db.execute(
            "INSERT INTO dictation_rules (id, kind, source_text, target_text, created_at) VALUES (?, ?, ?, ?, ?)",
            (rid, kind, src, dst, now),
        )
        return {"id": rid, "kind": kind, "source_text": src, "target_text": dst, "created_at": now}

    @app.post("/api/v1/dictation/rules/import")
    def bulk_import_dictation_rules(payload: dict[str, Any]) -> dict[str, Any]:
        items = payload.get("items") or []
        kind = "phrase" if str(payload.get("kind") or "spelling") == "phrase" else "spelling"
        added = 0
        now = utc_now_iso()
        for raw_line in items:
            line = str(raw_line or "").strip()
            if not line:
                continue
            if "->" in line:
                src, dst = [s.strip() for s in line.split("->", 1)]
            elif "=" in line:
                src, dst = [s.strip() for s in line.split("=", 1)]
            else:
                src, dst = line.lower(), line
            if src and dst:
                db.execute(
                    "INSERT INTO dictation_rules (id, kind, source_text, target_text, created_at) VALUES (?, ?, ?, ?, ?)",
                    (str(uuid.uuid4()), kind, src, dst, now),
                )
                added += 1
        return {"added": added, "rules": list_dictation_rules()}

    @app.delete("/api/v1/dictation/rules/{rule_id}")
    def delete_dictation_rule(rule_id: str) -> dict[str, Any]:
        db.execute("DELETE FROM dictation_rules WHERE id = ?", (rule_id,))
        return {"deleted": True, "id": rule_id}

    @app.get("/api/v1/insights")
    def get_insights() -> dict[str, Any]:
        p = get_prefs()
        typing_wpm = int(p.get("typing_wpm") or 42)
        rows = db.fetch_all("SELECT target_app, words_count, duration_ms FROM dictation_history")
        total_words = sum(int(r.get("words_count") or 0) for r in rows)
        total_ms = sum(int(r.get("duration_ms") or 0) for r in rows)
        sessions = len(rows)
        speaking_wpm = round((total_words / max(total_ms / 60000.0, 0.01)), 1) if total_words > 0 else 138.0
        time_at_typing_min = total_words / max(typing_wpm, 15)
        time_at_speech_min = total_ms / 60000.0
        time_saved_min = round(max(0.0, time_at_typing_min - time_at_speech_min), 1)
        by_app: dict[str, int] = {}
        for r in rows:
            ap = str(r.get("target_app") or "Desktop")
            by_app[ap] = by_app.get(ap, 0) + int(r.get("words_count") or 0)
        top_apps = [{"app": k, "words": v} for k, v in sorted(by_app.items(), key=lambda kv: -kv[1])[:5]]
        usage = db.fetch_one("SELECT * FROM usage_counters WHERE id = 'weekly'") or {
            "dictation_words": 0,
            "dictation_sessions": 0,
            "agent_runs": 0,
            "agent_weekly_limit": 50,
            "week_start": utc_now_iso()[:10],
        }
        return {
            "words_dictated": total_words,
            "sessions": sessions,
            "unlock_threshold": 100,
            "unlocked": sessions >= 100,
            "speaking_wpm": speaking_wpm,
            "typing_wpm": typing_wpm,
            "time_saved_minutes": time_saved_min,
            "top_apps": top_apps,
            "weekly_usage": usage,
        }

    @app.get("/api/v1/history")
    def list_unified_history(q: str = "", app_name: str = "", mode: str = "all", limit: int = 80) -> dict[str, Any]:
        items: list[dict[str, Any]] = []
        if mode in ("all", "dictation"):
            d_rows = db.fetch_all("SELECT * FROM dictation_history ORDER BY created_at DESC LIMIT 200")
            for r in d_rows:
                items.append({
                    "id": r["id"],
                    "mode": "dictation",
                    "app_name": r.get("target_app") or "Desktop",
                    "title": r.get("clean_text") or "",
                    "raw_text": r.get("raw_text") or "",
                    "subtitle": f"{r.get('cleanup_level', 'light')} · {r.get('style', 'casual')}",
                    "flagged_wrong": bool(r.get("flagged_wrong", 0)),
                    "created_at": r.get("created_at") or "",
                })
        if mode in ("all", "agent"):
            m_rows = db.fetch_all(
                "SELECT m.id, m.conversation_id, m.role, m.content, m.created_at, c.title AS conv_title "
                "FROM messages m LEFT JOIN conversations c ON c.id = m.conversation_id "
                "WHERE m.role = 'user' ORDER BY m.created_at DESC LIMIT 200"
            )
            for r in m_rows:
                items.append({
                    "id": r["id"],
                    "mode": "agent",
                    "conversation_id": r.get("conversation_id") or "",
                    "app_name": "Agent",
                    "title": r.get("content") or "",
                    "raw_text": r.get("content") or "",
                    "subtitle": r.get("conv_title") or "Conversation",
                    "flagged_wrong": False,
                    "created_at": r.get("created_at") or "",
                })
        items.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        total = len(items)
        ql = q.strip().lower()
        al = app_name.strip().lower()
        filtered = [
            it for it in items
            if (not ql or ql in (it["title"] + " " + it["raw_text"] + " " + it["app_name"]).lower())
            and (not al or al == "all" or al in it["app_name"].lower())
        ]
        shown = filtered[:max(1, min(300, limit))]
        apps_seen = sorted({it["app_name"] for it in items if it.get("app_name")})
        return {"items": shown, "showing": len(shown), "total": total, "apps": apps_seen}

    @app.post("/api/v1/history/{item_id}/flag")
    def flag_history_item(item_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        note = str(payload.get("note") or "Incorrect transcription")
        db.execute("UPDATE dictation_history SET flagged_wrong = 1, flag_note = ? WHERE id = ?", (note, item_id))
        return {"ok": True, "id": item_id, "flagged_wrong": True, "note": note}

    @app.delete("/api/v1/history/{item_id}")
    def delete_history_item(item_id: str) -> dict[str, Any]:
        db.execute("DELETE FROM dictation_history WHERE id = ?", (item_id,))
        db.execute("DELETE FROM messages WHERE id = ?", (item_id,))
        return {"deleted": True, "id": item_id}

    @app.post("/api/v1/conversations/new")
    def create_new_conversation(payload: dict[str, Any] | None = None) -> dict[str, Any]:
        cid = str(uuid.uuid4())
        now = utc_now_iso()
        title = str((payload or {}).get("title") or "New Chat").strip() or "New Chat"
        db.execute(
            "INSERT INTO conversations (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (cid, title, now, now),
        )
        return {"id": cid, "title": title, "created_at": now, "updated_at": now, "messages": []}

    @app.get("/api/v1/conversations/{conversation_id}")
    def get_single_conversation(conversation_id: str) -> dict[str, Any]:
        conv = db.fetch_one("SELECT * FROM conversations WHERE id = ?", (conversation_id,))
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found")
        conv["messages"] = db.fetch_all(
            "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at ASC",
            (conversation_id,),
        )
        return conv

    @app.patch("/api/v1/conversations/{conversation_id}")
    async def rename_conversation(conversation_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        title = str((payload or {}).get("title") or "").strip()[:160]
        if not title:
            raise HTTPException(status_code=400, detail="Conversation title cannot be empty.")
        conv = db.fetch_one("SELECT * FROM conversations WHERE id = ?", (conversation_id,))
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found")
        now = utc_now_iso()
        db.execute("UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?", (title, now, conversation_id))
        updated = dict(conv)
        updated["title"] = title
        updated["updated_at"] = now
        await event_bus.emit("conversations_updated", {"action": "renamed", "id": conversation_id, "title": title})
        return updated

    @app.delete("/api/v1/conversations/{conversation_id}")
    async def delete_conversation(conversation_id: str) -> dict[str, Any]:
        conv = db.fetch_one("SELECT * FROM conversations WHERE id = ?", (conversation_id,))
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found")
        db.execute("DELETE FROM messages WHERE conversation_id = ?", (conversation_id,))
        db.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
        await event_bus.emit("conversations_updated", {"action": "deleted", "id": conversation_id})
        return {"deleted": True, "id": conversation_id}

    @app.post("/api/v1/conversations/{conversation_id}/open")
    async def open_conversation_in_workspace(conversation_id: str) -> dict[str, Any]:
        conv = get_single_conversation(conversation_id)
        await event_bus.emit("workspace_select_conversation", {"conversation_id": conversation_id})
        return conv

    _saved_external_hwnd = {"hwnd": 0}

    @app.post("/api/v1/desktop/sidepanel-focus")
    def manage_sidepanel_focus(payload: dict[str, Any]) -> dict[str, Any]:
        from app.desktop.windows_native import capture_external_foreground_hwnd, restore_external_foreground_hwnd
        act = str((payload or {}).get("action") or "").lower()
        if act == "capture":
            hwnd = capture_external_foreground_hwnd()
            if hwnd:
                _saved_external_hwnd["hwnd"] = hwnd
            return {"captured": True, "hwnd": _saved_external_hwnd["hwnd"]}
        if act == "restore":
            ok = restore_external_foreground_hwnd(int(_saved_external_hwnd.get("hwnd") or 0))
            return {"restored": ok, "hwnd": _saved_external_hwnd.get("hwnd", 0)}
        return {"ok": False}

    @app.get("/api/v1/apps-hub")
    def list_apps_hub(category: str = "all", connected_only: bool = False) -> list[dict[str, Any]]:
        return connector_hub.list_apps_live(category=category, connected_only=connected_only)

    @app.get("/api/v1/connectors/composio")
    def get_composio_config() -> dict[str, Any]:
        return connector_hub.get_composio_status()

    @app.post("/api/v1/connectors/composio")
    def save_composio_config(payload: dict[str, Any]) -> dict[str, Any]:
        return connector_hub.save_composio_key(
            payload.get("api_key"),
            auth_configs=payload.get("auth_configs"),
        )

    @app.get("/api/v1/connectors/google/debug")
    def get_google_connectors_debug() -> dict[str, Any]:
        return google_account.get_debug_report()

    @app.post("/api/v1/desktop/focus")
    async def request_desktop_focus() -> dict[str, Any]:
        await event_bus.emit("focus_workspace", {"source": "oauth_callback"})
        return {"ok": True}

    @app.post("/api/v1/connectors/run-tests")
    async def run_all_connector_tests() -> dict[str, Any]:
        return await asyncio.to_thread(connector_hub.run_all_tests_sync)

    @app.get("/api/v1/connectors/{app_id}")
    def get_connector_detail(app_id: str) -> dict[str, Any]:
        return connector_hub.get_connector_detail(app_id)

    @app.post("/api/v1/connectors/{app_id}/config")
    def save_connector_config(app_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        aid = app_id.strip().lower()
        if aid == "obsidian":
            return connector_hub.save_obsidian_vault(str(payload.get("vault_path") or ""))
        if aid == "outlook":
            microsoft_account.save_client_config(str(payload.get("client_id") or ""))
            return connector_hub.get_connector_detail("outlook")
        if aid in ("grok", "manus", "circleback", "cue", "ara"):
            return connector_hub.save_api_key(aid, str(payload.get("api_key") or ""))
        return connector_hub._save_direct_app_config(aid, payload)

    @app.post("/api/v1/connectors/{app_id}/connect")
    def connect_app_connector(app_id: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        aid = app_id.strip().lower()
        mode = str((payload or {}).get("mode") or "").lower()
        force = bool((payload or {}).get("force_consent", False))
        if aid in ("gmail", "calendar", "google_calendar", "drive", "docs", "google_tasks"):
            return google_account.start_app_consent(canonical_google_app_id(aid), force_consent=force)
        if aid == "outlook" and mode != "composio":
            return microsoft_account.start_oauth_pkce()
        if aid in ("claude_code", "codex"):
            return connector_hub.start_cli_login(aid)
        if mode == "composio":
            return connector_hub.start_composio_link(aid)
        return connector_hub.start_direct_pkce(aid)

    @app.post("/api/v1/connectors/{app_id}/composio/link")
    def composio_link_app(app_id: str) -> dict[str, Any]:
        return connector_hub.start_composio_link(app_id.strip().lower())

    @app.get("/api/v1/connectors/{app_id}/composio/status")
    def composio_status_app(app_id: str) -> dict[str, Any]:
        return connector_hub.check_composio_status(app_id.strip().lower())

    @app.post("/api/v1/connectors/{app_id}/test")
    async def test_app_connector(app_id: str) -> dict[str, Any]:
        return await asyncio.to_thread(connector_hub.test_connector_sync, app_id)

    @app.post("/api/v1/connectors/{app_id}/disconnect")
    def disconnect_app_connector(app_id: str) -> dict[str, Any]:
        return connector_hub.disconnect_connector(app_id)

    @app.post("/api/v1/connectors/{app_id}/cli/check-install")
    def check_cli_install_connector(app_id: str) -> dict[str, Any]:
        return connector_hub.check_cli_installation(app_id.strip().lower())

    @app.post("/api/v1/connectors/{app_id}/cli/check-signin")
    def check_cli_signin_connector(app_id: str) -> dict[str, Any]:
        return connector_hub.check_cli_signin(app_id.strip().lower())

    @app.post("/api/v1/connectors/{app_id}/cli/test-task")
    async def run_cli_test_task_connector(app_id: str) -> dict[str, Any]:
        return await connector_hub.run_cli_test_task(app_id.strip().lower())

    @app.post("/api/v1/connectors/{app_id}/cli/stop")
    def stop_cli_connector_task(app_id: str) -> dict[str, Any]:
        return connector_hub.stop_cli_prompt(app_id.strip().lower())

    @app.post("/api/v1/apps-hub/custom")
    def add_custom_app_integration(payload: dict[str, Any]) -> dict[str, Any]:
        name = str(payload.get("name") or "").strip()
        if not name:
            raise HTTPException(status_code=400, detail="App name required")
        aid = f"custom_{uuid.uuid4().hex[:8]}"
        now = utc_now_iso()
        db.execute(
            "INSERT INTO app_integrations (id, name, category, description, connected, enabled, beta, coming_soon, docs_url, config_json, updated_at) "
            "VALUES (?, ?, 'custom', ?, 0, 1, 0, 0, ?, ?, ?)",
            (aid, name, str(payload.get("description") or "User custom workflow app."), str(payload.get("docs_url") or ""), json.dumps(payload.get("config") or {}), now),
        )
        r = db.fetch_one("SELECT * FROM app_integrations WHERE id = ?", (aid,)) or {}
        if r:
            r["is_connected"] = bool(r.get("connected"))
        return r

    @app.post("/api/v1/apps-hub/{app_id}/toggle")
    def toggle_app_integration(app_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        row = db.fetch_one("SELECT * FROM app_integrations WHERE id = ?", (app_id,))
        if not row:
            raise HTTPException(status_code=404, detail="Integration not found")
        if "is_connected" in payload:
            raise HTTPException(409, "Use the service authorization flow to change connection status.")
        conn_st = int(row["connected"])
        en_st = int(bool(payload["enabled"])) if "enabled" in payload else int(row["enabled"])
        db.execute(
            "UPDATE app_integrations SET connected = ?, enabled = ?, updated_at = ? WHERE id = ?",
            (conn_st, en_st, utc_now_iso(), app_id),
        )
        r = db.fetch_one("SELECT * FROM app_integrations WHERE id = ?", (app_id,)) or {}
        if r:
            r["is_connected"] = bool(r.get("connected"))
        return r

    @app.get("/api/v1/voices")
    def list_custom_voices() -> list[dict[str, Any]]:
        return list(SpeechService.VOICE_PROFILES)

    @app.post("/api/v1/agent/previews/{preview_id}/resolve")
    async def resolve_agent_preview(preview_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        action = str(payload.get("action") or "cancel").lower()
        if action not in {"confirm", "edit", "cancel"}:
            raise HTTPException(400, "Choose confirm, edit, or cancel.")
        edited_text = str(payload.get("edited_text") or "").strip()
        if action == "edit" and not edited_text:
            raise HTTPException(400, "Enter the edited command.")
        prev = orchestrator.pending_previews.pop(preview_id, None)
        if not prev:
            raise HTTPException(status_code=404, detail="Preview not found or already resolved")
        cid = str(prev.get("conversation_id") or "default")
        await event_bus.emit("action_preview_resolved", {"id": preview_id, "action": action})
        if action == "cancel":
            await orchestrator._emit_assistant_reply(cid, "Cancelled.", speak=False)
            return {"id": preview_id, "status": "cancelled"}
        return await orchestrator.handle_command(
            edited_text if action == "edit" else str(prev["raw_command"]),
            source="text",
            conversation_id=cid,
            idempotency_key=f"confirmed_{preview_id}" if action == "confirm" else None,
            wait_for_completion=True,
            approved_preview=prev if action == "confirm" else None,
        )

    @app.post("/api/v1/agent/actions/rewrite")
    async def agent_rewrite_selection(payload: dict[str, Any]) -> dict[str, Any]:
        p = get_prefs()
        if not bool(p.get("action_rewrite_selection", 1)):
            return {"ok": False, "reason": "Rewrite selection action is turned off."}
        text = str(payload.get("text") or "").strip() or capture_selected_text()
        if not text:
            return {"ok": False, "reason": "No selected text found."}
        instruction = str(payload.get("instruction") or "Polish clarity and grammar cleanly")
        rewritten = await ai_gateway.generate_llm_reply(
            f"Rewrite this text according to '{instruction}'. Return only the rewritten text:\n\n{text}",
            context={"source": "rewrite_selection"},
            history=[],
            system_prompt="You are a concise, precise editor. Return only the improved text without quotes or commentary.",
        )
        final_txt = (rewritten or text).strip()
        if bool(payload.get("replace_in_place", False)):
            inject_text_at_cursor(final_txt)
        return {"ok": True, "original": text, "rewritten": final_txt}

    @app.post("/api/v1/agent/actions/prompt-from-idea")
    async def agent_prompt_from_idea(payload: dict[str, Any]) -> dict[str, Any]:
        p = get_prefs()
        if not bool(p.get("action_circle_prompt", 1)):
            return {"ok": False, "reason": "Prompt builder action is turned off."}
        idea = str(payload.get("idea") or "").strip()
        if not idea:
            raise HTTPException(status_code=400, detail="idea cannot be empty")
        draft = await ai_gateway.generate_llm_reply(
            f"Convert this spoken idea into a crisp, high-signal prompt ready to paste into an AI coding or writing tool:\n\n{idea}",
            context={"source": "prompt_builder"},
            history=[],
            system_prompt="Return only the clean, structured prompt ready to paste.",
        )
        return {"ok": True, "idea": idea, "prompt": (draft or idea).strip()}

    @app.post("/api/v1/onboarding/shortcut-test")
    def toggle_onboarding_shortcut_test(payload: dict[str, Any]) -> dict[str, Any]:
        enabled = bool(payload.get("enabled", False))
        hotkey_monitor.shortcut_test_mode = enabled
        return {"shortcut_test_mode": enabled}

    @app.post("/api/v1/onboarding/sound")
    def play_onboarding_sound(payload: dict[str, Any] | None = None) -> dict[str, Any]:
        _play_sound(str((payload or {}).get("kind") or "start"))
        return {"ok": True}

    @app.get("/api/v1/onboarding/status")
    def get_onboarding_status() -> dict[str, Any]:
        p = get_prefs()
        return {
            "onboarding_completed": bool(p.get("onboarding_completed", 0)),
            "onboarding_step": int(p.get("onboarding_step") or 1),
            "mic_devices": list_input_devices(),
            "credentials": {
                "google": bool(read_json_secret("google_oauth")),
                "gmail": bool(read_json_secret("gmail_oauth")),
                "outlook": bool(read_json_secret("outlook_oauth")),
            },
        }

    @app.get("/api/v1/account/google/status")
    def get_google_signin_status() -> dict[str, Any]:
        return google_signin.get_status()

    @app.get("/api/v1/account/google/config")
    def get_google_signin_config() -> dict[str, Any]:
        return google_signin.get_client_config()

    @app.post("/api/v1/account/google/config")
    def save_google_signin_config(payload: dict[str, Any]) -> dict[str, Any]:
        cid = payload.get("client_id")
        csec = payload.get("client_secret")
        return google_signin.save_client_config(
            client_id=str(cid) if cid is not None else None,
            client_secret=str(csec) if csec is not None else None,
        )

    @app.post("/api/v1/account/google/start")
    def start_google_signin() -> dict[str, Any]:
        return google_signin.start_pkce_flow()

    @app.post("/api/v1/account/google/reopen")
    def reopen_google_signin() -> dict[str, Any]:
        return google_signin.reopen_browser()

    @app.post("/api/v1/account/google/cancel")
    def cancel_google_signin() -> dict[str, Any]:
        return google_signin.cancel_flow()

    @app.get("/api/v1/account/avatar")
    def get_account_avatar() -> FileResponse:
        avatar = google_signin.get_avatar_path()
        if not avatar:
            raise HTTPException(status_code=404, detail="No cached avatar")
        return FileResponse(str(avatar))

    @app.get("/api/v1/account/credentials")
    def get_credential_status() -> dict[str, Any]:
        g_prof = db.get_active_account()
        g = read_json_secret("google_oauth") or {}
        gm = read_json_secret("gmail_oauth") or {}
        ol = read_json_secret("outlook_oauth") or {}
        return {
            "storage": "Windows Credential Manager",
            "google_signed_in": bool(g_prof or g),
            "google_email": (g_prof or {}).get("email") or g.get("email", ""),
            "google_sub": (g_prof or {}).get("sub", ""),
            "google_name": (g_prof or {}).get("name", ""),
            "gmail_connected": bool(gm),
            "gmail_email": gm.get("email", ""),
            "outlook_connected": bool(ol),
            "outlook_email": ol.get("email", ""),
        }

    @app.post("/api/v1/account/credentials")
    def save_credential_provider(payload: dict[str, Any]) -> dict[str, Any]:
        provider = str(payload.get("provider") or "").lower().strip()
        if provider not in ("google_oauth", "gmail_oauth", "outlook_oauth", "cloud_api_key"):
            raise HTTPException(status_code=400, detail="Unsupported credential provider")
        secret_doc = {
            "email": str(payload.get("email") or ""),
            "access_token": str(payload.get("access_token") or ""),
            "refresh_token": str(payload.get("refresh_token") or ""),
            "scope": str(payload.get("scope") or "minimal"),
            "saved_at": utc_now_iso(),
        }
        ok = store_json_secret(provider, secret_doc, username=secret_doc["email"] or "monday-user")
        if provider in ("gmail_oauth", "outlook_oauth"):
            app_key = "gmail" if provider == "gmail_oauth" else "outlook"
            db.execute("UPDATE app_integrations SET connected = 1, updated_at = ? WHERE id = ?", (utc_now_iso(), app_key))
        if secret_doc["email"]:
            db.execute("UPDATE users_preferences SET account_email = ?, updated_at = ? WHERE id = 'default'", (secret_doc["email"], utc_now_iso()))
        return {"ok": ok, "provider": provider, "storage": "Windows Credential Manager", **get_credential_status()}

    @app.post("/api/v1/account/check-updates")
    def check_for_updates() -> dict[str, Any]:
        return {
            "current_version": "0.1.0",
            "latest_version": "0.1.0",
            "update_available": False,
            "release_notes": [
                "Unified Top Voice Bar capsule with live dictation & self-correction clean-up.",
                "Left-edge History side panel with Alt+` fast cycling.",
                "Fine-tuned 4B & 2B local QLoRA routing with Windows Credential Manager auth.",
            ],
            "checked_at": utc_now_iso(),
        }

    @app.post("/api/v1/account/sign-out")
    def sign_out_account(payload: dict[str, Any] | None = None) -> dict[str, Any]:
        disconnect_apps = bool((payload or {}).get("disconnect_apps", True))
        if disconnect_apps:
            google_account.disconnect_all()
            microsoft_account.disconnect()
        res = google_signin.sign_out(disconnect_apps=disconnect_apps)
        wiped = wipe_all_known_secrets() if disconnect_apps else 0
        if disconnect_apps:
            db.execute("UPDATE users_preferences SET google_cal_connected = 0, updated_at = ? WHERE id = 'default'", (utc_now_iso(),))
        return {"signed_out": True, "disconnected_apps": disconnect_apps, "credentials_wiped": wiped, **res}

    @app.delete("/api/v1/account")
    def delete_account_and_wipe_data() -> dict[str, Any]:
        wiped = wipe_all_known_secrets()
        res = google_signin.delete_account()
        db.execute("DELETE FROM audit_logs")
        return {"deleted": True, "credentials_wiped": wiped, **res}

    @app.get("/api/v1/tuned-router/status")
    def get_tuned_router_status() -> dict[str, Any]:
        return tuned_router.status()

    @app.post("/api/v1/tuned-router/start")
    async def start_tuned_router(payload: dict[str, Any] | None = None) -> dict[str, Any]:
        size = str((payload or {}).get("model_size") or "4b")
        ok = await tuned_router.start(model_size=size)
        return {"started": ok, **tuned_router.status()}

    @app.post("/api/v1/tuned-router/stop")
    async def stop_tuned_router() -> dict[str, Any]:
        await tuned_router.stop()
        return {"stopped": True, **tuned_router.status()}

    @app.websocket("/ws/events")
    async def ws_events(websocket: WebSocket) -> None:
        ws_host = websocket.client.host if websocket.client else ""
        if not _is_local_client(ws_host):
            tok = websocket.query_params.get("token", "")
            if not device_manager.verify_token(tok):
                await websocket.close(code=4401)
                return
        await event_bus.connect(websocket)
        try:
            await websocket.send_json({"type": "hello", "timestamp": utc_now_iso(), "payload": voice_machine.snapshot()})
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            await event_bus.disconnect(websocket)

    # Serve built UI for lightweight phone/browser access with zero extra server RAM
    from fastapi.staticfiles import StaticFiles
    ui_dist_candidates = [
        Path(os.getenv("MONDAY_UI_DIST_DIR", "")) if os.getenv("MONDAY_UI_DIST_DIR") else None,
        Path(__file__).resolve().parents[3] / "apps" / "desktop" / "dist",
    ]
    for dist_dir in ui_dist_candidates:
        if dist_dir and (dist_dir / "index.html").is_file():
            app.mount("/", StaticFiles(directory=str(dist_dir), html=True), name="monday-ui")
            break

    return app


app = create_app()
