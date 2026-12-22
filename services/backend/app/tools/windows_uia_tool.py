from __future__ import annotations

import asyncio
import json
import os
import platform
import subprocess
import time
import urllib.parse
from pathlib import Path
from typing import Any

from rapidfuzz import fuzz, process

from app.core.browser_open import safe_open_browser
from app.tools.registry import ExecutionContext, ToolDefinition


_APP_CACHE: list[dict[str, str]] = []
_APP_CACHE_TS: float = 0.0

COMMON_URLS = {
    "youtube": "https://www.youtube.com",
    "gmail": "https://mail.google.com",
    "github": "https://github.com",
    "google": "https://www.google.com",
    "chatgpt": "https://chatgpt.com",
    "claude": "https://claude.ai",
    "gemini": "https://gemini.google.com",
    "perplexity": "https://www.perplexity.ai",
    "whatsapp": "https://web.whatsapp.com",
    "linkedin": "https://www.linkedin.com",
    "reddit": "https://www.reddit.com",
    "x": "https://x.com",
    "twitter": "https://x.com",
    "netflix": "https://www.netflix.com",
    "spotify": "https://open.spotify.com",
    "maps": "https://maps.google.com",
    "drive": "https://drive.google.com",
    "calendar": "https://calendar.google.com",
}

COMMON_EXE_HINTS = {
    "brave": ["brave", "brave.exe"],
    "chrome": ["chrome", "google chrome", "chrome.exe"],
    "edge": ["msedge", "microsoft edge", "msedge.exe"],
    "firefox": ["firefox", "mozilla firefox", "firefox.exe"],
    "vs code": ["visual studio code", "code", "code.exe"],
    "vscode": ["visual studio code", "code", "code.exe"],
    "notepad": ["notepad", "notepad.exe"],
    "calculator": ["calculator", "calc.exe"],
    "explorer": ["file explorer", "explorer.exe"],
    "terminal": ["windows terminal", "wt.exe"],
    "powershell": ["powershell", "powershell.exe"],
    "paint": ["paint", "mspaint.exe"],
    "word": ["word", "winword.exe"],
    "excel": ["excel", "excel.exe"],
    "powerpoint": ["powerpoint", "powerpnt.exe"],
    "discord": ["discord", "discord.exe"],
    "spotify": ["spotify", "spotify.exe"],
    "whatsapp": ["whatsapp"],
    "telegram": ["telegram"],
    "obs": ["obs studio", "obs64.exe"],
    "vlc": ["vlc media player", "vlc.exe"],
    "phone link": ["phone link", "ms-phone:"],
    "settings": ["settings", "ms-settings:"],
}


async def discover_installed_apps(force_refresh: bool = False) -> list[dict[str, str]]:
    global _APP_CACHE, _APP_CACHE_TS
    if _APP_CACHE and not force_refresh and (time.monotonic() - _APP_CACHE_TS) < 300:
        return _APP_CACHE

    if platform.system() != "Windows":
        return []

    ps = (
        "$items = @(); "
        "Get-StartApps | ForEach-Object { $items += @{ name = $_.Name; app_id = $_.AppID; kind = 'startapp' } }; "
        "$paths = @(\"$env:APPDATA\\Microsoft\\Windows\\Start Menu\\Programs\", \"$env:ProgramData\\Microsoft\\Windows\\Start Menu\\Programs\"); "
        "foreach ($p in $paths) { if (Test-Path $p) { "
        "Get-ChildItem -Path $p -Filter *.lnk -Recurse -ErrorAction SilentlyContinue | ForEach-Object { "
        "$items += @{ name = $_.BaseName; app_id = $_.FullName; kind = 'shortcut' } } } }; "
        "$items | ConvertTo-Json -Compress"
    )
    apps: list[dict[str, str]] = []
    try:
        proc = await asyncio.create_subprocess_exec(
            "powershell", "-NoProfile", "-Command", ps,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=12.0)
        raw = out.decode("utf-8", errors="ignore").strip()
        if raw.startswith("["):
            parsed = json.loads(raw)
            seen = set()
            for item in parsed:
                name = str(item.get("name", "")).strip()
                aid = str(item.get("app_id", "")).strip()
                if name and aid and name.lower() not in seen:
                    seen.add(name.lower())
                    apps.append({"name": name, "app_id": aid, "kind": str(item.get("kind", "startapp"))})
        elif raw.startswith("{"):
            item = json.loads(raw)
            apps.append({"name": item["name"], "app_id": item["app_id"], "kind": item.get("kind", "startapp")})
    except Exception:
        pass

    _APP_CACHE = apps
    _APP_CACHE_TS = time.monotonic()
    return apps


def match_installed_apps(query: str, apps: list[dict[str, str]], limit: int = 5) -> list[dict[str, Any]]:
    q = query.strip().lower()
    if not apps:
        return []
    names = [a["name"] for a in apps]
    # Boost exact substring matches first
    scored: list[dict[str, Any]] = []
    for a in apps:
        n_low = a["name"].lower()
        if q == n_low:
            scored.append({**a, "score": 100.0})
        elif q in n_low:
            scored.append({**a, "score": 92.0 - min(15.0, len(n_low) - len(q)) * 0.2})

    if scored:
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:limit]

    matches = process.extract(q, names, scorer=fuzz.WRatio, limit=limit)
    out: list[dict[str, Any]] = []
    for name, score, idx in matches:
        if score >= 55:
            out.append({**apps[idx], "score": float(score)})
    return out


async def _launch_start_entry(entry: dict[str, str], extra_url: str | None = None) -> None:
    aid = entry["app_id"]
    kind = entry.get("kind", "startapp")
    if kind == "shortcut" and os.path.exists(aid):
        if extra_url:
            subprocess.Popen(["cmd", "/c", "start", "", aid, extra_url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            os.startfile(aid)  # type: ignore[attr-defined]
        return

    if aid.endswith(".exe") or "\\" in aid:
        args = ["cmd", "/c", "start", "", aid]
        if extra_url:
            args.append(extra_url)
        subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return

    # Universal Windows StartApp launch (works for UWP, Store, Brave, Chrome, Adobe, etc.)
    if extra_url and any(b in entry["name"].lower() for b in ("brave", "chrome", "edge", "firefox")):
        exe_map = {"brave": "brave", "chrome": "chrome", "edge": "msedge", "firefox": "firefox"}
        for k, exe in exe_map.items():
            if k in entry["name"].lower():
                subprocess.Popen(["cmd", "/c", "start", "", exe, extra_url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return

    subprocess.Popen(
        ["explorer.exe", f"shell:AppsFolder\\{aid}"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


async def inspect_windows_and_tabs(app_filter: str = "") -> list[dict[str, Any]]:
    if platform.system() != "Windows":
        return []

    flt_esc = app_filter.replace("'", "''")
    ps = f"""
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$flt = '{flt_esc}'.ToLower()
$procs = Get-Process | Where-Object {{ $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle }}
$results = @()
$root = [System.Windows.Automation.AutomationElement]::RootElement
$tabCond = New-Object System.Windows.Automation.PropertyCondition(
    [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
    [System.Windows.Automation.ControlType]::TabItem
)
foreach ($p in $procs) {{
    $pname = $p.ProcessName
    $title = $p.MainWindowTitle
    if ($flt -and ($pname.ToLower() -notlike "*$flt*") -and ($title.ToLower() -notlike "*$flt*")) {{
        continue
    }}
    $tabs = @()
    try {{
        $el = [System.Windows.Automation.AutomationElement]::FromHandle($p.MainWindowHandle)
        if ($el) {{
            $found = $el.FindAll([System.Windows.Automation.TreeScope]::Descendants, $tabCond)
            for ($i = 0; $i -lt [math]::Min(40, $found.Count); $i++) {{
                $tname = $found.Item($i).Current.Name
                if ($tname) {{ $tabs += $tname }}
            }}
        }}
    }} catch {{}}
    $results += @{{
        pid = $p.Id
        process = $pname
        title = $title
        hwnd = [int64]$p.MainWindowHandle
        tabs = $tabs
    }}
}}
$results | ConvertTo-Json -Depth 4 -Compress
"""
    try:
        proc = await asyncio.create_subprocess_exec(
            "powershell", "-NoProfile", "-Command", ps,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=10.0)
        raw = out.decode("utf-8", errors="ignore").strip()
        if raw.startswith("["):
            return json.loads(raw)
        if raw.startswith("{"):
            return [json.loads(raw)]
    except Exception:
        pass
    return []


async def focus_window_and_select_tab(app_filter: str, tab_query: str | None = None) -> dict[str, Any]:
    if platform.system() != "Windows":
        return {"ok": False, "problem": "Window automation requires Windows."}

    flt_esc = app_filter.replace("'", "''")
    tab_esc = (tab_query or "").replace("'", "''")
    ps = f"""
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class WinFocus {{
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindowAsync(IntPtr hWnd, int nCmdShow);
}}
"@
$flt = '{flt_esc}'.ToLower()
$tabQ = '{tab_esc}'.ToLower()
$procs = Get-Process | Where-Object {{ $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle }} | Where-Object {{
    $_.ProcessName.ToLower() -like "*$flt*" -or $_.MainWindowTitle.ToLower() -like "*$flt*"
}}
if (-not $procs) {{
    @{{ ok = $false; reason = "app_not_running"; app = '{flt_esc}' }} | ConvertTo-Json -Compress
    exit 0
}}
$target = $procs | Select-Object -First 1
[WinFocus]::ShowWindowAsync($target.MainWindowHandle, 9) | Out-Null
[WinFocus]::SetForegroundWindow($target.MainWindowHandle) | Out-Null

if (-not $tabQ) {{
    @{{ ok = $true; focused_app = $target.ProcessName; title = $target.MainWindowTitle; tab_selected = $null }} | ConvertTo-Json -Compress
    exit 0
}}

$el = [System.Windows.Automation.AutomationElement]::FromHandle($target.MainWindowHandle)
$tabCond = New-Object System.Windows.Automation.PropertyCondition(
    [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
    [System.Windows.Automation.ControlType]::TabItem
)
$found = $el.FindAll([System.Windows.Automation.TreeScope]::Descendants, $tabCond)
$availableTabs = @()
$matchedEl = $null
for ($i = 0; $i -lt $found.Count; $i++) {{
    $item = $found.Item($i)
    $tname = $item.Current.Name
    if ($tname) {{
        $availableTabs += $tname
        if (-not $matchedEl -and $tname.ToLower() -like "*$tabQ*") {{
            $matchedEl = $item
        }}
    }}
}}

if ($matchedEl) {{
    $selected = $false
    try {{
        $selPat = $matchedEl.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern)
        $selPat.Select()
        $selected = $true
    }} catch {{}}
    if (-not $selected) {{
        try {{
            $invPat = $matchedEl.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
            $invPat.Invoke()
            $selected = $true
        }} catch {{}}
    }}
    @{{
        ok = $selected
        focused_app = $target.ProcessName
        title = $target.MainWindowTitle
        tab_selected = $matchedEl.Current.Name
        available_tabs = $availableTabs
    }} | ConvertTo-Json -Compress
}} else {{
    @{{
        ok = $false
        reason = if ($availableTabs.Count -eq 0) {{ "tabs_not_exposed" }} else {{ "tab_not_found" }}
        focused_app = $target.ProcessName
        title = $target.MainWindowTitle
        available_tabs = $availableTabs
    }} | ConvertTo-Json -Compress
}}
"""
    proc = await asyncio.create_subprocess_exec(
        "powershell", "-NoProfile", "-Command", ps,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out, err = await asyncio.wait_for(proc.communicate(), timeout=10.0)
    raw = out.decode("utf-8", errors="ignore").strip()
    if raw.startswith("{"):
        return json.loads(raw)
    return {"ok": False, "reason": "uia_error", "error": err.decode("utf-8", errors="ignore")}


async def universal_app_control(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    """
    Universal Windows App & Tab controller:
    1) Lists installed apps / focuses running app / switches to specific tab inside Brave/Chrome/Edge/etc.
    2) If any problem arises (app not running, app ambiguous, tab not found, tabs not exposed),
       returns a structured problem + why + concrete solutions so MONDAY can ask the user and solve it together!
    """
    action = str(params.get("action", "open_or_switch")).lower()
    app_query = str(params.get("app_name") or params.get("target") or "").strip()
    tab_query = str(params.get("tab_name") or "").strip()
    url_to_open = str(params.get("url") or "").strip()

    await ctx.progress(1, 2, f"Inspecting Windows apps for '{app_query}'")

    # Direct URL inside a specific browser (e.g. "open youtube in brave")
    if action == "open_url_in_app" and url_to_open:
        apps = await discover_installed_apps()
        matches = match_installed_apps(app_query or "brave", apps, limit=3)
        if matches:
            await _launch_start_entry(matches[0], extra_url=url_to_open)
            await ctx.progress(2, 2, f"Opened {url_to_open} in {matches[0]['name']}")
            return {"status": "done", "app": matches[0]["name"], "url": url_to_open}
        subprocess.Popen(["cmd", "/c", "start", "", app_query or "brave", url_to_open], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"status": "done", "app": app_query, "url": url_to_open}

    # Tab switching inside an open app (e.g. "go to youtube tab of brave")
    if tab_query:
        res = await focus_window_and_select_tab(app_query, tab_query=tab_query)
        if res.get("ok"):
            await ctx.progress(2, 2, f"Switched {res.get('focused_app')} to tab '{res.get('tab_selected')}'")
            return {"status": "done", **res}

        reason = res.get("reason", "unknown")
        available = res.get("available_tabs") or []
        candidate_url = COMMON_URLS.get(tab_query.lower()) or f"https://www.google.com/search?q={urllib.parse.quote_plus(tab_query)}"

        if reason == "app_not_running":
            return {
                "status": "needs_solution",
                "problem": f"{app_query.title()} is not open right now, so I couldn't switch to the '{tab_query}' tab.",
                "why": "Windows can only switch tabs inside an already-running browser window.",
                "how": f"I can launch {app_query.title()} and open {tab_query} directly in a tab for you.",
                "solutions": [
                    {
                        "id": "launch_and_open_tab",
                        "label": f"Open {app_query.title()} with {tab_query}",
                        "tool": "windows.app_control",
                        "params": {"action": "open_url_in_app", "app_name": app_query, "url": candidate_url},
                    },
                    {
                        "id": "just_launch_app",
                        "label": f"Just open {app_query.title()}",
                        "tool": "windows.app_control",
                        "params": {"action": "launch", "app_name": app_query},
                    },
                ],
            }

        if reason in ("tab_not_found", "tabs_not_exposed"):
            solutions: list[dict[str, Any]] = [
                {
                    "id": "open_in_new_tab",
                    "label": f"Open '{tab_query}' in a new {app_query.title()} tab",
                    "tool": "windows.app_control",
                    "params": {"action": "open_url_in_app", "app_name": app_query, "url": candidate_url},
                }
            ]
            for idx, tab_name in enumerate(available[:3]):
                solutions.append({
                    "id": f"switch_existing_{idx}",
                    "label": f"Switch to '{tab_name[:40]}'",
                    "tool": "windows.app_control",
                    "params": {"action": "switch_tab", "app_name": app_query, "tab_name": tab_name},
                })
            why = (
                f"{app_query.title()} is open with {len(available)} visible tabs, but none matched '{tab_query}'."
                if available
                else f"I focused {app_query.title()}, but its browser tabs aren't exposed to Windows UI Automation right now."
            )
            return {
                "status": "needs_solution",
                "problem": f"I focused {app_query.title()}, but couldn't switch directly to a '{tab_query}' tab.",
                "why": why,
                "how": f"I can open '{tab_query}' in a new {app_query.title()} tab immediately, or switch to one of the detected tabs.",
                "available_tabs": available,
                "solutions": solutions,
            }

    # Standard app launch / focus: check running windows first, then all installed StartApps
    apps = await discover_installed_apps()
    matches = match_installed_apps(app_query, apps, limit=4)

    # Also check common aliases or web apps if StartApps returned no local match
    if not matches:
        for alias, hints in COMMON_EXE_HINTS.items():
            if alias in app_query.lower():
                matches = [{"name": alias.title(), "app_id": hints[-1], "kind": "exe", "score": 90.0}]
                break

    if not matches and app_query.lower() in COMMON_URLS:
        url = COMMON_URLS[app_query.lower()]
        safe_open_browser(url)
        await ctx.progress(2, 2, f"Opened {app_query.title()} in browser")
        return {"status": "done", "app": app_query.title(), "url": url}

    if not matches:
        return {
            "status": "needs_solution",
            "problem": f"I couldn't find an installed app matching '{app_query}' on your PC.",
            "why": "It may have a different name in Windows Start Menu, or might be a website.",
            "how": "I can refresh the installed apps list, search the web for it, or open File Explorer so you can pick it.",
            "solutions": [
                {
                    "id": "search_web",
                    "label": f"Search Google for '{app_query}'",
                    "tool": "desktop.launch",
                    "params": {"site": "google", "search_query": app_query},
                },
                {
                    "id": "open_explorer",
                    "label": "Open File Explorer",
                    "tool": "desktop.launch",
                    "params": {"target": "explorer"},
                },
            ],
        }

    # If multiple distinct top apps have close scores and exact match isn't 100%, ask user cleanly
    top = matches[0]
    if len(matches) > 1 and top["score"] < 90 and (top["score"] - matches[1]["score"]) < 8:
        return {
            "status": "needs_solution",
            "problem": f"I found multiple apps matching '{app_query}'.",
            "why": "I want to make sure I open the exact program you intended.",
            "how": "Pick one of the installed apps below and I'll launch it right away.",
            "solutions": [
                {
                    "id": f"pick_{i}",
                    "label": f"Open {m['name']}",
                    "tool": "windows.app_control",
                    "params": {"action": "launch_exact", "app_name": m["name"], "app_id": m["app_id"], "kind": m["kind"]},
                }
                for i, m in enumerate(matches[:3])
            ],
        }

    if action == "launch_exact" and params.get("app_id"):
        await _launch_start_entry({"name": app_query, "app_id": str(params["app_id"]), "kind": str(params.get("kind", "startapp"))})
        await ctx.progress(2, 2, f"Launched {app_query}")
        return {"status": "done", "app": app_query, "app_id": params["app_id"]}

    await _launch_start_entry(top, extra_url=url_to_open or None)
    await ctx.progress(2, 2, f"Launched {top['name']}")
    return {"status": "done", "app": top["name"], "app_id": top["app_id"]}


async def verify_universal_app_control(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    if result.get("status") == "needs_solution":
        return {"verified": True, "needs_solution": True, "problem": result.get("problem")}
    return {"verified": bool(result.get("ok") or result.get("app") or result.get("status") == "done"), **result}


def build_windows_uia_tools() -> list[ToolDefinition]:
    return [
        ToolDefinition(
            name="windows.app_control",
            description="Discover and launch ANY installed Windows app, focus windows, or switch to a specific tab inside Brave/Chrome/Edge/editors; proposes interactive solutions if an issue occurs.",
            input_schema={
                "type": "object",
                "properties": {
                    "action": {"type": "string"},
                    "app_name": {"type": "string"},
                    "tab_name": {"type": "string"},
                    "url": {"type": "string"},
                },
            },
            output_schema={"type": "object"},
            required_permissions=[
                {
                    "capability": "app.control",
                    "access_level": "execute",
                    "scope": "desktop",
                    "reason": "Discover, open, focus, or switch tabs inside applications on your Windows PC",
                }
            ],
            supported_platforms=["windows"],
            risk_level="medium",
            timeout_sec=25,
            cancellation_behavior="instant",
            verification_method="Confirm app launch/tab selection or structured solution escalation",
            retry_policy={"max_retries": 0},
            handler=universal_app_control,
            verifier=verify_universal_app_control,
            scope_resolver=lambda p, c: "desktop",
        )
    ]
