# MONDAY progress

[ ] Not started · [~] In progress · [x] Done and tested · [!] Blocked

## Stage 0 — Audit

- [!] Live Electron crawl of every page, overlay, modal and clickable control. All twelve workspace tabs and three detached views crawled. Modal, populated and native states still need fixtures.
- [!] Record controls, expected outcomes and before status in AUDIT.md. Source-level table exists. Per-control behavior and populated-state classification remain incomplete.
- [!] Regression clicks with observable effects, persistence after restart and mocked service calls. Navigation and mocked settings reload passed. Native effects and SQLite-through-Electron checks remain.
- [x] Run renderer smoke regression and commit audit. Output: PASS 13 renderer checks; network blocked; renderer API mocked.

## Stage 1 — Core plumbing

- [!] SQLite settings, shortcuts, writing styles, spelling, replacements and pinned apps — Restart tested for theme and cleanup; shortcut capture and pinning are incomplete.
- [x] Live settings and unified WebSocket events
- [!] Tool schema and Python risk enforcement with Confirm / Edit / Cancel — The preview regression covers selected paths; uniform schema and tool risk validation are pending.
- [!] 4B planning validation, clarifying questions and offline fallback — Guardrail fixtures passed. End-to-end offline fallback and required-argument coverage are incomplete.
- [!] Gemini chat and Windows Credential Manager — New prompt/history transfer via stored credentials was rejected by automatic approval review.
- [!] Action results and errors in History — History lacks comprehensive per-action result and error coverage.

Stage 1 evidence: `1 passed, 4 deselected, 12 warnings in 3.07s` for SQLite restart and settings WebSocket. `PASS 13 renderer checks; network blocked; renderer API mocked`.

Gemini is blocked. Automatic approval review rejected enabling cloud transmission of prompts and conversation history via a stored credential. Explicit approval for that transfer and a key are required for a live test. Confirm/Edit/Cancel coverage for all risky tools, full settings coverage, and comprehensive action logging are still pending.

## Stage 2 — Voice and dictation

- [!] Capsule states, live mic level, transcript, close and expand/shrink — Native microphone-to-capsule state coverage is pending.
- [!] Hold, double tap, press-once, key capture and conflict handling — Key capture, collision tests and Windows hotkey checks are pending.
- [!] Active-app paste, clipboard restore, typing fallback and paste last transcript — Clipboard restore, typing fallback and native foreground-window checks remain open.
- [x] None, Light and Polished cleanup
- [!] Foreground app category, four writing styles and pin app — Pinned-style overrides and the native foreground categorization path need tests.
- [!] Spelling add/delete/import, replacements and Hinglish word bias — Backend rules passed fixtures; file import and Hinglish bias need end-to-end verification.
- [!] Multiple languages, primary and restricted auto-detect — Restricted language auto-detection and primary-language behavior are unverified.
- [!] Microphone picker, interaction sounds, media duck and crash recovery — Hardware controls and crash recovery are unverified.
- [!] Cursor context, private mode and history exclusion — History exclusion passed. Windows cursor context and the native audio path still need coverage.
- [!] Pill, handle and capsule visibility, screen-sharing protection — Native window and screen-sharing tests are pending.

## Stage 3 — Agent

- [!] Five voices, three speeds, spoken reply toggle and preview — Distinct installed voices and preview audio still need real Windows checks.
- [!] Name capture and memory permission, count, edit/delete and sensitive filtering — The edit API and narrow filters passed. Consent-based learning and native UI checks are pending.
- [!] Point and ask, screen capture and vision answer — Screen capture and the vision provider still require end-to-end implementation/verification.
- [!] Draw/highlight and create/copy prompt — Drawing and screenshot-aware prompt generation are pending.
- [!] Edit selected text by voice — Selected text read/replace and voice workflow need a native test.
- [!] Persistent reminder notifications — Scheduled Windows delivery across restart is unverified.
- [!] Media commands, volume and connected Spotify — Native media control and Spotify authorization are unverified.
- [!] Launch or focus installed apps — Real Start-menu launch/focus behavior is unverified.
- [!] Follow-up, open answer, retry and flag — The complete follow-up, answer, retry and flag flow lacks a live regression.
- [!] Disabled action enforcement — Some existing switches are enforced; comprehensive downstream enforcement is pending.

## Stage 4 — Connecting apps

- [!] System browser OAuth PKCE, callback, relay, provider configuration and incremental consent — Calendar callback was mocked; the relay, incremental consent and real provider credentials are pending.
- [!] Credential Manager, refresh, revoke and reconnect — Legacy Calendar tokens need vault migration and provider revocation tests.
- [!] Status, account, last sync, scopes and Connect / Disconnect / Test — Catalog status improved; per-provider account and API tests are pending.
- [!] Google OAuth and Gmail read/search/draft/send — Google Cloud registration and Gmail adapter are pending.
- [!] Calendar list/create/edit/delete, Drive search/open/create, Docs read/create/edit and Tasks list/add/complete — Calendar integration is partial. Drive, Docs and Tasks adapters are pending.
- [!] Outlook mail/calendar/contacts — Entra registration and Microsoft Graph adapter are pending.
- [!] Slack channel selection/read/send — Slack registration, workspace and adapter are pending.
- [!] Spotify play/pause/skip/search/playlists/liked/save — Spotify registration, eligible test account and adapter are pending.
- [!] Notion, Linear and Jira search/read/create/update — Provider registrations and service adapters are pending.
- [!] X post/search/engage and Canvas courses/assignments — X application access, a school Canvas developer key and adapters are pending.
- [!] Obsidian folder selection, read/create/append — Vault picker and scoped note tools are pending.
- [!] Claude Code and Codex CLI discovery and task progress — Official CLI discovery, runner and progress are pending.
- [!] Manus, Cue, Grok Bot, Circleback and Ara official integration checks — Provider capabilities and integration contracts still require individual verification.
- [!] Custom MCP OAuth and API-key tool — MCP client authentication and API-key execution are pending.
- [!] Provider review/scope instructions and mocked voice-to-service workflows — Partial setup guidance is recorded; exact review and voice-to-service checks need adapters.

## Stage 5 — Pages

- [!] Home greeting, live shortcut cards, arrows and in-app tutorials — Page navigation passed; live shortcut behavior and complete tutorials need tests.
- [!] Insights usage metrics and unlock after 100 sessions — Full dynamic metric verification is pending.
- [!] History search, app/mode filters, count, retry, flag, delete, copy and continue — Full history action and continuation regression is pending.
- [!] Dictation, Agent and Apps page parity — The Dictation, Agent and Apps stages each have open features.
- [!] Calendar Google/Outlook connect, two-way sync, day/week/month, drag/edit/create and reminders — Mocked browser entry passed; OAuth, full sync and calendar interactions are pending.
- [!] Tasks, Notes and Files, Expenses and Notifications storage, add/edit/delete, voice and sync — Persistent UI changes, native reminders and sync each need complete coverage.
- [!] Side panel shortcut/handle, search/new chat, key switching and date groups — Only initial renderer view was crawled; native cycling and selection are pending.
- [!] General, Appearance and Account settings persistence — Selected settings passed restart tests. Native effects and full coverage are pending.
- [!] Edit name, version, What's New, manual updates, sign out and confirmed delete — Updater, credential revoke and account deletion surface need a complete test.
- [!] Community/feedback/email and permissioned log ZIP — Support destination and consented log export implementation/verification are pending.

## Stage 6 — First run

- [!] Intro, name and languages, Back and Skip on each step — Back passed with a mock; per-step Skip and saved progression still need tests.
- [!] Real Google and email sign-in — Google stopped truthfully at missing setup; real consent and mail adapters are pending.
- [!] Microphone, typing, screen and shortcut probes — Audio access logic exists; native permissions and real shortcut tests are pending.
- [!] Practice question and email draft — Live reasoned answer and draft workflows are unverified.
- [!] Real dictation cleanup and measured speed — Synthetic speed removed. Recorded audio and measured speech practice are pending.
- [!] Side-panel guide — Real side-panel IPC and finishing the walkthrough are unverified.

## Stage 7 — Motion and appearance

- [!] Spring windows/cards/toggles/tabs/lists/drag — The full spring animation set is pending.
- [!] Mica/acrylic capsule, side panel and popups — Native backdrop translucency still needs implementation/verification.
- [!] Capsule-to-answer, list-to-detail, slide-out handle and page transitions — Shared transitions and native window timing are pending.
- [!] Press, scroll, hover, focus and loading states — Complete interaction-state and motion checks are pending.
- [!] Light/dark, type, spacing and reduced motion — Reduced motion passed with an OS fixture; full theme and spacing review is pending.
- [!] Frame and capsule timing measurements — DOM timing was measured. The hidden window supplied no display frames.

## Stage 8 — Quality, safety and packaging

- [x] Confirmation enforcement and invalid router output regression
- [!] Real-command and flagged-data training with before/after evaluation — Twelve prompts ran offline; corrected expected actions and labeled History examples are pending.
- [!] Speech prewarm, capsule <200 ms and dictation <1.5 s measurement — Measured renderer DOM and GPU model inference only; native timing and speech prewarm are unverified.
- [!] Secret handling, encrypted tokens, least scopes, transparency and delete local data — Settings redaction and package exclusions passed; credential migration, scope enforcement and local deletion remain open.
- [!] Clean Windows installer, tray, auto-start and user-triggered update download — Unsigned NSIS package built. Python dependencies, clean Windows, auto-start and updater are unverified.
- [x] Final before/after audit, evidence, setup and limitations

Stage 2 evidence: `3 passed, 16 warnings in 7.17s`. The suite exercised cleanup levels, spelling/replacement rules, and private history against temporary SQLite, without native typing. Electron regression: `PASS 13 renderer checks; network blocked; renderer API mocked`. Existing dictionary rows were kept. Windows overlay, audio, key capture and native injection coverage remain open.

Stage 3 evidence: `1 passed, 3 deselected, 8 warnings in 2.44s` after correcting a missing import. The test edits a memory and rejects synthetic password and card-like values in temporary SQLite. TypeScript passed. Electron regression: `PASS 13 renderer checks; network blocked; renderer API mocked`. Automatic consented memory learning, fully reliable sensitive-data detection, native TTS/vision/media, and voice-driven actions remain open.

Stage 4 evidence: `2 passed, 4 deselected, 12 warnings in 2.60s`. Local Google callback with mocked exchange rejected invalid state and did not report success on a failed exchange. Catalog write could not manufacture a connection, and settings omitted legacy Calendar secrets. TypeScript and all 13 renderer checks passed. Real OAuth, service mutations, relay, encrypted-token migration and other provider adapters are still pending. See docs/CONNECTOR_STATUS.md.

Stage 5 evidence: `1 passed, 5 deselected, 8 warnings in 2.15s` for the mocked callback. TypeScript passed. Electron: `PASS Calendar sign-in requests the browser flow and displays the mocked setup response` and `PASS 14 renderer checks; network blocked; renderer API mocked`. The desktop Calendar form uses browser sign-in, accepts local date/time for new events, and displays the Outlook integration requirement. Live OAuth, Outlook, calendar view parity, and remaining page features need further work.

Stage 6 evidence: `1 passed, 5 deselected, 8 warnings in 2.09s` for the mock Calendar callback. TypeScript passed after correcting the method name. Electron: `PASS Onboarding Google setup and Back navigation with mocked provider` and `PASS 15 renderer checks; network blocked; renderer API mocked`. Removed synthetic WPM and pretend mail authorization. Microphone access now uses a short local media stream that is closed immediately. Native typing and screen permission tests and timed voice practice remain incomplete.

Stage 7 evidence: `PASS Electron renderer honors mocked OS reduced motion`, `PASS capsule renderer expansion; DOM found within 5 ms (50 ms poll, no native paint)`, and `PASS 17 renderer checks; network blocked; renderer API mocked`. TypeScript and the settings restart test passed. The hidden window produced no display-frame timings on the first attempt. The replacement measures DOM expansion only. Native frame timing, desktop translucency and spring animation coverage remain open.

Stage 8 evidence: `31 passed, 108 warnings in 62.95s (0:01:02)`; TypeScript passed; `PASS 18 renderer checks; network blocked; renderer API mocked`; `PASS workspace preview cancellation (mock API)`. Offline GPU exit 0 with 12 evaluated inputs, median 2,516 ms and max 5,485 ms. NSIS built an unsigned 84,195,255-byte installer with backend runtime data excluded. Clean-machine runtime, native timing and supervised retraining remain open. See MONDAY_STAGE_REPORT.md.

# UI rebuild checklist

- [x] Phase A — renderer recovery, Apps request states and fixed accent verified
  - PASS 33 page visits in real Electron with the Python sidecar
  - PASS Apps loaded the real backend catalog on all visits
  - PASS dark/light/auto token checks and screenshot capture, fixed accent and no dotted background
  - Proof: docs/proof/apps-rebuild-dark.png, apps-rebuild-light.png and apps-rebuild-auto.png.
  - The first real run caught a separate light accent of #D97706. Both themes now use #F59E0B. The brief's two-minute capsule-state comparison remains Phase G.
- [x] Phase B — sidebar, title strip, profile actions, hash navigation, fixed CSS colors and no top status bar. Verified by the real 33-visit rerun and dark/light/auto screenshots.
- [!] Phase B remaining — dedicated React Router/Zustand/Radix/Motion stack, full tokenization, local Inter and DPI drag acceptance are pending. npm run check currently performs strict TypeScript checking.
- [x] Phase C — centered Settings with General, Appearance, Account, Advanced and Escape. PASS real Settings dialog, Advanced section and Escape.
- [x] Phase C — replaced deleted monday.app Docs/Feedback/Support links. PASS real in-app documentation and feedback persisted to an isolated local file.
- [!] Phase C remaining — full per-control rewrites of Dashboard, History, Dictation, Agent, Apps, Insights and utility pages; support upload, send and log bundle pending. All 33 real navigation visits passed.
- [x] Phase D — native/renderer side-panel sync, new chat persisted to SQLite, collapse and Space-to-expand capsule. PASS native side-panel expansion, backend chat creation, collapse and capsule keyboard expansion.
- [!] Phase D remaining — full capsule state, shared transitions, native shortcut cycling and all onboarding acceptance checks are pending.
- [x] Phase E — Mic Check rendered and real Chromium detected three input devices. Selecting the default persisted in SQLite without starting the muted daemon.
- [!] Phase E remaining — live speaking and playback acceptance, hold-to-talk capture and model/latency benchmarks were not exercised by the isolated navigation test.
- [x] Phase F — provider setup dialogs, real Calendar setup response and unused external-link IPC removed. PASS Gmail setup guidance and real Google Calendar missing-client response (no external sign-in).
- [!] Phase F remaining — live provider registration, Credential Manager migration, hosted relay and other OAuth/MCP/CLI adapters remain open. See docs/CONNECTOR_STATUS.md.
- [x] Phase G — repaired the delayed-settings race observed in the Light test. Real Electron evidence: PASS dark, light and auto, each with 11 page color signatures stable after 120 seconds. Screenshots: docs/proof/stability/.
- [x] Phase G — real-app walkthrough and warm native resize. PASS captured 11 real-page walkthrough frames targeting a 500 ms page cadence. PASS native capsule expanded and resized in 33 ms from scripted Space (already running).
- [x] Phase G — TypeScript, production renderer build, backend regression and NSIS packaging. Backend: 31 passed, 108 warnings in 90.29s (0:01:30). Installer: apps/desktop/release/ui-rebuild-stable-20261218-191530/MONDAY Setup 0.1.0.exe.
- [!] Phase G remaining — two-minute checks during live voice states, full per-page and popup acceptance, 20 real spoken commands, and a clean-machine installer test are pending. The old UI remains in legacy/desktop-ui-9bc4436.

## MONDAY everything brief

- [x] Part 1 generated desktop cleanup. Free on C: before 56,423,706,624 bytes; after 57,604,231,168 bytes. Removed two older release directories, the old unpacked build, the older loose installer and its metadata, dist and pytest cache. The latest installer was retained and dist rebuilt for testing. The reusable cleaner defaults to a dry run.
- [!] Part 1 legacy and model cleanup. Automatic approval review blocked removal of the tracked legacy archive. Training models and checkpoints were not removed. Final-adapter verification for training cleanup is pending.
- [x] Part 2 grid and profile fixes. PASS real Apps layout at 900, 1100, 1400 and 1920 CSS pixels. Profile names truncate with their full text in a tooltip.
- [!] Part 2 remaining. Native Windows DPI checks at 100%, 125% and 150%, sticky page headers and final scrollbar acceptance are pending.
- [x] Part 3 rail and reflow. Ctrl+B expands the 64 px rail into a 240 px overlay without moving the content in the four-width Electron test. Hover and pin controls are implemented; pin preference lives in local renderer storage.
- [!] Part 3 remaining. Native hover timing, persistence across restart, spring/frame times and broader interaction polish are not verified.
- [ ] Parts 4–9. App Store redesign, live connectors, fading capsule, shortcut-only history panel, full licence audit and final acceptance.
- [x] Regression evidence. npm run check and the production build passed. PASS 33 page visits in real Electron with the Python sidecar. Backend: 31 passed, 108 warnings in 71.43s (0:01:11). Backend code was unchanged.

### Part 4 onward

- [x] Removed tracked legacy/ on main after explicit approval. Archive remains in Git history. Deletion commit: 1bca01f.
- [x] Part 4 compact App Store rows, neutral tabs, separate saved and available sections, and no misleading Enabled toggle. Real Electron: PASS App Store rows show setup instead of an unverified Enabled toggle. Commit: ce3987d.
- [!] Part 4 remaining: rows use letter tiles and setup buttons. Official logos, verified live switches, connected account and row actions depend on connection work.
- [x] Part 5 read-only Windows PATH check in Codex and Claude Code setup. Real Electron: PASS Codex setup checked Windows PATH without launching the CLI. Commit: d5da52d.
- [!] Part 5 remaining: CLI sign-in and task execution, managed OAuth, provider API calls, and credential migration are pending.
- [ ] Parts 6 and 7: fading capsule and shortcut-only history window.
- [ ] Parts 8 and 9: full licence review and final acceptance.
- [x] TypeScript and production build passed. PASS 33 page visits in real Electron with the Python sidecar. Backend: 31 passed, 108 warnings in 69.17s.

### Privacy-gated follow-up

- [!] Push gate. Automatic approval review rejected the bulk removal of tracked references and proof images from the Git index. The files were preserved and no push was attempted in this run because the existing tracked tree still contains account screenshots. Ignore rules prevent new captures from being staged accidentally; they do not change tracking for existing files. No history rewrite was attempted.
- [!] Part 4. Existing compact catalog and setup controls passed live navigation and setup checks. Official logos and live connection switches remain open.
- [!] Part 5. Reviewed managed OAuth custody, pricing and rate limits in docs/CONNECTOR_STATUS.md. Existing local CLI detection passed. Managed adapters, provider sign-in, secure token storage, and tool execution were not implemented or verified in this run.
- [x] Part 6 idle appearance. PASS real idle capsule renders only the orb with no interactive controls. Added fading and cooling text with existing explicit preview controls. Local commit 264b16b.
- [!] Part 6 remaining. Stable-word reconciliation, timed per-line exits, preview expiration, live speech proof and compositor or CPU timing need completion.
- [x] Part 7 hidden window. PASS native side-panel expansion, backend chat creation, and hides on close. Native bounds use the cursor's monitor. Local commit 1982365.
- [!] Part 7 remaining. Added the Alt+Backquote registration and blur dismissal. External-app shortcut, focus return, transition timing, editable shortcut, and history keyboard actions remain unverified or incomplete.
- [x] Part 8 reference review recorded in docs/third-party-licences.md. No third-party code or assets were reused.
- [!] Part 9 partial acceptance. Real Electron: 33 page visits passed, along with Apps, setup, local feedback, orb render, and panel checks. TypeScript and production build passed. Backend: 31 passed, 108 warnings in 63.49s. Voice-state colour proof, full provider tests, native timing and packaging remain open.
- Cleanup deliberately skipped model caches, the training environment, user data and Git history. No new proof screenshot was staged.

### Current completion pass

- [x] Part 4 local catalog marks for Canvas, Claude Code (Claude brand), Jira, Linear, Notion, Obsidian, Spotify and X. `npm run check` and production build passed. Real Electron: `PASS decoded local Spotify logo and Gmail letter fallback in the real catalog`.
- [!] Part 4 remaining brand marks. The other rows retain their letter tiles until an appropriate distributable mark is verified.
- [x] Part 5 Composio setup, native browser dispatch wiring and local access check. `PASS Composio setup reports missing configuration and rejects calls outside the desktop channel`. No provider request was made.
- [x] Part 5 CLI account checks. `PASS Codex sign-in confirmed by its own CLI without executing any task`. `PASS Claude Code sign-in confirmed by its own CLI without executing any task`.
- [x] Part 5 Manus missing-key path. `PASS Manus setup reports the missing Windows credential`. No provider request was made.
- [!] Part 5 live provider acceptance. Composio needs the project credential, auth config IDs and test account authorization. Manus needs a test key. Disconnect, retries after failed authorization, connected switches, provider tool calls, CLI task streaming, additional API and local adapters remain open. See docs/CONNECTOR_STATUS.md.
- [x] Part 6 offline recognition and idle capsule. `PASS local SAPI PCM through MONDAY Whisper cold: 1755 ms, en`; warm runs passed at 524 ms and 558 ms. `PASS real idle capsule renders only the orb with no interactive controls`.
- [!] Part 6 speech acceptance. Offline recognition used generated PCM and bypassed microphone capture, VAD timing, output playback and paste. Cold inference alone exceeded 1.5 s. Live word-by-word animation, end-to-end latency, frame timing and idle CPU/GPU measurements are still open.
- [x] Part 7 native focus, navigation and Escape. `PASS History opened and focused search in 41 ms from the workspace control`. `PASS Windows registered the History shortcut and Electron Arrow keys and Enter opened a saved chat`. Arrow keys moved between two actual SQLite conversations. Escape hid the native window.
- [!] Part 7 remaining. External-app Alt+Backquote delivery, focus return to that app, editable shortcut and frame timing remain unverified.
- [x] Part 8 provenance for the code references and the eight bundled marks documented. The live renderer decoded all logo assets in its catalog check.
- [x] Part 9 report records the before/after audit and remaining acceptance gaps in docs/MONDAY_PART_9_REPORT.md. Final backend regression: 31 passed, 108 warnings in 59.49s.
- [x] Part 9 privacy check. Two account-shaped fixtures now use a reserved address. Targeted tests: 7 passed, 32 warnings in 15.77s. Both screenshot folders are ignored and empty in the Git index.
- [x] Alt+Backquote from another app. `PASS Alt+Backquote from a separate Windows Forms process focused History`. Escape hid History. The regression only sends the chord while its own test window has focus. Focus return is still unmeasured.
- [!] Live Composio and Manus acceptance. Both Windows Credential Manager entries are still absent. Composio also needs the provider auth configurations and test accounts.
- [!] Mic-to-paste timing still needs a spoken phrase through the microphone and a receiving editor. The existing offline decoder benchmark bypasses those steps.
- [!] Remaining marks. Google product-icon approval and Codex logo usage terms still apply. The catalog retains a letter tile where an appropriate brand asset has not been verified.
- [!] Implemented Composio retry for provider-confirmed failed or expired accounts. TypeScript, production build, and 33 real Electron page visits passed. Verifying actual retry still requires a test project credential and account.
- [x] Part 2 sticky workspace heading. PASS App Store heading stays visible while the workspace scrolls. PASS real Apps layout at 900, 1100, 1400 and 1920 CSS pixels. Native 125% and 150% checks remain open.
- [x] Part 2 Electron scale matrix. PASS Electron reports 100%, 125%, and 150% device scale in separate native Windows Electron processes. PASS real Apps layout at 900, 1100, 1400 and 1920 CSS pixels at each factor. Process override used, so Windows display settings were not changed. A separate full walkthrough at 150% stopped after layout on a renderer script error.
- [x] Part 9 fresh NSIS build and archive test. PASS NSIS archive integrity, 84205546 bytes. 7-Zip tested 113 payload files and reported trailing wrapper data. Authenticode status was NotSigned.
- [!] Part 9 clean-machine installation. This host has an existing app environment and no Windows Sandbox executable. The isolated build and payload check do not prove a clean-machine install or first run.
- [!] Part 6 live mic-to-paste still needs a known spoken test phrase and a receiving editor. No end-to-end result is claimed from the earlier offline WAV test.
- [!] Parts 4 and 5 remaining logos and live service checks. The Slack media kit links to a separate asset collection. An appropriate asset for this catalog use was not verified. Composio has no process auth configuration IDs and the Composio and Manus test credentials remain missing.
- [x] Full 150% Electron walkthrough passed repeatedly. The regression waits for restored window geometry and the Settings menu action before interacting. The earlier generic renderer error did not recur.
- [x] Official Google Drive icon verified on the action that connects to Google Drive. PASS official Google Drive mark decoded on its connection action. Other remaining catalog tiles are open.
- [!] Clean Windows install still needs a disposable Windows instance. Windows Sandbox, Hyper-V management commands, VMware and VirtualBox tooling were unavailable on this host. Live mic-to-paste still needs controlled speech from an interactive microphone and an editor.
- [x] Catalog marks for Circleback, Grok, Manus and Slack. PASS publisher icons decoded for Circleback, Grok, Manus and Slack. The production build and 33 real Electron page visits passed.
- [!] Remaining catalog marks are Gmail, Google Calendar, Google Docs, Google Tasks, Outlook, Codex, Cue and Ara. Google Drive has its official mark on the connection action. Cue and Ara publisher icons were not verified.
- [!] Live mic-to-paste and clean Windows install remain open. Mic enumeration passed, but a controlled spoken phrase into an active microphone and an editor is still needed for timing. There is no disposable Windows instance available in this session.
- [!] Eight catalog logo slots remain. Gmail, Google Calendar, Google Docs and Google Tasks still use letter tiles pending product-icon approval or service-specific usage terms. Outlook needs applicable Microsoft icon permission. Codex needs a suitable asset under its product logo terms. Cue and Ara lack a verified matching publisher asset for the catalog entries.
- [!] Clean Windows verification needs a disposable Windows instance. No Windows Sandbox executable or VM management CLI was available on this machine. The unsigned installer archive integrity check remains the latest package evidence.
- [!] Live component mic-to-paste measurement did not complete. Automatic review rejected an immediate microphone-start command because it could capture ambient audio before a ready cue. A safer editor opened with the microphone off and required a personal Start click for a bounded 15-second capture. It closed or timed out without observing the agreed phrase pasted. No latency was reported. This attempted test exercised the intended capture/Whisper/native-paste components directly and did not validate the normal dictation shortcut.
- [!] Normal hotkey mic-to-paste also needs an implementation fix. The current backend starts listening on the Dictation hotkey but sends recognized text to the command orchestrator. The native paste routine is reached through the separate dictation commit or paste-last APIs.

## Top Notch & Real Google Sign-In

### Task 1 — Top Notch (grows only when AI speaks)
- [x] Notch state machine & size rule (`features/notch/notchMachine.ts`, `useNotchSize.ts`) — Asserted `440x72` in `idle`, `typing`, `listening`, `thinking`; expands only in `replying` (`440x108`), `confirming` (`440x120`), `error` (`640x120`).
- [x] Single SVG path notch shell with top ears, 28 px bottom radius, spring morph & reduced motion cross-fade (`NotchShell.tsx`) — Live `clipPath` + SVG `d` morph without window resize or layout thrash.
- [x] Notch Orb (`NotchOrb.tsx`), HintLine with live Settings `KeyChip`s, and reused Part 6 `FadeText.tsx` — Live shortcut chip update (`LeftCtrl+LeftAlt` -> `Ctrl+Shift+K`) verified.
- [x] Single fixed-size transparent click-through Electron window centered at `y = 0`, active-monitor tracking, single-tap typing, fullscreen auto-hide — Fixed 680x236 window at `y = 0`, `focusable=false` unless text box open.
- [x] Remove legacy `Capsule`, `DynamicIsland`, replaced CSS/tests, and migrate legacy settings safely — Passed `tests/unit/test_notch_backend.py` & `tests/e2e/test_dynamic_intelligence_and_voice.py` (5 passed).
- [x] Background Electron proof captures (`docs/proof/notch/`), frame timing (`avgFrameMs: 7.29 ms`, `p95: 7.1 ms`, `~120 fps`), idle CPU/GPU (`Browser 0.01%`, `GPU 0.1%`, `Tab 0.01–0.02%`), 100%/125%/150% DPI & fullscreen hide/restore (single primary monitor host).

### Task 2 — Real "Sign in with Google" for MONDAY Account
- [x] Backend OAuth 2.0 Authorization Code + PKCE (`S256`) + `nonce` + `state` + loopback `/callback` + JWKS ID token validation (`google-auth`) & local profile storage — Implemented in `services/backend/app/auth/google_signin.py`, wired via `/api/v1/account/google/*`.
- [x] Client ID (`connectors/connectors.config.json`, gitignored) & secret (`Windows Credential Manager`) config, `docs/google-signin-setup.md`, and secret pre-commit check — `scripts/pre_commit_secret_check.py` + `.git/hooks/pre-commit` verified blocking secret patterns.
- [x] Official Google "Sign in with Google" button (light/dark, states, plain errors) in Onboarding & Settings > Account + Advanced Setup/Test log — `GoogleSignInButton.tsx`, `GoogleSignInSetup.tsx`, `OnboardingModal.tsx`, `SettingsSuiteView.tsx`.
- [x] Per-account profile separation (`sub` as stable user id, connector migration, `login_hint`, sign-out disconnect prompt, confirmed delete) — Verified in `database.py`, `managed_connections.py`, `google_calendar.py`.
- [x] Backend unit tests (PKCE, state, nonce, local RSA ID token verification cases, timeout, server shutdown) & masked Electron screenshots — `19 passed` in `pytest` (`test_google_signin_pkce.py` + Notch/e2e suites) & `docs/proof/google-signin/01..07.png` (signed-in Account/Sidebar live screenshot awaits first real sign-in).
- [!] Waiting for the user to complete one real sign-in (user needs to create a Google Cloud Desktop OAuth Client ID/Secret in `docs/google-signin-setup.md` and approve sign-in in browser once).

## CPU/RAM Optimization, Layout Overhaul, Universal App Connect, and Hover Bump Notch

Decisions log:
- Task 1 (`Performance mode` default): `Balanced` (load speech & router on first use, unload after 15 min idle) per user prompt.
- Task 1 (`py-spy` + `psutil` & Electron tracing): Install missing `psutil` and `py-spy` packages for exact before/after metrics and flame-top inspection.

### Task 1 — Performance (CPU and RAM)
- [x] 1.1 Diagnose before changes (`scripts/measure_idle.py` 120s x 4 states, `py-spy` 60s, Electron `getAppMetrics()` + `contentTracing`, `docs/perf/findings.md`) — Captured `before` (`tray` 11.30% CPU / 1656.1 MB, `dashboard` 18.17% / 1709.0 MB, `notifications` 11.47% / 1630.7 MB, `calendar` 13.95% / 1595.9 MB).
- [x] 1.2 Apply backend event-driven waits, lazy Performance modes (`Fast`/`Balanced`/`Light`), Electron lazy windows/`backgroundThrottling`, cache caps, and React memo/throttling — Replaced 40 Hz shortcut poll (`WH_KEYBOARD_LL` + `SetWinEventHook`), Downloads `ReadDirectoryChangesW`, ctypes `GetSystemPowerStatus`, lazy Whisper/QLoRA/LocalLLM/SentenceTransformer + idle unloader, `AIVoiceOrb` standby rAF stop, WS 10 Hz throttle, lazy `sidePanelWindow`/tray release.
- [x] 1.3 Verify post-fix `measure_idle.py` targets (hidden < 2% CPU & < 600 MB RAM; open < 5% CPU) and full regression suite — Verified `after`: `tray` 0.27% CPU / 567.2 MB RAM, `dashboard` 0.56% / 809.9 MB, `notifications` 0.55% / 804.7 MB, `calendar` 0.14% / 656.8 MB; `py-spy` 1,014 -> 50 samples; pytest + Electron proofs passed.

### Task 2 — Overlapping and Layout Problems
- [x] 2.1 Sidebar fixed 64px rail, clean hover overlay (150ms in / 400ms out + blur/mouseleave collapse), pinned spring push (64->240px via `Ctrl+B` or pin toggle).
- [x] 2.2 Remove darker header rectangles across all pages (`position: static; background: transparent`), responsive wrapping toolbars & calendar add-event form.
- [x] 2.3 Window work-area fitting (`>= 900x600`, reclamped on move/resize/display change) & per-monitor size/position persistence (`window-bounds.json`).
- [x] 2.4 Layout proof across 11 pages x 4 widths (900/1100/1400/1920) x 3 scalings (100%/125%/150%) x 3 sidebar states (`docs/proof/layout/layout_matrix_summary.json`: `252` checks, `0` failures; PNGs gitignored).

### Task 3 — Connect Every App (Google first, then the rest)
- [x] 3.1/3.2 Unified `GoogleAccountService` (`google_account.py`) reusing saved Desktop OAuth client (removed env-var gate), incremental consent (`include_granted_scopes=true`, `login_hint`, PKCE), allowed scopes only (`gmail.readonly/compose/send`, `calendar.events`, `documents`, `tasks`, `drive.file`), per-`sub` Windows Credential Manager tokens, `invalid_grant` reconnect detection, real per-API health checks + Cloud enable links, and token revocation on disconnect.
- [x] 3.3 Rebuilt Calendar page top bar (single Google & Outlook chips, `Allow Calendar access`, explicit `Google Calendar` / `Outlook Calendar` / `Local calendar` source), real two-way `syncToken` sync (with 410 reset & 5-min visible auto-sync), Day/Week/Month views, click-to-edit, drag-to-move, Confirm delete, and voice actions.
- [x] 3.4 Implemented Microsoft 365 / Outlook PKCE (`microsoft_account.py`: `User.Read`, `offline_access`, `Calendars.ReadWrite`, `Mail.Read`, `Mail.Send`) + Entra Developer Setup screen + Graph Calendar/Mail/test endpoints & tools.
- [x] 3.5 Wired all 21 Apps page rows (`connector_hub.py`, `ConnectorSetup.tsx`, `AppsHubView`) with live status checks, Composio Managed setup + key storage in Settings > Advanced, Direct PKCE setup, Claude Code/Codex CLI detection/login/confirmed execution, Grok/Manus/Circleback/Cue/Ara API-key routes (honest reporting for Cue/Ara), Obsidian vault folder picker, and Python-enforced Confirm/Edit/Cancel on send/delete/write/CLI tools.
- [x] 3.6 Added strict Google allowed-scopes source scanner test & unit suite (`test_google_scopes_and_connectors.py`), `"Run all tests"` diagnostics button (`Settings > Advanced > Connectors`), and Electron proof (`test_connectors_background.cjs` testing 21 connectors, `docs/proof/connectors/`).

### Task 4 — Top Notch Hover Bump
- [x] 4.1/4.2 120x10px resting bump with subtle unread glow (`0px` text/chips, click-through via `setIgnoreMouseEvents`), 250ms hover dwell over centered 200x4px hot zone -> smooth spring reveal to 440x72px -> reply/confirm expand, 600ms leave retract, 1.5s post-session hold, 3-state visibility setting (`Reveal on hover` default, `Always revealed`, `Hidden`), active-monitor tracking — Implemented in `notchMachine.ts`, `useNotchSize.ts`, `NotchShell.tsx`, `TopNotch.tsx`, `notch.css`, `SettingsSuiteView.tsx`, `main.py`.
- [x] 4.3 Frame sequence captures, real pointer dwell vs fly-by test, idle CPU/GPU measurement — Passed `test_notch_background.cjs` (`120x10` resting bump, fly-by ignored, `250ms` dwell -> `reveal_0..300ms` -> `440x72`, `600ms` retract, unread glow, listening `440x72`, reply `440x108`, `~120 fps` / `7.02 ms` avg frame, `0%` renderer & appMetrics idle CPU, `100%/125%/150%` DPI scale checks) and `pytest tests/unit/ tests/e2e/ -q` (`35 passed`).

## Error Video 2 Fixes & Coral Black/Red Theme Overhaul

Decisions log:
- Error 2 (Remaining fallback tiles): Bundled 19 local brand SVGs/PNGs (`Simple Icons` + publisher marks) and kept styled letter fallback tiles only for `Ara` and `Cue` where no standalone downloadable official logo exists.
- Error 7 (`yt-dlp` fallback): Will use optional `yt-dlp` (`Unlicense`) metadata resolution / YouTube Data API when key present and document in `docs/third-party-licences.md`.

### Checklist
- [x] Walkthrough baseline (`test_video2_walkthrough.cjs --phase=before`) at 100%, 125%, 150% scaling (`docs/proof/errors2/before/scale-{100,125,150}/`: `2/17` passed, `15` failed reproducing all reported symptoms).
- [x] Error 1 — Sidebar layout margin/flex push (`64px` collapsed / `240px` expanded), header hamburger inside sidebar only, `400ms` pointer-leave + `blur` collapse — verified in `test_video2_walkthrough.cjs --phase=after` at `100%` (`23/23`), `125%` (`18/18`), `150%` (`18/18`).
- [x] Error 2 — Apps page 19 local brand logos (styled fallback tiles for `Ara` & `Cue` only), exact factual Part 4 descriptions (`Grok Bot`, `Canvas`, `Ara`, etc.), Google `Allow access`, one primary control + `...` overflow menu per row — verified at 100%/125%/150%.
- [x] Error 3 — Plain setup dialogs (zero `adapter`/`saved entry`/`MCP` jargon), real CLI `Check installation` / `Check sign-in` / `Log in` / `Run a test task` / `Stop`, inline Composio 3-step & Done/Cancel buttons, `canonical_google_app_id` import fix — verified at 100%/125%/150% and pytest.
- [x] Error 4 — Calendar verification (create/move/delete `"MONDAY test"` roundtrip) & zero leftover Google client env errors.
- [x] Error 5 — Borderless translucent `16px` notch typing input (`spellcheck=false`, `autocomplete="off"`, left-fade scroll) & inline Solution buttons (`Search web` / `Cancel`).
- [x] Error 6 — Multi-step command splitting (`app.navigate` in-app navigation first), pre-app-search check & concise single-option prompt (`Say yes or no.`), wrapped cards.
- [x] Error 7 — Clean media query & direct YouTube/Spotify playback (`yt-dlp` Unlicense metadata lookup / Data API / fallback) + `docs/third-party-licences.md`.
- [x] Error 8 — Remove leftover `Left Side Handle Surface` and old capsule references cleanly.
- [x] Error 9 — Clean Dashboard buttons (`Dictation`, `Agent`, `Wake Word: Off`, `Quick History`), accurate Orb state wording, and concise Recent Activity card.
- [x] Theme — Coral Black (`#0B0909`) & Coral Red (`#FF5A4F`) tokens everywhere (`design/tokens.css`, `design/theme.ts`), shared `components/ui/` primitives, `/#/design` storybook, recolored icons (`icon.png`/`icon.ico`), `0` hard-coded color violations (`scripts/lint_colors.py`), WCAG contrast audit (`36/36` pairs passing in `docs/proof/theme/contrast_report.json`), Dark/Light/Auto + Storybook captures, and color stability check.
- [x] Verification suites — `npm run build:ui` (0 errors), `scripts/lint_colors.py` (`0` violations), `scripts/check_contrast.py` (`36/36` passed), `pytest tests/unit/ tests/e2e/ -q` (`38 passed`), `test_video2_walkthrough.cjs --phase=after` (`23/23` @ 100%, `18/18` @ 125%, `18/18` @ 150%).




## Video 3 — Intelligence, Web Destinations, Google Calendar Auth, Smooth Notch & Left Side Panel

Decisions log:
- Reference PNGs (`docs/references/sidepanel-handle.png`, `sidepanel-open.png`, `sidepanel-menu.png`) were absent; Part C was built from C1–C7 specs using MONDAY Coral Black (`#0B0909` / `#000000`) & Coral Red (`#FF5A4F`) tokens (`lint:colors` = 0 violations).

### Part A — Intelligence, Web Apps & Calendar Auth
- [x] A1 & A2: Web destinations registry (`services/backend/app/intents/web_destinations.py`), installed browser detection, `"<Browser> me <dest> kholo"` / `"OPEN ... IN ..."` / `"create a new doc called ..."` Docs API creation, `"not installed"` fallback solutions in Notch, and removed shifting `"Decision Needed"` card from `App.tsx`. Verified via `pytest` (`6 passed`).
- [x] A3: Fixed Windows Credential Manager 2,560-byte `CRED_MAX_CREDENTIAL_BLOB_SIZE` truncation in `cred_store.py` via UTF-8 + transparent chunking, moved `app_tests` metadata out of Credential Manager to SQLite `google_app_checks`, switched Calendar test to `calendarList.list`, added Coral callback HTML & live `google_apps_updated`/`calendar_status_changed` WS events (`5 passed`). Live Google OAuth user sign-in still requires user's Google Cloud credentials.
- [x] A4: Updated `ConnectorSetup.tsx` with Composio `"Get Composio API key"` button, privacy explanation, 3-step instructions, Codex CLI install instructions, and collapsed `AiTuningPanel` / `System Controls` inside `Settings > Advanced` (`Show Advanced`).

### Part B — Smooth Top Notch Motion & Stress Verification
- [x] B1: Built pure `useMorphDimensions` rAF controller (`apps/desktop/src/design/useMorphDimensions.ts`) with exact ease curves (`reveal` 340ms / `grow` 380ms `[0.16, 1, 0.3, 1]`, `retract`/`shrink` 260ms `[0.65, 0, 0.35, 1]`, `140ms` content fade choreography, velocity-continuous interruption, `0` idle frames, DPR pixel snap).
- [x] B2: Executed 200-cycle notch morph stress tests (`apps/desktop/scripts/test_notch_stress_b2.cjs`) across `100%` (`6,698` frames, `avg 6.95ms`, `p95 7.0ms`, `p99 7.1ms`, `>16.7ms: 0`), `125%` (`6,666` frames, `avg 6.96ms`, `>16.7ms: 3`), and `150%` (`6,636` frames, `avg 7.0ms`, `>16.7ms: 11`), `0` idle frames, plus 16ms curve plot (`docs/proof/error3/notch/scale-100/notch_width_height_curve.png`).

### Part C — Left Side Panel Rebuilt Like Top Notch
- [x] C1–C6: Built left-edge transparent click-through `sidePanelWindow`, mirrored SVG path + `useMorphDimensions` (`SidePanelShell.tsx`, `sidePanelMachine.ts`), draggable `10x72` 5-dot handle with per-monitor position persistence & `250ms` hover peek (`10m`/`1h`/`Forever` snooze + tray timer), `<3h` session groups (`Today, ...` / `Yesterday, ...`), miniature orb + ellipsis + `...` Open/Rename/Delete(Confirm) + Search + `+` + Coral Lock, dismissible keyboard Tips card, global `WH_KEYBOARD_LL` `Alt+\`` / `Alt+Shift+\`` cycling & `Alt`-release open with HWND focus restore (`windows_native.py`), and `Settings > General` controls (`Show/Hidden`, shortcut, `Reset position`, `Show tips again`).
- [x] C7: Executed full `test_sidepanel_c7.cjs` proof & 200-cycle stress tests across `100%` (`1,237` frames, `avg 16.75ms`, `p95 17.1ms`, `idle: 0`), `125%` (`1,193` frames, `avg 16.93ms`), and `150%` (`1,178` frames, `avg 17.09ms`), smooth open/close curve plot (`sidepanel_width_height_curve.png`), screenshots, and `test_sidepanel_backend.py` (`2 passed`). Guarded `setBounds` in `positionSidePanelWindow` to skip redundant no-op DWM commits.


## Error 4 — Notch Cold-Start Hover, Handle Dots Easing & Rebuilt Dictation/STT Pipeline

Decisions log:
- Kept Local `faster-whisper` (`base` / `int8` CPU fallback when `cublas64_12.dll` is absent on RTX 4050 host) as the default private provider, with opt-in Fast cloud (Groq `whisper-large-v3-turbo` / `whisper-large-v3`) gated behind a plain consent dialog (`Allow` / `Keep local`), Windows Credential Manager key storage, and Private Apps / Private Mode local enforcement.
- Used Devanagari-to-Roman phonetic transliteration for `Roman (Hinglish)` mode (default) with optional `Devanagari` output.

### Part A — Notch Hover from a Cold Start
- [x] A1–A3: Diagnosed cold-start hover root causes in `docs/perf/notch-hover-findings.md` (`setIgnoreMouseEvents(true, { forward: true })` timing before `ready-to-show`/`did-finish-load`, exclusive DOM `mousemove` reliance, Z-order drift, narrow `200x4` hotzone). Implemented Win32 `WH_MOUSE_LL` `notch_hotzone` hook (`240x8` DIP top-center strip + bump) in `windows_native.py`, `reassertNotchZOrder()`, 20 Hz bump cursor watch + `forceLeaveDom`, `powerMonitor` resume/unlock, and `did-finish-load` ordering in `electron/main.cjs`, `preload.cjs`, `ipc.ts`, `notchMachine.ts`, `TopNotch.tsx`, `App.tsx`.
- [x] A4: Verified via `scripts/run_notch_a4_cold_suite.py` + `scripts/send_mouse_os.py` (Win32 `SendInput`): `20/20` cold starts revealed in `264–293 ms` (`avg = 284.7 ms`, `max = 293 ms`); `mainCoveringTopMs: 272 ms`, `mainMinimizedMs: 291 ms`, `externalWindowInFrontMs: 312 ms`, `afterResumeMs: 311 ms`; bump idle CPU `0.061%`; proofs in `docs/proof/error4/notch/`.

### Part B — Side-Panel Handle Dots & Hover Menu Easing
- [x] B1: Added 250ms dwell -> 160ms ease-out dots (`35ms` per-dot top-to-bottom stagger + `2px` settle) -> +120ms delayed menu 180ms ease-out `[0.16, 1, 0.3, 1]` + 6px slide; 400ms leave -> 140ms menu out -> 220ms dots out & peek close; matching row dots/menu easing and reduced-motion support in `sidepanel.css`, `SidePanelShell.tsx`, `SidePanel.tsx`.
- [x] B2: Verified via `test_sidepanel_b2_easing.cjs`: fly-by (`<250ms`) showed 0 dots/menu (`flybyZeroPopup: true`), handle-to-menu never flashed (`handleToMenuNoFlash: true`), `1,075` frames (`avg 16.75ms`, `p95 17.1ms`) in `docs/proof/error4/sidepanel_easing/`.

### Part C — Rebuilt Dictation & Speech-to-Text Pipeline
- [x] C1: Researched `notype` (MIT, `Windows/`) and current Groq STT (`whisper-large-v3-turbo` / `whisper-large-v3`) & chat models in `docs/dictation-research.md`; diagnosed stray red italic text under `"Listening for Monday"` (`windows_voice_daemon.py` emitting `voice_partial` during `WAKE_WORD_STANDBY` + unguarded `App.tsx` partial render).
- [x] C2–C6: Built `dictation_transcribe.py` (16kHz resampling, VAD trim/split/300ms short skip, `-3dBFS` norm, BT HFP detection, Groq STT + 4s timeout/429 cooldown + Local `faster-whisper` fallback, Roman Hinglish transliteration, zero temp WAVs on disk), `dictation_cleanup.py` (`None` / `<20ms` EN/HI/Hinglish `Light` / strict `Polished` LLM), `dictation_format.py` (app categories, styles, spoken commands, lists/emails/times/money/URLs, code casing, snippets), `dictation_pipeline.py` (orchestrator + Private Mode/Apps block), `windows_native.py` (multi-format clipboard snapshot/restore via `EnumClipboardFormats` + `GetClipboardSequenceNumber`, `Ctrl+Shift+V` terminal paste, `SendInput` Unicode fallback, `undo_last_dictation`), `windows_voice_daemon.py` (blocked standby partials, 270ms pre-roll dictation capture), `main.py` (hotkey routing + `/dictation/groq-key`, `/commit`, `/transcribe-audio`, `/undo-last`, `/accuracy-phrases`, `/accuracy-evaluate`).
- [x] C7–C8: Updated `MicCheck.tsx` (sample rate + BT HFP warning), `App.tsx` & `TopNotch.tsx` (guarded partial transcript + compact `440x72` dictation state & 1s done status), `MainSuiteTabs.tsx` (Provider & Privacy card + Groq consent modal + Credential Manager key UI, Last Dictation card, 40-Phrase Accuracy Test Tool).
- [!] C9: Verified `test_c9_latency_and_accuracy.py` (`2 passed`: Step 2 `0.06–0.08 ms`, Step 3 `0.07–0.09 ms`, `faster-whisper-base` CPU `int8` warm avg `1232.8 ms`, `cublas64_12.dll` missing on host so CUDA fell back to CPU) & `test_dictation_e2e_c9.cjs` (`C9_E2E_OK`: `0` standby italics, UI cards & consent modal, Notepad insertion + clipboard preservation + undo, 40-phrase API). Live Groq cloud STT & 40-phrase user-recorded mic test still require user's Groq API key and mic recording.


## Android App, Two-Way Sync & Camera-Cutout Dynamic Island

Decisions log:
- **Android Stack:** Native Kotlin + Jetpack Compose (`minSdk 28`, `compileSdk 36`, `targetSdk 36`) with Hilt, Room, DataStore, WorkManager, OkHttp/Ktor, Credential Manager (`GetGoogleIdOption`).
- **Sync Backend:** Supabase (Postgres + RLS + Realtime + Storage + `connector-proxy` Edge Function) behind a `SyncBackend` interface, paired with FCM for push wake-up and local-first SQLite/Room + XChaCha20-Poly1305/AES-GCM E2E encryption.
- **Cutout & Overlays:** `LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS` for floating windows, supporting both `TYPE_ACCESSIBILITY_OVERLAY` (trusted) and `TYPE_APPLICATION_OVERLAY` (`alpha <= 0.8f` when pass-through on Android 12+), plus Android 16 Live Updates (`POST_PROMOTED_NOTIFICATIONS`) strictly for ongoing activities.

### Milestones
- [x] M0: Research & Decisions (`docs/android-research.md`, `docs/sync-decision.md`, `docs/play-policy.md`, `docs/third-party-licences.md`, `shared/dictation-tests/core_cases.json`).
- [~] M1: Multi-module Kotlin/Compose Android skeleton (`:app`, `:core-ui`, `:core-data`, `:core-voice`, `:core-agent`, `:service-overlay`, `:service-ime`, `:service-access`, `:service-notify`), Coral Black/Red theme, Room DB + Keystore-wrapped E2E crypto + QR pairing + `SecureConfigStore` (`Settings > Developer`) + Supabase SQL/RLS/Realtime + `connector-proxy` + Google Sign-In (`GetGoogleIdOption`) + Notes — green CI (`51780374625`, `E2ECryptoSyncTest`, both `app-debug.apk` & signed `app-release.apk`); live Supabase/Google OAuth & real-phone sync round-trip pending user credentials/device.
- [~] M2: Full Page Parity (all 13 pages in `MondayAppScreen.kt` + `docs/parity.md`) — builds green; real-phone UI & two-device sync proof pending.
- [~] M3: Voice & Agent (`DictationPipeline` green in `DictationPipelineTest`, `AudioCaptureEngine`, `MondayInputMethodService`, `MondayAccessibilityService`, `AndroidAgentRouter`) — real-phone voice/IME/accuracy proof pending.
- [~] M4: Camera-Cutout Dynamic Island & Floating Quick Bubble (`CutoutHelper`, `MondayOverlayEngine`, `MondayOverlayForegroundService`) — builds green; real-phone cutout & fullscreen recordings pending.
- [~] M5: Connectors on Phone (Apps tab & `SyncBackend` interface implemented; `connector-proxy` Edge Function & live Google OAuth pending).
- [~] M6: Extras (Accessibility, NotificationListener & Android 16 Live Updates helper implemented; clipboard sync, find my phone, Glance widget & tile pending).
- [~] M7: Hardening (R8 + permanent release keystore signing green in `51778819074`; battery/frame-time reports & final walkthrough pending real device).
