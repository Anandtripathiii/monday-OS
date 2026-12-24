from __future__ import annotations

import asyncio
import json
import os
import platform
import re
import subprocess
import time
import urllib.parse
import webbrowser
from typing import Any

from rapidfuzz import fuzz

from app.core.browser_open import safe_open_browser
from app.tools.registry import ExecutionContext, ToolDefinition


_APP_CACHE: list[dict[str, Any]] = []
_APP_CACHE_TS: float = 0.0

_NOISE_NAME_RE = re.compile(
    r"\b(?:uninstall|setup|installer|updater|update\s+tool|redistributable|runtime|"
    r"sdk|driver|framework|vulkan|directx|visual\s+c\+\+|documentation|readme|"
    r"release\s+notes|manual|license|eula|user\s+guide|website|web\s+page|"
    r"defragment|diagnostics|troubleshoot|help\s+center|address\s+book)\b",
    re.IGNORECASE,
)
_QUERY_FILLER_RE = re.compile(
    r"\b(?:app|application|window|program|software|desktop|gaming|client|browser|tab)\b",
    re.IGNORECASE,
)
_PROTECTED_PROCESSES = {
    "monday", "electron", "python", "pythonw", "uvicorn", "explorer",
    "dwm", "csrss", "wininit", "lsass", "svchost", "services", "smss",
    "system", "idle", "sihost", "ctfmon", "fontdrvhost", "winlogon",
    "taskmgr", "applicationframehost", "shellexperiencehost", "startmenuexperiencehost",
}


_NON_APP_HINT_RE = re.compile(
    r"\b(?:course|sem|semester|syllabus|lecture|tutorial|notes|exam|question|paper|"
    r"how\s+to|what\s+is|who\s+is|where\s+is|why\s+|meaning|lyrics|definition|pdf|ppt|video|song)\b",
    re.IGNORECASE,
)


def looks_like_non_app_query(app_name: str) -> bool:
    clean = re.sub(r"\s+", " ", (app_name or "").strip())
    words = [w for w in clean.split(" ") if w]
    if len(words) >= 4:
        return True
    if len(words) >= 2 and _NON_APP_HINT_RE.search(clean):
        return True
    return False


def _is_noise_entry(name: str, app_id: str, kind: str) -> bool:
    if not name or not app_id:
        return True
    if kind == "installed_dir":
        return True
    if _NOISE_NAME_RE.search(name):
        return True
    low_aid = app_id.lower()
    if any(x in low_aid for x in ("unins0", "uninstall", "msiexec", ".chm", ".url", ".txt", "dfrgui", "wabmig", "wab.exe")):
        return True
    # Filter overly technical runtime package names like "Microsoft.VCLibs..."
    if name.startswith("Microsoft.") and len(name.split(".")) >= 3:
        return True
    return False


def _normalize_app_query(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
    cleaned = _QUERY_FILLER_RE.sub(" ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


async def discover_all_apps(force_refresh: bool = False, db: Any = None) -> list[dict[str, Any]]:
    """Dynamically discover ALL launchable installed & running apps on Windows (StartApps, Start Menu .lnk, App Paths, Running Processes)."""
    global _APP_CACHE, _APP_CACHE_TS
    if _APP_CACHE and not force_refresh and (time.monotonic() - _APP_CACHE_TS) < 300:
        return _APP_CACHE

    if platform.system() != "Windows":
        return []

    ps = r"""
$items = @()
$runningSet = @{}
Get-Process | Where-Object { $_.MainWindowHandle -ne 0 } | ForEach-Object {
    $runningSet[$_.ProcessName.ToLower()] = $true
}
$menuPaths = @("$env:APPDATA\Microsoft\Windows\Start Menu\Programs", "$env:ProgramData\Microsoft\Windows\Start Menu\Programs")
foreach ($p in $menuPaths) {
    if (Test-Path $p) {
        Get-ChildItem -Path $p -Filter *.lnk -Recurse -ErrorAction SilentlyContinue | ForEach-Object {
            $items += @{ name = $_.BaseName; app_id = $_.FullName; kind = 'shortcut'; publisher = ''; version = ''; install_location = $_.DirectoryName }
        }
    }
}
Get-StartApps | ForEach-Object {
    $items += @{ name = $_.Name; app_id = $_.AppID; kind = 'startapp'; publisher = ''; version = ''; install_location = '' }
}
$regPaths = @(
    "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\*",
    "HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\*"
)
foreach ($rp in $regPaths) {
    Get-ItemProperty -Path $rp -ErrorAction SilentlyContinue | ForEach-Object {
        $exePath = $_.'(default)'
        if ($exePath) {
            $cleanExe = ($exePath -replace '"','').Trim()
            if ($cleanExe -and (Test-Path $cleanExe)) {
                $base = [System.IO.Path]::GetFileNameWithoutExtension($cleanExe)
                if ($base) { $items += @{ name = $base; app_id = $cleanExe; kind = 'app_path'; publisher = ''; version = ''; install_location = (Split-Path $cleanExe -Parent) } }
            }
        }
    }
}
@{ running = @($runningSet.Keys); apps = $items } | ConvertTo-Json -Depth 4 -Compress
"""
    apps: list[dict[str, Any]] = []
    try:
        proc = await asyncio.create_subprocess_exec(
            "powershell", "-NoProfile", "-Command", ps,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=15.0)
        raw = out.decode("utf-8", errors="ignore").strip()
        payload = json.loads(raw) if raw.startswith("{") else {}
        running_keys = {str(r).lower() for r in (payload.get("running") or [])}
        parsed = payload.get("apps") or []
        seen: set[str] = set()
        for item in parsed:
            name = str(item.get("name", "")).strip()
            aid = str(item.get("app_id", "")).strip()
            kind = str(item.get("kind", "startapp"))
            if _is_noise_entry(name, aid, kind):
                continue
            key = name.lower()
            if key not in seen:
                seen.add(key)
                is_running = any(rk in key or rk in aid.lower() for rk in running_keys if len(rk) >= 3)
                apps.append({
                    "name": name,
                    "app_id": aid,
                    "kind": kind,
                    "publisher": str(item.get("publisher", "")),
                    "version": str(item.get("version", "")),
                    "install_location": str(item.get("install_location", "")),
                    "running": is_running,
                    "capability_status": "discovered",
                })
    except Exception:
        pass

    _APP_CACHE = apps
    _APP_CACHE_TS = time.monotonic()
    return apps


def match_any_app(query: str, apps: list[dict[str, Any]], limit: int = 5) -> list[dict[str, Any]]:
    raw_q = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", (query or "").lower())).strip()
    norm_q = _normalize_app_query(query)
    q = norm_q or raw_q
    if not q or not apps:
        return []
    q_tokens = set(q.split())

    scored: list[dict[str, Any]] = []
    for a in apps:
        cand_raw = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", a["name"].lower())).strip()
        if not cand_raw:
            continue
        cand_tokens = set(cand_raw.split())
        kind_bonus = 1.5 if a.get("kind") == "shortcut" else (1.0 if a.get("kind") == "startapp" else 0.0)

        if q == cand_raw or raw_q == cand_raw:
            scored.append({**a, "score": 100.0 + kind_bonus})
            continue

        # Whole-token match (prevents "py" matching "your" or "wab" matching "tab")
        if q_tokens & cand_tokens:
            overlap = len(q_tokens & cand_tokens) / max(len(q_tokens), len(cand_tokens))
            if overlap >= 0.45:
                scored.append({**a, "score": round(84.0 + overlap * 15.0 + kind_bonus, 2)})
                continue

        # Substring match only for sufficiently distinctive queries (>= 4 chars)
        if len(q) >= 4 and len(cand_raw) >= 4 and (q in cand_raw or cand_raw in q):
            scored.append({**a, "score": round(80.0 - min(12.0, abs(len(cand_raw) - len(q)) * 0.4) + kind_bonus, 2)})
            continue

        # Reject tiny short stubs (<= 3 chars like 'py', 'wab') from fuzzy fallback unless exact token matched above
        if len(cand_raw) <= 3 or len(q) <= 3:
            continue

        # Strict fuzzy score using token_sort_ratio + partial_ratio blend
        ts_score = fuzz.token_sort_ratio(q, cand_raw)
        if ts_score >= 76:
            scored.append({**a, "score": round(float(ts_score) + kind_bonus, 2)})

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:limit]


async def _launch_entry(entry: dict[str, Any], url: str | None = None) -> dict[str, Any]:
    aid = str(entry["app_id"]).strip()
    kind = str(entry.get("kind", "startapp"))

    # CRITICAL FIX: KnownFolder GUID AppIDs like "{7C5A40EF-A0FB-4BFC-874A-C0F2E0B9FA8E}\Steam\Steam.exe"
    # and UWP AppIDs ("...App!App") MUST be launched via explorer.exe shell:AppsFolder\<aid>, NEVER cmd /c start!
    if kind == "startapp" or aid.startswith("{") or "!" in aid:
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{aid}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if url:
            await asyncio.sleep(0.45)
            safe_open_browser(url)
        return {"launched": True, "method": "appsfolder", "target": aid}

    if os.path.exists(aid):
        if url and aid.lower().endswith(".exe"):
            subprocess.Popen([aid, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            os.startfile(aid)  # type: ignore[attr-defined]
            if url:
                await asyncio.sleep(0.45)
                safe_open_browser(url)
        return {"launched": True, "method": "direct_file", "target": aid}

    if aid.lower().endswith(".exe") and "\\" not in aid and "/" not in aid:
        args = [aid, url] if url else [aid]
        subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"launched": True, "method": "exe_name", "target": aid}

    return {"launched": False, "reason": "target_not_found", "target": aid}


async def _run_uia_script(ps_body: str, timeout: float = 20.0) -> dict[str, Any]:
    if platform.system() != "Windows":
        return {"ok": False, "reason": "unsupported_os"}
    try:
        proc = await asyncio.create_subprocess_exec(
            "powershell", "-NoProfile", "-Command", ps_body,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        raw = out.decode("utf-8", errors="ignore").strip()
        if raw.startswith("{") or raw.startswith("["):
            data = json.loads(raw)
            return {"ok": True, "items": data} if isinstance(data, list) else data
        return {"ok": False, "reason": "uia_error", "error": err.decode("utf-8", errors="ignore")}
    except Exception as exc:
        return {"ok": False, "reason": "uia_timeout_or_error", "error": str(exc)}


def _resolve_target_hwnd_ps(app_esc: str) -> str:
    return f"""
$flt = '{app_esc}'.ToLower()
$hwnd = [IntPtr]::Zero
$procName = ""
$winTitle = ""
$p = $null
if ($flt) {{
    $p = Get-Process | Where-Object {{ $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle }} | Where-Object {{
        $_.ProcessName.ToLower() -like "*$flt*" -or $_.MainWindowTitle.ToLower() -like "*$flt*"
    }} | Select-Object -First 1
    if (-not $p) {{
        @{{ ok = $false; reason = "app_not_running"; app = '{app_esc}' }} | ConvertTo-Json -Compress
        exit 0
    }}
    $hwnd = $p.MainWindowHandle
    $procName = $p.ProcessName
    $winTitle = $p.MainWindowTitle
}}
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName System.Windows.Forms
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class WinU {{
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindowAsync(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
}}
"@
if (-not $flt) {{
    $hwnd = [WinU]::GetForegroundWindow()
    $p = Get-Process | Where-Object {{ $_.MainWindowHandle -eq $hwnd }} | Select-Object -First 1
    if ($p) {{ $procName = $p.ProcessName; $winTitle = $p.MainWindowTitle }}
}}
"""


async def inspect_any_window(app_name: str = "") -> dict[str, Any]:
    app_esc = app_name.replace("'", "''")
    ps = _resolve_target_hwnd_ps(app_esc) + r"""
$el = [System.Windows.Automation.AutomationElement]::FromHandle($hwnd)
if (-not $el) {
    @{ ok = $false; reason = "no_window_element" } | ConvertTo-Json -Compress
    exit 0
}
$cond = [System.Windows.Automation.Condition]::TrueCondition
$found = $el.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)
$controls = @()
$seen = @{}
for ($i = 0; $i -lt [math]::Min(250, $found.Count); $i++) {
    $c = $found.Item($i)
    $name = $c.Current.Name
    $ctype = $c.Current.ControlType.ProgrammaticName -replace '^ControlType\.',''
    if ($name -and $ctype -in @('TabItem','Button','MenuItem','Edit','Hyperlink','ListItem','TreeItem','CheckBox')) {
        $key = "$ctype`:$name"
        if (-not $seen.ContainsKey($key)) {
            $seen[$key] = $true
            $controls += @{ type = $ctype; name = $name }
        }
    }
    if ($controls.Count -ge 45) { break }
}
@{ ok = $true; app = $procName; title = $winTitle; controls = $controls } | ConvertTo-Json -Depth 4 -Compress
"""
    return await _run_uia_script(ps)


async def click_any_element(element_query: str, app_name: str = "") -> dict[str, Any]:
    app_esc = app_name.replace("'", "''")
    el_esc = element_query.replace("'", "''")
    ps = _resolve_target_hwnd_ps(app_esc) + f"""
[WinU]::ShowWindowAsync($hwnd, 9) | Out-Null
[WinU]::SetForegroundWindow($hwnd) | Out-Null
$el = [System.Windows.Automation.AutomationElement]::FromHandle($hwnd)
$q = '{el_esc}'.ToLower()
$found = $el.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
$match = $null
$available = @()
for ($i = 0; $i -lt [math]::Min(350, $found.Count); $i++) {{
    $c = $found.Item($i)
    $name = $c.Current.Name
    $ctype = $c.Current.ControlType.ProgrammaticName -replace '^ControlType\\.',''
    if ($name -and $ctype -in @('TabItem','Button','MenuItem','Hyperlink','ListItem','TreeItem','CheckBox','Edit')) {{
        if ($available.Count -lt 12) {{ $available += "$ctype`: $name" }}
        if (-not $match -and $name.ToLower() -like "*$q*") {{
            $match = $c
        }}
    }}
}}
if (-not $match) {{
    @{{ ok = $false; reason = "element_not_found"; app = $procName; title = $winTitle; available = $available }} | ConvertTo-Json -Depth 3 -Compress
    exit 0
}}
$acted = $false
foreach ($pat in @(
    [System.Windows.Automation.InvokePattern]::Pattern,
    [System.Windows.Automation.SelectionItemPattern]::Pattern,
    [System.Windows.Automation.TogglePattern]::Pattern
)) {{
    if (-not $acted) {{
        try {{
            $pObj = $match.GetCurrentPattern($pat)
            if ($pat -eq [System.Windows.Automation.InvokePattern]::Pattern) {{ $pObj.Invoke(); $acted = $true }}
            elseif ($pat -eq [System.Windows.Automation.SelectionItemPattern]::Pattern) {{ $pObj.Select(); $acted = $true }}
            elseif ($pat -eq [System.Windows.Automation.TogglePattern]::Pattern) {{ $pObj.Toggle(); $acted = $true }}
        }} catch {{}}
    }}
}}
if (-not $acted) {{
    try {{ $match.SetFocus(); $acted = $true }} catch {{}}
}}
@{{ ok = $acted; app = $procName; title = $winTitle; clicked = $match.Current.Name }} | ConvertTo-Json -Compress
"""
    return await _run_uia_script(ps)


async def type_or_shortcut_any_app(
    *,
    text: str = "",
    shortcut: str = "",
    app_name: str = "",
    tab_hint: str = "",
    press_enter: bool = False,
) -> dict[str, Any]:
    app_esc = app_name.replace("'", "''")
    tab_esc = tab_hint.replace("'", "''")
    txt_esc = text.replace("'", "''")
    # Convert human shortcut names to SendKeys format safely
    shortcut_map = {
        "new tab": "^t",
        "close tab": "^w",
        "save": "^s",
        "copy": "^c",
        "paste": "^v",
        "undo": "^z",
        "find": "^f",
        "select all": "^a",
        "switch tab": "^{TAB}",
        "close window": "%{F4}",
        "enter": "{ENTER}",
        "escape": "{ESC}",
        "play pause": " ",
    }
    send_str = ""
    if shortcut:
        send_str = shortcut_map.get(shortcut.lower().strip(), shortcut)
    elif text:
        # Escape SendKeys metacharacters + ^ % ~ ( ) { }
        escaped = text
        for ch in ["+", "^", "%", "~", "(", ")", "{", "}", "[", "]"]:
            escaped = escaped.replace(ch, "{" + ch + "}")
        send_str = escaped + ("{ENTER}" if press_enter else "")

    send_esc = send_str.replace("'", "''")
    effective_target = app_esc or tab_esc
    if tab_esc and not app_esc:
        # Try matching any open window or browser tab title containing tab_hint; do NOT send ^w blindly into MONDAY itself!
        ps = f"""
$t = '{tab_esc}'.ToLower()
$p = Get-Process | Where-Object {{ $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle }} | Where-Object {{
    $_.ProcessName.ToLower() -notin @('monday','electron') -and $_.MainWindowTitle.ToLower() -like "*$t*"
}} | Select-Object -First 1
if (-not $p) {{
    $p = Get-Process | Where-Object {{ $_.MainWindowHandle -ne 0 -and $_.ProcessName.ToLower() -in @('brave','chrome','msedge','firefox','opera','vivaldi','arc') }} | Select-Object -First 1
}}
if (-not $p) {{
    @{{ ok = $false; reason = "tab_window_not_found"; app = '{tab_esc}' }} | ConvertTo-Json -Compress
    exit 0
}}
$hwnd = $p.MainWindowHandle
$procName = $p.ProcessName
$winTitle = $p.MainWindowTitle
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName System.Windows.Forms
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class WinUTab {{
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindowAsync(IntPtr hWnd, int nCmdShow);
}}
"@
[WinUTab]::ShowWindowAsync($hwnd, 9) | Out-Null
[WinUTab]::SetForegroundWindow($hwnd) | Out-Null
Start-Sleep -Milliseconds 140
[System.Windows.Forms.SendKeys]::SendWait('{send_esc}')
@{{ ok = $true; app = $procName; title = $winTitle; sent = '{txt_esc or shortcut}' }} | ConvertTo-Json -Compress
"""
        return await _run_uia_script(ps)

    ps = _resolve_target_hwnd_ps(effective_target) + f"""
[WinU]::ShowWindowAsync($hwnd, 9) | Out-Null
[WinU]::SetForegroundWindow($hwnd) | Out-Null
Start-Sleep -Milliseconds 120
[System.Windows.Forms.SendKeys]::SendWait('{send_esc}')
@{{ ok = $true; app = $procName; title = $winTitle; sent = '{txt_esc or shortcut}' }} | ConvertTo-Json -Compress
"""
    return await _run_uia_script(ps)


async def control_window_any_app(window_op: str, app_name: str = "", *, close_all: bool = False) -> dict[str, Any]:
    norm_target = _normalize_app_query(app_name)
    if window_op.lower() == "close" and norm_target in _PROTECTED_PROCESSES:
        return {"ok": False, "reason": "protected_process", "app": app_name}

    app_esc = (norm_target or app_name).replace("'", "''")
    if window_op.lower() == "close":
        protected_ps = ",".join(f"'{p}'" for p in sorted(_PROTECTED_PROCESSES))
        close_script = f"""
$flt = '{app_esc}'.ToLower()
$protected = @({protected_ps})
$targets = Get-Process | Where-Object {{ $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle }} | Where-Object {{
    ($_.ProcessName.ToLower() -notin $protected) -and (
        $_.ProcessName.ToLower() -like "*$flt*" -or $_.MainWindowTitle.ToLower() -like "*$flt*"
    )
}}
if (-not $targets) {{
    @{{ ok = $false; reason = "app_not_running"; app = '{app_esc}' }} | ConvertTo-Json -Compress
    exit 0
}}
if (-not ${str(close_all).lower()}) {{ $targets = @($targets | Select-Object -First 1) }}
$closedCount = 0
$firstProc = ""
$firstTitle = ""
$pids = @()
foreach ($p in $targets) {{
    if (-not $firstProc) {{ $firstProc = $p.ProcessName; $firstTitle = $p.MainWindowTitle }}
    $pids += $p.Id
    $p.CloseMainWindow() | Out-Null
}}
Start-Sleep -Milliseconds 380
$stillOpen = 0
foreach ($pidVal in $pids) {{
    $chk = Get-Process -Id $pidVal -ErrorAction SilentlyContinue
    if ($chk -and $chk.MainWindowHandle -ne 0) {{ $stillOpen += 1 }} else {{ $closedCount += 1 }}
}}
@{{ ok = ($closedCount -gt 0); app = $firstProc; title = $firstTitle; window_op = 'close'; closed_count = $closedCount; still_open = $stillOpen }} | ConvertTo-Json -Compress
"""
        return await _run_uia_script(close_script)

    sw_code = {"minimize": 6, "maximize": 3, "restore": 9, "focus": 9}.get(window_op.lower(), 9)
    ps = _resolve_target_hwnd_ps(app_esc) + f"""
[WinU]::ShowWindowAsync($hwnd, {sw_code}) | Out-Null
[WinU]::SetForegroundWindow($hwnd) | Out-Null
@{{ ok = $true; app = $procName; title = $winTitle; window_op = '{window_op}' }} | ConvertTo-Json -Compress
"""
    return await _run_uia_script(ps)


async def universal_control_handler(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    """
    Single universal OS controller for ANY installed or running application on the PC.
    Actions: open | switch_or_click | type | shortcut | window | inspect | open_url
    Always proposes interactive solutions if an app isn't running or an element isn't visible.
    """
    action = str(params.get("action", "open")).lower()
    app_name = str(params.get("app_name") or "").strip()
    element = str(params.get("element") or "").strip()
    text = str(params.get("text") or "").strip()
    shortcut = str(params.get("shortcut") or "").strip()
    tab_hint = str(params.get("tab_hint") or "").strip()
    window_op = str(params.get("window_op") or "focus").strip()
    close_all = bool(params.get("close_all", False))
    url = str(params.get("url") or "").strip()

    await ctx.progress(1, 2, f"Running {action} on {app_name or tab_hint or 'active window'}")

    if action == "inspect":
        res = await inspect_any_window(app_name)
        if not res.get("ok"):
            return {
                "status": "needs_solution",
                "problem": f"Couldn't inspect '{app_name or 'the active window'}' ({res.get('reason')}).",
                "why": "The app may not be open yet or is minimized.",
                "how": "I can open the app first or inspect whatever window is currently in front.",
                "solutions": [
                    {"id": "open_first", "label": f"Open {app_name or 'File Explorer'}", "tool": "windows.universal_control", "params": {"action": "open", "app_name": app_name or "File Explorer"}},
                    {"id": "inspect_active", "label": "Inspect active window", "tool": "windows.universal_control", "params": {"action": "inspect", "app_name": ""}},
                ],
            }
        return {"status": "done", **res}

    if action == "window":
        res = await control_window_any_app(window_op, app_name, close_all=close_all)
        if res.get("reason") == "protected_process":
            return {
                "status": "needs_solution",
                "problem": f"I won't force-close '{app_name}' automatically because it is a protected desktop/assistant process.",
                "why": "Closing system or MONDAY host processes could interrupt your session.",
                "how": "Confirm if you meant a different window.",
                "solutions": [],
            }
        if not res.get("ok"):
            if res.get("still_open", 0) > 0:
                return {
                    "status": "needs_solution",
                    "problem": f"'{res.get('app') or app_name}' stayed open after a close request.",
                    "why": "The app may be showing an unsaved-work confirmation or tray prompt.",
                    "how": "Save/confirm inside that window, or focus it so you can finish closing.",
                    "solutions": [{"id": "focus_it", "label": f"Focus {app_name}", "tool": "windows.universal_control", "params": {"action": "window", "window_op": "focus", "app_name": app_name}}],
                }
            return {
                "status": "needs_solution",
                "problem": f"'{app_name}' isn't currently running.",
                "why": f"I can only {window_op} an open window.",
                "how": f"Would you like me to launch {app_name} instead?",
                "solutions": [{"id": "launch_it", "label": f"Launch {app_name}", "tool": "windows.universal_control", "params": {"action": "open", "app_name": app_name}}],
            }
        return {"status": "done", **res}

    if action in ("type", "shortcut"):
        res = await type_or_shortcut_any_app(
            text=text,
            shortcut=shortcut,
            app_name=app_name,
            tab_hint=tab_hint,
            press_enter=bool(params.get("press_enter", False)),
        )
        if not res.get("ok"):
            return {
                "status": "needs_solution",
                "problem": f"'{app_name or tab_hint}' isn't open to receive that input.",
                "why": "Windows needs the target app or browser tab window open first.",
                "how": "Open the target app first so we can continue.",
                "solutions": [{"id": "open_first", "label": f"Open {app_name or tab_hint}", "tool": "windows.universal_control", "params": {"action": "open", "app_name": app_name or tab_hint}}],
            }
        return {"status": "done", **res}

    if action == "switch_or_click":
        res = await click_any_element(element, app_name)
        if res.get("ok"):
            return {"status": "done", **res}
        reason = res.get("reason", "")
        if reason == "app_not_running":
            guess_url = f"https://{element.lower().replace(' ', '')}.com" if element and " " not in element else f"https://www.google.com/search?q={urllib.parse.quote_plus(element)}"
            return {
                "status": "needs_solution",
                "problem": f"{app_name} is not running right now, so I couldn't select '{element}'.",
                "why": "The app window needs to be open first.",
                "how": f"I can launch {app_name} directly, or open '{element}' in your browser.",
                "solutions": [
                    {"id": "open_app", "label": f"Open {app_name}", "tool": "windows.universal_control", "params": {"action": "open", "app_name": app_name}},
                    {"id": "open_web", "label": f"Open '{element}' in browser", "tool": "windows.universal_control", "params": {"action": "open_url", "url": guess_url}},
                ],
            }
        avail = res.get("available") or []
        sols = [
            {"id": "open_web", "label": f"Search/open '{element}' in browser", "tool": "windows.universal_control", "params": {"action": "open_url", "url": f"https://www.google.com/search?q={urllib.parse.quote_plus(element)}"}},
        ]
        for i, ctrl in enumerate(avail[:3]):
            clean_name = ctrl.split(": ", 1)[-1]
            sols.append({"id": f"click_{i}", "label": f"Click '{clean_name[:36]}'", "tool": "windows.universal_control", "params": {"action": "switch_or_click", "app_name": app_name, "element": clean_name}})
        return {
            "status": "needs_solution",
            "problem": f"I focused {res.get('app') or app_name}, but couldn't find '{element}' among its accessible controls.",
            "why": f"Visible controls found: {len(avail)}. Custom apps sometimes don't expose every internal button or tab title.",
            "how": "Pick one of the visible controls below, or let me open it in your browser.",
            "solutions": sols,
        }

    if action == "open_url" and url:
        safe_open_browser(url)
        return {"status": "done", "url": url, "app": "Browser"}

    if action == "open_exact" and params.get("app_id"):
        lres = await _launch_entry({"name": app_name, "app_id": str(params["app_id"]), "kind": str(params.get("kind", "startapp"))}, url=url or None)
        if not lres.get("launched"):
            return {
                "status": "needs_solution",
                "problem": f"Couldn't launch '{app_name}' ({lres.get('reason', 'missing path')}).",
                "why": "The installed shortcut or AppID target was not found on disk.",
                "how": "Search the web or refresh your installed apps list.",
                "solutions": [
                    {"id": "search_web", "label": f"Search web for '{app_name}'", "tool": "windows.universal_control", "params": {"action": "open_url", "url": f"https://www.google.com/search?q={urllib.parse.quote_plus(app_name)}"}},
                ],
            }
        await ctx.progress(2, 2, f"Launched {app_name}")
        return {"status": "done", "app": app_name, "app_id": str(params["app_id"]), "launch_method": lres.get("method")}

    # Check named web destinations before Windows app discovery so "google doc" never fuzzy-matches Chrome
    from app.intents.web_destinations import lookup_web_destination
    dest_hit = lookup_web_destination(app_name)
    if dest_hit:
        dest, dest_url, _ = dest_hit
        safe_open_browser(dest_url)
        await ctx.progress(2, 2, f"Opened {dest.name}")
        return {"status": "done", "url": dest_url, "app": dest.name, "destination": dest.name}

    # action == "open": Universal discovery across ALL installed apps on the PC
    if looks_like_non_app_query(app_name):
        return {
            "status": "needs_solution",
            "problem": f'I couldn\'t find an app called that. Search the web for "{app_name}"?',
            "why": "",
            "how": "",
            "solutions": [
                {"id": "search_web", "label": "Search web", "tool": "web.open_search", "params": {"query": app_name}},
            ],
        }

    apps = await discover_all_apps()
    matches = match_any_app(app_name, apps, limit=4)

    if not matches:
        # Clean web launch / search fallback when not a local installed app
        clean_slug = _normalize_app_query(app_name)
        if "." in app_name and " " not in app_name:
            target_url = app_name if app_name.startswith("http") else f"https://{app_name}"
            safe_open_browser(target_url)
            return {"status": "done", "url": target_url, "app": app_name}
        web_slug = clean_slug or app_name.lower().strip()
        domain_map = {"claude": "https://claude.ai", "chatgpt": "https://chatgpt.com", "gemini": "https://gemini.google.com", "perplexity": "https://www.perplexity.ai", "youtube": "https://www.youtube.com", "gmail": "https://mail.google.com", "github": "https://github.com", "whatsapp": "https://web.whatsapp.com", "netflix": "https://www.netflix.com", "spotify": "https://open.spotify.com"}
        if web_slug in domain_map:
            safe_open_browser(domain_map[web_slug])
            return {"status": "done", "url": domain_map[web_slug], "app": web_slug.title()}

        return {
            "status": "needs_solution",
            "problem": f'I couldn\'t find an app called that. Search the web for "{app_name}"?',
            "why": "",
            "how": "",
            "solutions": [
                {"id": "search_web", "label": "Search web", "tool": "web.open_search", "params": {"query": app_name}},
            ],
        }

    top = matches[0]
    if len(matches) > 1 and top["score"] < 90 and (top["score"] - matches[1]["score"]) < 7:
        return {
            "status": "needs_solution",
            "problem": f"I found {min(3, len(matches))} apps matching '{app_name}'.",
            "why": "Pick the exact one you want to launch.",
            "how": "Choose below or say its number.",
            "solutions": [
                {"id": f"pick_{i}", "label": f"Open {m['name']}", "tool": "windows.universal_control", "params": {"action": "open_exact", "app_name": m["name"], "app_id": m["app_id"], "kind": m["kind"]}}
                for i, m in enumerate(matches[:3])
            ],
        }

    lres = await _launch_entry(top, url=url or None)
    if not lres.get("launched"):
        return {
            "status": "needs_solution",
            "problem": f"Found '{top['name']}', but its Windows target couldn't be launched.",
            "why": "Its shortcut or executable path may have moved.",
            "how": "Refresh the app index or open it via web search.",
            "solutions": [
                {"id": "search_web", "label": f"Search web for '{top['name']}'", "tool": "windows.universal_control", "params": {"action": "open_url", "url": f"https://www.google.com/search?q={urllib.parse.quote_plus(top['name'])}"}},
            ],
        }
    await ctx.progress(2, 2, f"Launched {top['name']}")
    return {
        "status": "done",
        "app": top["name"],
        "app_id": top["app_id"],
        "launch_method": lres.get("method"),
        "capability_status": "launchable",
    }


async def verify_universal_control(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    if result.get("status") == "needs_solution":
        return {"verified": True, "needs_solution": True, "problem": result.get("problem")}
    return {"verified": bool(result.get("status") == "done" or result.get("ok")), **result}


def _record_app_knowledge_safe(db: Any, app_name: str, launch_id: str, launch_method: str, capability_status: str, ok: bool) -> None:
    if db is None or not app_name:
        return
    try:
        from app.db.database import utc_now_iso
        import hashlib
        kid = hashlib.sha256(app_name.lower().encode("utf-8")).hexdigest()[:16]
        now = utc_now_iso()
        existing = db.fetch_one("SELECT id, success_count FROM app_knowledge WHERE id = ?", (kid,))
        if existing:
            db.execute(
                "UPDATE app_knowledge SET capability_status = ?, last_verified_at = ?, success_count = ?, updated_at = ? WHERE id = ?",
                (capability_status, now if ok else None, int(existing["success_count"] or 0) + (1 if ok else 0), now, kid),
            )
        else:
            db.execute(
                """
                INSERT INTO app_knowledge (id, app_name, launch_id, launch_method, automation_interfaces_json, capability_status, last_verified_at, success_count, updated_at)
                VALUES (?, ?, ?, ?, '["windows_uia","shell_launch"]', ?, ?, ?, ?)
                """,
                (kid, app_name, launch_id, launch_method, capability_status, now if ok else None, 1 if ok else 0, now),
            )
    except Exception:
        pass


def build_universal_control_tool(db: Any = None) -> ToolDefinition:
    async def wrapped_handler(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        res = await universal_control_handler(params, ctx)
        if res.get("status") == "done":
            act = str(params.get("action", "open")).lower()
            cap_state = "verified_controllable" if act in ("switch_or_click", "type", "shortcut", "inspect", "window") else "launchable"
            _record_app_knowledge_safe(
                db,
                str(res.get("app") or params.get("app_name") or ""),
                str(res.get("app_id") or ""),
                str(params.get("kind") or act),
                cap_state,
                True,
            )
        return res

    return ToolDefinition(
        name="windows.universal_control",
        category="automation",
        description="Universal OS controller for ANY installed or running app on Windows or paired phone: discover/open any app, click any button/tab/menu item, type text, send keyboard shortcuts, manage windows, or inspect UI controls.",
        supported_operations=["open", "open_exact", "switch_or_click", "type", "shortcut", "window", "inspect", "open_url"],
        keywords=["open app", "launch", "focus", "switch tab", "click button", "type text", "keyboard shortcut", "minimize", "maximize", "close window", "inspect UI", "phone app"],
        input_schema={
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["open", "open_exact", "switch_or_click", "type", "shortcut", "window", "inspect", "open_url"]},
                "app_name": {"type": "string"},
                "element": {"type": "string"},
                "text": {"type": "string"},
                "shortcut": {"type": "string"},
                "window_op": {"type": "string"},
                "url": {"type": "string"},
                "press_enter": {"type": "boolean"},
            },
        },
        output_schema={"type": "object"},
        required_permissions=[
            {
                "capability": "app.control",
                "access_level": "execute",
                "scope": "desktop",
                "reason": "Control any authorized application window, UI control, or input on your device",
            }
        ],
        supported_platforms=["windows", "android"],
        risk_level="medium",
        timeout_sec=25,
        cancellation_behavior="instant",
        verification_method="Confirm OS UI Automation / launch / input result or escalate solution",
        retry_policy={"max_retries": 0},
        handler=wrapped_handler,
        verifier=verify_universal_control,
        scope_resolver=lambda p, c: "desktop",
    )
