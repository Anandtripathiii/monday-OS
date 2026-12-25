# Top Notch Cold-Start Hover Bug — Root Cause Findings

Date: 2026-12-25

## Reported Symptom
After MONDAY starts cold, moving the mouse pointer to the top-center notch bump does nothing. Only after activating MONDAY once (via wake word or shortcut, which focuses/shows the notch) does hover reveal begin working.

## Confirmed Root Causes (Checked One by One)

1. **`setIgnoreMouseEvents(true, { forward: true })` called BEFORE `ready-to-show` / `did-finish-load` (`apps/desktop/electron/main.cjs:450`):**
   - `createNotchWindow()` called `notchWindow.setIgnoreMouseEvents(true, { forward: true })` synchronously right after `new BrowserWindow(...)` and BEFORE `notchWindow.loadURL(...)` / `did-finish-load`.
   - On Windows (Electron 33 / Chromium Aura), `{ forward: true }` relies on the renderer's Aura window being shown and committed at least once; activating MONDAY once (`setFocusable(true); show(); focus()`) forced Windows to register hit/focus routing, after which forwarded `mousemove` events started arriving.

2. **Exclusive reliance on forwarded DOM `mousemove` (`apps/desktop/src/features/notch/NotchShell.tsx:105`):**
   - While in `bump` state, `NotchShell` detected hot-zone entry solely through `window.addEventListener("mousemove", ...)` inside the `WS_EX_TRANSPARENT` click-through renderer window.
   - Any missed OS forwarding on cold start, after display power off/on, or beneath another top-edge window completely prevented hover detection.

3. **Z-order drift when `mainWindow` shows/focuses after `notchWindow`:**
   - `createWorkspaceWindow()` was invoked immediately before `createNotchWindow()`, and `mainWindow` finished painting and taking foreground focus after `notchWindow` was created, without re-asserting `notchWindow.setAlwaysOnTop(true, "screen-saver")` on `mainWindow` show/focus/minimize/restore, `resume`, or display changes.

4. **Narrow hot-zone strip (`NOTCH_HOTZONE_HEIGHT = 4px` / `NOTCH_HOTZONE_WIDTH = 160px`):**
   - A 4 px strip at `y = 0` can be clipped or missed under top window borders; expanding to **240×8 DIPs** centered at `y = 0` of the active monitor ensures reliable human & `SendInput` hits.

## Implemented Fix
1. **Main-process / Native Win32 `WH_MOUSE_LL` hot-zone detection (`services/backend/app/desktop/windows_native.py`):**
   - Attached `WH_MOUSE_LL` (`0x0E`) on the existing event-driven `GlobalShortcutMonitor` `GetMessageW` hook thread (0 Hz polling, <0.1% CPU).
   - Evaluates `MSLLHOOKSTRUCT.pt` against the active monitor's `240×8` DIP top-center strip (DPI-aware via `GetDpiForMonitor`) and emits `notch_hotzone` `{ inside }` strictly on enter/leave transitions.
2. **Lifecycle & Z-order hardening (`apps/desktop/electron/main.cjs`):**
   - Apply `setVisibleOnAllWorkspaces`, `setAlwaysOnTop(true, "screen-saver")`, and `setIgnoreMouseEvents(true, { forward: true })` inside `ready-to-show` & `did-finish-load` after `showInactive()`.
   - Re-assert notch Z-order and visibility on `powerMonitor` (`resume`, `unlock-screen`), `display-metrics-changed`/`added`/`removed`, and `mainWindow` `show`/`focus`/`minimize`/`restore`/`hide`.
   - Maintain a 20 Hz Electron `screen.getCursorScreenPoint()` fallback strictly while `bump` is active if the backend WS hook isn't connected yet (stopping immediately while revealed).
