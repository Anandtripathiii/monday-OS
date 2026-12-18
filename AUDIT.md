# MONDAY desktop audit

This initial pass traces React controls to their handlers and records evidence from the existing backend suite and training artifacts. A live Electron control crawl and click-by-click regression suite are still pending.

| Surface | Controls and expected result | Source inspection |
| --- | --- | --- |
| App shell | Navigate modules, expand/collapse sidebar, open help and community, minimize, maximize, close | React navigation and Electron window handlers exist. Community and support destinations need verification. |
| Home | Follow shortcut hints, open onboarding or the history panel, page through tutorials and open the relevant tools | Tutorial controls navigate to modules. Live shortcut behavior and tutorial completion need verification. Weekly usage, upgrade, referral and affiliate controls were removed. |
| Insights | Refresh and unlock usage metrics after the session threshold | Backend insights are queried. Recorded-session calculations and threshold behavior need desktop verification. |
| History | Search, filter by app/mode, copy, retry, flag, delete | Renderer handlers exist. Verify confirmations, clipboard text, and whether a row can reopen its conversation. |
| Dictation | Change cleanup and destination style, add or remove spellings and replacements, import rules | Preference and rule handlers exist. Current import UI takes pasted input. Verify active-app detection, saved preferences, and actual Windows paste. |
| Agent | Choose voice, speed and spoken replies, edit profile, manage memories, toggle actions and try prompt builder | Handlers exist for several preferences, memories and text prompt building. Verify distinct installed voices, action enforcement, and screen capture through the real pipeline. |
| Apps | Filter available/connected apps, enable services, add custom integration, open help | Cards and custom metadata entry exist. Provider sign-in, token refresh/revocation, account identity and live API tests need verification per service. |
| Calendar | Connect, change views, browse dates, add or edit events | Existing Google connection form still exposes client ID, secret and access-token fields. The desired system-browser flow and Outlook path are pending. |
| Tasks, reminders, notes, files and expenses | Add or complete items, schedule reminders, open files and undo file actions, record or import expenses | Local API and Windows handlers exist. Verify data writes, restart behavior and confirmation for destructive operations. |
| Notifications | Poll, open, mark read, snooze and dismiss | Backend routes and renderer handlers exist. Verify the Windows notification experience and state after restart. |
| Capsule, compact assistant and side panel | Start/submit voice or text, open answer/workspace, pause/cancel, approve/deny, reposition capsule, navigate history | Handlers span React, Electron and FastAPI. Verify native microphone levels, overlays, keyboard navigation, and focus behavior live. |
| Settings | Change shortcuts, devices, startup, privacy, visibility, theme, profile and router settings; check updates and manage account data | Settings and account handlers exist. Verify actual effect after a restart, update download behavior and deletion scope. Subscription, offer-code and team-plan sections were removed. |
| Onboarding | Intro, name, languages, Google, permissions, shortcut practice, question, email, dictation, speed and side-panel walkthrough, Back/Continue/Skip | The referral step was removed and the side-panel guide is now step 12. Typing readiness and shortcut confirmation have local UI setters. Google and mail require real authorization checks. |
| Training | Evaluate the 4B router and verify the real-command list | The saved report records promotion of the trained adapter and an increase in strict accuracy from 61.56% to 73.43% over 463 examples. The custom command runner exists and needs a fresh GPU run. |

References are in docs/references. Training results are in fine_tuning/outputs/report_qwen3_4b_v3.json.

## Stage 0 renderer evidence

Electron loaded the production build in a temporary profile with all network requests blocked. The runner exercised twelve workspace navigation buttons and the Full Polish settings control. It also enumerated visible controls in the compact assistant, capsule and side-panel entry view.

    PASS dictation settings PATCH and restore after renderer reload (mock persistence)
    PASS 13 renderer checks; network blocked; renderer API mocked
    Electron exit 0 null

Run from apps/desktop with node scripts/run_renderer_crawl.cjs. Native IPC, live credentials, populated states and full click coverage are pending.
