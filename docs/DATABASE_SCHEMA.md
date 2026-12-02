# MONDAY — Database Schema (SQLite / PostgreSQL Compatible)

All persistent state is stored in SQLite (`services/backend/data/monday.db`) using WAL mode for safe concurrent reads/writes and crash recovery.

## Core Tables

1. **`users_preferences`**:
   - `id` TEXT PK (`default`)
   - `display_name` TEXT (optional how user wants to be addressed; never forced "Sir/Madam")
   - `role_profile` TEXT (`general`, `student`, `teacher`, `professional`, `developer`, `business_owner`, `creator`)
   - `language` TEXT (`en`, `hi`, `hinglish`)
   - `theme` TEXT (`light`, `dark`)
   - `concise_mode` INTEGER (1/0)
   - `silent_execution` INTEGER (1/0)
   - `voice_name` TEXT, `speaking_rate` REAL
   - `wake_word` TEXT, `wake_sensitivity` REAL, `wake_enabled` INTEGER
   - `conversation_timeout_sec` INTEGER
   - `retain_voice_history` INTEGER (default 0)
   - `onboarding_completed` INTEGER
   - `updated_at` TEXT

2. **`tasks`**:
   - `id` TEXT PK (UUID)
   - `idempotency_key` TEXT UNIQUE
   - `source_device_id` TEXT
   - `target_device_id` TEXT
   - `conversation_id` TEXT
   - `raw_command` TEXT
   - `intent` TEXT
   - `state` TEXT (`received`, `planning`, `waiting_for_permission`, `queued`, `executing`, `waiting_for_device`, `waiting_for_external_service`, `paused`, `verifying`, `completed`, `partially_completed`, `failed`, `cancelled`)
   - `progress_current` INTEGER
   - `progress_total` INTEGER
   - `current_step_label` TEXT
   - `plan_json` TEXT
   - `result_json` TEXT
   - `verification_json` TEXT
   - `error_message` TEXT
   - `created_at` TEXT, `updated_at` TEXT, `completed_at` TEXT

3. **`task_checkpoints`**:
   - `id` INTEGER PK AUTOINCREMENT
   - `task_id` TEXT FK -> `tasks(id)`
   - `step_index` INTEGER
   - `step_name` TEXT
   - `status` TEXT
   - `output_json` TEXT
   - `created_at` TEXT

4. **`permissions`**:
   - `id` TEXT PK
   - `capability` TEXT (e.g., `files.read`, `files.write`, `spreadsheet.create`, `microphone.active`, `wake_word.background`, `terminal.execute`, `remote.execute`)
   - `scope` TEXT (e.g., `C:\Users\...\Documents` or `*` for non-path capabilities)
   - `mode` TEXT (`allow_once`, `allow_session`, `always_in_scope`, `ask_every_time`, `deny`)
   - `access_level` TEXT (`read`, `write`, `execute`)
   - `device_id` TEXT
   - `granted_at` TEXT, `expires_at` TEXT, `revoked_at` TEXT

5. **`permission_requests`**:
   - `id` TEXT PK
   - `task_id` TEXT
   - `capability` TEXT
   - `scope` TEXT
   - `access_level` TEXT
   - `reason` TEXT
   - `status` TEXT (`pending`, `approved`, `denied`)
   - `granted_mode` TEXT
   - `created_at` TEXT, `resolved_at` TEXT

6. **`notes`**:
   - `id` TEXT PK
   - `title` TEXT
   - `content` TEXT
   - `source_device_id` TEXT
   - `tags_json` TEXT
   - `synced` INTEGER
   - `created_at` TEXT, `updated_at` TEXT

7. **`reminders`**:
   - `id` TEXT PK
   - `title` TEXT
   - `due_at` TEXT
   - `status` TEXT (`pending`, `completed`, `cancelled`)
   - `source_device_id` TEXT
   - `created_at` TEXT

8. **`devices`**:
   - `id` TEXT PK
   - `name` TEXT
   - `platform` TEXT (`windows`, `android`, `web`, `ios`, `macos`, `linux`)
   - `capabilities_json` TEXT
   - `status` TEXT (`online`, `offline`, `revoked`)
   - `token_hash` TEXT
   - `last_seen_at` TEXT
   - `paired_at` TEXT

9. **`pairing_codes`**:
   - `code` TEXT PK
   - `expires_at` TEXT
   - `used` INTEGER
   - `created_by_device` TEXT

10. **`conversations` & `messages`**:
    - `conversations`: `id`, `title`, `created_at`, `updated_at`
    - `messages`: `id`, `conversation_id`, `role` (`user`, `assistant`, `system`), `content`, `language`, `task_id`, `created_at`

11. **`memory_items`**:
    - `id` TEXT PK
    - `category` TEXT (`preference`, `project`, `workflow`, `fact`)
    - `key` TEXT
    - `value` TEXT
    - `editable` INTEGER
    - `created_at` TEXT, `updated_at` TEXT

12. **`audit_logs`**:
    - `id` INTEGER PK AUTOINCREMENT
    - `timestamp` TEXT
    - `actor` TEXT (`user`, `assistant`, `system`, `device:<id>`)
    - `action` TEXT
    - `resource` TEXT
    - `decision` TEXT (`allowed`, `denied`, `executed`, `failed`, `revoked`)
    - `details_json` TEXT
