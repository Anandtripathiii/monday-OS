# MONDAY — Granular Permission Model

## Core Principles
1. **Default-Deny**: Every optional capability begins ungranted (`deny` / `ask_every_time`).
2. **Just-In-Time Contextual Prompts**: Permissions are requested only when a user command actually requires them, explaining *why* and *exact scope*.
3. **Engine-Level Enforcement**: The `PermissionEngine` wraps tool execution inside the Python backend. Neither the AI model nor frontend code can bypass `PermissionEngine.authorize(...)`.
4. **Non-Blocking Denial**: Denying one permission (e.g., microphone or a specific folder) never disables text commands, notes, or unrelated authorized tools.
5. **Immediate Revocation**: Revoking a permission updates the persistent store, clears matching session grants, and signals any active task relying on that capability to halt safely.

## Capabilities Matrix
| Capability | Default Mode | Scope Format | Risk Level |
|---|---|---|---|
| `notes.read` / `notes.write` | `always_in_scope` (app DB) | `internal` | Low |
| `reminders.write` | `always_in_scope` (app DB) | `internal` | Low |
| `microphone.active` | `ask_every_time` | `device` | Medium |
| `wake_word.background` | `deny` (opt-in) | `device` | Medium |
| `files.read` | `ask_every_time` | Canonical directory path | Medium |
| `files.write` | `ask_every_time` | Canonical directory path | High |
| `files.delete` | `ask_every_time` (requires confirm) | Canonical directory path | Critical |
| `spreadsheet.create` | `ask_every_time` | Target output folder path | Medium |
| `documents.create` | `ask_every_time` | Target output folder path | Medium |
| `app.launch` | `ask_every_time` | App identifier | High |
| `terminal.execute` | `deny` | Project directory + command allowlist | Critical |
| `browser.automate` | `ask_every_time` | Domain / session | High |
| `remote.execute` | `ask_every_time` | Target `device_id` | High |
| `cloud_ai.external` | `deny` | Provider name | Medium |

## Permission Modes
- `allow_once`: Consumed automatically after a single tool invocation.
- `allow_session`: Held in memory until application shutdown or explicit revocation.
- `always_in_scope`: Persisted in SQLite for the exact capability + canonical path/scope (subpaths inherit only downward, never `..` traversal).
- `ask_every_time`: Prompts user via UI & voice before each invocation.
- `deny`: Immediately blocks execution without prompting repeatedly.
