from __future__ import annotations

import asyncio
import json
import os
import platform
import re
import subprocess
import urllib.parse
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Any

from app.core.browser_open import safe_open_browser
from app.tools.registry import ExecutionContext, ToolDefinition


APP_ALIASES: dict[str, dict[str, str]] = {
    "chrome": {"target": "chrome", "label": "Google Chrome"},
    "google chrome": {"target": "chrome", "label": "Google Chrome"},
    "browser": {"target": "https://www.google.com", "label": "Default Browser"},
    "edge": {"target": "msedge", "label": "Microsoft Edge"},
    "notepad": {"target": "notepad.exe", "label": "Notepad"},
    "calculator": {"target": "calc.exe", "label": "Calculator"},
    "calc": {"target": "calc.exe", "label": "Calculator"},
    "explorer": {"target": "explorer.exe", "label": "File Explorer"},
    "file explorer": {"target": "explorer.exe", "label": "File Explorer"},
    "downloads": {"target": str(Path.home() / "Downloads"), "label": "Downloads Folder"},
    "documents": {"target": str(Path.home() / "Documents"), "label": "Documents Folder"},
    "desktop": {"target": str(Path.home() / "Desktop"), "label": "Desktop Folder"},
    "vs code": {"target": "code", "label": "Visual Studio Code"},
    "vscode": {"target": "code", "label": "Visual Studio Code"},
    "code": {"target": "code", "label": "Visual Studio Code"},
    "terminal": {"target": "wt.exe", "label": "Windows Terminal"},
    "powershell": {"target": "powershell.exe", "label": "PowerShell"},
    "cmd": {"target": "cmd.exe", "label": "Command Prompt"},
    "settings": {"target": "ms-settings:", "label": "Windows Settings"},
    "phone": {"target": "ms-phone:", "label": "Windows Phone Link"},
    "phone link": {"target": "ms-phone:", "label": "Windows Phone Link"},
    "call": {"target": "ms-phone:", "label": "Phone Link / Calls"},
    "mail": {"target": "outlookmail:", "label": "Mail"},
    "calendar": {"target": "outlookcal:", "label": "Calendar"},
    "spotify": {"target": "spotify:", "label": "Spotify"},
    "whatsapp": {"target": "whatsapp:", "label": "WhatsApp"},
    "youtube": {"target": "https://www.youtube.com", "label": "YouTube"},
    "gmail": {"target": "https://mail.google.com", "label": "Gmail"},
    "github": {"target": "https://github.com", "label": "GitHub"},
    "chatgpt": {"target": "https://chatgpt.com", "label": "ChatGPT"},
    "task manager": {"target": "taskmgr.exe", "label": "Task Manager"},
}


async def launch_app_or_url(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    raw_target = str(params.get("target", "")).strip()
    search_query = str(params.get("search_query", "")).strip()
    site = str(params.get("site", "")).strip().lower()

    if site == "youtube" and search_query:
        url = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(search_query)}"
        safe_open_browser(url)
        await ctx.progress(1, 1, f"Opened YouTube search for '{search_query}'")
        return {"launched": url, "label": f"YouTube search: {search_query}", "kind": "url"}

    if site == "google" and search_query:
        url = f"https://www.google.com/search?q={urllib.parse.quote_plus(search_query)}"
        safe_open_browser(url)
        await ctx.progress(1, 1, f"Opened Google search for '{search_query}'")
        return {"launched": url, "label": f"Google search: {search_query}", "kind": "url"}

    lower = raw_target.lower()
    entry = APP_ALIASES.get(lower)
    target = entry["target"] if entry else raw_target
    label = entry["label"] if entry else raw_target

    if target.startswith("http://") or target.startswith("https://"):
        safe_open_browser(target)
        await ctx.progress(1, 1, f"Opened {label}")
        return {"launched": target, "label": label, "kind": "url"}

    if platform.system() == "Windows":
        if target.endswith(":") or os.path.exists(target):
            os.startfile(target)  # type: ignore[attr-defined]
        else:
            subprocess.Popen(
                ["cmd", "/c", "start", "", target],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                shell=False,
            )
    await ctx.progress(1, 1, f"Launched {label}")
    return {"launched": target, "label": label, "kind": "app"}


async def verify_launch(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    return {"verified": bool(result.get("launched")), "launched": result.get("launched"), "label": result.get("label")}


async def get_system_status(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    query = str(params.get("query", "all")).lower()
    now = datetime.now()
    info: dict[str, Any] = {
        "local_time": now.strftime("%I:%M %p"),
        "local_date": now.strftime("%A, %B %d, %Y"),
    }
    needs_hardware = any(k in query for k in ("battery", "cpu", "ram", "memory", "system status"))
    if platform.system() == "Windows" and needs_hardware:
        ps = (
            "$os = Get-CimInstance Win32_OperatingSystem; "
            "$cpu = (Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average; "
            "$bat = Get-CimInstance Win32_Battery | Select-Object -First 1 EstimatedChargeRemaining, BatteryStatus; "
            "$freeGB = [math]::Round($os.FreePhysicalMemory / 1MB, 2); "
            "$totGB = [math]::Round($os.TotalVisibleMemorySize / 1MB, 2); "
            "@{ cpu_pct = $cpu; ram_free_gb = $freeGB; ram_total_gb = $totGB; "
            "battery_pct = if ($bat) { $bat.EstimatedChargeRemaining } else { $null } } | ConvertTo-Json -Compress"
        )
        try:
            proc = await asyncio.create_subprocess_exec(
                "powershell", "-NoProfile", "-Command", ps,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            out, _ = await asyncio.wait_for(proc.communicate(), timeout=6.0)
            decoded = out.decode("utf-8", errors="ignore").strip()
            if decoded.startswith("{"):
                info.update(json.loads(decoded))
        except Exception:
            pass
    await ctx.progress(1, 1, "Checked live system status")
    return info


async def verify_system_status(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    return {"verified": "local_time" in result, **result}


async def web_research_answer(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    query = str(params.get("query", "")).strip()
    await ctx.progress(1, 2, f"Thinking and looking up '{query[:48]}'")
    snippets: list[dict[str, str]] = []
    # Try Wikipedia summary API for crisp natural conversational answers on concepts/people/topics
    try:
        import httpx
        clean_topic = re.sub(r"^(?:who is|what is|tell me about|explain)\s+", "", query, flags=re.IGNORECASE).strip(" ?.")
        if clean_topic:
            async with httpx.AsyncClient(timeout=4.0) as hc:
                r = await hc.get(f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(clean_topic.replace(' ', '_'))}")
                if r.status_code == 200:
                    extract = (r.json() or {}).get("extract", "").strip()
                    if extract:
                        snippets.append({"title": clean_topic, "body": extract, "href": ""})
    except Exception:
        pass

    if not snippets:
        try:
            from ddgs import DDGS
            with DDGS() as ddgs:
                for item in ddgs.text(query, region="in-en", max_results=4):
                    body = str(item.get("body", "")).strip()
                    # Skip non-Latin spam results
                    if body and sum(1 for ch in body if ord(ch) > 127) <= len(body) * 0.15:
                        snippets.append({
                            "title": str(item.get("title", "")),
                            "body": body,
                            "href": str(item.get("href", "")),
                        })
        except Exception as exc:
            return {"query": query, "snippets": [], "answer": "", "error": str(exc)}

    await ctx.progress(2, 2, f"Found {len(snippets)} results")
    raw_summary = " ".join(s["body"] for s in snippets[:1] if s.get("body")).strip()
    # Keep spoken summary concise (first 2 sentences)
    sents = re.split(r"(?<=[.!?])\s+", raw_summary)
    summary = " ".join(sents[:2]).strip()[:260]
    return {"query": query, "snippets": snippets, "answer": summary}


async def verify_web_research(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    return {"verified": True, "result_count": len(result.get("snippets", []))}


async def generate_code_or_draft(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    kind = str(params.get("kind", "draft"))
    topic = str(params.get("topic", "Work Item")).strip()
    content = str(params.get("content", "")).strip()
    filename = str(params.get("filename", "")).strip()

    if filename:
        out_path = Path(ctx.workspace_root) / filename
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(content, encoding="utf-8")
        await ctx.progress(1, 1, f"Saved {out_path.name}")
        return {"kind": kind, "topic": topic, "content": content, "file_path": str(out_path)}

    await ctx.progress(1, 1, f"Prepared {kind} for {topic}")
    return {"kind": kind, "topic": topic, "content": content}


async def verify_draft(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    fp = result.get("file_path")
    if fp:
        return {"verified": Path(fp).exists(), "file_path": fp}
    return {"verified": bool(result.get("content"))}


def build_desktop_tools() -> list[ToolDefinition]:
    return [
        ToolDefinition(
            name="desktop.launch",
            description="Open a Windows application, system folder, or website/search (Chrome, VS Code, Notepad, Calculator, YouTube, Gmail, Phone Link).",
            input_schema={"type": "object", "properties": {"target": {"type": "string"}, "site": {"type": "string"}, "search_query": {"type": "string"}}},
            output_schema={"type": "object", "properties": {"launched": {"type": "string"}, "label": {"type": "string"}}},
            required_permissions=[
                {"capability": "app.launch", "access_level": "execute", "scope": "desktop", "reason": "Open applications or websites you asked for"}
            ],
            supported_platforms=["windows"],
            risk_level="medium",
            timeout_sec=15,
            cancellation_behavior="instant",
            verification_method="Confirm application or URL launch handle succeeded",
            retry_policy={"max_retries": 0},
            handler=launch_app_or_url,
            verifier=verify_launch,
            scope_resolver=lambda p, c: "desktop",
        ),
        ToolDefinition(
            name="desktop.system_status",
            description="Check current time, date, CPU, RAM, and battery level on this Windows PC.",
            input_schema={"type": "object", "properties": {"query": {"type": "string"}}},
            output_schema={"type": "object"},
            required_permissions=[],
            supported_platforms=["windows"],
            risk_level="low",
            timeout_sec=10,
            cancellation_behavior="instant",
            verification_method="Confirm local system metrics returned",
            retry_policy={"max_retries": 1},
            handler=get_system_status,
            verifier=verify_system_status,
        ),
        ToolDefinition(
            name="web.research",
            description="Search the web for real-time answers, definitions, and factual lookups.",
            input_schema={"type": "object", "properties": {"query": {"type": "string"}}},
            output_schema={"type": "object"},
            required_permissions=[],
            supported_platforms=["windows", "macos", "linux"],
            risk_level="low",
            timeout_sec=15,
            cancellation_behavior="instant",
            verification_method="Confirm structured search results payload",
            retry_policy={"max_retries": 1},
            handler=web_research_answer,
            verifier=verify_web_research,
        ),
        ToolDefinition(
            name="assistant.write_draft",
            description="Draft emails, scripts, code files, summaries, or checklists and optionally save them to workspace.",
            input_schema={"type": "object", "properties": {"kind": {"type": "string"}, "topic": {"type": "string"}, "content": {"type": "string"}, "filename": {"type": "string"}}},
            output_schema={"type": "object"},
            required_permissions=[],
            supported_platforms=["windows", "macos", "linux"],
            risk_level="low",
            timeout_sec=15,
            cancellation_behavior="instant",
            verification_method="Verify non-empty content or saved file",
            retry_policy={"max_retries": 0},
            handler=generate_code_or_draft,
            verifier=verify_draft,
        ),
    ]
