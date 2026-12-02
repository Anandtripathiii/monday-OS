# MONDAY — Product Requirements Document (PRD)

**Tagline:** *Just ask. Consider it done.*  
**Secondary:** *Your voice. Your devices. Your work, automated.*

## 1. Product Vision
MONDAY is a real, installable, universal voice-activated AI automation assistant. It combines hands-free wake-word accessibility ("Hey Monday") with a permission-first, verified task execution engine across desktop and mobile devices.

## 2. Target Users
Students, teachers, professionals, developers, business owners, content creators, and general users.

## 3. Core Functional Pillars (Phase 1 Vertical Slice + Foundation)
1. **Local-First Wake Word & Voice Pipeline**:
   - Standby listening for "Hey Monday" (local processing, zero ambient audio retention/upload).
   - Echo/self-activation suppression while MONDAY speaks.
   - Multi-lingual natural conversation support: English, Hindi, Hinglish.
   - Fallbacks: push-to-talk, global keyboard shortcut (`Ctrl+Shift+M`), and text commands when mic is muted or denied.
2. **Dual State Machines**:
   - **Voice State Machine**: `disabled` → `standby` → `wake_word_detected` → `listening` → `understanding` → `speaking` → `returning_to_standby`.
   - **Task State Machine**: `received` → `planning` → `waiting_for_permission` → `queued` → `executing` → `waiting_for_device` → `waiting_for_external_service` → `paused` → `verifying` → `completed` / `partially_completed` / `failed` / `cancelled`.
   - Concurrent operation: Users can ask status, pause, cancel, or issue new tasks while background tasks run.
3. **Permission-First Execution Engine**:
   - All optional permissions start denied/ungranted.
   - Just-in-time contextual approval (`allow_once`, `allow_session`, `always_in_scope`, `ask_every_time`, `deny`).
   - Enforced inside the Python execution layer, never solely in UI or AI prompts.
4. **Real Automation & Verification**:
   - **Excel & Spreadsheets**: Multi-sheet workbooks, formulas (`SUM`, `AVERAGE`, `IF`), formatted tables, embedded openpyxl charts, data validation, post-write workbook verification.
   - **Documents**: Word (`.docx`), PowerPoint (`.pptx`), PDF generation/splitting/merging/extraction.
   - **Filesystem**: Safe folder listing, searching, organizing, moving/renaming with recoverable backups inside user-authorized folder scopes.
   - **Built-in Notes & Reminders**: Local SQLite persistence + cross-device sync queue.
   - **Live Progress & Emergency Stop**: Real step-by-step progress events over WebSocket; genuine failure reporting; immediate cancellation.
5. **Installable Windows Desktop Application**:
   - Electron + React + TypeScript shell with System Tray, Compact Floating Assistant mode, Full Workspace Dashboard, native notifications, and NSIS installer.
6. **Cross-Device & Android Foundation**:
   - QR/short-lived pairing code, device capability registry, authenticated outbound WebSocket channel, offline task queue, Kotlin/Jetpack Compose Android client foundation.

## 4. Non-Goals / Integrity Constraints
- No simulated task execution, fake progress bars, or fabricated verification results.
- No bypass of OS permissions, CAPTCHAs, or payment gates.
- No continuous cloud upload of ambient microphone audio.
