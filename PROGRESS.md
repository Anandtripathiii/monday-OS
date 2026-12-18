# MONDAY progress

[ ] Not started · [~] In progress · [x] Done and tested · [!] Blocked

## Stage 0 — Audit

- [!] Live Electron crawl of every page, overlay, modal and clickable control. All twelve workspace tabs and three detached views crawled. Modal, populated and native states still need fixtures.
- [!] Record controls, expected outcomes and before status in AUDIT.md. Source-level table exists. Per-control behavior and populated-state classification remain incomplete.
- [!] Regression clicks with observable effects, persistence after restart and mocked service calls. Navigation and mocked settings reload passed. Native effects and SQLite-through-Electron checks remain.
- [x] Run renderer smoke regression and commit audit. Output: PASS 13 renderer checks; network blocked; renderer API mocked.

## Stage 1 — Core plumbing

- [!] SQLite settings, shortcuts, writing styles, spelling, replacements and pinned apps
- [x] Live settings and unified WebSocket events
- [!] Tool schema and Python risk enforcement with Confirm / Edit / Cancel
- [!] 4B planning validation, clarifying questions and offline fallback
- [!] Gemini chat and Windows Credential Manager
- [!] Action results and errors in History

Stage 1 evidence: `1 passed, 4 deselected, 12 warnings in 3.07s` for SQLite restart and settings WebSocket. `PASS 13 renderer checks; network blocked; renderer API mocked`.

Gemini is blocked. Automatic approval review rejected enabling cloud transmission of prompts and conversation history via a stored credential. Explicit approval for that transfer and a key are required for a live test. Confirm/Edit/Cancel coverage for all risky tools, full settings coverage, and comprehensive action logging are still pending.

## Stage 2 — Voice and dictation

- [!] Capsule states, live mic level, transcript, close and expand/shrink
- [!] Hold, double tap, press-once, key capture and conflict handling
- [!] Active-app paste, clipboard restore, typing fallback and paste last transcript
- [x] None, Light and Polished cleanup
- [!] Foreground app category, four writing styles and pin app
- [!] Spelling add/delete/import, replacements and Hinglish word bias
- [!] Multiple languages, primary and restricted auto-detect
- [!] Microphone picker, interaction sounds, media duck and crash recovery
- [!] Cursor context, private mode and history exclusion
- [!] Pill, handle and capsule visibility, screen-sharing protection

## Stage 3 — Agent

- [!] Five voices, three speeds, spoken reply toggle and preview
- [!] Name capture and memory permission, count, edit/delete and sensitive filtering
- [!] Point and ask, screen capture and vision answer
- [!] Draw/highlight and create/copy prompt
- [!] Edit selected text by voice
- [!] Persistent reminder notifications
- [!] Media commands, volume and connected Spotify
- [!] Launch or focus installed apps
- [!] Follow-up, open answer, retry and flag
- [!] Disabled action enforcement

## Stage 4 — Connecting apps

- [!] System browser OAuth PKCE, callback, relay, provider configuration and incremental consent
- [!] Credential Manager, refresh, revoke and reconnect
- [!] Status, account, last sync, scopes and Connect / Disconnect / Test
- [!] Google OAuth and Gmail read/search/draft/send
- [!] Calendar list/create/edit/delete, Drive search/open/create, Docs read/create/edit and Tasks list/add/complete
- [!] Outlook mail/calendar/contacts
- [!] Slack channel selection/read/send
- [!] Spotify play/pause/skip/search/playlists/liked/save
- [!] Notion, Linear and Jira search/read/create/update
- [!] X post/search/engage and Canvas courses/assignments
- [!] Obsidian folder selection, read/create/append
- [!] Claude Code and Codex CLI discovery and task progress
- [!] Manus, Cue, Grok Bot, Circleback and Ara official integration checks
- [!] Custom MCP OAuth and API-key tool
- [!] Provider review/scope instructions and mocked voice-to-service workflows

## Stage 5 — Pages

- [!] Home greeting, live shortcut cards, arrows and in-app tutorials
- [!] Insights usage metrics and unlock after 100 sessions
- [!] History search, app/mode filters, count, retry, flag, delete, copy and continue
- [!] Dictation, Agent and Apps page parity
- [!] Calendar Google/Outlook connect, two-way sync, day/week/month, drag/edit/create and reminders
- [!] Tasks, Notes and Files, Expenses and Notifications storage, add/edit/delete, voice and sync
- [!] Side panel shortcut/handle, search/new chat, key switching and date groups
- [!] General, Appearance and Account settings persistence
- [!] Edit name, version, What's New, manual updates, sign out and confirmed delete
- [!] Community/feedback/email and permissioned log ZIP

## Stage 6 — First run

- [!] Intro, name and languages, Back and Skip on each step
- [!] Real Google and email sign-in
- [!] Microphone, typing, screen and shortcut probes
- [!] Practice question and email draft
- [!] Real dictation cleanup and measured speed
- [!] Side-panel guide

## Stage 7 — Motion and appearance

- [!] Spring windows/cards/toggles/tabs/lists/drag
- [!] Mica/acrylic capsule, side panel and popups
- [!] Capsule-to-answer, list-to-detail, slide-out handle and page transitions
- [!] Press, scroll, hover, focus and loading states
- [!] Light/dark, type, spacing and reduced motion
- [!] Frame and capsule timing measurements

## Stage 8 — Quality, safety and packaging

- [ ] Confirmation enforcement and invalid router output regression
- [ ] Real-command and flagged-data training with before/after evaluation
- [ ] Speech prewarm, capsule <200 ms and dictation <1.5 s measurement
- [ ] Secret handling, encrypted tokens, least scopes, transparency and delete local data
- [ ] Clean Windows installer, tray, auto-start and user-triggered update download
- [ ] Final before/after audit, evidence, setup and limitations

Stage 2 evidence: `3 passed, 16 warnings in 7.17s`. The suite exercised cleanup levels, spelling/replacement rules, and private history against temporary SQLite, without native typing. Electron regression: `PASS 13 renderer checks; network blocked; renderer API mocked`. Existing dictionary rows were kept. Windows overlay, audio, key capture and native injection coverage remain open.

Stage 3 evidence: `1 passed, 3 deselected, 8 warnings in 2.44s` after correcting a missing import. The test edits a memory and rejects synthetic password and card-like values in temporary SQLite. TypeScript passed. Electron regression: `PASS 13 renderer checks; network blocked; renderer API mocked`. Automatic consented memory learning, fully reliable sensitive-data detection, native TTS/vision/media, and voice-driven actions remain open.

Stage 4 evidence: `2 passed, 4 deselected, 12 warnings in 2.60s`. Local Google callback with mocked exchange rejected invalid state and did not report success on a failed exchange. Catalog write could not manufacture a connection, and settings omitted legacy Calendar secrets. TypeScript and all 13 renderer checks passed. Real OAuth, service mutations, relay, encrypted-token migration and other provider adapters are still pending. See docs/CONNECTOR_STATUS.md.

Stage 5 evidence: `1 passed, 5 deselected, 8 warnings in 2.15s` for the mocked callback. TypeScript passed. Electron: `PASS Calendar sign-in requests the browser flow and displays the mocked setup response` and `PASS 14 renderer checks; network blocked; renderer API mocked`. The desktop Calendar form uses browser sign-in, accepts local date/time for new events, and displays the Outlook integration requirement. Live OAuth, Outlook, calendar view parity, and remaining page features need further work.

Stage 6 evidence: `1 passed, 5 deselected, 8 warnings in 2.09s` for the mock Calendar callback. TypeScript passed after correcting the method name. Electron: `PASS Onboarding Google setup and Back navigation with mocked provider` and `PASS 15 renderer checks; network blocked; renderer API mocked`. Removed synthetic WPM and pretend mail authorization. Microphone access now uses a short local media stream that is closed immediately. Native typing and screen permission tests and timed voice practice remain incomplete.

Stage 7 evidence: `PASS Electron renderer honors mocked OS reduced motion`, `PASS capsule renderer expansion; DOM found within 5 ms (50 ms poll, no native paint)`, and `PASS 17 renderer checks; network blocked; renderer API mocked`. TypeScript and the settings restart test passed. The hidden window produced no display-frame timings on the first attempt. The replacement measures DOM expansion only. Native frame timing, desktop translucency and spring animation coverage remain open.
