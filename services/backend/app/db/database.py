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

CREATE TABLE IF NOT EXISTS account_profiles (
    sub TEXT PRIMARY KEY,
    name TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    picture_url TEXT NOT NULL DEFAULT '',
    avatar_path TEXT NOT NULL DEFAULT '',
    signed_in_at TEXT NOT NULL,
    last_active_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS account_archives (
    account_id TEXT PRIMARY KEY,
    snapshot_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS connector_identity_map (
    old_user_id TEXT PRIMARY KEY,
    new_sub TEXT NOT NULL,
    migrated_at TEXT NOT NULL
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
    ("active_account_sub", "TEXT DEFAULT ''"),
    ("account_avatar_path", "TEXT DEFAULT ''"),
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
    ("performance_mode", "TEXT DEFAULT 'balanced'"),
    ("google_cal_sync_token", "TEXT DEFAULT ''"),
    ("calendar_default_source", "TEXT DEFAULT 'auto'"),
    ("obsidian_vault_path", "TEXT DEFAULT ''"),
    ("top_notch_mode", "TEXT DEFAULT 'hover'"),
    ("side_panel_visibility", "TEXT DEFAULT 'show'"),
    ("side_panel_hidden_until", "TEXT DEFAULT ''"),
    ("side_panel_positions_json", "TEXT DEFAULT '{}'"),
    ("side_panel_tips_dismissed", "INTEGER DEFAULT 0"),
    ("side_panel_locked", "INTEGER DEFAULT 0"),
    ("dictation_provider", "TEXT DEFAULT 'local'"),
    ("dictation_groq_model", "TEXT DEFAULT 'whisper-large-v3-turbo'"),
    ("dictation_groq_consent", "INTEGER DEFAULT 0"),
    ("dictation_hindi_script", "TEXT DEFAULT 'roman'"),
    ("dictation_private_apps_json", "TEXT DEFAULT '[\"1password\",\"bitwarden\",\"keepass\",\"dashlane\",\"lastpass\"]'"),
    ("dictation_keep_recordings", "INTEGER DEFAULT 0"),
    ("dictation_noise_suppression", "INTEGER DEFAULT 0"),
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
            if "top_notch_mode" not in existing_cols:
                conn.execute(
                    "UPDATE users_preferences SET top_notch_mode = CASE WHEN COALESCE(hide_top_notch, 0) = 1 THEN 'hidden' ELSE 'hover' END WHERE id = 'default'"
                )
            if "side_panel_visibility" not in existing_cols and "hide_side_handle_when_minimized" in existing_cols:
                conn.execute(
                    "UPDATE users_preferences SET side_panel_visibility = CASE WHEN COALESCE(hide_side_handle_when_minimized, 0) = 1 THEN 'hidden' ELSE 'show' END WHERE id = 'default'"
                )
            hist_cols = {row["name"] for row in conn.execute("PRAGMA table_info(dictation_history)").fetchall()}
            for hcol, hdef in (
                ("provider", "TEXT DEFAULT 'local'"),
                ("model_used", "TEXT DEFAULT ''"),
                ("formatted_text", "TEXT DEFAULT ''"),
                ("timings_json", "TEXT DEFAULT '{}'"),
            ):
                if hcol not in hist_cols:
                    conn.execute(f"ALTER TABLE dictation_history ADD COLUMN {hcol} {hdef}")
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
                ("gmail", "Gmail", "official", "Send, read, and manage emails.", 0, 1, 0, 0, "https://developers.google.com/gmail/api"),
                ("calendar", "Google Calendar", "official", "View and create calendar events.", 0, 1, 0, 0, "https://developers.google.com/calendar"),
                ("drive", "Google Drive", "official", "Manage files and spreadsheets.", 0, 0, 1, 1, "https://developers.google.com/drive"),
                ("docs", "Google Docs", "official", "Open, write, polish and tidy your Google Docs.", 0, 0, 1, 1, "https://developers.google.com/docs"),
                ("google_tasks", "Google Tasks", "official", "See your list, check things off, and add tasks.", 0, 0, 1, 1, "https://developers.google.com/tasks"),
                ("outlook", "Outlook", "official", "Email, calendar, and contacts in Microsoft 365.", 0, 0, 1, 1, "https://learn.microsoft.com/graph"),
                ("slack", "Slack", "official", "Read and send messages.", 0, 0, 1, 1, "https://api.slack.com"),
                ("spotify", "Spotify", "official", "Play your playlists and liked songs, save music.", 0, 1, 1, 0, "https://developer.spotify.com"),
                ("notion", "Notion", "official", "Manage pages and databases.", 0, 0, 1, 1, "https://developers.notion.com"),
                ("linear", "Linear", "official", "Create, manage, and track issues.", 0, 0, 1, 1, "https://developers.linear.app"),
                ("jira", "Jira", "official", "Create, update, search, and manage Jira issues.", 0, 0, 1, 1, "https://developer.atlassian.com"),
                ("obsidian", "Obsidian", "official", "Read, create, and append vault notes.", 0, 1, 0, 0, "https://obsidian.md"),
                ("x", "X (Twitter)", "official", "Post, search, and engage on X.", 0, 0, 1, 1, "https://developer.x.com"),
                ("canvas", "Canvas", "official", "View courses and assignments.", 0, 0, 1, 1, "https://canvas.instructure.com"),
                ("claude_code", "Claude Code", "official", "Give Claude Code tasks by voice.", 0, 1, 1, 0, "https://docs.anthropic.com"),
                ("codex", "Codex", "official", "Run coding tasks with the Codex app or CLI by voice.", 0, 0, 1, 1, "https://platform.openai.com"),
                ("manus", "Manus", "official", "Have Manus do tasks for you by voice.", 0, 0, 1, 1, "https://manus.im"),
                ("grok", "Grok Bot", "official", "Talk to your Grok Bot AI teammates by voice.", 0, 0, 1, 1, "https://docs.x.ai"),
                ("cue", "Cue", "official", "Give your Cue agents jobs by voice.", 0, 0, 1, 1, "https://cue.so"),
                ("circleback", "Circleback", "official", "Ask about your meetings, get prepped for the next one.", 0, 0, 1, 1, "https://circleback.ai"),
                ("ara", "Ara", "official", "Conversational voice companion mode in Grok.", 0, 0, 1, 1, "https://grok.com"),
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
                else:
                    conn.execute(
                        "UPDATE app_integrations SET name = ?, description = ?, docs_url = ? WHERE id = ?",
                        (name, desc, doc, aid),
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

    _ACCOUNT_TABLES = (
        "conversations",
        "messages",
        "dictation_history",
        "dictation_rules",
        "memory_items",
        "notes",
        "reminders",
        "user_tasks",
        "calendar_events",
        "expenses",
        "notifications",
        "tasks",
    )

    _GLOBAL_PREF_KEYS = {
        "id",
        "google_cal_client_id",
        "google_cal_client_secret",
        "active_account_sub",
        "account_avatar_path",
    }

    def get_active_account(self) -> dict[str, Any] | None:
        prefs = self.fetch_one("SELECT active_account_sub FROM users_preferences WHERE id = 'default'") or {}
        sub = str(prefs.get("active_account_sub") or "").strip()
        if not sub:
            return None
        return self.fetch_one("SELECT * FROM account_profiles WHERE sub = ?", (sub,))

    def _export_snapshot(self, conn: sqlite3.Connection) -> dict[str, Any]:
        pref_row = conn.execute("SELECT * FROM users_preferences WHERE id = 'default'").fetchone()
        prefs = {
            k: pref_row[k]
            for k in (pref_row.keys() if pref_row else ())
            if k not in self._GLOBAL_PREF_KEYS
        }
        tables: dict[str, list[dict[str, Any]]] = {}
        for tbl in self._ACCOUNT_TABLES:
            rows = conn.execute(f"SELECT * FROM {tbl}").fetchall()
            tables[tbl] = [dict(r) for r in rows]
        usage = conn.execute("SELECT * FROM usage_counters WHERE id = 'weekly'").fetchone()
        return {"prefs": prefs, "tables": tables, "usage": dict(usage) if usage else None}

    def _clear_workspace_tables(self, conn: sqlite3.Connection, *, reset_prefs: bool = True, keep_cal_connected: bool = False) -> None:
        for tbl in ("messages", "conversations", "dictation_history", "dictation_rules", "memory_items", "notes", "reminders", "user_tasks", "calendar_events", "expenses", "notifications", "tasks"):
            conn.execute(f"DELETE FROM {tbl}")
        now = utc_now_iso()
        conn.execute(
            "UPDATE usage_counters SET dictation_words = 0, dictation_sessions = 0, agent_runs = 0, updated_at = ? WHERE id = 'weekly'",
            (now,),
        )
        if reset_prefs:
            existing_cal_cid = ""
            existing_cal_sec = ""
            existing_cal_email = ""
            existing_cal_conn = 0
            if keep_cal_connected:
                row = conn.execute("SELECT google_cal_client_id, google_cal_client_secret, google_cal_email, google_cal_connected FROM users_preferences WHERE id = 'default'").fetchone()
                if row:
                    existing_cal_cid = row["google_cal_client_id"] or ""
                    existing_cal_sec = row["google_cal_client_secret"] or ""
                    existing_cal_email = row["google_cal_email"] or ""
                    existing_cal_conn = row["google_cal_connected"] or 0
            conn.execute("DELETE FROM users_preferences WHERE id = 'default'")
            conn.execute("INSERT INTO users_preferences (id, updated_at) VALUES ('default', ?)", (now,))
            conn.execute(
                "UPDATE users_preferences SET google_cal_client_id = ?, google_cal_client_secret = ?, google_cal_email = ?, google_cal_connected = ? WHERE id = 'default'",
                (existing_cal_cid, existing_cal_sec, existing_cal_email, existing_cal_conn),
            )

    def _restore_snapshot(self, conn: sqlite3.Connection, snap: dict[str, Any]) -> None:
        self._clear_workspace_tables(conn, reset_prefs=True)
        prefs = snap.get("prefs") or {}
        if prefs:
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(users_preferences)").fetchall()}
            valid = {k: v for k, v in prefs.items() if k in cols and k not in self._GLOBAL_PREF_KEYS}
            if valid:
                assigns = ", ".join(f"{k} = ?" for k in valid)
                conn.execute(f"UPDATE users_preferences SET {assigns} WHERE id = 'default'", tuple(valid.values()))
        tables = snap.get("tables") or {}
        # Restore conversations before messages due to foreign keys
        ordered = [t for t in self._ACCOUNT_TABLES]
        for tbl in ordered:
            rows = tables.get(tbl) or []
            for row in rows:
                if not row:
                    continue
                keys = list(row.keys())
                placeholders = ", ".join("?" for _ in keys)
                conn.execute(f"INSERT OR REPLACE INTO {tbl} ({', '.join(keys)}) VALUES ({placeholders})", tuple(row[k] for k in keys))
        usage = snap.get("usage")
        if usage:
            conn.execute(
                "UPDATE usage_counters SET dictation_words = ?, dictation_sessions = ?, agent_runs = ?, updated_at = ? WHERE id = 'weekly'",
                (usage.get("dictation_words", 0), usage.get("dictation_sessions", 0), usage.get("agent_runs", 0), utc_now_iso()),
            )

    def switch_to_google_profile(
        self,
        *,
        sub: str,
        name: str,
        email: str,
        picture_url: str = "",
        avatar_path: str = "",
    ) -> dict[str, Any]:
        """Activate a Google account profile while isolating chats, history, and settings per account."""
        now = utc_now_iso()
        parts = [p for p in (name or "").strip().split() if p]
        first_name = parts[0] if parts else (email.split("@")[0] if email else "User")
        last_name = " ".join(parts[1:]) if len(parts) > 1 else ""
        display_name = (name or "").strip() or first_name

        with self.connection() as conn:
            cur_row = conn.execute("SELECT active_account_sub, onboarding_completed, onboarding_step FROM users_preferences WHERE id = 'default'").fetchone()
            cur_sub = str(cur_row["active_account_sub"] if cur_row else "" or "").strip()

            if cur_sub and cur_sub != sub:
                # Save outgoing Google account state, then load or initialize target sub state cleanly
                snap_out = self._export_snapshot(conn)
                conn.execute(
                    "INSERT OR REPLACE INTO account_archives (account_id, snapshot_json, updated_at) VALUES (?, ?, ?)",
                    (cur_sub, json.dumps(snap_out), now),
                )
                target_arc = conn.execute("SELECT snapshot_json FROM account_archives WHERE account_id = ?", (sub,)).fetchone()
                if target_arc:
                    self._restore_snapshot(conn, json.loads(target_arc["snapshot_json"]))
                else:
                    self._clear_workspace_tables(conn, reset_prefs=True)
            elif not cur_sub:
                # Coming from signed-out state: save 'local' snapshot, then restore sub's archive if returning user
                target_arc = conn.execute("SELECT snapshot_json FROM account_archives WHERE account_id = ?", (sub,)).fetchone()
                other_profiles = conn.execute("SELECT COUNT(*) AS cnt FROM account_profiles WHERE sub != ?", (sub,)).fetchone()["cnt"]
                if target_arc:
                    local_snap = self._export_snapshot(conn)
                    conn.execute(
                        "INSERT OR REPLACE INTO account_archives (account_id, snapshot_json, updated_at) VALUES ('local', ?, ?)",
                        (json.dumps(local_snap), now),
                    )
                    self._restore_snapshot(conn, json.loads(target_arc["snapshot_json"]))
                elif other_profiles > 0:
                    # Another Google account used this PC previously -> keep new account completely isolated
                    self._clear_workspace_tables(conn, reset_prefs=True)

            existing_prof = conn.execute("SELECT signed_in_at FROM account_profiles WHERE sub = ?", (sub,)).fetchone()
            signed_in_at = existing_prof["signed_in_at"] if existing_prof else now
            conn.execute(
                """
                INSERT OR REPLACE INTO account_profiles (sub, name, email, picture_url, avatar_path, signed_in_at, last_active_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (sub, display_name, email, picture_url, avatar_path, signed_in_at, now),
            )
            conn.execute(
                """
                UPDATE users_preferences
                SET active_account_sub = ?, first_name = ?, last_name = ?, display_name = ?, account_email = ?, account_avatar_path = ?, updated_at = ?
                WHERE id = 'default'
                """,
                (sub, first_name, last_name, display_name, email, avatar_path, now),
            )
            prof = conn.execute("SELECT * FROM account_profiles WHERE sub = ?", (sub,)).fetchone()
            return dict(prof) if prof else {}

    def sign_out_profile(self, *, disconnect_apps: bool = True) -> None:
        now = utc_now_iso()
        with self.connection() as conn:
            cur_row = conn.execute("SELECT active_account_sub FROM users_preferences WHERE id = 'default'").fetchone()
            cur_sub = str(cur_row["active_account_sub"] if cur_row else "" or "").strip()
            if cur_sub:
                snap = self._export_snapshot(conn)
                conn.execute(
                    "INSERT OR REPLACE INTO account_archives (account_id, snapshot_json, updated_at) VALUES (?, ?, ?)",
                    (cur_sub, json.dumps(snap), now),
                )
            self._clear_workspace_tables(conn, reset_prefs=True, keep_cal_connected=not disconnect_apps)
            if disconnect_apps:
                conn.execute("UPDATE app_integrations SET connected = 0, updated_at = ?", (now,))
            conn.execute(
                "UPDATE users_preferences SET active_account_sub = '', account_email = '', account_avatar_path = '', updated_at = ? WHERE id = 'default'",
                (now,),
            )

    def delete_active_account_data(self) -> str | None:
        now = utc_now_iso()
        avatar_to_remove: str | None = None
        with self.connection() as conn:
            cur_row = conn.execute("SELECT active_account_sub, account_avatar_path FROM users_preferences WHERE id = 'default'").fetchone()
            cur_sub = str(cur_row["active_account_sub"] if cur_row else "" or "").strip()
            if cur_row and cur_row["account_avatar_path"]:
                avatar_to_remove = str(cur_row["account_avatar_path"])
            if cur_sub:
                conn.execute("DELETE FROM account_archives WHERE account_id = ?", (cur_sub,))
                conn.execute("DELETE FROM account_profiles WHERE sub = ?", (cur_sub,))
                conn.execute("DELETE FROM connector_identity_map WHERE new_sub = ?", (cur_sub,))
            self._clear_workspace_tables(conn, reset_prefs=True, keep_cal_connected=False)
            conn.execute("UPDATE app_integrations SET connected = 0, updated_at = ?", (now,))
            conn.execute(
                "UPDATE users_preferences SET onboarding_completed = 0, onboarding_step = 1, active_account_sub = '', account_email = '', account_avatar_path = '', google_cal_connected = 0, updated_at = ? WHERE id = 'default'",
                (now,),
            )
        return avatar_to_remove

    def record_connector_identity_migration(self, old_user_id: str, new_sub: str) -> None:
        if not old_user_id or not new_sub or old_user_id == new_sub:
            return
        with self.connection() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO connector_identity_map (old_user_id, new_sub, migrated_at) VALUES (?, ?, ?)",
                (old_user_id, new_sub, utc_now_iso()),
            )

    def resolve_connector_user_ids(self, current_sub: str) -> list[str]:
        if not current_sub:
            return []
        rows = self.fetch_all(
            "SELECT old_user_id FROM connector_identity_map WHERE new_sub = ?",
            (current_sub,),
        )
        return [current_sub] + [str(r["old_user_id"]) for r in rows]
