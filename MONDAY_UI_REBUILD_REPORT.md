# MONDAY UI rebuild report

The active Electron source has a rebuilt shell, and the previous desktop source is archived in legacy/desktop-ui-9bc4436. The earlier mocked renderer runner is archived there too. Project data, reference images, router adapters, and earlier installers were kept.

## What changed

| Phase | Change | Real Electron evidence |
| --- | --- | --- |
| A | Root and page error boundaries. Apps loading, error, retry and empty states. One theme application path and stable amber. | 33 page visits through the real Electron app and Python API. Apps returned data from isolated SQLite. The real test found a separate light-mode accent; the rerun passed after fixing it. |
| B | New grouped sidebar, profile controls, window strip, hash navigation, and initial CSS token split. Removed the cluttered status bar, dot grid and competing color controls. | 33 repeat visits and dark/light/auto proof screenshots. |
| C | Centered Settings modal with General, Appearance, Account, and Advanced. Replaced dead product-domain Docs and Feedback links with in-app search and local feedback. | Opened the real modal, selected Advanced and closed with Escape. Saved a feedback fixture through Electron IPC and read the resulting local file. |
| D | The detached history window and renderer now agree on expansion. Capsule accepts Enter and Space. | Opened and collapsed the real panel, created a conversation in SQLite and expanded the native capsule. |
| E | Local three-second Mic Check with a meter and local playback. Saved native microphone choice to SQLite. | Chromium reported three inputs. Changing the saved default kept the muted daemon off. No live speech was recorded by the automated run. |
| F | In-app provider setup, no unsupported connector badges, and removal of the unused external-link IPC bridge. | Gmail displayed setup requirements. The real Google Calendar endpoint returned its missing-client setup message without opening an external sign-in. |

## How to rerun

From apps/desktop, run npm run build:ui, then node scripts/run_real_workspace.cjs. The runner starts the shipped Electron main script and Python sidecar with a temporary userData directory, SQLite file and workspace on a fresh loopback port. It leaves the microphone daemon and tuned router off for the navigation pass. It never uses the existing MONDAY profile or a real service account.

To run the longer idle-color comparison, set MONDAY_VERIFY_COLOR_STABILITY=1 before running the same command. The runner captures before and after images for the 11 workspace tabs and compares sampled background/card pixels and computed text/token colors. The test is not a voice-state test. Proof is under docs/proof.

npm run check currently runs strict TypeScript. It does not yet include the requested lint and Vitest pipeline. The live suite uses Electron's own webContents controls rather than Playwright.

## Idle theme regression

The first long test did not reload the Apps catalog on the first dark-theme return. A second run passed the dark comparison and reproduced the reported Light-to-Dark flip. The renderer had dark pixels and computed styles while the isolated SQLite settings row still contained light. The old refresh batch could apply a previously fetched settings snapshot after the newer WebSocket event. Settings now load separately from the slow data batch and older timestamped snapshots are ignored. Workspace refreshes do not overlap, and Apps and Settings requests have bounded timeouts.

## Package

Unsigned NSIS build: apps/desktop/release/ui-rebuild-stable-20261218-191530/MONDAY Setup 0.1.0.exe

- Bytes: 84,199,696
- SHA-256: 4D1BA86816F64FB2C9DB167A8EAB3CF90EA33D811689DFDA5A6DF0CE5C359A1D

The installer was built but not installed over the existing app. Clean-Windows operation is unverified. The backend still depends on a usable Python environment. The package excludes backend runtime data.

## Remaining acceptance

- Several workspace pages still wrap existing layouts and components. Complete per-control coverage, architectural migration, local Inter, modal/theme proof for every state, and DPI and frame-time checks remain open.
- Keyboard shortcut capture, actual hold-to-talk, device playback, and the 20-command microphone-to-action benchmark were not exercised. This run does not establish a before/after speech speed improvement.
- In-app feedback saves locally. It does not upload screenshots, attach logs, or send to a destination. A configured support address or issue repository and explicit send behavior are still needed.
- The active renderer no longer contains external Help, Community, or Feedback launch links. Google Calendar authorization is the existing backend system-browser flow. Its provider account and client ID were deliberately absent from this navigation run. Other provider adapters and registrations remain open. See docs/CONNECTOR_STATUS.md.
- Keep the legacy archive until full acceptance. Do not use this installer as a clean-machine release candidate until the Python runtime and live voice path are checked.

## Final verification output

    PASS 33 page visits in real Electron with the Python sidecar
    PASS Apps loaded the real backend catalog on all visits
    PASS Mic Check renders, Chromium enumerated 3 input devices, and saved selection kept the daemon off
    PASS real Settings dialog, Advanced section and Escape
    PASS Gmail setup guidance and real Google Calendar missing-client response (no external sign-in)
    PASS real in-app documentation and feedback persisted to an isolated local file
    PASS native side-panel expansion, backend chat creation, collapse and capsule keyboard expansion
    PASS dark: 11 page color signatures stable after 120 seconds in real Electron
    PASS light: 11 page color signatures stable after 120 seconds in real Electron
    PASS auto: 11 page color signatures stable after 120 seconds in real Electron
    PASS native capsule expanded and resized in 33 ms from scripted Space (already running)
    PASS captured 11 real-page walkthrough frames targeting a 500 ms page cadence
    31 passed, 108 warnings in 90.29s (0:01:30)

The 33 ms observation covers a running capsule from a scripted keyboard event until the renderer and native bounds changed. It is a single warm observation, with no cold-start, microphone, speech-to-text or native frame-rate measurement. The 66 before/after theme screenshots cover idle workspace pages only. The 11-frame walkthrough covers workspace navigation and is not a continuous video.

The initial UI screenshots retain application-specific branding and colors. The current layout still differs from the references in connector card density, Settings control layout and legacy pages. Those areas and the Native Windows DPI checks were not accepted as complete.
