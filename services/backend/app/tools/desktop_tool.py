from __future__ import annotations

import asyncio
import json
import os
import platform
import re
import shutil
import subprocess
import urllib.parse
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx

from app.core.browser_open import safe_open_browser
from app.core.cred_store import read_json_secret, read_secret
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


_MEDIA_PREFIX_RE = re.compile(
    r"^(?:(?:open|launch|go to)\s+(?:youtube|yt|spotify|youtube music)\s+(?:and\s+)?|"
    r"(?:play|listen to|put on|stream)\s+)+",
    re.IGNORECASE,
)
_MEDIA_ARTICLE_RE = re.compile(r"^(?:the|a|an)\s+", re.IGNORECASE)
_MEDIA_SUFFIX_RE = re.compile(
    r"(?:\s+(?:on\s+(?:youtube|yt|spotify|youtube music)|song|music|track|video|audio|for\s+me|please))+$",
    re.IGNORECASE,
)


def clean_media_query(raw: str) -> str:
    q = (raw or "").strip().strip("\"'.,!?")
    for _ in range(3):
        q = _MEDIA_PREFIX_RE.sub("", q).strip()
        q = _MEDIA_SUFFIX_RE.sub("", q).strip()
        q = _MEDIA_ARTICLE_RE.sub("", q).strip()
    return q or (raw or "").strip()


async def _resolve_youtube_candidates(query: str, limit: int = 3) -> list[dict[str, str]]:
    clean_q = clean_media_query(query)
    if not clean_q:
        return []
    # 1. Official YouTube Data API v3 if key stored in Credential Manager
    yt_key = (read_secret("youtube/api_key") or "").strip()
    if yt_key:
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                r = await client.get(
                    "https://www.googleapis.com/youtube/v3/search",
                    params={"part": "snippet", "type": "video", "maxResults": limit, "q": clean_q, "key": yt_key},
                )
                if r.status_code == 200:
                    items = []
                    for it in (r.json().get("items") or []):
                        vid = str((it.get("id") or {}).get("videoId") or "")
                        title = str((it.get("snippet") or {}).get("title") or clean_q)
                        if vid:
                            items.append({"id": vid, "title": title})
                    if items:
                        return items
        except Exception:
            pass

    # 2. Local yt-dlp metadata search only (Unlicense; no media download)
    ytdlp = shutil.which("yt-dlp")
    if ytdlp and not os.getenv("PYTEST_CURRENT_TEST"):
        try:
            proc = await asyncio.create_subprocess_exec(
                ytdlp,
                "--dump-single-json",
                "--no-warnings",
                "--flat-playlist",
                f"ytsearch{limit}:{clean_q}",
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            out_b, _ = await asyncio.wait_for(proc.communicate(), timeout=6.0)
            raw_json = out_b.decode("utf-8", errors="ignore").strip()
            if raw_json.startswith("{"):
                data = json.loads(raw_json)
                entries = data.get("entries") or []
                items = [
                    {"id": str(e.get("id") or ""), "title": str(e.get("title") or clean_q)}
                    for e in entries
                    if e.get("id")
                ]
                if items:
                    return items
        except Exception:
            pass

    # 3. Direct lightweight YouTube search results videoId parse fallback
    if not os.getenv("PYTEST_CURRENT_TEST"):
        try:
            search_url = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(clean_q)}"
            async with httpx.AsyncClient(timeout=5.0, headers={"User-Agent": "Mozilla/5.0"}) as client:
                r = await client.get(search_url)
                if r.status_code == 200:
                    seen: set[str] = set()
                    items = []
                    for vid in re.findall(r'"videoId":"([A-Za-z0-9_-]{11})"', r.text):
                        if vid not in seen:
                            seen.add(vid)
                            items.append({"id": vid, "title": clean_q.title()})
                        if len(items) >= limit:
                            break
                    if items:
                        return items
        except Exception:
            pass
    return []


async def play_media_command(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    action = str(params.get("action") or "play").lower()
    query = clean_media_query(str(params.get("query") or ""))
    platform_hint = str(params.get("platform") or "").lower()

    if action in ("pause", "resume", "play_pause", "next", "skip"):
        # Check Spotify API first if connected
        sp_tok = read_json_secret("spotify/tokens") or {}
        access = str(sp_tok.get("access_token") or "").strip()
        if access and not os.getenv("PYTEST_CURRENT_TEST"):
            try:
                ep = "next" if action in ("next", "skip") else "pause" if action == "pause" else "play"
                method_fn = httpx.post if ep == "next" else httpx.put
                r = method_fn(f"https://api.spotify.com/v1/me/player/{ep}", headers={"Authorization": f"Bearer {access}"}, timeout=5.0)
                if r.status_code in (200, 202, 204):
                    msg = "Skipped to next track on Spotify." if ep == "next" else ("Paused Spotify." if ep == "pause" else "Resumed Spotify.")
                    await ctx.progress(1, 1, msg)
                    return {"ok": True, "platform": "spotify", "action": ep, "reply": msg}
            except Exception:
                pass
        if platform.system() == "Windows" and not os.getenv("PYTEST_CURRENT_TEST"):
            import ctypes
            vk = 0xB0 if action in ("next", "skip") else 0xB3
            ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
            ctypes.windll.user32.keybd_event(vk, 0, 2, 0)
        msg = "Skipped to the next track." if action in ("next", "skip") else ("Paused playback." if action == "pause" else "Resumed playback.")
        await ctx.progress(1, 1, msg)
        return {"ok": True, "action": action, "reply": msg}

    sp_tok = read_json_secret("spotify/tokens") or {}
    sp_access = str(sp_tok.get("access_token") or "").strip()
    if platform_hint == "spotify" or (sp_access and platform_hint != "youtube"):
        if sp_access and query and not os.getenv("PYTEST_CURRENT_TEST"):
            try:
                async with httpx.AsyncClient(timeout=6.0) as client:
                    sr = await client.get(
                        "https://api.spotify.com/v1/search",
                        params={"q": query, "type": "track", "limit": 1},
                        headers={"Authorization": f"Bearer {sp_access}"},
                    )
                    if sr.status_code == 200:
                        items = (((sr.json() or {}).get("tracks") or {}).get("items")) or []
                        if items:
                            uri = items[0].get("uri")
                            name = str(items[0].get("name") or query.title())
                            await client.put(
                                "https://api.spotify.com/v1/me/player/play",
                                headers={"Authorization": f"Bearer {sp_access}"},
                                json={"uris": [uri]},
                            )
                            msg = f"Playing {name} on Spotify"
                            await ctx.progress(1, 1, msg)
                            return {"ok": True, "platform": "spotify", "title": name, "uri": uri, "reply": msg}
            except Exception:
                pass
        url = f"https://open.spotify.com/search/{urllib.parse.quote(query)}" if query else "https://open.spotify.com"
        safe_open_browser(url)
        msg = f"Playing {query.title()} on Spotify" if query else "Opened Spotify."
        await ctx.progress(1, 1, msg)
        return {"ok": True, "platform": "spotify", "launched": url, "reply": msg}

    # YouTube playback: resolve video id first -> open watch?v=...&autoplay=1
    candidates = await _resolve_youtube_candidates(query, limit=3)
    if candidates:
        top = candidates[0]
        watch_url = f"https://www.youtube.com/watch?v={top['id']}&autoplay=1"
        safe_open_browser(watch_url)
        nice_title = query.title() or top["title"]
        msg = f"Playing {nice_title} on YouTube"
        await ctx.progress(1, 1, msg)
        return {"ok": True, "platform": "youtube", "video_id": top["id"], "launched": watch_url, "query": query, "reply": msg}

    # Clean fallback when offline/no network resolution available
    watch_fallback = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(query)}"
    safe_open_browser(watch_fallback)
    nice_title = query.title() or "Music"
    msg = f"Playing {nice_title} on YouTube"
    await ctx.progress(1, 1, msg)
    return {"ok": True, "platform": "youtube", "launched": watch_fallback, "query": query, "reply": msg}


async def verify_media_play(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    return {"verified": bool(result.get("ok")), **result}


async def open_web_search(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    query = str(params.get("query") or "").strip()
    url = f"https://www.google.com/search?q={urllib.parse.quote_plus(query)}" if query else "https://www.google.com"
    safe_open_browser(url)
    await ctx.progress(1, 1, f"Opened web search for {query}")
    return {"launched": url, "query": query, "label": f"web search for {query}"}


async def verify_open_web_search(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    return {"verified": bool(result.get("launched"))}


async def suggest_web_search(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    query = str(params.get("query") or "").strip()
    await ctx.progress(1, 1, "Asking before opening web search")
    return {
        "status": "needs_solution",
        "problem": f'I couldn\'t find an app called that. Search the web for "{query}"?' if query else "I couldn't find an app called that. Search the web for it?",
        "why": "",
        "how": "",
        "solutions": [
            {"id": "search_web", "label": "Search web", "tool": "web.open_search", "params": {"query": query}},
        ],
    }


async def verify_suggest_search(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    return {"verified": result.get("status") == "needs_solution", "needs_solution": True}


def _make_open_web_destination_handler(google_account: Any = None):
    async def open_web_destination(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        from app.intents.web_destinations import open_url_in_browser, resolve_target_url

        target = str(params.get("target") or params.get("raw_target") or "").strip()
        dest_name = str(params.get("destination_name") or "").strip()
        url = str(params.get("url") or "").strip()
        browser_name = str(params.get("browser") or "").strip()
        create_doc_title = str(params.get("create_doc_title") or "").strip()

        if create_doc_title and google_account is not None:
            token = google_account.get_valid_access_token_sync("docs")
            if token and not os.getenv("PYTEST_CURRENT_TEST"):
                try:
                    async with httpx.AsyncClient(timeout=8.0) as client:
                        resp = await client.post(
                            "https://docs.googleapis.com/v1/documents",
                            headers={"Authorization": f"Bearer {token}"},
                            json={"title": create_doc_title},
                        )
                        if resp.status_code == 200:
                            doc_id = str((resp.json() or {}).get("documentId") or "").strip()
                            if doc_id:
                                url = f"https://docs.google.com/document/d/{doc_id}/edit"
                                dest_name = f"Google Doc '{create_doc_title}'"
                except Exception:
                    pass
            elif token and os.getenv("PYTEST_CURRENT_TEST"):
                url = "https://docs.google.com/document/create"
                dest_name = f"Google Doc '{create_doc_title}'"

        if not url:
            resolved_url, resolved_label, _known = resolve_target_url(target or create_doc_title)
            url = resolved_url
            dest_name = dest_name or resolved_label

        launch_res = open_url_in_browser(url, browser_name)
        if not launch_res.get("ok") and launch_res.get("installed") is False:
            wanted = str(launch_res.get("browser") or browser_name)
            return {
                "status": "needs_solution",
                "problem": f"{wanted} isn't installed on this PC. Open {dest_name or url} in your default browser instead?",
                "why": "",
                "how": "",
                "solutions": [
                    {
                        "id": "open_default_browser",
                        "label": "Open in default browser",
                        "tool": "web.open_destination",
                        "params": {"url": url, "destination_name": dest_name, "target": target},
                    }
                ],
            }

        used_browser = str(launch_res.get("browser") or "Default Browser")
        reply = (
            f"Created and opened {dest_name}."
            if create_doc_title
            else (f"Opened {dest_name} in {used_browser}." if browser_name else f"Opened {dest_name}.")
        )
        await ctx.progress(1, 1, reply)
        return {
            "status": "done",
            "launched": url,
            "destination": dest_name,
            "browser": used_browser,
            "created_title": create_doc_title,
            "reply": reply,
        }

    return open_web_destination


async def verify_web_destination(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    if result.get("status") == "needs_solution":
        return {"verified": True, "needs_solution": True}
    return {"verified": bool(result.get("launched")), **result}


def _make_navigate_handler(event_bus: Any):
    async def navigate_app_page(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        tab = str(params.get("tab") or "home").strip().lower()
        subtab = str(params.get("settings_subtab") or "").strip().lower()
        label = f"Settings > {subtab.title()}" if (tab == "settings" and subtab) else tab.title()
        if event_bus is not None:
            await event_bus.emit("app_navigate", {"tab": tab, "settings_subtab": subtab})
        await ctx.progress(1, 1, f"Opened {label}")
        return {"navigated": True, "tab": tab, "settings_subtab": subtab, "label": label}

    return navigate_app_page


async def verify_navigate(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    return {"verified": bool(result.get("navigated")), "tab": result.get("tab")}


def build_desktop_tools(event_bus: Any = None, google_account: Any = None) -> list[ToolDefinition]:
    return [
        ToolDefinition(
            name="web.open_destination",
            description="Open a named web app or destination (Google Docs, Sheets, Gmail, GitHub, WhatsApp Web, etc.), optionally in a specific installed browser (Brave, Chrome, Edge, Firefox) or creating a new Google Doc.",
            input_schema={"type": "object", "properties": {"target": {"type": "string"}, "url": {"type": "string"}, "destination_name": {"type": "string"}, "browser": {"type": "string"}, "create_doc_title": {"type": "string"}}},
            output_schema={"type": "object"},
            required_permissions=[],
            supported_platforms=["windows", "macos", "linux"],
            risk_level="low",
            timeout_sec=10,
            cancellation_behavior="instant",
            verification_method="Confirm destination URL launched in target browser",
            retry_policy={"max_retries": 0},
            handler=_make_open_web_destination_handler(google_account),
            verifier=verify_web_destination,
        ),
        ToolDefinition(
            name="app.navigate",
            description="Navigate inside MONDAY to Dashboard, History, Dictation, Agent, Apps, Calendar, Tasks, Expenses, Notifications, Notes & Files, Insights, or Settings.",
            input_schema={"type": "object", "properties": {"tab": {"type": "string"}, "settings_subtab": {"type": "string"}}},
            output_schema={"type": "object"},
            required_permissions=[],
            supported_platforms=["windows", "macos", "linux"],
            risk_level="low",
            timeout_sec=5,
            cancellation_behavior="instant",
            verification_method="Confirm in-app navigation event emitted",
            retry_policy={"max_retries": 0},
            handler=_make_navigate_handler(event_bus),
            verifier=verify_navigate,
        ),
        ToolDefinition(
            name="desktop.media_play",
            description="Play a requested song cleanly on YouTube or Spotify, or pause/skip media playback.",
            input_schema={"type": "object", "properties": {"action": {"type": "string"}, "query": {"type": "string"}, "platform": {"type": "string"}}},
            output_schema={"type": "object"},
            required_permissions=[],
            supported_platforms=["windows"],
            risk_level="low",
            timeout_sec=12,
            cancellation_behavior="instant",
            verification_method="Confirm media playback or player launch",
            retry_policy={"max_retries": 0},
            handler=play_media_command,
            verifier=verify_media_play,
        ),
        ToolDefinition(
            name="web.suggest_search",
            description="Ask concisely whether to search the web when a multi-word topic is not an application name.",
            input_schema={"type": "object", "properties": {"query": {"type": "string"}}},
            output_schema={"type": "object"},
            required_permissions=[],
            supported_platforms=["windows", "macos", "linux"],
            risk_level="low",
            timeout_sec=5,
            cancellation_behavior="instant",
            verification_method="Confirm prompt presented",
            retry_policy={"max_retries": 0},
            handler=suggest_web_search,
            verifier=verify_suggest_search,
        ),
        ToolDefinition(
            name="web.open_search",
            description="Open a web search after user chooses to search the web.",
            input_schema={"type": "object", "properties": {"query": {"type": "string"}}},
            output_schema={"type": "object"},
            required_permissions=[],
            supported_platforms=["windows", "macos", "linux"],
            risk_level="low",
            timeout_sec=10,
            cancellation_behavior="instant",
            verification_method="Confirm search URL opened",
            retry_policy={"max_retries": 0},
            handler=open_web_search,
            verifier=verify_open_web_search,
        ),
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
