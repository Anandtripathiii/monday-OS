#!/usr/bin/env python3
"""Move the real Windows OS mouse cursor via Win32 SendInput (no synthetic DOM events)."""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import sys


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUT_UNION)]


def move_cursor_sendinput(x: int, y: int) -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    user32 = ctypes.windll.user32
    sw = max(1, int(user32.GetSystemMetrics(0)))
    sh = max(1, int(user32.GetSystemMetrics(1)))
    abs_x = int((int(x) * 65535) / max(1, sw - 1))
    abs_y = int((int(y) * 65535) / max(1, sh - 1))
    MOUSEEVENTF_MOVE = 0x0001
    MOUSEEVENTF_ABSOLUTE = 0x8000
    inp = _INPUT(
        type=0,
        u=_INPUT_UNION(mi=_MOUSEINPUT(dx=abs_x, dy=abs_y, mouseData=0, dwFlags=MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE, time=0, dwExtraInfo=0)),
    )
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--stdin":
        for line in sys.stdin:
            parts = line.strip().split()
            if len(parts) == 2:
                move_cursor_sendinput(int(parts[0]), int(parts[1]))
                sys.stdout.write("OK\n")
                sys.stdout.flush()
    else:
        move_cursor_sendinput(int(sys.argv[1]), int(sys.argv[2]))
