# MONDAY Part 9 acceptance report

## Before and after

| Area | Before | Verified after |
| --- | --- | --- |
| Disk and legacy files | Part 1 started with 56,423,706,624 bytes free on C: | Part 1 ended with 57,604,231,168 bytes free. The tracked legacy UI archive was removed in `1bca01f`. Model caches, the training environment and user data were excluded from cleanup. |
| Layout and rail | Oversized catalog rows and sidebar layout shifts | Earlier real renderer checks passed at 900, 1100, 1400 and 1920 CSS pixels. Ctrl+B expanded the rail without moving body content in those checks. Earlier two-minute dark, light and auto checks passed. Native DPI at 100%, 125% and 150% still needs coverage. |
| Apps catalog | Letter tiles and generic setup guidance | Eight local brand marks, remaining letter tiles, a Composio developer-configuration error, two live CLI sign-in states and a Manus missing-key state. The real catalog decoded all bundled marks. An active remote row, switches backed by provider status and the developer settings and diagnostics screens are still pending. |
| Speech capsule | Warm resize and idle orb had earlier proof. Live speech timing was open. | The real idle capsule showed the orb with no interactive controls. Earlier warm resize was 33 ms from scripted Space. Offline recognition of a generated test phrase took 1,755 ms cold and 524 and 558 ms warm. Live color/word states, compositor frames, CPU/GPU use and capture-to-paste timing are unverified. |
| History panel | Native panel opened, but keyboard acceptance was incomplete | Native focus from the workspace control took 35 and 41 ms across two runs. Windows registered Alt+Backquote. Electron key input moved the highlight between two SQLite conversations, opened the selected conversation with Enter and hid the panel with Escape. Delivery from another app and focus return remain unverified. |
| References and proof | Screenshot folders were previously tracked | `99c6f7f` stopped tracking both folders and added ignore rules. Current captures remain local. No Git history rewrite was performed. |

## Provider acceptance

Composio connection links, browser handoff and two-minute status polling are implemented for the listed managed apps. The real desktop and Python sidecar verified the missing configuration response and rejection of calls outside the private desktop channel. Windows Credential Manager had no Composio project credential and the process had no auth config IDs. Provider requests and successful links were outside the tested path.

| App | Connector and evidence | Requirement or remaining work |
| --- | --- | --- |
| Gmail | Composio missing-config path passed | Test Gmail account, project key and Gmail auth config. Provider actions remain pending. |
| Google Calendar | Managed entry and direct desktop OAuth entry. Direct missing-client response passed. | Composio Calendar auth config or a Google Desktop OAuth client and test user. Live calendar actions remain pending. |
| Google Drive | Composio setup available | Drive auth config and test Google account. |
| Google Docs | Composio setup available | Docs auth config and test Google account. |
| Google Tasks | Composio setup available | Tasks auth config and test Google account. |
| Outlook | Composio setup available | Outlook auth config and test Microsoft mailbox. |
| Slack | Composio setup available | Slack auth config and test workspace. |
| Spotify | Composio setup available | Spotify auth config and test account. Playback implementation and account eligibility remain pending. |
| Notion | Composio setup available | Notion auth config and permitted test pages. |
| Linear | Composio setup available | Linear auth config and development workspace. |
| Jira | Composio setup available | Jira auth config and development site. |
| X | Composio setup available | X auth config, test account and eligible API access. |
| Codex | Installed CLI confirmed signed in | Task submission and streaming remain pending. |
| Claude Code | Installed CLI confirmed signed in | Task submission and streaming remain pending. |
| Manus | Real missing-key path verified. Read-only API key check implemented. | A dedicated test account and key. Task execution remains pending. |
| Canvas LMS | School-specific setup guidance | School URL and administrator-approved developer key or test token. Adapter remains pending. |
| Obsidian | Local setup guidance | Local vault picker and scoped vault adapter remain pending. |
| Grok | Setup guidance | Verify the intended product and wire the matching xAI service interface or bot adapter. |
| Circleback | Setup guidance | Create a read-only key in a test workspace when the adapter is available. [Circleback API](https://circleback.ai/docs/api) |
| Cue | Setup guidance | Reconcile the catalog URL with the intended provider. |
| Ara | Setup guidance | Establish the intended service and documented adapter. |

Start with a test Composio project. Put the project key in Windows Credential Manager under `MONDAY/composio/project` and provide the auth config IDs described in the connector setup guide. Its US custom OAuth callback is `https://backend.composio.dev/api/v3/toolkits/auth/callback`. The existing direct Google desktop flow uses `http://127.0.0.1:<random-port>/callback`. For Manus use `MONDAY/manus/api-key` with a dedicated test key. [Connector setup, scopes and provider links](CONNECTOR_STATUS.md)

Composio's published Hobby allowance is 100,000 monthly tool calls, including up to 20,000 for managed apps. Pro is listed at $29 per month. Published organization request limits are 2,000 per minute for Hobby and 10,000 for Pro. Provider limits and managed configuration availability apply separately. [Composio pricing](https://composio.dev/pricing/platform) · [Composio limits](https://docs.composio.dev/reference/rate-limits)

## Test evidence

- Backend `31 passed, 108 warnings in 59.49s`. Tests ran from the repository root with isolated SQLite and workspace paths.
- After replacing two account-shaped email fixtures with a reserved address, the affected suites returned `7 passed, 32 warnings in 15.77s`.
- TypeScript and the production Vite renderer built successfully.
- Real Electron `PASS 33 page visits in real Electron with the Python sidecar` and `PASS Apps loaded the real backend catalog on all visits`.
- Real Electron `PASS Composio setup reports missing configuration and rejects calls outside the desktop channel`.
- Real Electron `PASS Codex sign-in confirmed by its own CLI without executing any task` and `PASS Claude Code sign-in confirmed by its own CLI without executing any task`.
- Real Electron `PASS Manus setup reports the missing Windows credential`.
- Real Electron `PASS History opened and focused search in 35 ms from the workspace control` and `PASS Windows registered the History shortcut and Electron Arrow keys and Enter opened a saved chat`.
- Real Electron `PASS Mic Check renders, Chromium enumerated 4 input devices, and saved selection kept the daemon off`.
- Real Electron `PASS real idle capsule renders only the orb with no interactive controls`. Synthetic Windows SAPI PCM exercised the production Whisper decoder with cached weights and no microphone or remote transcription service. The first benchmark attempt exposed an incompatible PyAV keyword in the WAV decode helper. The successful test supplied the same PCM format as the voice daemon.
- No provider messages, deletions, coding tasks or spending were performed. CLI status checks returned booleans and no account details were recorded.

## Cleanup and outstanding acceptance

Part 1 removed two older release directories, the old unpacked build, the older loose installer and its metadata, generated renderer output and the pytest cache. The renderer output was rebuilt. The latest installer was retained. The tracked `legacy/` archive was removed after approval. There were no source or data deletions in this completion pass. The reference review and local mark sources are recorded separately. [Third-party review](third-party-licences.md)

The catalog still uses letter tiles for Gmail, Google Calendar, Google Drive, Google Docs, Google Tasks, Outlook, Slack, Codex, Grok, Manus, Circleback, Cue and Ara. Google directs product-icon users to request approval through its Partner Marketing Hub. [Google product-icon guidelines](https://partnermarketinghub.withgoogle.com/brands/google/branding-guidelines/how-to-show-googles-brand/) Managed OAuth needs test accounts and project setup. Account reset after an expired link, remote disconnect, verified connection switches, direct OAuth fallback parity, provider actions and CLI task streaming remain incomplete. The 1.5 s dictation target remains open. The cold recognition measurement alone exceeded it. Spoken microphone tests, playback and paste, microphone-state visual capture, external-app shortcut focus return, idle performance and a clean-machine installer test are still pending.
