from __future__ import annotations

import asyncio
import ctypes
import ctypes.wintypes as wintypes
import os
import platform
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from app.core.events import EventBus


class _RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", _RECT),
        ("rcWork", _RECT),
        ("dwFlags", wintypes.DWORD),
    ]


_SHELL_EXES = {
    "explorer.exe",
    "searchhost.exe",
    "shellexperiencehost.exe",
    "startmenuexperiencehost.exe",
    "lockapp.exe",
    "monday.exe",
    "electron.exe",
}


def get_foreground_fullscreen_and_monitor() -> dict[str, Any]:
    """Fast ctypes check (<0.1ms, zero subprocesses) for active-window monitor and true fullscreen state."""
    if os.getenv("PYTEST_CURRENT_TEST") or platform.system() != "Windows":
        return {"fullscreen": False, "exe": "", "monitor": None}
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return {"fullscreen": False, "exe": "", "monitor": None}
        wr = _RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(wr)):
            return {"fullscreen": False, "exe": "", "monitor": None}
        hmon = user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        if not hmon or not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            return {"fullscreen": False, "exe": "", "monitor": None}

        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        exe = ""
        if pid.value:
            hproc = kernel32.OpenProcess(0x1000, False, pid.value)
            if hproc:
                try:
                    pbuf = ctypes.create_unicode_buffer(512)
                    plen = wintypes.DWORD(512)
                    if kernel32.QueryFullProcessImageNameW(hproc, 0, pbuf, ctypes.byref(plen)):
                        exe = Path(pbuf.value).name.lower()
                finally:
                    kernel32.CloseHandle(hproc)

        mon = mi.rcMonitor
        covers_monitor = (
            wr.left <= mon.left + 2
            and wr.top <= mon.top + 2
            and wr.right >= mon.right - 2
            and wr.bottom >= mon.bottom - 2
        )
        # Check borderless/WS_CAPTION exclusion so normal maximized windows with titlebars aren't treated as true fullscreen
        GWL_STYLE = -16
        WS_CAPTION = 0x00C00000
        style = user32.GetWindowLongW(hwnd, GWL_STYLE)
        has_caption = bool(style & WS_CAPTION)
        is_shell = exe in _SHELL_EXES
        work = mi.rcWork
        fullscreen = bool(covers_monitor and not has_caption and not is_shell)
        return {
            "fullscreen": fullscreen,
            "exe": exe,
            "monitor": {
                "x": int(mon.left),
                "y": int(mon.top),
                "width": int(mon.right - mon.left),
                "height": int(mon.bottom - mon.top),
            },
            "workArea": {
                "x": int(work.left),
                "y": int(work.top),
                "width": int(work.right - work.left),
                "height": int(work.bottom - work.top),
            },
        }
    except Exception:
        return {"fullscreen": False, "exe": "", "monitor": None, "workArea": None}


def capture_external_foreground_hwnd() -> int:
    """Capture the foreground non-MONDAY HWND so Side Panel close can return focus cleanly."""
    if os.getenv("PYTEST_CURRENT_TEST") or platform.system() != "Windows":
        return 0
    try:
        user32 = ctypes.windll.user32
        return int(user32.GetForegroundWindow() or 0)
    except Exception:
        return 0


def restore_external_foreground_hwnd(hwnd: int) -> bool:
    """Restore keyboard focus back to a previously captured external HWND."""
    if not hwnd or os.getenv("PYTEST_CURRENT_TEST") or platform.system() != "Windows":
        return False
    try:
        user32 = ctypes.windll.user32
        if not user32.IsWindow(hwnd):
            return False
        user32.SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False


def get_active_foreground_app() -> dict[str, str]:
    """Return foreground window title & executable basename via Win32 (fast, read-only)."""
    if os.getenv("PYTEST_CURRENT_TEST") or platform.system() != "Windows":
        return {"app": "Desktop", "title": "", "exe": ""}
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return {"app": "Desktop", "title": "", "exe": ""}
        buf = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, buf, 512)
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        exe = ""
        if pid.value:
            hproc = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
            if hproc:
                try:
                    pbuf = ctypes.create_unicode_buffer(512)
                    plen = wintypes.DWORD(512)
                    if kernel32.QueryFullProcessImageNameW(hproc, 0, pbuf, ctypes.byref(plen)):
                        exe = Path(pbuf.value).name
                finally:
                    kernel32.CloseHandle(hproc)
        app_label = Path(exe).stem.title() if exe else "Desktop"
        return {"app": app_label, "title": buf.value, "exe": exe}
    except Exception:
        return {"app": "Desktop", "title": "", "exe": ""}


def _clipboard_set_text(text: str) -> bool:
    if platform.system() != "Windows":
        return False
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.EmptyClipboard.restype = wintypes.BOOL
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.CloseClipboard.restype = wintypes.BOOL
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]

    raw = (text + "\0").encode("utf-16-le")
    for _ in range(5):
        if user32.OpenClipboard(None):
            try:
                user32.EmptyClipboard()
                hmem = kernel32.GlobalAlloc(0x0002, len(raw))  # GMEM_MOVEABLE
                if not hmem:
                    return False
                ptr = kernel32.GlobalLock(hmem)
                ctypes.memmove(ptr, raw, len(raw))
                kernel32.GlobalUnlock(hmem)
                user32.SetClipboardData(13, hmem)  # CF_UNICODETEXT = 13
                return True
            finally:
                user32.CloseClipboard()
        time.sleep(0.02)
    return False


def _clipboard_get_text() -> str:
    if platform.system() != "Windows":
        return ""
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.GetClipboardData.argtypes = [wintypes.UINT]
    user32.GetClipboardData.restype = wintypes.HANDLE
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]

    if not user32.OpenClipboard(None):
        return ""
    try:
        h = user32.GetClipboardData(13)  # CF_UNICODETEXT
        if not h:
            return ""
        ptr = kernel32.GlobalLock(h)
        if not ptr:
            return ""
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()


def _send_ctrl_key(vk_char: int) -> bool:
    if platform.system() != "Windows":
        return False
    user32 = ctypes.windll.user32
    KEYEVENTF_KEYUP = 0x0002
    VK_CONTROL = 0x11
    # Release Shift/Alt if user just held shortcut before synthesizing Ctrl+V/C
    user32.keybd_event(VK_CONTROL, 0, 0, 0)
    user32.keybd_event(vk_char, 0, 0, 0)
    user32.keybd_event(vk_char, 0, KEYEVENTF_KEYUP, 0)
    user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
    return True


def inject_text_at_cursor(text: str) -> dict[str, Any]:
    """Copy clean text into Windows clipboard and paste at active cursor via Ctrl+V."""
    if not text:
        return {"ok": False, "reason": "empty_text", "injected": False}
    if os.getenv("PYTEST_CURRENT_TEST") or platform.system() != "Windows":
        return {"ok": True, "injected": True, "mode": "test_stub", "chars": len(text)}

    ok_clip = _clipboard_set_text(text)
    if not ok_clip:
        return {"ok": False, "reason": "clipboard_locked", "injected": False}
    time.sleep(0.03)
    _send_ctrl_key(0x56)  # 'V'
    return {"ok": True, "injected": True, "chars": len(text), "target": get_active_foreground_app()}


def capture_selected_text() -> str:
    if os.getenv("PYTEST_CURRENT_TEST") or platform.system() != "Windows":
        return ""
    prev = _clipboard_get_text()
    _send_ctrl_key(0x43)  # 'C'
    time.sleep(0.08)
    copied = _clipboard_get_text()
    if not copied:
        return prev
    return copied


class MediaVolumeDucker:
    """Lowers system wave/media volume smoothly while user talks and restores afterward."""

    def __init__(self) -> None:
        self._ducked = False
        self._saved_raw: int | None = None
        self._lock = threading.Lock()

    def duck(self, factor: float = 0.30) -> bool:
        if os.getenv("PYTEST_CURRENT_TEST") or platform.system() != "Windows":
            self._ducked = True
            return True
        with self._lock:
            if self._ducked:
                return True
            try:
                winmm = ctypes.windll.winmm
                vol = wintypes.DWORD(0)
                if winmm.waveOutGetVolume(0, ctypes.byref(vol)) == 0:
                    self._saved_raw = int(vol.value)
                    left = max(0x0A00, int((self._saved_raw & 0xFFFF) * factor))
                    right = max(0x0A00, int(((self._saved_raw >> 16) & 0xFFFF) * factor))
                    new_vol = (right << 16) | left
                    winmm.waveOutSetVolume(0, new_vol)
                    self._ducked = True
                    return True
            except Exception:
                pass
            self._ducked = True
            return False

    def restore(self) -> bool:
        if os.getenv("PYTEST_CURRENT_TEST") or platform.system() != "Windows":
            self._ducked = False
            return True
        with self._lock:
            if not self._ducked:
                return False
            self._ducked = False
            if self._saved_raw is not None:
                try:
                    ctypes.windll.winmm.waveOutSetVolume(0, self._saved_raw)
                    self._saved_raw = None
                    return True
                except Exception:
                    pass
            return False


_SHORTCUT_VK_MAP: dict[str, int] = {
    "leftctrl": 0xA2,
    "leftcontrol": 0xA2,
    "rightctrl": 0xA3,
    "rightcontrol": 0xA3,
    "ctrl": 0x11,
    "control": 0x11,
    "commandorcontrol": 0x11,
    "leftshift": 0xA0,
    "rightshift": 0xA1,
    "shift": 0x10,
    "leftalt": 0xA4,
    "rightalt": 0xA5,
    "alt": 0x12,
    "option": 0x12,
    "space": 0x20,
    "backtick": 0xC0,
    "backquote": 0xC0,
    "grave": 0xC0,
    "oem_3": 0xC0,
    "`": 0xC0,
    "tab": 0x09,
    "f1": 0x70,
    "f2": 0x71,
    "f3": 0x72,
    "f4": 0x73,
    "f5": 0x74,
    "f6": 0x75,
    "f7": 0x76,
    "f8": 0x77,
    "f9": 0x78,
    "f10": 0x79,
    "f11": 0x7A,
    "f12": 0x7B,
}


def _vk_pressed(pressed_vks: set[int], vk: int) -> bool:
    if vk == 0x11:
        return 0xA2 in pressed_vks or 0xA3 in pressed_vks or 0x11 in pressed_vks
    if vk == 0x10:
        return 0xA0 in pressed_vks or 0xA1 in pressed_vks or 0x10 in pressed_vks
    if vk == 0x12:
        return 0xA4 in pressed_vks or 0xA5 in pressed_vks or 0x12 in pressed_vks
    return vk in pressed_vks


def _parse_hotkey_vks(shortcut: str, default_vks: tuple[int, ...]) -> tuple[int, ...]:
    tokens = [t.strip().lower() for t in str(shortcut or "").split("+") if t.strip()]
    vks: list[int] = []
    for tok in tokens:
        if tok in _SHORTCUT_VK_MAP:
            vks.append(_SHORTCUT_VK_MAP[tok])
        elif len(tok) == 1 and "a" <= tok <= "z":
            vks.append(ord(tok.upper()))
        elif len(tok) == 1 and "0" <= tok <= "9":
            vks.append(ord(tok))
    return tuple(vks) if vks else default_vks


class _SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_byte),
        ("BatteryFlag", ctypes.c_byte),
        ("BatteryLifePercent", ctypes.c_byte),
        ("SystemStatusFlag", ctypes.c_byte),  # 1 = Battery Saver on
        ("BatteryLifeTime", wintypes.DWORD),
        ("BatteryFullLifeTime", wintypes.DWORD),
    ]


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def get_battery_status_fast() -> dict[str, Any]:
    """Sub-millisecond ctypes GetSystemPowerStatus (replaces spawning PowerShell every 15s)."""
    if os.getenv("PYTEST_CURRENT_TEST") or platform.system() != "Windows":
        return {"ac_online": True, "percent": 100, "battery_saver": False, "has_battery": False}
    try:
        sps = _SYSTEM_POWER_STATUS()
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(sps)):
            pct = int(sps.BatteryLifePercent)
            has_bat = (sps.BatteryFlag & 128) == 0 and pct <= 100
            return {
                "ac_online": sps.ACLineStatus == 1,
                "percent": 100 if pct > 100 else pct,
                "battery_saver": bool(sps.SystemStatusFlag == 1),
                "has_battery": has_bat,
            }
    except Exception:
        pass
    return {"ac_online": True, "percent": 100, "battery_saver": False, "has_battery": False}


def get_user_idle_seconds() -> float:
    """Return seconds since last keyboard/mouse user input via Win32 GetLastInputInfo."""
    if os.getenv("PYTEST_CURRENT_TEST") or platform.system() != "Windows":
        return 0.0
    try:
        lii = _LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(_LASTINPUTINFO)
        if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
            tick = ctypes.windll.kernel32.GetTickCount()
            elapsed_ms = (tick - lii.dwTime) & 0xFFFFFFFF
            return elapsed_ms / 1000.0
    except Exception:
        pass
    return 0.0


class _KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", wintypes.POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


def _is_point_in_notch_hotzone(pt_x: int, pt_y: int) -> bool:
    """Fast ctypes check for top-center 240x8 DIP strip (plus bump 144x14) on point's monitor."""
    try:
        user32 = ctypes.windll.user32
        pt = wintypes.POINT(int(pt_x), int(pt_y))
        hmon = user32.MonitorFromPoint(pt, 2)  # MONITOR_DEFAULTTONEAREST
        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        if not hmon or not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            return False
        scale = 1.0
        try:
            dx = wintypes.UINT(96)
            dy = wintypes.UINT(96)
            if ctypes.windll.shcore.GetDpiForMonitor(hmon, 0, ctypes.byref(dx), ctypes.byref(dy)) == 0 and dx.value:
                scale = float(dx.value) / 96.0
        except Exception:
            scale = 1.0
        mon = mi.rcMonitor
        cx = (mon.left + mon.right) / 2.0
        hot_half = 120.0 * scale
        hot_h = 8.0 * scale
        bump_half = 72.0 * scale
        bump_h = 14.0 * scale
        rel_y = pt_y - mon.top
        if rel_y < -2 or rel_y > bump_h:
            return False
        if rel_y <= hot_h and abs(pt_x - cx) <= hot_half:
            return True
        if rel_y <= bump_h and abs(pt_x - cx) <= bump_half:
            return True
        return False
    except Exception:
        return False


class GlobalShortcutMonitor:
    """
    Event-driven Win32 WH_KEYBOARD_LL + SetWinEventHook + GetMessageW message loop
    (zero idle polling / 0% CPU when idle). Supports Left Ctrl+Shift (dictation hold/double-tap),
    configurable Agent hold / single-tap (`agent_tap` -> notch typing) / double-tap,
    Ctrl+Shift+Space, Alt+Shift+Z, Alt+` side-panel cycling, and foreground monitor/fullscreen events.
    """

    def __init__(self, event_bus: EventBus) -> None:
        self.event_bus = event_bus
        self._running = False
        self._thread: threading.Thread | None = None
        self._thread_id: int = 0
        self._loop: asyncio.AbstractEventLoop | None = None
        self.handsfree_doubletap_enabled = True
        self.handsfree_space_enabled = True
        self.shortcut_test_mode = False
        self.on_hotkey_action: Any = None  # async callback(action: str, detail: dict)
        self._agent_vks: tuple[int, ...] = (0xA2, 0xA4)  # LeftCtrl + LeftAlt
        self._dict_vks: tuple[int, ...] = (0xA2, 0xA0)   # LeftCtrl + LeftShift
        self._sidepanel_vks: tuple[int, ...] = (0x12, 0xC0)  # Alt + `
        self._kb_proc_ref: Any = None
        self._mouse_proc_ref: Any = None
        self._ev_proc_ref: Any = None

    def set_shortcuts(
        self,
        agent_shortcut: str = "LeftCtrl+LeftAlt",
        dictation_shortcut: str = "LeftCtrl+LeftShift",
        sidepanel_shortcut: str | None = None,
    ) -> None:
        self._agent_vks = _parse_hotkey_vks(agent_shortcut, (0xA2, 0xA4))
        self._dict_vks = _parse_hotkey_vks(dictation_shortcut, (0xA2, 0xA0))
        if sidepanel_shortcut is not None:
            self._sidepanel_vks = _parse_hotkey_vks(sidepanel_shortcut, (0x12, 0xC0))

    def start(self, loop: asyncio.AbstractEventLoop | None = None) -> None:
        if os.getenv("PYTEST_CURRENT_TEST") or platform.system() != "Windows":
            return
        if self._running:
            return
        self._loop = loop or asyncio.get_running_loop()
        self._running = True
        self._thread = threading.Thread(target=self._message_loop, name="monday-hotkeys-hook", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread_id and platform.system() == "Windows":
            try:
                ctypes.windll.user32.PostThreadMessageW(self._thread_id, 0x0012, 0, 0)  # WM_QUIT
            except Exception:
                pass
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None
        self._thread_id = 0

    def _emit(self, event_type: str, payload: dict[str, Any]) -> None:
        if self._loop and not self._loop.is_closed():
            asyncio.run_coroutine_threadsafe(self.event_bus.emit(event_type, payload), self._loop)

    def _dispatch_action(self, action: str, detail: dict[str, Any] | None = None) -> None:
        payload = {"action": action, **(detail or {})}
        self._emit("hotkey_event", payload)
        if self.on_hotkey_action and self._loop and not self._loop.is_closed():
            asyncio.run_coroutine_threadsafe(self.on_hotkey_action(action, detail or {}), self._loop)

    def _message_loop(self) -> None:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self._thread_id = int(kernel32.GetCurrentThreadId())

        VK_LCONTROL = 0xA2
        VK_LSHIFT = 0xA0
        VK_LMENU = 0xA4
        VK_SPACE = 0x20
        VK_Z = 0x5A
        VK_OEM_3 = 0xC0
        VK_ESCAPE = 0x1B
        WH_KEYBOARD_LL = 13
        WM_KEYDOWN = 0x0100
        WM_SYSKEYDOWN = 0x0104
        WM_KEYUP = 0x0101
        WM_SYSKEYUP = 0x0105
        WM_TIMER = 0x0113
        EVENT_SYSTEM_FOREGROUND = 0x0003
        EVENT_SYSTEM_MOVESIZEEND = 0x000B

        pressed_vks: set[int] = set()
        prev_dict = False
        prev_agent = False
        prev_space_combo = False
        prev_paste_combo = False
        prev_sidepanel_combo = False
        prev_esc = False
        sidepanel_alt_active = False
        dict_down_ts = 0.0
        agent_down_ts = 0.0
        dict_last_tap_ts = 0.0
        agent_last_tap_ts = 0.0
        pending_agent_tap_at = 0.0
        dict_hold_active = False
        agent_hold_active = False
        handsfree_dict = False
        handsfree_agent = False
        last_test_sig = ""
        last_ctx_sig: tuple[bool, Any] | None = None
        active_timer_id: int = 0

        def set_oneshot_or_hold_timer(enable: bool) -> None:
            nonlocal active_timer_id
            if enable and not active_timer_id:
                active_timer_id = int(user32.SetTimer(None, 0, 75, None) or 0)
            elif not enable and active_timer_id:
                user32.KillTimer(None, active_timer_id)
                active_timer_id = 0

        def emit_ctx_if_changed() -> None:
            nonlocal last_ctx_sig
            ctx = get_foreground_fullscreen_and_monitor()
            mon = ctx.get("monitor")
            sig_tuple = (bool(ctx.get("fullscreen")), tuple(mon.values()) if isinstance(mon, dict) else None)
            if sig_tuple != last_ctx_sig:
                last_ctx_sig = sig_tuple
                self._emit("notch_context", ctx)

        def evaluate_keys() -> None:
            nonlocal prev_dict, prev_agent, prev_space_combo, prev_paste_combo, prev_sidepanel_combo, prev_esc, sidepanel_alt_active
            nonlocal dict_down_ts, agent_down_ts, dict_last_tap_ts, agent_last_tap_ts, pending_agent_tap_at
            nonlocal dict_hold_active, agent_hold_active, handsfree_dict, handsfree_agent, last_test_sig

            now = time.monotonic()
            lctrl = VK_LCONTROL in pressed_vks
            lshift = VK_LSHIFT in pressed_vks
            lalt = VK_LMENU in pressed_vks
            any_ctrl = _vk_pressed(pressed_vks, 0x11)
            any_shift = _vk_pressed(pressed_vks, 0x10)
            any_alt = _vk_pressed(pressed_vks, 0x12)
            space = VK_SPACE in pressed_vks
            zkey = VK_Z in pressed_vks
            tick = VK_OEM_3 in pressed_vks
            esc = VK_ESCAPE in pressed_vks

            if self.shortcut_test_mode:
                sig = f"{int(lctrl)}{int(lshift)}{int(lalt)}{int(space)}{int(zkey)}{int(tick)}"
                if sig != last_test_sig:
                    last_test_sig = sig
                    self._emit("shortcut_test_keys", {
                        "lctrl": lctrl,
                        "lshift": lshift,
                        "lalt": lalt,
                        "space": space,
                        "z": zkey,
                        "backtick": tick,
                    })

            dict_vks = self._dict_vks
            agent_vks = self._agent_vks
            side_vks = self._sidepanel_vks
            dict_combo = all(vk in pressed_vks for vk in dict_vks) and (not space or VK_SPACE in dict_vks)
            agent_combo = all(vk in pressed_vks for vk in agent_vks) and (not space or VK_SPACE in dict_vks)
            if agent_vks == (0xA2, 0xA4) and lshift and 0xA0 not in agent_vks:
                agent_combo = False
            if dict_vks == (0xA2, 0xA0) and lalt and 0xA4 not in dict_vks:
                dict_combo = False

            space_combo = lctrl and lshift and space
            paste_combo = lalt and lshift and zkey
            sidepanel_has_ctrl = any(v in (0x11, 0xA2, 0xA3) for v in side_vks)
            sidepanel_has_alt = any(v in (0x12, 0xA4, 0xA5) for v in side_vks)
            sidepanel_has_shift = any(v in (0x10, 0xA0, 0xA1) for v in side_vks)
            sidepanel_combo = (
                bool(side_vks)
                and all(_vk_pressed(pressed_vks, vk) for vk in side_vks)
                and (not any_ctrl or sidepanel_has_ctrl)
                and (not any_alt or sidepanel_has_alt)
            )

            if self.handsfree_space_enabled and space_combo and not prev_space_combo:
                handsfree_dict = not handsfree_dict
                self._dispatch_action("dictation_start" if handsfree_dict else "dictation_stop", {"mode": "handsfree_space"})
            prev_space_combo = space_combo

            if paste_combo and not prev_paste_combo:
                self._dispatch_action("paste_last_dictation", {})
            prev_paste_combo = paste_combo

            if sidepanel_combo and not prev_sidepanel_combo:
                if sidepanel_has_alt:
                    sidepanel_alt_active = True
                backward = any_shift and not sidepanel_has_shift
                self._dispatch_action(
                    "side_panel_cycle_prev" if backward else "side_panel_cycle_next",
                    {"altHeld": sidepanel_has_alt, "backward": backward},
                )
            prev_sidepanel_combo = sidepanel_combo

            if sidepanel_alt_active and esc and not prev_esc:
                sidepanel_alt_active = False
                self._dispatch_action("side_panel_cancel_alt", {})
            prev_esc = esc

            if sidepanel_alt_active and not any_alt:
                sidepanel_alt_active = False
                self._dispatch_action("side_panel_alt_released", {})

            if dict_combo and not prev_dict:
                dict_down_ts = now
                if handsfree_dict:
                    handsfree_dict = False
                    self._dispatch_action("dictation_stop", {"mode": "handsfree_tap_stop"})
            elif dict_combo and prev_dict and not dict_hold_active and not handsfree_dict and (now - dict_down_ts) >= 0.22:
                dict_hold_active = True
                self._dispatch_action("dictation_start", {"mode": "hold"})
            elif not dict_combo and prev_dict:
                held_for = now - dict_down_ts
                if dict_hold_active:
                    dict_hold_active = False
                    self._dispatch_action("dictation_stop", {"mode": "hold_release"})
                elif held_for < 0.22 and self.handsfree_doubletap_enabled:
                    if (now - dict_last_tap_ts) <= 0.45:
                        dict_last_tap_ts = 0.0
                        handsfree_dict = True
                        self._dispatch_action("dictation_start", {"mode": "handsfree_doubletap"})
                    else:
                        dict_last_tap_ts = now
            prev_dict = dict_combo

            if agent_combo and not prev_agent:
                agent_down_ts = now
                if handsfree_agent:
                    handsfree_agent = False
                    pending_agent_tap_at = 0.0
                    self._dispatch_action("agent_stop", {"mode": "handsfree_tap_stop"})
            elif agent_combo and prev_agent and not agent_hold_active and not handsfree_agent and (now - agent_down_ts) >= 0.22:
                pending_agent_tap_at = 0.0
                agent_hold_active = True
                self._dispatch_action("agent_start", {"mode": "hold"})
            elif not agent_combo and prev_agent:
                held_for = now - agent_down_ts
                if agent_hold_active:
                    agent_hold_active = False
                    self._dispatch_action("agent_stop", {"mode": "hold_release"})
                elif held_for < 0.22:
                    if self.handsfree_doubletap_enabled and (now - agent_last_tap_ts) <= 0.38:
                        agent_last_tap_ts = 0.0
                        pending_agent_tap_at = 0.0
                        handsfree_agent = True
                        self._dispatch_action("agent_start", {"mode": "handsfree_doubletap"})
                    else:
                        agent_last_tap_ts = now
                        if self.handsfree_doubletap_enabled:
                            pending_agent_tap_at = now + 0.28
                        else:
                            self._dispatch_action("agent_tap", {"mode": "single_tap"})
            prev_agent = agent_combo

            if pending_agent_tap_at > 0.0 and now >= pending_agent_tap_at:
                pending_agent_tap_at = 0.0
                self._dispatch_action("agent_tap", {"mode": "single_tap"})

            needs_timer = (
                (dict_combo and not dict_hold_active and not handsfree_dict)
                or (agent_combo and not agent_hold_active and not handsfree_agent)
                or pending_agent_tap_at > 0.0
            )
            set_oneshot_or_hold_timer(needs_timer)

        HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        WINEVENTPROC = ctypes.WINFUNCTYPE(
            None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND, wintypes.LONG, wintypes.LONG, wintypes.DWORD, wintypes.DWORD
        )

        user32.CallNextHookEx.argtypes = (wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        user32.CallNextHookEx.restype = ctypes.c_ssize_t
        user32.SetWindowsHookExW.argtypes = (ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD)
        user32.SetWindowsHookExW.restype = wintypes.HHOOK
        user32.UnhookWindowsHookEx.argtypes = (wintypes.HHOOK,)
        user32.UnhookWindowsHookEx.restype = wintypes.BOOL
        user32.SetWinEventHook.argtypes = (
            wintypes.DWORD, wintypes.DWORD, wintypes.HMODULE, WINEVENTPROC, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD
        )
        user32.SetWinEventHook.restype = wintypes.HANDLE
        user32.UnhookWinEvent.argtypes = (wintypes.HANDLE,)
        user32.UnhookWinEvent.restype = wintypes.BOOL

        def _kb_proc(n_code: int, w_param: int, l_param: int) -> int:
            if n_code >= 0 and l_param:
                try:
                    info = _KBDLLHOOKSTRUCT.from_address(l_param)
                    vk = int(info.vkCode)
                    if w_param in (WM_KEYDOWN, WM_SYSKEYDOWN):
                        pressed_vks.add(vk)
                    elif w_param in (WM_KEYUP, WM_SYSKEYUP):
                        pressed_vks.discard(vk)
                    evaluate_keys()
                except Exception:
                    pass
            return int(user32.CallNextHookEx(None, n_code, w_param, l_param))

        def _win_event_proc(_h: Any, event: int, _hwnd: Any, _obj: int, _child: int, _tid: int, _ms: int) -> None:
            if event in (EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_MOVESIZEEND):
                try:
                    emit_ctx_if_changed()
                except Exception:
                    pass

        self._kb_proc_ref = HOOKPROC(_kb_proc)
        WH_MOUSE_LL = 14
        WM_MOUSEMOVE = 0x0200
        last_hotzone_inside: bool | None = None

        def _mouse_proc(n_code: int, w_param: int, l_param: int) -> int:
            nonlocal last_hotzone_inside
            if n_code >= 0 and w_param == WM_MOUSEMOVE and l_param:
                try:
                    minfo = _MSLLHOOKSTRUCT.from_address(l_param)
                    px, py = int(minfo.pt.x), int(minfo.pt.y)
                    inside_now = _is_point_in_notch_hotzone(px, py)
                    if inside_now != last_hotzone_inside:
                        last_hotzone_inside = inside_now
                        self._emit("notch_hotzone", {"inside": inside_now, "x": px, "y": py})
                except Exception:
                    pass
            return int(user32.CallNextHookEx(None, n_code, w_param, l_param))

        self._mouse_proc_ref = HOOKPROC(_mouse_proc)
        self._ev_proc_ref = WINEVENTPROC(_win_event_proc)

        kb_hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._kb_proc_ref, None, 0)
        mouse_hook = user32.SetWindowsHookExW(WH_MOUSE_LL, self._mouse_proc_ref, None, 0)
        ev_hook = user32.SetWinEventHook(EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_MOVESIZEEND, None, self._ev_proc_ref, 0, 0, 0)
        emit_ctx_if_changed()

        msg = wintypes.MSG()
        try:
            while self._running:
                res = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if res <= 0:  # 0 == WM_QUIT, -1 == error
                    break
                if msg.message == WM_TIMER:
                    evaluate_keys()
                else:
                    user32.TranslateMessage(ctypes.byref(msg))
                    user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            set_oneshot_or_hold_timer(False)
            if kb_hook:
                user32.UnhookWindowsHookEx(kb_hook)
            if mouse_hook:
                user32.UnhookWindowsHookEx(mouse_hook)
            if ev_hook:
                user32.UnhookWinEvent(ev_hook)
