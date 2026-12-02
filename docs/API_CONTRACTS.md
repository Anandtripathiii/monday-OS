# MONDAY — API & WebSocket Contracts

Base URL (local): `http://127.0.0.1:8765/api/v1`  
WebSocket URL: `ws://127.0.0.1:8765/ws/events`

## 1. Assistant & Voice Endpoints
- `GET /health` — Backend health, version, brand identity, active states.
- `GET /state` — Current `voice_state`, active tasks summary, microphone/wake status.
- `POST /voice/state` — Transition voice state (`standby`, `listening`, `disabled`, `ptt_start`, `ptt_stop`, `mute`, `unmute`).
- `POST /voice/wake-word/detect` — Submit local audio frame / wake-word calibration probe; returns score, threshold, triggered boolean.
- `POST /voice/command` — Execute natural voice/text command:
  ```json
  {
    "text": "Create an Excel sheet for my monthly expenses",
    "source": "voice | text | shortcut",
    "language": "auto | en | hi | hinglish",
    "conversation_id": "optional-uuid",
    "target_device_id": "optional-device-id",
    "idempotency_key": "optional-key"
  }
  ```
- `POST /voice/speak` — Synthesize local TTS or queue voice response (updates voice state to `speaking` and activates echo suppression).
- `POST /emergency-stop` — Immediately cancel all running tasks, return voice to `standby` or `disabled`, and halt TTS.

## 2. Tasks & Execution Endpoints
- `GET /tasks` — List active and historical tasks (filterable by `state`).
- `GET /tasks/{task_id}` — Detailed task record, checkpoints, verification evidence.
- `POST /tasks/{task_id}/pause` — Pause executing task.
- `POST /tasks/{task_id}/resume` — Resume paused task.
- `POST /tasks/{task_id}/cancel` — Cancel task cleanly.

## 3. Permission Engine Endpoints
- `GET /permissions` — List all configured permission grants & defaults.
- `GET /permissions/requests` — List pending just-in-time permission prompts.
- `POST /permissions/requests/{request_id}/resolve` — Approve (`allow_once`, `allow_session`, `always_in_scope`) or `deny` a pending request; resumes waiting task or marks denied safely.
- `POST /permissions/grant` — Explicitly grant/update a capability + scope + mode.
- `POST /permissions/{permission_id}/revoke` — Revoke grant immediately & abort affected active tasks.

## 4. Tools, Skills, Files, Notes, Devices, Settings
- `GET /tools` — Registered tools with schemas, risk level, required permissions, supported platforms.
- `GET /notes` / `POST /notes` / `DELETE /notes/{id}` — Built-in notes CRUD & sync.
- `GET /reminders` / `POST /reminders` — Reminders CRUD.
- `GET /files/authorized` — List authorized folder scopes and recent verified artifacts.
- `GET /devices` — List paired devices, online status, and advertised capabilities.
- `POST /devices/pair/init` — Generate short-lived 6-digit pairing code + QR payload.
- `POST /devices/pair/complete` — Exchange pairing code for device auth token.
- `POST /devices/{device_id}/revoke` — Revoke device token.
- `GET /memory` / `PUT /memory/{id}` / `DELETE /memory/{id}` — Personal memory inspection & deletion.
- `GET /audit` — Immutable audit log viewer.
- `GET /settings` / `PATCH /settings` — Language, voice, wake-word, privacy, theme, user address.

## 5. WebSocket Event Envelope (`/ws/events`)
```json
{
  "type": "voice_state_changed | task_updated | permission_requested | assistant_message | device_updated | wake_probe",
  "timestamp": "2026-12-03T00:40:00Z",
  "payload": {}
}
```
