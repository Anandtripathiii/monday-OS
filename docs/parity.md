# MONDAY Platform Parity Table (PC & Android)

| PC Feature | Phone Version | Sync Behaviour | Status |
|---|---|---|---|
| Top notch with orb, fading text, confirm buttons | Camera-cutout Dynamic Island (`service-overlay`) | `commands` & session state | Implemented (`MondayOverlayEngine.kt`); real-device cutout recording pending |
| Left history side panel | History page (`HistoryTab`) | `history_entries` (E2E) | Implemented locally in Room; cloud merge awaiting Supabase config |
| Dictation anywhere (`Ctrl+Shift`) | MONDAY Keyboard (`service-ime`) + Accessibility bubble (`service-access`) | `dictation_vocab`, `dictation_replacements` | Implemented (`DictationPipeline` + `DictationPipelineTest`) |
| Agent mode (`Alt+Ctrl` / `"Monday"`) | Agent tab + bubble hold + Dynamic Island (`core-agent`) | `commands` | Implemented (`AndroidAgentRouter.kt`) |
| Apps page & connectors | Apps page (`MondayPage.APPS`) | `app_connections_meta` | UI parity implemented; `connector-proxy` Edge Function pending Supabase project |
| Calendar (Google/Outlook) | Calendar page (`CalendarTab`) | Local synced; Google/Outlook via provider | Local Room CRUD implemented; OAuth client needed for live Google Calendar |
| Tasks, Notes & Files, Expenses | Tasks, Notes, Expenses tabs (`MondayAppScreen.kt`) | `tasks`, `notes`, `expenses` (E2E) | Room CRUD + Outbox/Inbox implemented |
| Notifications center | NotificationListenerService + Android 16 Live Updates (`service-notify`) | Read/snooze synced | Service + `LiveUpdateNotifier` implemented |
| Insights | Insights page (`MondayPage.INSIGHTS`) | Derived from synced history | Implemented |
| Settings & Permissions | Settings + Permissions Health (`SettingsTab`) | `settings_shared` only | Implemented with explicit system-settings links |
| Reminders | Room `reminders` + `SCHEDULE_EXACT_ALARM` | `reminders` | Room schema/DAO implemented |
| Private mode | Local per-device setting | Never synced | Enforced in `SyncEngine` / `MondayAccessibilityService` (`isPassword`) |
