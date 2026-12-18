# MONDAY: make every feature really work (full process)

You are fixing the existing MONDAY repo (Windows desktop voice assistant: Electron + React front end,
Python backend, local fine-tuned Qwen3 router, faster-whisper speech to text).
Keep our own name, logo and design. The previous build has screens and buttons that only show
data and do nothing. Fix that completely, following the stages below in order.

## Golden rules
1. Do NOT remove buttons, switches or screens. Make each one do the job its name says.
   (Exception, remove only these for now: subscription and plans, upgrade buttons, usage limits and
   meters, referral, affiliate, invite link, team plan and offer code.)
2. No fake or hard-coded data anywhere. Empty data gives a clear empty state.
3. If a feature needs something from me (a key, an account), still build everything around it
   and show a clear "Connect" or "Add key" state with exact steps. Never fake a success.
4. Anything that sends, deletes, changes or spends needs a Confirm / Edit / Cancel preview,
   enforced in Python code, not by the model.
5. Never claim a feature works unless an automated test or a recorded check passed.
   Include the real output.
6. Work in stages. After each stage run the tests, fix failures, then give me a short report
   and continue.

---

## Stage 0: Audit (do this first)
1. Crawl the whole UI and list every clickable element: page, label, what its name promises.
2. Mark each: works / fake / partly works / needs key. Save as `AUDIT.md`.
3. Write a Playwright (or Electron-compatible) test that clicks every element and checks the real
   result (a file saved, a setting persisted after restart, an API call made).
4. Keep this test suite. Re-run it at the end of every stage.

## Stage 1: Core plumbing
- One settings store (SQLite) for all switches, the shortcut map, styles, spellings,
  replacements and pinned apps. Everything persists across restarts and updates the running app live.
- One event bus between the Electron UI and the Python backend (WebSocket).
- Tool system: every tool is `name`, `input schema`, `risk level`, `run()`. Risky tools
  (send, delete, shutdown, restart, lock, overwrite) always require confirmation.
- The router (fine-tuned 4B) produces the plan, Python validates it, then runs it.
  Invalid JSON, unknown tools or missing fields produce a question, never a guess.
- For normal chat and answers that need reasoning, use a stronger model: Gemini through an API key
  kept in Windows Credential Manager (ask me for the key), with the local model as an offline fallback.
- Logging for every action, shown in History, with the result or the error.

## Stage 2: Voice and dictation (button by button)
- Capsule: real states from the real pipeline (idle, listening, thinking, replying, done, error),
  live sound level from the microphone, real transcript text, close button, expand/shrink.
- Hold-to-talk, double-tap and press-once hands-free all work; shortcuts are changeable with
  key capture; conflicting shortcuts are rejected with a message.
- Dictation puts text into the active app (clipboard paste with restore, fallback to simulated typing).
  "Paste last transcript" pastes the previous dictation.
- Clean-up: None / Light / Polished each give different output (Light removes fillers and
  self-corrections, Polished also smooths wording). Test each with fixed examples.
- Writing style per app category (personal chat, work chat, email, other): Formal, Casual,
  Very casual, Excited. Detect the active app (Windows foreground window) and apply its category.
  "Pin app" lets me pick an app and always use a style for it.
- Spelling list: add, delete, Import (from a text/CSV file). Replacements: say a phrase, get the text.
  Both are applied after transcription. Add Hinglish custom-word biasing so names and words like
  "bhai", "mera", "yaar" are recognised better.
- Languages: multi-select, one primary, auto-detect among the chosen ones.
- Microphone picker lists real devices. Interaction sounds and lower-media-volume work (restore volume
  even after a crash).
- Context awareness: read limited text near the cursor (Windows UI Automation) to spell names right.
- Private mode: save nothing (no audio, no transcript, no history). Test it.
- Visibility switches really hide the pill, the side handle and the top capsule, and hide
  overlays from screen sharing (content protection).

## Stage 3: Agent mode (button by button)
- Voice list: five different voices that really sound different. Use an offline text-to-speech engine
  with several voice models (for example Piper) or the best available Windows voices. Speed
  slow/normal/fast works. The spoken-reply switch works. Preview button plays a sample.
- About you: first and last name saved and used. Memories: the agent saves durable facts I tell
  it (with my permission), lists them with a count, lets me edit and delete each, and never stores
  card numbers, passwords or ID numbers.
- Action switches, each with real behaviour:
  - Point and ask about your screen: capture the area under the cursor (or the screen), send to a
    vision-capable model (Gemini, or a local vision model if it fits in 6 GB), and answer.
  - Create prompt: let me circle or highlight parts of the screen while talking, then turn the
    screenshot plus my words into a ready prompt and copy it.
  - Edit selected text: read the selection, rewrite/translate/fix it by voice command, then replace it.
  - Set reminders: real Windows notifications at the right time, even after restart.
  - Control music and system volume: media keys and Windows volume API; Spotify when connected.
  - Open app: launch or focus an app by spoken name (search Start menu and installed apps).
- Follow-up box keeps the earlier chat. "Open answer" opens the full answer in the main window.
  Retry re-runs the task. Flag saves it as wrong for later training data.
- Turning a switch off makes the agent refuse that action and say why.

## Stage 4: Connecting apps (the most important stage)
Goal: the user presses Connect, approves a normal permission screen, and it works.
The user never types client IDs, secrets or tokens.

### 4.1 Auth design
- Use OAuth 2.0 authorization code with PKCE, in the system browser. Never an embedded web view.
- Redirect back to the app by a loopback address (`http://127.0.0.1:<random port>/callback`) or a
  custom link (`monday://oauth`). Use whichever the provider accepts.
- MONDAY has its own developer app registered with each provider. IDs live in our config.
  Providers that require a client secret must not get it from the desktop app. Build a tiny
  hosted "token relay" (for example a Vercel or Cloudflare function) that holds the secrets,
  swaps the code for tokens, and returns them to the app. Give me the deploy steps.
- Where a provider has an official remote MCP server with OAuth, prefer it: our app is
  the MCP client and handles the sign-in. Check each provider's current docs first, do not assume.
- Tokens are encrypted in Windows Credential Manager. Refresh automatically. On expiry or
  revocation show "Reconnect". Disconnect revokes the token at the provider and deletes it locally.
- Each connector card shows: status, connected account (for example name@email), last sync time,
  the permissions in plain words, and Connect / Disconnect / Test buttons. "Test" really calls the API.
- Ask for each permission only when the user turns that app on (incremental consent).

### 4.2 Connectors to build (use the best official method for each, verify in the docs)
- Google (one sign-in, separate switches): Gmail (read, search, draft, send), Calendar
  (list, create, edit, delete), Drive (search, open, create), Docs (read, create, edit text),
  Tasks (list, add, complete).
- Microsoft Outlook: mail, calendar, contacts through Microsoft's official sign-in and Graph API.
- Slack: read channels I pick, send messages (with confirmation).
- Spotify: play, pause, skip, search, playlists, liked songs, save track. Needs Spotify Premium
  for playback control; say so clearly.
- Notion, Linear, Jira: search, read, create and update items.
- X (Twitter): post, search, engage, using the official API and its limits.
- Canvas: courses and assignments (the user enters their school's Canvas address, then signs in).
- Obsidian: local. I pick my vault folder; read, create and append notes.
- Claude Code and Codex: run through their official command-line tools on my PC, passing my spoken
  task, showing progress and the result. Check they are installed; if not, show install steps.
- Manus, Cue, Grok Bot, Circleback, Ara: research each one's official API or integration.
  Use OAuth if they have it; if they only offer an API key, show a normal "Paste your API key"
  sign-in box with a link to where to get it. Keep the card in the list in every case.
  If a service has no public API at all, keep the card but show the exact reason and what is needed.
- "Custom" tab: let me add my own MCP server by URL (with OAuth if it asks) or my own API key tool.
- Tell me, per provider, which ones need app review or verification before other people can use
  MONDAY (Google restricted Gmail permissions need it), and how to test with only myself now.

### 4.3 Actions after connecting
Every connected app adds real tools to the agent. Examples I will test by voice:
"summarise my unread emails", "email Rohit the report" (asks for address if unknown),
"what is on my calendar tomorrow", "move my 4 pm to 5", "find the invoice in Drive",
"add milk to my tasks", "play my liked songs on Spotify", "message the team on Slack",
"create a Linear issue for the login bug", "ask Codex to fix the failing test".
Results must appear in the real service as well as in MONDAY.

## Stage 5: Pages (button by button)
- Home: greeting by time of day; both shortcut cards show the real current shortcuts;
  tutorials carousel with arrows; real in-app tutorial steps.
- Insights: real numbers from real usage (words dictated, time saved, speaking vs typing speed,
  top apps, modes); locked screen with real progress until 100 sessions.
- History: search, app filter, mode filter, "Showing X of Y", retry, flag as wrong, delete, copy;
  clicking an item opens it and continues the chat.
- Dictation page: everything in Stage 2.
- Agent page: everything in Stage 3.
- Apps page: everything in Stage 4.
- Calendar page: no IDs or tokens, only "Sign in with Google" or "Connect Outlook". Two-way sync.
  Day, week and month views, drag to move, click to edit, create by voice or by hand,
  reminders that really notify.
- Tasks, Notes and Files, Expenses, Notifications pages: real storage, real add/edit/delete,
  voice commands for each, and sync with connected apps where it makes sense.
- Side panel (history): open with the shortcut or the handle, search, new chat, switch tasks
  with arrows, release to select, grouped by date.
- Settings: every switch changes real behaviour and survives a restart (General, Appearance,
  Account). Account: edit name, version, What's New, Check updates (download only after I click),
  Sign out (also deletes tokens), Delete account and data (confirm first).
- Help popup: community, feedback and email support links; a "Report a problem" button that
  collects logs (with my permission) into a zip.

## Stage 6: First-run setup (every step real)
Intro, name, languages, Google sign-in, permissions check (the app really tests microphone,
typing control and screen capture), shortcut test with live key highlight, practice question
(really answered), connect email, practice email draft, dictation practice with real clean-up,
speaking-speed result from the real practice, side-panel guide. Back and Skip work everywhere.

## Stage 7: Apple-like feel
- Spring physics animation everywhere (a library such as Framer Motion): windows, cards, toggles,
  tabs, lists, drag and drop. Interruptible, 60 fps, no jank.
- Blurred glass on the capsule, side panel and popups, with real translucency over the desktop
  where Windows allows it (Mica or acrylic).
- Shared transitions: capsule grows into the answer card, list items open into detail, the side
  handle slides out, pages cross-fade with slight movement.
- Press feedback (buttons shrink slightly), spring toggles, rubber-band scrolling feel,
  hover highlights, focus rings, smooth skeleton loading states.
- Perfect light and dark themes, a clean system font, generous spacing, no layout jumps.
- Respect "reduce motion". Measure frame times and the capsule open time and show me the numbers.

## Stage 8: Quality, safety and speed
- Router guardrails stay: risky actions always confirm, invalid output asks a question.
- Retrain the router with data from my real use (History "flag as wrong" items and
  `my_real_commands.txt`); show before and after numbers.
- Speed targets: capsule appears under 200 ms; dictated text appears within 1.5 s of release
  (pre-warm the speech model at startup); report anything slower and how to improve it.
- Security: no secrets in code, logs or URLs; encrypted token storage; least permissions;
  clear "what MONDAY can see" screen; a button to delete all local data.
- Packaging: installer that works on a clean Windows machine, auto-start, tray icon,
  auto-update that only downloads when I click.

## Final report (give me this at the end)
1. The audit table (before and after).
2. Test results for every stage, with the real output.
3. What still needs me: exact step-by-step instructions for each key, account or developer
   registration (Google Cloud, Microsoft, Slack, Spotify, Notion, Linear, Atlassian, X, Gemini),
   including which fields to fill and which permission scopes to request.
4. Honest list of anything slow, rough or limited by a provider.
