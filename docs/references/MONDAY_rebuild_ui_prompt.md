# MONDAY: rebuild the whole UI from zero, with clean code, and make everything work

This file replaces MONDAY_ui_fix_prompt.md. It adds the mic, speed and colour problems.
For connecting apps (Google, Slack, Spotify and others) keep following Stage 4 of
MONDAY_master_prompt.md. Do not touch the backend, the fine-tuned router, or the data files
unless a task below says so.

Reference images are in `docs/references/`. Our own name, logo, colours and icons stay (MONDAY).
Copy the structure, spacing and behaviour of the references, not another product's branding.

---

## 0. How you must work (read twice)

1. Everything is tested in the REAL Electron app, never with mocks. Earlier tests passed
   while the real app was broken. That is not acceptable again.
2. A task is done only when there is proof: a screenshot in `docs/proof/`, or test output pasted
   in `PROGRESS.md`. No proof, no tick.
3. Keep a live checklist in `PROGRESS.md`. Marks: `[ ]` not started, `[~]` working on it,
   `[x]` done with proof, `[!]` blocked (say why). Update it after every task.
4. Make a git commit after every phase. Don't delete my data or the old UI until the new one
   passes the acceptance checks. Keep the old UI in `legacy/` until then.
5. If something needs my key or account, build everything around it, show a clear setup
   screen, mark `[!]`, and keep going.
6. If a test fails, fix and re-run up to 3 times, then mark `[!]` with the real error.
7. No fake data, no dead buttons, no dead links, no "Beta" or "Coming soon" labels.
   Every control does what its name says.

---

## 1. Problems seen in the real app (all must be fixed and proven)

1. Pages go blank after the first visit. Agent showed once; after visiting other pages and
   coming back it was empty. Also check Insights, History, Dictation, Calendar, Tasks.
2. The Apps page is empty: only the title and Available / Connected buttons show.
3. Docs and Feedback open a blank page at `monday.app/feedback` (a site that doesn't exist).
4. Settings is one huge page of sliders and does not look like the reference popup.
5. A dotted background covers the main area.
6. The top bar is cluttered (Connected, Standby, 2 new, name pill, Listening On, theme button).
7. **Colours change by themselves after some time.** Find the real cause (for example an Auto
   theme that flips, an accent or glass-opacity setting being re-applied, a timer, a CSS
   variable overwritten at runtime, a theme loaded twice, OS colour-scheme events). Fix it at the
   root. See section 3 for the colour rules and the test that proves it.
8. The microphone doesn't work reliably and every step has a long delay. See section 8.
9. Many buttons do nothing or open nothing.
10. Apps and connectors show "Beta" even though they should simply connect.

---

## 2. Code quality rules (this is a rewrite, so do it properly)

**Stack (keep what we have, tighten it):** Electron, React 18, TypeScript in strict mode
(`"strict": true`, no `any`, no `@ts-ignore`), Vite, React Router (hash router for Electron),
Zustand for state, Motion (Framer Motion) for animation, Radix UI primitives for accessible
dropdowns, dialogs, switches and tabs, Lucide icons, Vitest for unit tests,
Playwright for end to end tests on the real Electron window, ESLint and Prettier with CI-style
`npm run check` (lint, type check, unit tests).

**Folder structure (create exactly this under `apps/desktop/src/`):**
```
app/            app shell, router, providers, error boundaries
design/         tokens.css, theme.ts, motion.ts, icons.tsx
components/ui/  Button, IconButton, Switch, Segmented, Tabs, Card, Chip, KeyChip, Dropdown,
                Dialog, Popover, Tooltip, Toast, Skeleton, EmptyState, SearchInput, Avatar,
                ProgressBar, Badge
components/     Sidebar, WindowFrame, PageHeader, ShortcutRow, SettingRow, SessionCard,
                AppRow, VoiceCard, ChatBubble, StyleCard
features/       dashboard/, insights/, history/, dictation/, agent/, apps/, calendar/, tasks/,
                expenses/, notifications/, notes/, settings/, onboarding/, capsule/, sidepanel/
services/       ipc.ts (typed channels), api.ts (backend client), storage.ts, logger.ts
stores/         settings.ts, session.ts, apps.ts, voice.ts
types/          shared types, with zod schemas for every IPC message and API response
tests/          unit/, e2e/
```
**Rules:**
- One component per file. Files under 250 lines. Functions do one thing.
- Pages never talk to Electron directly. They use `services/ipc.ts` with typed, validated channels.
- Every page is lazy loaded and wrapped in its own error boundary that shows the real
  error and a Reload button, and writes it to the log file. A crash must never produce a blank page.
- Every data screen has loading (skeleton), empty, error and success states.
- Settings live in one store, saved to SQLite through the backend and applied live. Nothing
  keeps a second copy of a setting.
- No global CSS leaks. No inline magic numbers: use tokens. No duplicated components.
- Accessibility: keyboard navigation, visible focus rings, labels on every control,
  contrast at least 4.5:1.
- Delete dead code from the rewrite. Comments only where the reason isn't obvious.
- Add unit tests for stores and utilities, and one end to end test per page.

---

## 3. Design system (own style, one source of truth)

All colours, sizes and motion come from `design/tokens.css`. Nothing else may hold a colour.

**Tokens (dark):**
- `--bg-window: #0F1012` (window), `--bg-sidebar: #131417`, `--bg-surface: #1A1B1F` (cards),
  `--bg-raised: #222328` (hover, selected), `--border: rgba(255,255,255,0.07)`
- `--text: #F3F3F5`, `--text-muted: #9B9DA5`, `--text-faint: #6B6D75`
- `--accent: #F59E0B` (MONDAY amber, used for the logo mark, the capsule status line and
  selected tab underlines), `--on: #34C759` (switches that are on), `--focus: #4C8DFF`,
  `--danger: #FF5A5F`, `--success: #34C759`
- Radius: 8 / 12 / 16 / 22. Spacing scale: 4, 8, 12, 16, 24, 32, 48.
- Font: Inter (bundled locally, not loaded from the web), sizes 12 / 13 / 14 / 16 / 20 / 28.
- Shadows: very subtle. No glow. No gradients on cards. No dotted or textured backgrounds.

**Tokens (light):** same names, with light values (window `#F5F5F7`, surface `#FFFFFF`,
border `rgba(0,0,0,0.08)`, text `#1D1D1F`, muted `#6E6E73`). Both themes must look polished.

**Colour stability rules (this fixes bug 7):**
- Theme choice is `auto | light | dark`, stored once. It changes ONLY when I change it,
  or when "auto" and the OS theme really changes (listen to the OS change event, not a timer).
- The accent colour is fixed. Remove the accent colour picker, glass-opacity, blur and
  similar runtime colour sliders from the main UI. If kept, they live in Settings > Advanced,
  and they write only to the tokens, never directly to elements.
- No code may set colours with inline styles or by editing random CSS variables at runtime.
- **Proof test:** a Playwright test opens every page, takes a screenshot, waits 2 minutes
  (while the capsule goes through listening, thinking and replying), and takes another. The pixel
  colours of the page background, sidebar, cards and text must be identical. Run it in dark,
  light and auto. Save the screenshots.

**Motion (`design/motion.ts`):**
- Spring presets: `snappy` (stiffness 500, damping 38), `smooth` (stiffness 260, damping 30),
  `gentle` (stiffness 170, damping 26).
- Page change: 12 px slide plus fade with `smooth`. Dropdowns and popups: scale from 0.96 plus fade
  with `snappy`. Switch: knob slides with `snappy`. Buttons: scale to 0.97 on press.
  Cards: very slight lift on hover. Lists: items animate in with a short stagger.
  The capsule grows into the answer card with a shared layout animation.
- 60 fps. Interruptible. Respect "reduce motion". Measure frame times and put the numbers
  in the report.
- Subtle blur only on the capsule, popups and side panel (real Windows Mica or acrylic
  where available), with a solid fallback.

---

## 4. App shell

- Frameless rounded window, our own minimise / maximise / close buttons (top right), draggable
  title area. The window keeps its size while dragging at 100%, 125%, 150% scaling.
- **Sidebar (left, collapsible with a spring animation).** Top: MONDAY logo and wordmark.
  Group 1: Dashboard, Insights, History, Dictation, Agent, Apps. Thin divider.
  Group 2: Calendar, Tasks, Expenses, Notifications (with a count badge), Notes & Files.
  Bottom: Community button, then the profile row (avatar circle, name, chevron) that opens a menu:
  Settings, Help, Sign out. The selected item has a raised, rounded highlight.
- **No top status bar.** The old chips go away. The listening state belongs to the capsule.
  Notifications badge belongs to the sidebar.
- Content area: page title (28 px, bold) top left, generous empty space, max width 960 px
  centred for text pages.

---

## 5. Pages (build each one fully; every control works)

### 5.1 Dashboard
- Greeting with a round avatar: "Good morning/afternoon/evening, <first name>".
- Two cards side by side:
  Dictation Mode, text "Hold [Ctrl] + [Shift] in any text field"; Agent Mode, text
  "Hold [Alt] [Ctrl] to ask". Key chips show the real current shortcuts from settings and update live.
- Tutorials: heading, left and right arrow buttons that scroll the row, large cards with a
  title, one-line description and a duration badge. Clicking one opens a real in-app tutorial
  (steps with screenshots or a short video you create; write the content).
- No referral, affiliate, plans or usage meters.

### 5.2 Insights
- Real numbers from stored sessions: total sessions, total words, time saved, speaking speed vs
  typing speed, top apps (bars), mode usage (bars), weekly chart.
- Until 100 sessions exist: show the same layout blurred, with a lock icon, "Insights locked",
  and a real progress bar "N of 100 sessions".

### 5.3 History
- Search box (searches text and app), "All Apps" dropdown (real list from data), mode dropdown
  (Dictation, Agent), summary line "Showing X of Y sessions".
- Session card: app icon and name, mode label with mic icon, the text, a time-ago badge, icon
  buttons: Retry (runs it again), Flag (saves as "wrong" for training data, shows a toast),
  Delete (confirm), Copy (copies, shows a toast). Clicking the card opens it and lets me continue.
- Empty state when nothing matches. Virtualised list for long histories.

### 5.4 Dictation
- **Polishing** card with three columns: None (Instant), Light (Fast), Polished (Smart). Each has
  bullet points and a before/after chat bubble. The selected one has a blue tick and an outline.
  Choice changes the real cleaning code. Add a test with fixed sentences for each level.
- **Writing Style** card: tabs Personal Chat, Work Chat, Email, Other. Four preview bubbles:
  Formal, Casual, Very Casual, Excited. The selected one is outlined. Helper line "Pinned apps
  always dictate in this style" and a Pin app button (opens a dialog listing running and
  installed apps; selecting one pins it). The active window decides which category applies.
- **Spelling** card: Import (CSV or text file) and Add buttons; chips with an X to remove.
  Used by the speech recogniser as hints and after transcription.
- **Replacements** card: Add button; chips "phrase -> text" with an X. Applied after transcription.

### 5.5 Agent
- **Agent voice** card: title and description, Slow / Normal / Fast segmented control, an on/off
  switch (speak confirmations or not), and a dropdown. The open dropdown lists five voices of our own,
  each with a round avatar, name, a short description, and a tick on the chosen one. Each voice
  really sounds different (offline text to speech with different voice models) and a preview plays on
  selection.
- **About you** card: first and last name fields (saved), and a Memories row with a count and
  Show / Hide. The list can edit and delete each memory. Never store card numbers, passwords or IDs.
- **Actions** card: two columns; each has an icon square, title, one-line description and a green
  switch. Point and ask about your screen; Create prompt (draw circles on screen while talking);
  Edit selected text; Set reminders; Control music; Open app. A switch off blocks that action
  and the agent says why.

### 5.6 Apps
- Header "App Store" with the line "Connect apps to use with Agent Mode". Official / Custom tabs.
  Documentation and Feedback buttons (in-app pages, see 5.12).
- Sections "Connected" and "Available", two columns. Each row: app icon, name, one-line
  description, and a switch or Connect button. Apps: Gmail, Manus, Claude Code, Cue, Grok Bot,
  Google Docs, Google Tasks, Circleback, Spotify, Slack, Google Calendar, Outlook, Google Drive,
  Linear, Jira, Codex, Notion, Obsidian, Canvas, X.
- Turning one on starts the real connection described in Stage 4 of MONDAY_master_prompt.md
  (system browser, PKCE, loopback redirect, tokens in Windows Credential Manager). The row then shows
  the connected account email and a Disconnect option. Missing developer keys give a setup
  screen with the exact steps, never a silent failure.
- Custom tab: add an MCP server by URL or an API-key tool, with a Test button.

### 5.7 Calendar, Tasks, Expenses, Notifications, Notes & Files
- Calendar: Google or Outlook sign-in only (no IDs or tokens), two way sync, day / week / month
  views, drag to move, click to edit, create by voice or by hand, real reminders.
- Tasks: add, edit, complete, delete, due dates, sync with Google Tasks when connected.
- Expenses: add manually or by voice, parse bank messages pasted in, totals, categories.
- Notifications: real notification list, mark read, per-app rules, quiet hours.
- Notes & Files: create, edit, delete notes; list created documents; open them.

### 5.8 Settings (centred popup over the window, close X, Escape closes)
Left nav: General, Appearance, Account, Advanced.
- **General** — Shortcuts: Agent Mode, Dictation Mode, Hands-Free Dictation (Double tap, Press once),
  Hands-Free Agent (Double tap), Paste Last Transcript, Open sidebar. Each row: icon, title, small
  description, key chips, a Change button that captures the new keys and rejects conflicts.
  General: Languages (multi-select dropdown), Launch at Login, Start in background, Close to
  tray, Context Awareness, Private mode. Visibility: hide dictation pill, hide side handle when
  minimised, hide top capsule, show overlays in screen sharing. Audio & Speech: default microphone
  dropdown, Interaction sounds, Lower media volume while talking, and a **Mic Check** button (see 8).
  Extras: Creator Mode.
- **Appearance:** Theme with three preview cards (Auto, Light, Dark); capsule style and side
  handle style, each solid or translucent.
- **Account:** name with Edit, email, app version with What's New and Check updates, Delete
  account (confirm) and Sign out (also deletes tokens).
- **Advanced:** all the old controls (orb, glass, wake word, notification rules). Collapsed
  by default. Nothing here may change colours at runtime (see section 3).
- Every switch takes effect immediately and survives a restart. Test this.

### 5.9 Voice capsule and side panel
- Capsule at top centre, always on top, never steals focus. States: idle, listening (live sound
  bars from the real mic), thinking, replying, done, error. The answer card shows words, answer, Open
  answer, Close, a follow-up box, and Confirm / Edit / Cancel for risky actions.
- Side panel from the left edge handle or Alt+`: search, New chat, grouped by date, arrows
  to switch tasks, release to select.

### 5.10 Onboarding (13 steps, all real) — as in MONDAY_build_prompt.md, without any plan or
referral screens.

### 5.11 Profile menu and Help
- Help popup: Live chat, Community, Follow on X, Email support, each opening something that
  works (a real link we own, or an in-app form). A "Report a problem" button zips the logs
  (after asking me) into a file I can send.

### 5.12 Docs and Feedback (fix of bug 3)
- Documentation: an in-app help centre (searchable markdown pages: getting started,
  shortcuts, dictation, agent, connecting apps, privacy, troubleshooting). Write the content.
- Feedback: an in-app form (type, message, optional logs and screenshot). It saves locally and has
  a Send button that works once I configure an email or GitHub repository. Never open a page
  that doesn't exist. Check every external link in the app; list them and prove each loads.

---

## 6. Connecting apps
Follow Stage 4 of MONDAY_master_prompt.md exactly (one OAuth app of ours per provider, PKCE,
tokens in Credential Manager, a hosted token relay for providers that need a client secret,
Google single sign-in for Gmail / Calendar / Drive / Docs / Tasks, local vault for Obsidian,
official CLIs for Claude Code and Codex). The UI for it is section 5.6.

---

## 7. Proof that the UI is right
For each page and popup:
- [ ] Screenshot of the real app in `docs/proof/<page>-dark.png` and `<page>-light.png`
- [ ] Side by side check against the matching file in `docs/references/`; list the differences
      and fix them (differences in branding are fine; layout, spacing and behaviour must match)
- [ ] An end to end test clicks every control and checks the real result
- [ ] Opened and left 3 times in random order with no blank state
- [ ] No dotted background, no Beta or Coming soon labels, no dead links
- [ ] Colour stability test passed (section 3)
Also: a video-like sequence of screenshots (every 0.5 s) of one full walk through the app,
saved in `docs/proof/walkthrough/`.

---

## 8. Microphone and speed (must be fixed and measured)

**Mic Check (Settings > Audio):**
- List the real input devices. Choose one. Live level meter while I speak.
- Record 3 seconds and play it back. Show a clear message if Windows blocks the mic,
  if no device exists, or if the device is in use.
- Fix whatever stops hold-to-talk from hearing me (device selection, permission, sample rate,
  exclusive-mode conflicts, shortcut capture not firing).

**Timing:** log timestamps for key press, mic open, speech end, speech-to-text, router, action,
reply. Show them in a debug panel in the capsule. Report the slowest stage.

**Speed fixes:**
- Load the speech and router models at startup and keep them loaded.
- Show the capsule and play the start sound instantly, before any processing.
- Voice activity detection. Stop recording the moment I release the key.
- Faster speech setup (compare faster-whisper small.en or distil on the GPU, int8, against the
  current base on CPU; measure speed and Hinglish accuracy; keep the best that fits in 6 GB
  together with the router).
- A rule-based fast path for simple commands (open app, volume, brightness, mute, play, pause,
  next, wifi, bluetooth, screenshot, lock). Under 300 ms, no model call.
- Only complex commands go to the model; compare the 2B and 4B router for speed and accuracy.
- Keep the GPU free: nothing else of ours may use it while I'm speaking.

**Report:** before and after for 20 real commands: total time from key release to action and every
stage. Targets on this laptop: capsule appears under 200 ms, simple commands under 1 s,
complex under 3 s. Say honestly what can't be reached and why.

---

## 9. Order of work
1. Phase A: root cause of blank pages and colour change; add error boundaries and logging.
2. Phase B: tokens, theme system, UI components, app shell, sidebar, routing.
3. Phase C: pages in this order: Settings popup, Dashboard, History, Dictation, Agent, Apps,
   Insights, then the second group of pages.
4. Phase D: capsule, side panel, onboarding.
5. Phase E: mic check and speed work.
6. Phase F: connectors (Stage 4 of the master prompt).
7. Phase G: full test run, proof folder, packaged installer, final report.
Run `npm run check` and the end to end tests after every phase. Commit after every phase.

## 10. Final report (give me this at the end)
1. The checklist with proof links. 2. Before and after timings. 3. The colour-stability test result.
4. A list of every external link and where it goes. 5. What still needs my keys, accounts or
decisions, with exact steps. 6. An honest list of what is slow, rough or limited, and why.
