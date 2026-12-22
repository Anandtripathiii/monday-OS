from __future__ import annotations

import os
import webbrowser


def safe_open_browser(url: str) -> bool:
    """Open URL in the system browser unless suppressed for background tests."""
    if os.getenv("PYTEST_CURRENT_TEST") or os.getenv("MONDAY_DISABLE_BROWSER_OPEN") == "1":
        return False
    return bool(webbrowser.open(url))
