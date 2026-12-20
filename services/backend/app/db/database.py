from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS users_preferences (
    id TEXT PRIMARY KEY,
    display_name TEXT DEFAULT '',
    role_profile TEXT DEFAULT 'general',
    language TEXT DEFAULT 'en',
    theme TEXT DEFAULT 'light',
    concise_mode INTEGER DEFAULT 1,
    silent_execution INTEGER DEFAULT 0,
    voice_name TEXT DEFAULT 'default',
    speaking_rate REAL DEFAULT 1.0,
    wake_word TEXT DEFAULT 'Monday',
    wake_sensitivity REAL DEFAULT 0.65,
    wake_enabled INTEGER DEFAULT 1,
    mic_muted INTEGER DEFAULT 0,
    conversation_timeout_sec INTEGER DEFAULT 90,
    retain_voice_history INTEGER DEFAULT 0,
    onboarding_completed INTEGER DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    idempotency_key TEXT UNIQUE,
    source_device_id TEXT NOT NULL,
    target_device_id TEXT NOT NULL,
    conversation_id TEXT,
    raw_command TEXT NOT NULL,
    intent TEXT,
    state TEXT NOT NULL,
    progress_current INTEGER DEFAULT 0,
    progress_total INTEGER DEFAULT 1,
    current_step_label TEXT DEFAULT '',
    plan_json TEXT DEFAULT '{}',
    result_json TEXT DEFAULT '{}',
    verification_json TEXT DEFAULT '{}',
    error_message TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS task_checkpoints (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL,
    step_index INTEGER NOT NULL,
    step_name TEXT NOT NULL,
    status TEXT NOT NULL,
    output_json TEXT DEFAULT '{}',
    created_at TEXT NOT NULL,
    FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS permissions (
    id TEXT PRIMARY KEY,
    capability TEXT NOT NULL,
    scope TEXT NOT NULL,
    mode TEXT NOT NULL,
    access_level TEXT NOT NULL,
    device_id TEXT NOT NULL DEFAULT 'local-desktop',
    granted_at TEXT NOT NULL,
    expires_at TEXT,
    revoked_at TEXT
);

CREATE TABLE IF NOT EXISTS permission_requests (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    capability TEXT NOT NULL,
    scope TEXT NOT NULL,
    access_level TEXT NOT NULL,
    reason TEXT NOT NULL,
    status TEXT NOT NULL,
    granted_mode TEXT,
    created_at TEXT NOT NULL,
    resolved_at TEXT
);

CREATE TABLE IF NOT EXISTS notes (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    source_device_id TEXT NOT NULL DEFAULT 'local-desktop',
    tags_json TEXT DEFAULT '[]',
    synced INTEGER DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reminders (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    due_at TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    source_device_id TEXT NOT NULL DEFAULT 'local-desktop',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS devices (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    platform TEXT NOT NULL,
    capabilities_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'offline',
    token_hash TEXT,
    last_seen_at TEXT NOT NULL,
    paired_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pairing_codes (
    code TEXT PRIMARY KEY,
    expires_at TEXT NOT NULL,
    used INTEGER NOT NULL DEFAULT 0,
    created_by_device TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    language TEXT DEFAULT 'en',
    task_id TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS memory_items (
    id TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    editable INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS workflows (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    trigger_type TEXT NOT NULL,
    trigger_spec TEXT NOT NULL,
    command_template TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 0,
    last_run_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    resource TEXT NOT NULL,
    decision TEXT NOT NULL,
    details_json TEXT DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS app_knowledge (
    id TEXT PRIMARY KEY,
    app_name TEXT NOT NULL,
    launch_id TEXT NOT NULL,
    launch_method TEXT NOT NULL DEFAULT 'startapp',
    publisher TEXT DEFAULT '',
    version TEXT DEFAULT '',
    install_location TEXT DEFAULT '',
    automation_interfaces_json TEXT DEFAULT '[]',
    capability_status TEXT NOT NULL DEFAULT 'discovered',
    last_verified_at TEXT,
    success_count INTEGER DEFAULT 0,
    failure_notes TEXT DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notifications (
    id TEXT PRIMARY KEY,
    source_app TEXT NOT NULL,
    source_kind TEXT NOT NULL DEFAULT 'system',
    notif_type TEXT NOT NULL DEFAULT 'info',
    sender TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    body_preview TEXT NOT NULL DEFAULT '',
    sensitive_redacted INTEGER NOT NULL DEFAULT 0,
    priority TEXT NOT NULL DEFAULT 'normal',
    group_key TEXT NOT NULL DEFAULT '',
    group_count INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'unread',
    announced INTEGER NOT NULL DEFAULT 0,
    snooze_until TEXT NOT NULL DEFAULT '',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    external_id TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_tasks (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'general',
    priority TEXT NOT NULL DEFAULT 'medium',
    status TEXT NOT NULL DEFAULT 'todo',
    due_at TEXT NOT NULL DEFAULT '',
    calendar_event_id TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS calendar_events (
    id TEXT PRIMARY KEY,
    google_event_id TEXT NOT NULL DEFAULT '',
    calendar_id TEXT NOT NULL DEFAULT 'primary',
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    location TEXT NOT NULL DEFAULT '',
    start_at TEXT NOT NULL,
    end_at TEXT NOT NULL,
    all_day INTEGER NOT NULL DEFAULT 0,
    reminder_minutes INTEGER NOT NULL DEFAULT 15,
    source TEXT NOT NULL DEFAULT 'local',
    sync_status TEXT NOT NULL DEFAULT 'local_only',
    last_synced_at TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS expenses (
    id TEXT PRIMARY KEY,
    amount REAL NOT NULL,
    currency TEXT NOT NULL DEFAULT 'INR',
    tx_type TEXT NOT NULL DEFAULT 'debit',
    merchant TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'Other',
    account_hint TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'manual',
    raw_message TEXT NOT NULL DEFAULT '',
    dedup_hash TEXT NOT NULL DEFAULT '',
    spent_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_tuning_examples (
    id TEXT PRIMARY KEY,
    question TEXT NOT NULL,
    ideal_answer TEXT NOT NULL,
    style_tag TEXT NOT NULL DEFAULT 'human',
    language TEXT NOT NULL DEFAULT 'auto',
    source TEXT NOT NULL DEFAULT 'curated',
    enabled INTEGER NOT NULL DEFAULT 1,
    hit_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dictation_history (
    id TEXT PRIMARY KEY,
    mode TEXT NOT NULL DEFAULT 'dictation',
    target_app TEXT NOT NULL DEFAULT 'Desktop',
    app_category TEXT NOT NULL DEFAULT 'other',
    raw_text TEXT NOT NULL,
    clean_text TEXT NOT NULL,
    cleanup_level TEXT NOT NULL DEFAULT 'light',
    style TEXT NOT NULL DEFAULT 'casual',
    words_count INTEGER NOT NULL DEFAULT 0,
    wpm REAL NOT NULL DEFAULT 0.0,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    injected INTEGER NOT NULL DEFAULT 0,
    flagged_wrong INTEGER NOT NULL DEFAULT 0,
    flag_note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dictation_rules (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL DEFAULT 'spelling',
    source_text TEXT NOT NULL,
    target_text TEXT NOT NULL,
    app_pin TEXT NOT NULL DEFAULT '',
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS app_integrations (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'official',
    description TEXT NOT NULL DEFAULT '',
    connected INTEGER NOT NULL DEFAULT 0,
    enabled INTEGER NOT NULL DEFAULT 1,
    beta INTEGER NOT NULL DEFAULT 0,
    coming_soon INTEGER NOT NULL DEFAULT 0,
    docs_url TEXT NOT NULL DEFAULT '',
    config_json TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS usage_counters (
    id TEXT PRIMARY KEY,
    week_start TEXT NOT NULL,
    dictation_words INTEGER NOT NULL DEFAULT 0,
    dictation_sessions INTEGER NOT NULL DEFAULT 0,
    agent_runs INTEGER NOT NULL DEFAULT 0,
    agent_weekly_limit INTEGER NOT NULL DEFAULT 50,
    updated_at TEXT NOT NULL
);
"""


_PREF_MIGRATIONS = [
    ("speaker_device", "TEXT DEFAULT ''"),
    ("voice_volume", "REAL DEFAULT 1.0"),
    ("communication_style", "TEXT DEFAULT 'natural'"),
    ("stt_provider", "TEXT DEFAULT 'faster_whisper'"),
    ("tts_provider", "TEXT DEFAULT 'edge_tts'"),
    ("noise_suppression", "INTEGER DEFAULT 1"),
    ("echo_cancellation", "INTEGER DEFAULT 1"),
    ("barge_in_sensitivity", "REAL DEFAULT 0.65"),
    ("vad_sensitivity", "REAL DEFAULT 0.60"),
    ("accent_color", "TEXT DEFAULT '#8FC5B5'"),
    ("glass_opacity", "REAL DEFAULT 0.65"),
    ("blur_intensity", "INTEGER DEFAULT 24"),
    ("font_scale", "REAL DEFAULT 1.0"),
    ("island_size", "TEXT DEFAULT 'medium'"),
    ("island_position", "TEXT DEFAULT 'top'"),
    ("island_auto_hide", "INTEGER DEFAULT 0"),
    ("island_always_on_top", "INTEGER DEFAULT 1"),
    ("island_click_through", "INTEGER DEFAULT 0"),
    ("animation_intensity", "TEXT DEFAULT 'full'"),
    ("reduced_motion", "INTEGER DEFAULT 0"),
    ("proactive_enabled", "INTEGER DEFAULT 1"),
    ("quiet_hours_start", "TEXT DEFAULT ''"),
    ("quiet_hours_end", "TEXT DEFAULT ''"),
    ("notifications_enabled", "INTEGER DEFAULT 1"),
    ("notif_spoken_enabled", "INTEGER DEFAULT 1"),
    ("notif_speak_sender", "INTEGER DEFAULT 1"),
    ("notif_speak_preview", "INTEGER DEFAULT 0"),
    ("notif_allowed_apps_json", "TEXT DEFAULT '[]'"),
    ("notif_muted_apps_json", "TEXT DEFAULT '[]'"),
    ("notif_important_apps_json", "TEXT DEFAULT '[\"WhatsApp\",\"Phone Link\",\"Outlook\",\"Gmail\",\"Reminders\",\"MONDAY System\"]'"),
    ("notif_important_contacts_json", "TEXT DEFAULT '[]'"),
    ("notif_grouping_window_sec", "INTEGER DEFAULT 300"),
    ("notif_dnd", "INTEGER DEFAULT 0"),
    ("notif_gaming_mode", "INTEGER DEFAULT 0"),
    ("notif_presentation_mode", "INTEGER DEFAULT 0"),
    ("notif_fullscreen_policy", "TEXT DEFAULT 'defer'"),
    ("notif_sound_enabled", "INTEGER DEFAULT 1"),
    ("notif_island_visible", "INTEGER DEFAULT 1"),
    ("notif_orb_pulse", "INTEGER DEFAULT 1"),
    ("orb_size", "TEXT DEFAULT 'medium'"),
    ("orb_style", "TEXT DEFAULT 'neural'"),
    ("orb_particle_density", "REAL DEFAULT 0.75"),
    ("orb_lighting_intensity", "REAL DEFAULT 0.85"),
    ("orb_audio_sensitivity", "REAL DEFAULT 1.0"),
    ("orb_fps_limit", "INTEGER DEFAULT 60"),
    ("orb_performance_mode", "TEXT DEFAULT 'balanced'"),
    ("google_cal_client_id", "TEXT DEFAULT ''"),
    ("google_cal_client_secret", "TEXT DEFAULT ''"),
    ("google_cal_refresh_token", "TEXT DEFAULT ''"),
    ("google_cal_access_token", "TEXT DEFAULT ''"),
    ("google_cal_email", "TEXT DEFAULT ''"),
    ("google_cal_connected", "INTEGER DEFAULT 0"),
    ("google_cal_auto_sync", "INTEGER DEFAULT 1"),
    ("google_cal_last_sync", "TEXT DEFAULT ''"),
    ("expense_auto_parse_messages", "INTEGER DEFAULT 1"),
    ("ai_human_tuning_enabled", "INTEGER DEFAULT 1"),
    ("ai_temperature", "REAL DEFAULT 0.62"),
    ("first_name", "TEXT DEFAULT 'Anand'"),
    ("last_name", "TEXT DEFAULT ''"),
    ("account_email", "TEXT DEFAULT ''"),
    ("typing_wpm", "INTEGER DEFAULT 42"),
    ("referral_code", "TEXT DEFAULT 'MONDAY-ANAND'"),
    ("selected_languages_json", "TEXT DEFAULT '[\"en\",\"hi\",\"hinglish\"]'"),
    ("primary_language", "TEXT DEFAULT 'en'"),
    ("shortcut_agent", "TEXT DEFAULT 'LeftCtrl+LeftAlt'"),
    ("shortcut_dictation", "TEXT DEFAULT 'LeftCtrl+LeftShift'"),
    ("shortcut_handsfree_doubletap", "INTEGER DEFAULT 1"),
    ("shortcut_handsfree_space", "INTEGER DEFAULT 1"),
    ("shortcut_paste_last", "TEXT DEFAULT 'Alt+Shift+Z'"),
    ("shortcut_sidepanel", "TEXT DEFAULT 'Alt+`'"),
    ("launch_at_login", "INTEGER DEFAULT 0"),
    ("start_in_background", "INTEGER DEFAULT 0"),
    ("close_to_tray", "INTEGER DEFAULT 1"),
    ("interaction_sounds", "INTEGER DEFAULT 1"),
    ("duck_media_volume", "INTEGER DEFAULT 1"),
    ("context_awareness", "INTEGER DEFAULT 1"),
    ("private_mode", "INTEGER DEFAULT 0"),
    ("creator_mode", "INTEGER DEFAULT 0"),
    ("pill_only_while_dictating", "INTEGER DEFAULT 0"),
    ("hide_side_handle_when_minimized", "INTEGER DEFAULT 0"),
    ("hide_top_capsule", "INTEGER DEFAULT 0"),
    ("hide_top_notch", "INTEGER DEFAULT 0"),
    ("hide_in_recordings", "INTEGER DEFAULT 0"),
    ("capsule_style", "TEXT DEFAULT 'translucent'"),
    ("handle_style", "TEXT DEFAULT 'translucent'"),
    ("dictation_cleanup_level", "TEXT DEFAULT 'light'"),
    ("dictation_style_personal", "TEXT DEFAULT 'casual'"),
    ("dictation_style_work", "TEXT DEFAULT 'formal'"),
    ("dictation_style_email", "TEXT DEFAULT 'formal'"),
    ("dictation_style_other", "TEXT DEFAULT 'casual'"),
    ("dictation_app_pins_json", "TEXT DEFAULT '{}'"),
    ("voice_speed", "TEXT DEFAULT 'normal'"),
    ("spoken_replies_enabled", "INTEGER DEFAULT 1"),
    ("action_screen_ask", "INTEGER DEFAULT 1"),
    ("action_circle_prompt", "INTEGER DEFAULT 1"),
    ("action_rewrite_selection", "INTEGER DEFAULT 1"),
    ("action_reminders", "INTEGER DEFAULT 1"),
    ("action_media_volume", "INTEGER DEFAULT 1"),
    ("action_app_launch", "INTEGER DEFAULT 1"),
    ("mic_device_index", "INTEGER DEFAULT -1"),
    ("feature_tuned_router", "INTEGER DEFAULT 1"),
    ("tuned_model_size", "TEXT DEFAULT '4b'"),
    ("subscription_plan", "TEXT DEFAULT 'free'"),
    ("subscription_billing", "TEXT DEFAULT 'monthly'"),
    ("team_name", "TEXT DEFAULT 'My Workspace'"),
    ("team_members_json", "TEXT DEFAULT '[]'"),
    ("team_shared_words_json", "TEXT DEFAULT '[]'"),
    ("onboarding_step", "INTEGER DEFAULT 1"),
]


class Database:
    """SQLite database manager with WAL concurrency and atomic helpers."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False, timeout=30.0)
        conn.row_factory = sqlite3.Row
        return conn

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = self._connect()
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _init_schema(self) -> None:
        with self.connection() as conn:
            conn.executescript(SCHEMA_SQL)
            existing_cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(users_preferences)").fetchall()
            }
            for col_name, col_def in _PREF_MIGRATIONS:
                if col_name not in existing_cols:
                    conn.execute(f"ALTER TABLE users_preferences ADD COLUMN {col_name} {col_def}")
            if "hide_top_notch" not in existing_cols and "hide_top_capsule" in existing_cols:
                conn.execute(
                    "UPDATE users_preferences SET hide_top_notch = COALESCE(hide_top_capsule, 0) WHERE id = 'default'"
                )
            now = utc_now_iso()
            existing = conn.execute("SELECT id FROM users_preferences WHERE id = 'default'").fetchone()
            if not existing:
                conn.execute(
                    "INSERT INTO users_preferences (id, updated_at) VALUES ('default', ?)",
                    (now,),
                )
            else:
                conn.execute(
                    "UPDATE users_preferences SET wake_word = 'Monday' WHERE id = 'default' AND wake_word = 'Hey Monday'"
                )
            local_dev = conn.execute("SELECT id FROM devices WHERE id = 'local-desktop'").fetchone()
            default_caps = json.dumps([
                "excel_generation",
                "word_generation",
                "pptx_generation",
                "pdf_processing",
                "filesystem_local",
                "notes_local",
                "reminders_local",
                "voice_wake_word",
                "notifications",
            ])
            if not local_dev:
                conn.execute(
                    """
                    INSERT INTO devices (id, name, platform, capabilities_json, status, last_seen_at, paired_at)
                    VALUES ('local-desktop', 'This Windows PC', 'windows', ?, 'online', ?, ?)
                    """,
                    (default_caps, now, now),
                )
            else:
                conn.execute(
                    "UPDATE devices SET status = 'online', last_seen_at = ?, capabilities_json = ? WHERE id = 'local-desktop'",
                    (now, default_caps),
                )

            # Seed official App Integrations & default weekly usage meter if empty
            if not conn.execute("SELECT id FROM usage_counters WHERE id = 'weekly'").fetchone():
                conn.execute(
                    "INSERT INTO usage_counters (id, week_start, dictation_words, dictation_sessions, agent_runs, agent_weekly_limit, updated_at) VALUES ('weekly', ?, 0, 0, 0, 50, ?)",
                    (now[:10], now),
                )
            seeded_apps = [
                ("gmail", "Gmail", "official", "Read inbox, parse purchase receipts, and draft replies.", 0, 1, 0, 0, "https://developers.google.com/gmail/api"),
                ("calendar", "Google Calendar", "official", "Two-way schedule sync and event reminders.", 0, 1, 0, 0, "https://developers.google.com/calendar"),
                ("drive", "Google Drive", "official", "Search and attach Drive files to prompts and drafts.", 0, 0, 1, 1, "https://developers.google.com/drive"),
                ("docs", "Google Docs", "official", "Summarize and draft structured Google Docs.", 0, 0, 1, 1, "https://developers.google.com/docs"),
                ("spotify", "Spotify", "official", "Control tracks, playlists, and media ducking.", 0, 1, 1, 0, "https://developer.spotify.com"),
                ("slack", "Slack", "official", "Draft work channel updates in Work Chat tone.", 0, 0, 1, 1, "https://api.slack.com"),
                ("notion", "Notion", "official", "Save dictated notes and action items into Notion.", 0, 0, 1, 1, "https://developers.notion.com"),
                ("outlook", "Microsoft Outlook", "official", "Email drafting and calendar lookup for Outlook.", 0, 0, 1, 1, "https://learn.microsoft.com/graph"),
                ("google_tasks", "Google Tasks", "official", "Sync tasks and reminders seamlessly.", 0, 0, 1, 1, "https://developers.google.com/tasks"),
                ("linear", "Linear", "official", "Turn spoken bugs into Linear issues.", 0, 0, 1, 1, "https://developers.linear.app"),
                ("obsidian", "Obsidian", "official", "Write local vault notes and daily markdown logs.", 0, 1, 0, 0, "https://obsidian.md"),
                ("x", "X", "official", "Draft concise posts and threads cleanly.", 0, 0, 1, 1, "https://developer.x.com"),
                ("canvas", "Canvas LMS", "official", "Track assignments and upcoming deadlines.", 0, 0, 1, 1, "https://canvas.instructure.com"),
                ("jira", "Jira", "official", "Draft tickets and sprint notes from speech.", 0, 0, 1, 1, "https://developer.atlassian.com"),
                ("claude_code", "Claude Code", "official", "Dictate structured prompts directly into terminal coding.", 0, 1, 1, 0, "https://docs.anthropic.com"),
                ("codex", "Codex", "official", "Hands-free code prompt generation.", 0, 0, 1, 1, "https://platform.openai.com"),
                ("grok", "Grok", "official", "Alternate model backend connector.", 0, 0, 1, 1, "https://docs.x.ai"),
                ("manus", "Manus", "official", "Delegate long web research tasks.", 0, 0, 1, 1, "https://manus.im"),
                ("circleback", "Circleback", "official", "Sync meeting transcripts and action items.", 0, 0, 1, 1, "https://circleback.ai"),
                ("cue", "Cue", "official", "Ambient note capture integration.", 0, 0, 1, 1, "https://cue.so"),
                ("ara", "Ara", "official", "Mobile voice shortcut companion.", 0, 0, 1, 1, "https://ara.ai"),
            ]
            for aid, name, cat, desc, conn_st, en_st, beta, soon, doc in seeded_apps:
                if not conn.execute("SELECT id FROM app_integrations WHERE id = ?", (aid,)).fetchone():
                    conn.execute(
                        """
                        INSERT INTO app_integrations (id, name, category, description, connected, enabled, beta, coming_soon, docs_url, config_json, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '{}', ?)
                        """,
                        (aid, name, cat, desc, conn_st, en_st, beta, soon, doc, now),
                    )

    def fetch_one(self, query: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute(query, params).fetchone()
            return dict(row) if row else None

    def fetch_all(self, query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def execute(self, query: str, params: tuple[Any, ...] = ()) -> int:
        with self.connection() as conn:
            cur = conn.execute(query, params)
            return cur.lastrowid or 0

    def log_audit(
        self,
        actor: str,
        action: str,
        resource: str,
        decision: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.execute(
            """
            INSERT INTO audit_logs (timestamp, actor, action, resource, decision, details_json)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (utc_now_iso(), actor, action, resource, decision, json.dumps(details or {})),
        )
