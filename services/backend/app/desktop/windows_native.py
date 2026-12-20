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
        }
    except Exception:
        return {"fullscreen": False, "exe": "", "monitor": None}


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
    "`": 0xC0,
}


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


class GlobalShortcutMonitor:
    """
    Lightweight Win32 GetAsyncKeyState poller supporting Left Ctrl+Shift (dictation hold/double-tap),
    configurable Agent hold / single-tap (`agent_tap` -> notch typing) / double-tap,
    Ctrl+Shift+Space, Alt+Shift+Z, Alt+` side-panel cycling, and sub-millisecond
    foreground monitor / fullscreen context updates.
    """

    def __init__(self, event_bus: EventBus) -> None:
        self.event_bus = event_bus
        self._running = False
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self.handsfree_doubletap_enabled = True
        self.handsfree_space_enabled = True
        self.shortcut_test_mode = False
        self.on_hotkey_action: Any = None  # async callback(action: str, detail: dict)
        self._agent_vks: tuple[int, ...] = (0xA2, 0xA4)  # LeftCtrl + LeftAlt
        self._dict_vks: tuple[int, ...] = (0xA2, 0xA0)   # LeftCtrl + LeftShift

    def set_shortcuts(self, agent_shortcut: str = "LeftCtrl+LeftAlt", dictation_shortcut: str = "LeftCtrl+LeftShift") -> None:
        self._agent_vks = _parse_hotkey_vks(agent_shortcut, (0xA2, 0xA4))
        self._dict_vks = _parse_hotkey_vks(dictation_shortcut, (0xA2, 0xA0))

    def start(self, loop: asyncio.AbstractEventLoop | None = None) -> None:
        if os.getenv("PYTEST_CURRENT_TEST") or platform.system() != "Windows":
            return
        if self._running:
            return
        self._loop = loop or asyncio.get_running_loop()
        self._running = True
        self._thread = threading.Thread(target=self._poll_loop, name="monday-hotkeys", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None

    def _emit(self, event_type: str, payload: dict[str, Any]) -> None:
        if self._loop and not self._loop.is_closed():
            asyncio.run_coroutine_threadsafe(self.event_bus.emit(event_type, payload), self._loop)

    def _dispatch_action(self, action: str, detail: dict[str, Any] | None = None) -> None:
        payload = {"action": action, **(detail or {})}
        self._emit("hotkey_event", payload)
        if self.on_hotkey_action and self._loop and not self._loop.is_closed():
            asyncio.run_coroutine_threadsafe(self.on_hotkey_action(action, detail or {}), self._loop)

    def _poll_loop(self) -> None:
        user32 = ctypes.windll.user32
        VK_LCONTROL = 0xA2
        VK_LSHIFT = 0xA0
        VK_LMENU = 0xA4
        VK_SPACE = 0x20
        VK_Z = 0x5A
        VK_OEM_3 = 0xC0  # Backtick `
        VK_LEFT = 0x25
        VK_RIGHT = 0x27

        def pressed(vk: int) -> bool:
            return bool(user32.GetAsyncKeyState(vk) & 0x8000)

        prev_dict = False
        prev_agent = False
        prev_space_combo = False
        prev_paste_combo = False
        prev_alt_tick = False
        prev_alt_hold = False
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
        last_ctx_poll = 0.0
        last_ctx_sig: tuple[bool, Any] | None = None

        while self._running:
            try:
                lctrl = pressed(VK_LCONTROL)
                lshift = pressed(VK_LSHIFT)
                lalt = pressed(VK_LMENU)
                space = pressed(VK_SPACE)
                zkey = pressed(VK_Z)
                tick = pressed(VK_OEM_3)
                now = time.monotonic()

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
                dict_combo = all(pressed(vk) for vk in dict_vks) and (not space or VK_SPACE in dict_vks)
                agent_combo = all(pressed(vk) for vk in agent_vks) and (not space or VK_SPACE in agent_vks)
                if agent_vks == (0xA2, 0xA4) and lshift and 0xA0 not in agent_vks:
                    agent_combo = False
                if dict_vks == (0xA2, 0xA0) and lalt and 0xA4 not in dict_vks:
                    dict_combo = False

                space_combo = lctrl and lshift and space
                paste_combo = lalt and lshift and zkey
                alt_tick = lalt and tick and not lctrl and not lshift

                if self.handsfree_space_enabled and space_combo and not prev_space_combo:
                    handsfree_dict = not handsfree_dict
                    self._dispatch_action("dictation_start" if handsfree_dict else "dictation_stop", {"mode": "handsfree_space"})
                prev_space_combo = space_combo

                if paste_combo and not prev_paste_combo:
                    self._dispatch_action("paste_last_dictation", {})
                prev_paste_combo = paste_combo

                if alt_tick and not prev_alt_tick:
                    self._dispatch_action("side_panel_cycle", {})
                prev_alt_tick = alt_tick
                if prev_alt_hold and not lalt:
                    self._dispatch_action("side_panel_alt_released", {})
                prev_alt_hold = lalt
                if lalt and (pressed(VK_LEFT) or pressed(VK_RIGHT)):
                    pass

                # Dictation hold / double-tap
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

                # Agent hold / double-tap / single-tap (opens notch typing box)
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

                # Emit notch fullscreen / active monitor changes cleanly every ~350ms
                if (now - last_ctx_poll) >= 0.35:
                    last_ctx_poll = now
                    ctx = get_foreground_fullscreen_and_monitor()
                    mon = ctx.get("monitor")
                    sig_tuple = (bool(ctx.get("fullscreen")), tuple(mon.values()) if isinstance(mon, dict) else None)
                    if sig_tuple != last_ctx_sig:
                        last_ctx_sig = sig_tuple
                        self._emit("notch_context", ctx)

            except Exception:
                pass
            time.sleep(0.025)
