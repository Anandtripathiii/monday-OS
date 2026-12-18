# MONDAY stage run report

## Before and after

| Stage | Before | Verified change | Remaining |
| --- | --- | --- | --- |
| 0 | Source-only inventory | Electron crawls the twelve workspace tabs and three detached entry views. The runner grew to 18 checks. | Full controls, populated data and every modal need fixtures and assertions. Native IPC needs a separate pass. |
| 1 | Existing SQLite settings and WebSocket, with unclear restart evidence | A real FastAPI/SQLite test patches settings, observes the WebSocket event and reads the same values after recreating the backend. | Settings and tool-schema coverage are incomplete. Gemini credential-store integration was rejected by automatic approval review because it would transmit prompts and history to Google without specific authorization. |
| 2 | A new profile inserted example dictionary entries. Private commits broadcast transcript data. | Fresh databases start without sample rules. Cleanup and history exclusion passed in temporary SQLite. The private commit branch omits the shared transcript event. | Key capture, native injection, media recovery, restricted language detection, cursor context, and overlay behavior still need implementation or Windows tests. |
| 3 | Manual memory creation and deletion, with no edit or input filter | Memory edits persist. A narrow filter rejects common credential labels and long numeric sequences. | Consent-based learning and comprehensive ID detection are pending. Five voices, screen actions, selection edits, notifications, media, app launch, follow-up, and all switch paths lack end-to-end verification. |
| 4 | The catalog could set its own Connected flag. Google callback did not validate state and announced success before token exchange. | Mocked callback validates state and reports a failed exchange. Catalog cannot manufacture a connection. Settings omits Calendar secrets. | Existing Calendar credentials still require vault migration. Other adapters, remote MCP, hosted relay, refresh/revoke parity and live accounts remain pending. |
| 5 | Calendar asked users to paste credentials or tokens | The desktop page asks the backend to open Google sign-in. Renderer test verifies the resulting setup message. | Live Google/Outlook authorization, two-way sync, calendar views, and the other pages still have the coverage gaps in PROGRESS.md. |
| 6 | Setup accepted a typed email as proof of sign-in and showed synthetic WPM | Google setup shows actual flow/status responses. Placeholder mail connector discloses that it is unavailable. Synthetic WPM was removed. Back navigation passed with mocked APIs. | Live permissions and typing control, measured voice practice, accounts, per-step Skip and side-panel completion still need end-to-end verification. |
| 7 | CSS respected OS motion preferences, but the orb's animation configuration did not | Mocked OS preference reaches the renderer, and the reduced-motion orb no longer schedules continuous frames. Capsule expands via keyboard. | Full scene transitions, spring effects, backdrop translucency, display frame times and native window latency remain open. |
| 8 | Typing or adding an idempotency key bypassed deterministic preview. Calendar credentials could leak in settings and runtime data could enter the installer. | Mock router confirms typed/idempotent requests receive a preview. Edits re-plan and require renewed confirmation for risky actions. Main workspace cancellation passed against the mock API. NSIS build excludes backend runtime data. | Other mutation routes need confirmation coverage. Real-command training, voice speed, credential migration, clean Windows runtime, updates and installation verification remain open. |

## Evidence by stage

| Stage | Observed output |
| --- | --- |
| 0 | PASS 13 renderer checks; network blocked; renderer API mocked |
| 1 | 1 passed, 4 deselected, 12 warnings in 3.07s. Renderer 13 checks passed. |
| 2 | 3 passed, 16 warnings in 7.17s. Renderer 13 checks passed. |
| 3 | 1 passed, 3 deselected, 8 warnings in 2.44s. Renderer 13 checks passed. |
| 4 | 2 passed, 4 deselected, 12 warnings in 2.60s. Renderer 13 checks passed. |
| 5 | 1 passed, 5 deselected, 8 warnings in 2.15s. Renderer 14 checks passed. |
| 6 | 1 passed, 5 deselected, 8 warnings in 2.09s. Renderer 15 checks passed. |
| 7 | 1 passed, 4 deselected, 12 warnings in 2.06s. Renderer 17 checks passed. DOM expansion observed within 5 ms in a hidden test window. |
| 8 | 31 passed, 108 warnings in 62.95s. Renderer 18 checks passed, with network blocked and API mocked. TypeScript and NSIS build passed. |

Tests used temporary local SQLite, synthetic values, a mock router, an isolated Electron profile, a mocked Google token exchange and a loopback callback. Tests did not send, delete or spend real account data. The GPU evaluation only generated plans and never executed them.

The new installer is apps/desktop/release/stage8-20261218-183237/MONDAY Setup 0.1.0.exe. It is unsigned and 84,195,255 bytes. SHA-256 is 8ADEBCFEC1EDDC0AD980B1FDB45A1623DF3C976CE6EDB78EED1CADF9E30CC24E. The unpacked backend resource directory contained application source and requirements, with no runtime data directory. The installer was not installed. It still needs a boot check on a clean Windows system and a bundled Python dependency plan.

## Router and timing

The saved Antigravity evaluation used 463 labeled examples. Strict routing accuracy improved from 61.56% to 73.43% and tool/device accuracy improved from 69.33% to 78.83%. The report records promotion of the trained 4B adapter.

The new offline smoke evaluation returned process exit 0 with 12 real-command inputs, median model inference of 2,516 ms and maximum of 5,485 ms on the RTX 4050. The real command file contains prompts, with no expected action fields. The current training runner consumes a separate labeled JSONL dataset and does not use History flags as labels. A new supervised accuracy result needs corrected expected outputs and a held-out split. Neither the local GPU timing nor the hidden renderer DOM timing measures the end-to-end microphone-release or Windows window-open targets.

## Accounts and approvals

See docs/CONNECTOR_STATUS.md for registrations, scopes and test-account requirements. Google Calendar is the only catalog connection wired to a browser setup flow in this run. The pending adapters require implementation before most provider registrations can be exercised. A Gemini test needs specific approval for sending prompts and any included history to Google, plus a test key. No secret is needed to run the existing local regression suite.
