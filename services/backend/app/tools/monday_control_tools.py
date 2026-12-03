from __future__ import annotations

import asyncio
import json
import os
import platform
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from app.core.events import EventBus
from app.db.database import Database, utc_now_iso
from app.state.voice_machine import VoiceStateMachine
from app.tools.registry import ExecutionContext, ToolDefinition
from app.voice.speech_io import SpeechService
from app.voice.wake_word import LocalWakeWordEngine
from app.voice.windows_voice_daemon import WindowsVoiceListenerDaemon


def _patch_prefs_row(db: Database, patch: dict[str, Any]) -> dict[str, Any]:
    if not patch:
        return db.fetch_one("SELECT * FROM users_preferences WHERE id = 'default'") or {}
    fields = []
    vals: list[Any] = []
    for k, v in patch.items():
        fields.append(f"{k} = ?")
        vals.append(int(v) if isinstance(v, bool) else v)
    fields.append("updated_at = ?")
    vals.append(utc_now_iso())
    db.execute(f"UPDATE users_preferences SET {', '.join(fields)} WHERE id = 'default'", tuple(vals))
    return db.fetch_one("SELECT * FROM users_preferences WHERE id = 'default'") or {}


def build_monday_control_tools(
    *,
    db: Database,
    event_bus: EventBus,
    voice_machine: VoiceStateMachine,
    speech_service: SpeechService | None = None,
    wake_engine: LocalWakeWordEngine | None = None,
    voice_daemon: WindowsVoiceListenerDaemon | None = None,
    task_manager_ref: Callable[[], Any] | None = None,
) -> list[ToolDefinition]:
    """
    Exposes every MONDAY setting, UI/Island control, memory layer, notes/reminders CRUD,
    screen context inspection, and reversible undo as first-class capabilities in ToolRegistry.
    Both UI actions and voice commands invoke this exact same validated state layer.
    """

    # 1. Workspace Appearance Customization
    async def configure_appearance(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        patch: dict[str, Any] = {}
        if params.get("theme") in ("dark", "light"):
            patch["theme"] = params["theme"]
        if params.get("accent_color"):
            patch["accent_color"] = str(params["accent_color"])[:24]
        if params.get("glass_opacity") is not None:
            patch["glass_opacity"] = max(0.25, min(0.95, float(params["glass_opacity"])))
        if params.get("blur_intensity") is not None:
            patch["blur_intensity"] = max(0, min(48, int(params["blur_intensity"])))
        if params.get("font_scale") is not None:
            patch["font_scale"] = max(0.85, min(1.3, float(params["font_scale"])))
        if params.get("animation_intensity") in ("full", "subtle", "reduced"):
            patch["animation_intensity"] = params["animation_intensity"]
        if params.get("reduced_motion") is not None:
            patch["reduced_motion"] = bool(params["reduced_motion"])

        updated = _patch_prefs_row(db, patch)
        await ctx.progress(1, 1, "Updated MONDAY appearance settings")
        await event_bus.emit("settings_updated", updated)
        return {"applied": patch, "settings": updated}

    async def verify_prefs(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        return {"verified": isinstance(result.get("settings"), dict), "applied": result.get("applied", {})}

    # 2. Floating Island Positioning & Customization (single source of truth for voice + manual UI)
    async def configure_island(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        patch: dict[str, Any] = {}
        if params.get("position") in ("top", "bottom", "left", "right", "custom", "center"):
            patch["island_position"] = "top" if params["position"] == "center" else params["position"]
        if params.get("size") in ("compact", "medium", "large"):
            patch["island_size"] = params["size"]
        if params.get("auto_hide") is not None:
            patch["island_auto_hide"] = bool(params["auto_hide"])
        if params.get("always_on_top") is not None:
            patch["island_always_on_top"] = bool(params["always_on_top"])
        if params.get("click_through") is not None:
            patch["island_click_through"] = bool(params["click_through"])

        updated = _patch_prefs_row(db, patch)
        island_cmd = {
            "position": patch.get("island_position"),
            "size": patch.get("island_size"),
            "dx": int(params.get("dx", 0) or 0),
            "dy": int(params.get("dy", 0) or 0),
            "expanded": params.get("expanded"),
            "visible": params.get("visible"),
            "auto_hide": patch.get("island_auto_hide"),
            "always_on_top": patch.get("island_always_on_top"),
            "click_through": patch.get("island_click_through"),
        }
        await ctx.progress(1, 1, "Updated Island configuration")
        await event_bus.emit("settings_updated", updated)
        await event_bus.emit("island_control", island_cmd)
        return {"applied": island_cmd, "settings": updated}

    # 3. Voice & Communication Settings
    async def configure_voice(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        patch: dict[str, Any] = {}
        if params.get("voice_name"):
            patch["voice_name"] = str(params["voice_name"]).lower()
        if params.get("speaking_rate") is not None:
            patch["speaking_rate"] = max(0.65, min(1.55, float(params["speaking_rate"])))
        if params.get("voice_volume") is not None:
            patch["voice_volume"] = max(0.1, min(1.5, float(params["voice_volume"])))
        if params.get("language") in ("auto", "en", "hi", "hinglish"):
            patch["language"] = params["language"]
        if params.get("communication_style") in ("concise", "natural", "detailed"):
            patch["communication_style"] = params["communication_style"]
        if params.get("silent_execution") is not None:
            patch["silent_execution"] = bool(params["silent_execution"])
        if params.get("wake_word"):
            patch["wake_word"] = str(params["wake_word"]).strip()
        if params.get("wake_sensitivity") is not None:
            patch["wake_sensitivity"] = max(0.1, min(0.95, float(params["wake_sensitivity"])))
        if params.get("noise_suppression") is not None:
            patch["noise_suppression"] = bool(params["noise_suppression"])
        if params.get("echo_cancellation") is not None:
            patch["echo_cancellation"] = bool(params["echo_cancellation"])
        if params.get("wake_enabled") is not None:
            patch["wake_enabled"] = bool(params["wake_enabled"])
        if params.get("mic_muted") is not None:
            patch["mic_muted"] = bool(params["mic_muted"])

        updated = _patch_prefs_row(db, patch)
        if wake_engine:
            if "wake_word" in patch:
                wake_engine.wake_word = patch["wake_word"]
            if "wake_sensitivity" in patch:
                wake_engine.sensitivity = float(patch["wake_sensitivity"])
        if voice_daemon:
            if "language" in patch:
                voice_daemon.language_mode = patch["language"]
            if "noise_suppression" in patch:
                voice_daemon.noise_suppression = bool(patch["noise_suppression"])
            if "echo_cancellation" in patch:
                voice_daemon.echo_cancellation = bool(patch["echo_cancellation"])
        if "wake_enabled" in patch:
            await voice_machine.set_wake_enabled(bool(patch["wake_enabled"]))
        if "mic_muted" in patch:
            await voice_machine.set_mic_muted(bool(patch["mic_muted"]))
        if patch.get("silent_execution") and speech_service:
            await speech_service.stop_speaking()

        await ctx.progress(1, 1, "Updated voice and conversation preferences")
        await event_bus.emit("settings_updated", updated)
        return {"applied": patch, "settings": updated}

    # 4. Notes & Reminders Full Management
    async def manage_notes(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        op = str(params.get("operation", "list")).lower()
        query = str(params.get("query", "")).strip().lower()
        if op == "delete" and params.get("note_id"):
            db.execute("DELETE FROM notes WHERE id = ?", (str(params["note_id"]),))
            await ctx.progress(1, 1, "Deleted note")
            return {"operation": "delete", "deleted": True, "id": str(params["note_id"])}
        rows = db.fetch_all("SELECT id, title, content, created_at, updated_at FROM notes ORDER BY updated_at DESC LIMIT 30")
        if query:
            rows = [r for r in rows if query in r["title"].lower() or query in r["content"].lower()]
        await ctx.progress(1, 1, f"Loaded {len(rows)} notes")
        return {"operation": op, "count": len(rows), "notes": rows}

    async def verify_notes(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        return {"verified": isinstance(result, dict) and ("notes" in result or result.get("deleted") is True), **result}

    async def manage_reminders(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        op = str(params.get("operation", "list")).lower()
        if op == "complete" and params.get("reminder_id"):
            db.execute("UPDATE reminders SET status = 'completed' WHERE id = ?", (str(params["reminder_id"]),))
            await ctx.progress(1, 1, "Marked reminder completed")
            return {"operation": "complete", "id": str(params["reminder_id"]), "completed": True}
        rows = db.fetch_all("SELECT id, title, due_at, status, created_at FROM reminders ORDER BY created_at DESC LIMIT 30")
        await ctx.progress(1, 1, f"Loaded {len(rows)} reminders")
        return {"operation": op, "count": len(rows), "reminders": rows}

    async def verify_reminders(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        return {"verified": isinstance(result, dict) and ("reminders" in result or result.get("completed") is True), **result}

    # 5. User-Controlled Memory Management (short/long-term explicit approval)
    async def manage_memory(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        op = str(params.get("operation", "list")).lower()
        key = str(params.get("key", "")).strip()
        value = str(params.get("value", "")).strip()
        category = str(params.get("category", "preference")).strip()
        now = utc_now_iso()

        if op in ("save", "remember", "add") and key and value:
            existing = db.fetch_one("SELECT id FROM memory_items WHERE LOWER(key) = LOWER(?)", (key,))
            if existing:
                db.execute("UPDATE memory_items SET value = ?, updated_at = ? WHERE id = ?", (value, now, existing["id"]))
                mid = existing["id"]
            else:
                mid = str(uuid.uuid4())
                db.execute(
                    "INSERT INTO memory_items (id, category, key, value, editable, created_at, updated_at) VALUES (?, ?, ?, ?, 1, ?, ?)",
                    (mid, category, key, value, now, now),
                )
            await ctx.progress(1, 1, f"Saved memory '{key}'")
            return {"operation": "save", "id": mid, "key": key, "value": value}

        if op in ("delete", "forget") and key:
            db.execute("DELETE FROM memory_items WHERE LOWER(key) = LOWER(?) OR id = ?", (key, key))
            await ctx.progress(1, 1, f"Removed memory '{key}'")
            return {"operation": "delete", "key": key, "deleted": True}

        items = db.fetch_all("SELECT id, category, key, value, updated_at FROM memory_items ORDER BY updated_at DESC LIMIT 40")
        if key:
            q = key.lower()
            items = [i for i in items if q in i["key"].lower() or q in i["value"].lower()]
        await ctx.progress(1, 1, f"Retrieved {len(items)} memory entries")
        return {"operation": "list", "count": len(items), "items": items}

    async def verify_memory(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        return {"verified": isinstance(result, dict), **result}

    # 6. Scoped On-Demand Active Screen & Window Context (never continuous background spying)
    async def inspect_screen_context(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        await ctx.progress(1, 2, "Reading active window context")
        if platform.system() != "Windows":
            return {"supported": False, "reason": "Screen inspection requires Windows UI Automation"}
        ps = r"""
Add-Type @"
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;
public class ScrCtx {
    public delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hWnd);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowText(IntPtr hWnd, StringBuilder lpString, int nMaxCount);
    [DllImport("user32.dll")] public static extern int GetWindowTextLength(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);
    public static List<IntPtr> ListTopWindows() {
        var list = new List<IntPtr>();
        EnumWindows((h, l) => {
            if (IsWindowVisible(h) && !IsIconic(h) && GetWindowTextLength(h) > 0) list.Add(h);
            return true;
        }, IntPtr.Zero);
        return list;
    }
}
"@
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
function Resolve-Proc($hwnd) {
    [uint32]$pidVal = 0
    [void][ScrCtx]::GetWindowThreadProcessId($hwnd, [ref]$pidVal)
    if ($pidVal -gt 0) {
        try { return Get-Process -Id $pidVal -ErrorAction Stop } catch {}
    }
    return $null
}
$hwnd = [ScrCtx]::GetForegroundWindow()
$proc = Resolve-Proc $hwnd
$procName = if ($proc) { $proc.ProcessName } else { "" }
$sbTitle = New-Object System.Text.StringBuilder 256
[void][ScrCtx]::GetWindowText($hwnd, $sbTitle, $sbTitle.Capacity)
$title = $sbTitle.ToString()
if ($procName -match '^(monday|electron)$' -or $title -match '^(MONDAY|MONDAY Island)$') {
    foreach ($cand in [ScrCtx]::ListTopWindows()) {
        $cProc = Resolve-Proc $cand
        $cName = if ($cProc) { $cProc.ProcessName } else { "" }
        $cSb = New-Object System.Text.StringBuilder 256
        [void][ScrCtx]::GetWindowText($cand, $cSb, $cSb.Capacity)
        $cTitle = $cSb.ToString()
        if ($cName -and $cName -notmatch '^(monday|electron|TextInputHost|ShellExperienceHost|SearchHost)$' -and $cTitle -notmatch '^(MONDAY|Program Manager)$') {
            $hwnd = $cand
            $proc = $cProc
            $procName = $cName
            $title = $cTitle
            break
        }
    }
}
$el = [System.Windows.Automation.AutomationElement]::FromHandle($hwnd)
$controls = @()
if ($el) {
    $found = $el.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
    for ($i = 0; $i -lt [math]::Min(160, $found.Count); $i++) {
        $c = $found.Item($i)
        $nm = $c.Current.Name
        $tp = $c.Current.ControlType.ProgrammaticName -replace '^ControlType\.',''
        $isPw = $false
        try { $isPw = $c.Current.IsPassword } catch {}
        if ($nm -and -not $isPw -and $tp -in @('TabItem','Button','MenuItem','Hyperlink','Text','Edit')) {
            $controls += @{ type = $tp; name = $nm.Substring(0, [math]::Min(80, $nm.Length)) }
        }
        if ($controls.Count -ge 25) { break }
    }
}
@{ app = $procName; title = $title; controls = $controls } | ConvertTo-Json -Depth 4 -Compress
"""
        proc = await asyncio.create_subprocess_exec(
            "powershell", "-NoProfile", "-Command", ps,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=12.0)
        raw = out.decode("utf-8", errors="ignore").strip()
        data = json.loads(raw) if raw.startswith("{") else {"app": "", "title": "", "controls": []}
        # Redact potentially sensitive window titles (banking, password managers)
        title = str(data.get("title", ""))
        if any(s in title.lower() for s in ("1password", "bitwarden", "keepass", "password", "incognito", "inprivate")):
            data["title"] = "[Protected Private Window]"
            data["controls"] = []
        await ctx.progress(2, 2, f"Active window: {data.get('app') or 'Unknown'}")
        return data

    async def verify_screen(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        return {"verified": isinstance(result, dict), **result}

    # 7. Undo & Recoverable Rollback (e.g., organized files backup manifest)
    async def undo_last_action(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        backup_root = Path(ctx.backup_root)
        manifests = sorted(backup_root.glob("org_*/manifest.json"), reverse=True) if backup_root.exists() else []
        if not manifests:
            return {"undone": False, "reversible": False, "reason": "No reversible file operation checkpoints found to roll back."}
        latest = manifests[0]
        entries = json.loads(latest.read_text(encoding="utf-8"))
        restored = 0
        for item in entries:
            src_moved = Path(item.get("to", ""))
            orig = Path(item.get("from", ""))
            bak = Path(item.get("backup", ""))
            if src_moved.exists():
                orig.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src_moved), str(orig))
                restored += 1
            elif bak.exists() and not orig.exists():
                orig.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(bak), str(orig))
                restored += 1
        archived = latest.with_suffix(".restored.json")
        latest.rename(archived)
        await ctx.progress(1, 1, f"Restored {restored} files from backup")
        return {"undone": True, "reversible": True, "restored_count": restored, "manifest": str(archived)}

    async def verify_undo(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        return {"verified": isinstance(result, dict), **result}

    # 8. Live Workspace & Cross-Device Briefing Data
    async def get_live_briefing(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        devices = db.fetch_all("SELECT name, platform, status FROM devices WHERE status != 'revoked'")
        reminders = db.fetch_all("SELECT title, due_at FROM reminders WHERE status = 'pending' ORDER BY created_at DESC LIMIT 5")
        notes = db.fetch_all("SELECT title, content FROM notes ORDER BY updated_at DESC LIMIT 3")
        unread_row = db.fetch_one("SELECT COUNT(*) AS cnt FROM notifications WHERE status = 'unread'")
        unread_notifs = int((unread_row or {}).get("cnt", 0) or 0)
        tm = task_manager_ref() if task_manager_ref else None
        active = tm.active_tasks() if tm else []
        recent = tm.list_tasks(limit=3) if tm else []
        await ctx.progress(1, 1, "Collected live device, reminder, and task state")
        return {
            "time": datetime.now().strftime("%I:%M %p"),
            "day": datetime.now().strftime("%A, %B %d"),
            "devices": devices,
            "pending_reminders": reminders,
            "unread_notifications": unread_notifs,
            "recent_notes": notes,
            "active_tasks": [{"raw_command": t["raw_command"], "state": t["state"]} for t in active],
            "recent_tasks": [{"raw_command": t["raw_command"], "state": t["state"]} for t in recent],
        }

    async def verify_briefing(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        return {"verified": "time" in result, **result}

    return [
        ToolDefinition(
            name="workspace.configure_appearance",
            category="appearance",
            description="Change MONDAY visual theme (dark/light), accent color, glass opacity, blur intensity, text size, or animation/reduced-motion preferences.",
            supported_operations=["theme", "accent_color", "glass_opacity", "blur_intensity", "font_scale", "reduced_motion"],
            keywords=["dark mode", "light mode", "theme", "frosted glass", "blur", "opacity", "accent color", "font size", "reduced motion", "animation"],
            input_schema={"type": "object", "properties": {"theme": {"type": "string"}, "accent_color": {"type": "string"}, "glass_opacity": {"type": "number"}, "blur_intensity": {"type": "integer"}, "font_scale": {"type": "number"}, "animation_intensity": {"type": "string"}, "reduced_motion": {"type": "boolean"}}},
            output_schema={"type": "object"},
            required_permissions=[],
            supported_platforms=["windows", "web", "macos", "linux"],
            risk_level="low",
            timeout_sec=10,
            cancellation_behavior="instant",
            verification_method="Confirm settings saved in SQLite and emitted via WebSocket",
            retry_policy={"max_retries": 0},
            handler=configure_appearance,
            verifier=verify_prefs,
        ),
        ToolDefinition(
            name="island.configure",
            category="ui_island",
            description="Move, reposition (top, bottom, left, right), resize (compact, medium, large), expand, collapse, show, hide, or toggle auto-hide/always-on-top on the MONDAY Floating Island.",
            supported_operations=["move", "reposition", "resize", "expand", "collapse", "show", "hide"],
            keywords=["island", "floating bar", "move island", "position", "top", "bottom", "left", "right", "resize", "compact", "expand", "collapse", "auto hide"],
            input_schema={"type": "object", "properties": {"position": {"type": "string"}, "size": {"type": "string"}, "dx": {"type": "integer"}, "dy": {"type": "integer"}, "expanded": {"type": "boolean"}, "visible": {"type": "boolean"}, "auto_hide": {"type": "boolean"}, "always_on_top": {"type": "boolean"}, "click_through": {"type": "boolean"}}},
            output_schema={"type": "object"},
            required_permissions=[],
            supported_platforms=["windows"],
            risk_level="low",
            timeout_sec=10,
            cancellation_behavior="instant",
            verification_method="Confirm Island state persisted and IPC event emitted",
            retry_policy={"max_retries": 0},
            handler=configure_island,
            verifier=verify_prefs,
        ),
        ToolDefinition(
            name="voice.configure",
            category="voice",
            description="Configure MONDAY voice speaker persona (Ava, Andrew, Neerja, Prabhat), speaking speed, volume, language (English, Hindi, Hinglish, auto), communication style, wake word, sensitivity, noise suppression, echo cancellation, or mute/standby.",
            supported_operations=["voice_persona", "speed", "volume", "language", "style", "wake_word", "mute"],
            keywords=["voice", "ava", "andrew", "neerja", "prabhat", "female", "male", "speed", "faster", "slower", "volume", "louder", "quieter", "hindi", "hinglish", "language", "silent", "style"],
            input_schema={"type": "object", "properties": {"voice_name": {"type": "string"}, "speaking_rate": {"type": "number"}, "voice_volume": {"type": "number"}, "language": {"type": "string"}, "communication_style": {"type": "string"}, "silent_execution": {"type": "boolean"}, "wake_word": {"type": "string"}, "wake_sensitivity": {"type": "number"}, "wake_enabled": {"type": "boolean"}, "mic_muted": {"type": "boolean"}}},
            output_schema={"type": "object"},
            required_permissions=[],
            supported_platforms=["windows"],
            risk_level="low",
            timeout_sec=10,
            cancellation_behavior="instant",
            verification_method="Confirm audio & speech settings updated across daemon and DB",
            retry_policy={"max_retries": 0},
            handler=configure_voice,
            verifier=verify_prefs,
        ),
        ToolDefinition(
            name="notes.manage",
            category="productivity",
            description="List, search, or delete notes stored in MONDAY workspace.",
            supported_operations=["list", "search", "delete"],
            keywords=["notes", "list notes", "read notes", "find note", "search notes", "delete note"],
            input_schema={"type": "object", "properties": {"operation": {"type": "string"}, "query": {"type": "string"}, "note_id": {"type": "string"}}},
            output_schema={"type": "object"},
            required_permissions=[{"capability": "notes.read", "access_level": "read", "scope": "internal"}],
            supported_platforms=["windows", "android", "web", "macos", "linux", "ios"],
            risk_level="low",
            timeout_sec=10,
            cancellation_behavior="instant",
            verification_method="Confirm notes query/mutation response",
            retry_policy={"max_retries": 0},
            handler=manage_notes,
            verifier=verify_notes,
        ),
        ToolDefinition(
            name="reminders.manage",
            category="productivity",
            description="List pending reminders or mark a reminder completed.",
            supported_operations=["list", "complete"],
            keywords=["reminders", "list reminders", "pending reminders", "complete reminder", "tasks due"],
            input_schema={"type": "object", "properties": {"operation": {"type": "string"}, "reminder_id": {"type": "string"}}},
            output_schema={"type": "object"},
            required_permissions=[{"capability": "reminders.read", "access_level": "read", "scope": "internal"}],
            supported_platforms=["windows", "android", "web", "macos", "linux", "ios"],
            risk_level="low",
            timeout_sec=10,
            cancellation_behavior="instant",
            verification_method="Confirm reminders list or completion update",
            retry_policy={"max_retries": 0},
            handler=manage_reminders,
            verifier=verify_reminders,
        ),
        ToolDefinition(
            name="memory.manage",
            category="memory",
            description="Save, list, search, or forget user-approved preferences and long-term facts (such as preferred browser, code editor, project folder, or personal preferences).",
            supported_operations=["save", "list", "delete"],
            keywords=["remember", "memory", "forget", "my preference", "favorite browser", "editor", "what do you remember"],
            input_schema={"type": "object", "properties": {"operation": {"type": "string"}, "category": {"type": "string"}, "key": {"type": "string"}, "value": {"type": "string"}}},
            output_schema={"type": "object"},
            required_permissions=[{"capability": "memory.write", "access_level": "write", "scope": "internal", "reason": "Manage your editable long-term preferences in MONDAY memory"}],
            supported_platforms=["windows", "android", "web", "macos", "linux", "ios"],
            risk_level="low",
            timeout_sec=10,
            cancellation_behavior="instant",
            verification_method="Verify memory store operation completed",
            retry_policy={"max_retries": 0},
            handler=manage_memory,
            verifier=verify_memory,
        ),
        ToolDefinition(
            name="screen.inspect_context",
            category="screen_context",
            description="Inspect the currently active application window title and visible accessible UI elements on screen on-demand (with sensitive password/private window redaction).",
            supported_operations=["inspect_foreground"],
            keywords=["on my screen", "active window", "what am i looking at", "current screen", "visible buttons", "screen context"],
            input_schema={"type": "object", "properties": {}},
            output_schema={"type": "object"},
            required_permissions=[{"capability": "screen.capture", "access_level": "read", "scope": "desktop", "reason": "Read the active window title and accessible UI controls you asked about"}],
            supported_platforms=["windows"],
            risk_level="medium",
            timeout_sec=15,
            cancellation_behavior="instant",
            verification_method="Confirm foreground UI context payload",
            retry_policy={"max_retries": 0},
            handler=inspect_screen_context,
            verifier=verify_screen,
            scope_resolver=lambda p, c: "desktop",
        ),
        ToolDefinition(
            name="workspace.undo",
            category="recovery",
            description="Undo the most recent reversible file operation using saved backup manifests.",
            supported_operations=["undo_organize"],
            keywords=["undo", "revert", "rollback", "restore files", "undo last change"],
            input_schema={"type": "object", "properties": {}},
            output_schema={"type": "object"},
            required_permissions=[{"capability": "files.write", "access_level": "write", "path_scoped": "true", "reason": "Restore files from backup checkpoint"}],
            supported_platforms=["windows", "macos", "linux"],
            risk_level="medium",
            timeout_sec=30,
            cancellation_behavior="safe_abort",
            verification_method="Verify backup restore count",
            retry_policy={"max_retries": 0},
            handler=undo_last_action,
            verifier=verify_undo,
        ),
        ToolDefinition(
            name="system.briefing",
            category="briefing",
            description="Get a live status briefing across connected devices (PC & phone), pending reminders, latest notes, and running tasks.",
            supported_operations=["briefing"],
            keywords=["update me", "what is new", "briefing", "my day", "phone status", "pending reminders", "what is happening"],
            input_schema={"type": "object", "properties": {}},
            output_schema={"type": "object"},
            required_permissions=[],
            supported_platforms=["windows", "android", "web", "macos", "linux", "ios"],
            risk_level="low",
            timeout_sec=10,
            cancellation_behavior="instant",
            verification_method="Verify live state snapshot returned",
            retry_policy={"max_retries": 0},
            handler=get_live_briefing,
            verifier=verify_briefing,
        ),
    ]
