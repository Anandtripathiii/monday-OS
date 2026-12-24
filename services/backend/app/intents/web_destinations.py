from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.browser_open import safe_open_browser


@dataclass(frozen=True)
class WebDestination:
    id: str
    name: str
    url: str
    aliases: tuple[str, ...]
    create_url: str | None = None
    create_aliases: tuple[str, ...] = ()


WEB_DESTINATIONS: tuple[WebDestination, ...] = (
    WebDestination(
        id="google_docs",
        name="Google Docs",
        url="https://docs.google.com/document/",
        create_url="https://docs.google.com/document/create",
        aliases=("google doc", "google docs", "docs", "gdocs", "gdoc", "g doc", "g docs"),
        create_aliases=("new doc", "new google doc", "blank google doc", "blank doc", "create google doc", "naya google doc"),
    ),
    WebDestination(
        id="google_sheets",
        name="Google Sheets",
        url="https://docs.google.com/spreadsheets/",
        create_url="https://docs.google.com/spreadsheets/create",
        aliases=("google sheet", "google sheets", "sheets", "gsheets", "gsheet"),
        create_aliases=("new sheet", "new google sheet", "blank sheet", "blank google sheet", "new spreadsheet"),
    ),
    WebDestination(
        id="google_slides",
        name="Google Slides",
        url="https://docs.google.com/presentation/",
        create_url="https://docs.google.com/presentation/create",
        aliases=("google slide", "google slides", "slides", "gslides"),
        create_aliases=("new slide", "new google slide", "new slides", "new presentation"),
    ),
    WebDestination(
        id="gmail",
        name="Gmail",
        url="https://mail.google.com/",
        create_url="https://mail.google.com/mail/?view=cm&fs=1",
        aliases=("gmail", "google mail", "g mail"),
        create_aliases=("compose gmail", "new gmail"),
    ),
    WebDestination(
        id="google_calendar",
        name="Google Calendar",
        url="https://calendar.google.com/",
        create_url="https://calendar.google.com/calendar/r/eventedit",
        aliases=("google calendar", "gcal", "g calendar", "g cal"),
        create_aliases=("new calendar event",),
    ),
    WebDestination(
        id="google_drive",
        name="Google Drive",
        url="https://drive.google.com/",
        aliases=("google drive", "gdrive", "g drive", "drive"),
    ),
    WebDestination(
        id="google_meet",
        name="Google Meet",
        url="https://meet.google.com/",
        create_url="https://meet.google.com/new",
        aliases=("google meet", "gmeet", "meet"),
        create_aliases=("new google meet", "new meet", "new meeting"),
    ),
    WebDestination(
        id="google_keep",
        name="Google Keep",
        url="https://keep.google.com/",
        aliases=("google keep", "keep"),
    ),
    WebDestination(
        id="google_maps",
        name="Google Maps",
        url="https://maps.google.com/",
        aliases=("google maps", "maps", "google map"),
    ),
    WebDestination(
        id="google_tasks",
        name="Google Tasks",
        url="https://tasks.google.com/",
        aliases=("google tasks", "google task", "gtasks"),
    ),
    WebDestination(
        id="youtube",
        name="YouTube",
        url="https://www.youtube.com/",
        aliases=("youtube", "yt"),
    ),
    WebDestination(
        id="youtube_music",
        name="YouTube Music",
        url="https://music.youtube.com/",
        aliases=("youtube music", "yt music", "ytmusic"),
    ),
    WebDestination(
        id="chatgpt",
        name="ChatGPT",
        url="https://chatgpt.com/",
        aliases=("chatgpt", "chat gpt"),
    ),
    WebDestination(
        id="claude",
        name="Claude",
        url="https://claude.ai/",
        aliases=("claude", "claude ai"),
    ),
    WebDestination(
        id="gemini",
        name="Gemini",
        url="https://gemini.google.com/",
        aliases=("gemini", "google gemini"),
    ),
    WebDestination(
        id="perplexity",
        name="Perplexity",
        url="https://www.perplexity.ai/",
        aliases=("perplexity", "perplexity ai"),
    ),
    WebDestination(
        id="github",
        name="GitHub",
        url="https://github.com/",
        aliases=("github", "git hub"),
    ),
    WebDestination(
        id="linkedin",
        name="LinkedIn",
        url="https://www.linkedin.com/",
        aliases=("linkedin", "linked in"),
    ),
    WebDestination(
        id="whatsapp_web",
        name="WhatsApp Web",
        url="https://web.whatsapp.com/",
        aliases=("whatsapp web", "whats app web", "wa web"),
    ),
    WebDestination(
        id="notion",
        name="Notion",
        url="https://www.notion.so/",
        aliases=("notion",),
    ),
    WebDestination(
        id="canvas",
        name="Canvas",
        url="https://canvas.instructure.com/",
        aliases=("canvas", "canvas lms", "canvas web"),
    ),
    WebDestination(
        id="outlook_web",
        name="Outlook Web",
        url="https://outlook.office.com/mail/",
        aliases=("outlook web", "outlook mail web", "outlook online", "owa"),
    ),
    WebDestination(
        id="jira",
        name="Jira",
        url="https://id.atlassian.com/",
        aliases=("jira",),
    ),
    WebDestination(
        id="linear",
        name="Linear",
        url="https://linear.app/",
        aliases=("linear",),
    ),
    WebDestination(
        id="spotify_web",
        name="Spotify Web",
        url="https://open.spotify.com/",
        aliases=("spotify web",),
    ),
    WebDestination(
        id="figma",
        name="Figma",
        url="https://www.figma.com/",
        aliases=("figma",),
    ),
    WebDestination(
        id="x",
        name="X",
        url="https://x.com/",
        aliases=("x.com", "twitter"),
    ),
)

_ALIAS_INDEX: dict[str, tuple[WebDestination, bool]] = {}
for _dest in WEB_DESTINATIONS:
    for _al in _dest.aliases:
        _ALIAS_INDEX[_al.lower()] = (_dest, False)
    for _cal in _dest.create_aliases:
        _ALIAS_INDEX[_cal.lower()] = (_dest, True)

BROWSER_ALIASES: dict[str, tuple[str, tuple[str, ...]]] = {
    "brave": ("Brave", ("brave", "brave browser")),
    "chrome": ("Google Chrome", ("chrome", "google chrome")),
    "edge": ("Microsoft Edge", ("edge", "msedge", "microsoft edge")),
    "firefox": ("Mozilla Firefox", ("firefox", "mozilla firefox")),
    "opera": ("Opera", ("opera", "opera browser", "opera gx")),
    "vivaldi": ("Vivaldi", ("vivaldi", "vivaldi browser")),
}

_BROWSER_TOKEN_TO_CANON: dict[str, str] = {}
for _bk, (_blabel, _bals) in BROWSER_ALIASES.items():
    for _a in _bals:
        _BROWSER_TOKEN_TO_CANON[_a] = _bk

_KNOWN_BROWSER_PATHS: dict[str, tuple[str, ...]] = {
    "brave": (
        r"%ProgramFiles%\BraveSoftware\Brave-Browser\Application\brave.exe",
        r"%ProgramFiles(x86)%\BraveSoftware\Brave-Browser\Application\brave.exe",
        r"%LocalAppData%\BraveSoftware\Brave-Browser\Application\brave.exe",
    ),
    "chrome": (
        r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
        r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
        r"%LocalAppData%\Google\Chrome\Application\chrome.exe",
    ),
    "edge": (
        r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
        r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
        r"%LocalAppData%\Microsoft\Edge\Application\msedge.exe",
    ),
    "firefox": (
        r"%ProgramFiles%\Mozilla Firefox\firefox.exe",
        r"%ProgramFiles(x86)%\Mozilla Firefox\firefox.exe",
        r"%LocalAppData%\Mozilla Firefox\firefox.exe",
    ),
    "opera": (
        r"%LocalAppData%\Programs\Opera\opera.exe",
        r"%LocalAppData%\Programs\Opera GX\opera.exe",
        r"%ProgramFiles%\Opera\opera.exe",
    ),
    "vivaldi": (
        r"%LocalAppData%\Vivaldi\Application\vivaldi.exe",
        r"%ProgramFiles%\Vivaldi\Application\vivaldi.exe",
    ),
}

_BROWSER_CACHE: dict[str, dict[str, str]] | None = None


def _norm_phrase(text: str) -> str:
    clean = re.sub(r"[^\w\s\.]", " ", (text or "").lower())
    return re.sub(r"\s+", " ", clean).strip()


def lookup_web_destination(phrase: str) -> tuple[WebDestination, str, bool] | None:
    """Resolve spoken phrase to (WebDestination, url_to_open, is_create)."""
    raw = _norm_phrase(phrase)
    if not raw:
        return None
    # Strip polite fillers like "my ", "the ", "website", "web app"
    trimmed = re.sub(r"^(?:the|my|a|an)\s+", "", raw).strip()
    trimmed = re.sub(r"\s+(?:website|webpage|site|web\s+app)$", "", trimmed).strip()

    for candidate in (raw, trimmed):
        hit = _ALIAS_INDEX.get(candidate)
        if hit:
            dest, is_create = hit
            return dest, (dest.create_url or dest.url) if is_create else dest.url, is_create

    # Handle "new google doc" / "new sheet" variations not verbatim in create_aliases
    if trimmed.startswith(("new ", "create ")):
        tail = re.sub(r"^(?:new|create)\s+(?:a\s+|an\s+|blank\s+)?", "", trimmed).strip()
        hit = _ALIAS_INDEX.get(tail)
        if hit:
            dest, _ = hit
            if dest.create_url:
                return dest, dest.create_url, True
            return dest, dest.url, False

    return None


def normalize_browser_name(phrase: str) -> tuple[str, str] | None:
    low = _norm_phrase(phrase)
    low = re.sub(r"\s+browser$", "", low).strip() or low
    canon = _BROWSER_TOKEN_TO_CANON.get(low)
    if canon:
        return canon, BROWSER_ALIASES[canon][0]
    for tok, ckey in _BROWSER_TOKEN_TO_CANON.items():
        if re.search(rf"\b{re.escape(tok)}\b", low):
            return ckey, BROWSER_ALIASES[ckey][0]
    return None


def detect_installed_browsers(force_refresh: bool = False) -> dict[str, dict[str, str]]:
    """
    Detect installed browsers via Windows Registry (StartMenuInternet & App Paths),
    Start Menu shortcuts, PATH, and standard Windows install paths.
    """
    global _BROWSER_CACHE
    if _BROWSER_CACHE is not None and not force_refresh:
        return dict(_BROWSER_CACHE)

    found: dict[str, dict[str, str]] = {}
    if platform.system() != "Windows":
        _BROWSER_CACHE = found
        return found

    # 1. Windows Registry: Clients\StartMenuInternet + App Paths
    try:
        import winreg

        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(hive, r"SOFTWARE\Clients\StartMenuInternet") as root:
                    idx = 0
                    while True:
                        try:
                            sub_name = winreg.EnumKey(root, idx)
                            idx += 1
                            with winreg.OpenKey(root, rf"{sub_name}\shell\open\command") as cmd_key:
                                val, _ = winreg.QueryValueEx(cmd_key, None)
                                exe = str(val or "").strip().strip('"').split('"')[0].strip()
                                if exe and os.path.exists(exe):
                                    low = f"{sub_name} {exe}".lower()
                                    for bkey, (blabel, bals) in BROWSER_ALIASES.items():
                                        if bkey not in found and any(a.replace(" ", "") in low.replace(" ", "") for a in bals):
                                            found[bkey] = {"id": bkey, "name": blabel, "exe": exe, "source": "registry"}
                        except OSError:
                            break
            except OSError:
                pass

            for bkey, (blabel, _) in BROWSER_ALIASES.items():
                if bkey in found:
                    continue
                exe_name = "msedge.exe" if bkey == "edge" else f"{bkey}.exe"
                try:
                    with winreg.OpenKey(hive, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe_name}") as ap_key:
                        val, _ = winreg.QueryValueEx(ap_key, None)
                        exe = str(val or "").strip().strip('"')
                        if exe and os.path.exists(exe):
                            found[bkey] = {"id": bkey, "name": blabel, "exe": exe, "source": "app_paths"}
                except OSError:
                    pass
    except Exception:
        pass

    # 2. Known Program Files / LocalAppData paths & PATH
    for bkey, (blabel, _) in BROWSER_ALIASES.items():
        if bkey in found:
            continue
        for raw_p in _KNOWN_BROWSER_PATHS.get(bkey, ()):
            exp = os.path.expandvars(raw_p)
            if os.path.exists(exp):
                found[bkey] = {"id": bkey, "name": blabel, "exe": exp, "source": "disk"}
                break
        if bkey not in found:
            exe_name = "msedge.exe" if bkey == "edge" else f"{bkey}.exe"
            on_path = shutil.which(exe_name)
            if on_path:
                found[bkey] = {"id": bkey, "name": blabel, "exe": on_path, "source": "path"}

    # 3. Start Menu shortcut fallback (handles custom user installs)
    for bkey, (blabel, _) in BROWSER_ALIASES.items():
        if bkey in found:
            continue
        for menu_dir in (
            Path(os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs")),
            Path(os.path.expandvars(r"%ProgramData%\Microsoft\Windows\Start Menu\Programs")),
        ):
            if not menu_dir.exists():
                continue
            for lnk in menu_dir.rglob("*.lnk"):
                if bkey in lnk.stem.lower():
                    found[bkey] = {"id": bkey, "name": blabel, "exe": str(lnk), "source": "start_menu"}
                    break
            if bkey in found:
                break

    _BROWSER_CACHE = found
    return dict(found)


def open_url_in_browser(url: str, browser_name: str = "") -> dict[str, Any]:
    """Open URL either in the explicitly requested installed browser or default browser."""
    if not browser_name.strip():
        ok = safe_open_browser(url)
        return {"ok": ok, "launched": url, "browser": "Default Browser"}

    norm = normalize_browser_name(browser_name)
    if norm is None:
        return {
            "ok": False,
            "installed": False,
            "browser": browser_name.strip(),
            "url": url,
            "error": f"Unknown browser '{browser_name.strip()}'.",
        }

    bkey, blabel = norm
    installed = detect_installed_browsers()
    entry = installed.get(bkey)
    if not entry:
        return {
            "ok": False,
            "installed": False,
            "browser": blabel,
            "browser_id": bkey,
            "url": url,
            "available": [v["name"] for v in installed.values()],
        }

    if os.getenv("MONDAY_DISABLE_BROWSER_OPEN") == "1" or os.getenv("PYTEST_CURRENT_TEST"):
        return {"ok": True, "installed": True, "launched": url, "browser": blabel, "exe": entry["exe"], "suppressed": True}

    exe = entry["exe"]
    try:
        if exe.lower().endswith(".lnk"):
            subprocess.Popen(["cmd", "/c", "start", "", exe, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.Popen([exe, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"ok": True, "installed": True, "launched": url, "browser": blabel, "exe": exe}
    except Exception as exc:
        return {"ok": False, "installed": True, "browser": blabel, "url": url, "error": str(exc)}


def resolve_target_url(target_phrase: str) -> tuple[str, str, bool]:
    """
    Resolve a target phrase to (url, human_label, is_known_destination).
    Never invents placeholder words like 'BROWSER'.
    """
    hit = lookup_web_destination(target_phrase)
    if hit:
        dest, url, _is_create = hit
        return url, dest.name, True

    clean = (target_phrase or "").strip().rstrip(".")
    if "." in clean and " " not in clean:
        url = clean if clean.startswith(("http://", "https://")) else f"https://{clean}"
        return url, clean, True

    return f"https://www.google.com/search?q={urllib.parse.quote_plus(clean)}", clean, False


def parse_open_in_browser(cmd: str) -> dict[str, str] | None:
    """
    Match English and Hinglish commands like:
      - open google doc in brave
      - open youtube in edge
      - in firefox open github
      - brave me google doc kholo / brave mein youtube khol do
      - google doc brave me kholo
    Returns {"target": ..., "browser": ...} or None.
    """
    raw = (cmd or "").strip().rstrip(".")
    if not raw:
        return None

    patterns = (
        # Hinglish prefix browser: "brave me google doc kholo" / "chrome mein gmail open karo"
        r"^(?:in|on|inside)?\s*(?P<browser>brave(?:\s+browser)?|google\s+chrome|chrome|microsoft\s+edge|edge|mozilla\s+firefox|firefox|opera(?:\s+gx)?|vivaldi)\s+(?:me|mein|m|par|pe)\s+(?P<target>.+?)\s+(?:kholo|khol\s*do|open\s*karo|chalu\s*karo|open|launch)$",
        # Hinglish suffix browser: "google doc brave me kholo"
        r"^(?:please\s+)?(?P<target>.+?)\s+(?P<browser>brave(?:\s+browser)?|google\s+chrome|chrome|microsoft\s+edge|edge|mozilla\s+firefox|firefox|opera(?:\s+gx)?|vivaldi)\s+(?:me|mein|m|par|pe)\s+(?:kholo|khol\s*do|open\s*karo|chalu\s*karo)$",
        # English: "open <thing> in/on/via <browser>" (also handles Hinglish verb tails)
        r"^(?:please\s+)?(?:open|launch|go\s+to|start|kholo)\s+(?P<target>.+?)\s+(?:in|on|inside|via|using|with)\s+(?P<browser>[a-zA-Z0-9\s\.\-]+?)(?:\s+(?:kholo|khol\s*do|open\s*karo))?$",
        # Prefix English: "in brave open google doc"
        r"^(?:in|on|using)\s+(?P<browser>[a-zA-Z0-9\s\.\-]+?)\s+(?:open|launch|go\s+to)\s+(?P<target>.+)$",
    )
    for pat in patterns:
        m = re.match(pat, raw, re.IGNORECASE)
        if not m:
            continue
        target = m.group("target").strip()
        browser = m.group("browser").strip()
        # Exclude tab-switching phrasing handled elsewhere ("tab of ...")
        if re.search(r"\btab$", target, re.IGNORECASE):
            continue
        if normalize_browser_name(browser):
            return {"target": target, "browser": browser}
    return None


def parse_web_destination_command(cmd: str) -> dict[str, Any] | None:
    """
    Match direct web destination commands like:
      - open google doc / google docs / docs / gdocs
      - open new google doc / new google sheet
      - google doc kholo / youtube khol do
      - open whatsapp web / outlook web / chatgpt / gmail / canvas
    Note: defers compound play commands like "open youtube and play ..." to desktop.media_play.
    """
    raw = (cmd or "").strip().rstrip(".")
    if not raw:
        return None
    low = raw.lower()
    if ("youtube" in low or "spotify" in low) and "youtube music" not in low and any(v in low for v in ("play ", "song", "track")):
        return None

    m = re.match(r"^(?:please\s+)?(?:open|launch|go\s+to|start|visit|kholo)\s+(.+)$", raw, re.IGNORECASE)
    phrase = m.group(1).strip() if m else ""
    if not phrase:
        hm = re.match(r"^(.+?)\s+(?:kholo|khol\s*do|khol\s*de|chalu\s*karo|open\s*karo)$", raw, re.IGNORECASE)
        if hm:
            phrase = hm.group(1).strip()
    if not phrase:
        return None

    phrase_clean = re.sub(r"\s+(?:please|right\s+now|for\s+me)$", "", phrase, flags=re.IGNORECASE).strip()
    hit = lookup_web_destination(phrase_clean)
    if hit:
        dest, url, is_create = hit
        return {"destination_id": dest.id, "destination_name": dest.name, "url": url, "is_create": is_create, "raw_target": phrase_clean}
    return None
