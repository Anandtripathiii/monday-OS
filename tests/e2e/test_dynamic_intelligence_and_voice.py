from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.permissions.engine import PermissionMode
from app.tools.registry import ExecutionContext, ToolDefinition


def _make_app(tmp_path: Path):
    ws = tmp_path / "workspace"
    ws.mkdir()
    app = create_app(
        Settings(
            db_path=tmp_path / "dynamic_test.db",
            workspace_root=ws,
            backup_root=tmp_path / "backups",
        )
    )
    return app, ws


def test_dynamic_extensible_capability_discovery_without_code_edits(tmp_path: Path):
    app, _ = _make_app(tmp_path)
    registry = app.state.monday["tool_registry"]

    async def schedule_handler(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        await ctx.progress(1, 1, "Scheduled calendar event")
        return {"event_created": True, "raw": params}

    async def schedule_verify(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        return {"verified": bool(result.get("event_created"))}

    # Dynamically register a completely unseen tool at runtime (no gateway.py edits!)
    registry.register(
        ToolDefinition(
            name="calendar.schedule_meeting",
            category="calendar",
            description="Schedule a calendar meeting or appointment with attendees and agenda.",
            supported_operations=["schedule", "meeting", "appointment"],
            keywords=["calendar", "schedule", "meeting", "appointment", "invite", "agenda"],
            input_schema={"type": "object", "properties": {"raw_command": {"type": "string"}}},
            output_schema={"type": "object"},
            required_permissions=[],
            supported_platforms=["windows", "android"],
            risk_level="low",
            timeout_sec=10,
            cancellation_behavior="instant",
            verification_method="Verify event created flag",
            retry_policy={"max_retries": 0},
            handler=schedule_handler,
            verifier=schedule_verify,
        )
    )

    client = TestClient(app)
    res = client.post(
        "/api/v1/voice/command",
        json={
            "text": "Schedule a calendar meeting appointment for design review",
            "source": "voice",
            "wait_for_completion": True,
        },
    ).json()
    assert res["task"] is not None
    assert res["task"]["intent"] == "calendar.schedule_meeting"
    assert res["task"]["state"] == "completed"


def test_unified_island_appearance_memory_multistep_and_undo(tmp_path: Path):
    app, ws = _make_app(tmp_path)
    client = TestClient(app)

    # 1. Voice-driven Island positioning & size -> single source of truth in SQLite
    isl = client.post(
        "/api/v1/voice/command",
        json={"text": "Move the island to bottom and make it compact", "source": "voice"},
    ).json()
    assert isl["task"]["state"] == "completed"
    prefs = client.get("/api/v1/settings").json()
    assert prefs["island_position"] == "bottom"
    assert prefs["island_size"] == "compact"

    # 2. Voice self-correction + Appearance control -> switches to light theme & reduced motion
    app_res = client.post(
        "/api/v1/voice/command",
        json={"text": "No actually switch to light theme and reduced motion", "source": "voice"},
    ).json()
    assert app_res["task"]["state"] == "completed"
    prefs2 = client.get("/api/v1/settings").json()
    assert prefs2["theme"] == "light"
    assert prefs2["reduced_motion"] == 1

    # 3. Personal Memory write requires user permission, then saves & recalls
    app.state.monday["permission_engine"].grant(
        capability="memory.write",
        scope="internal",
        mode=PermissionMode.ALLOW_SESSION,
        access_level="write",
    )
    mem_save = client.post(
        "/api/v1/voice/command",
        json={"text": "Remember that my favorite code editor is VS Code", "source": "voice", "wait_for_completion": True},
    ).json()
    assert mem_save["task"]["state"] == "completed"
    mem_list = client.post(
        "/api/v1/voice/command",
        json={"text": "What do you remember?", "source": "voice", "wait_for_completion": True},
    ).json()
    assert "vs code" in str(mem_list["task"]["result"]).lower()

    # 4. Dynamic multi-step composition + recoverable undo
    (ws / "draft.txt").write_text("hello", encoding="utf-8")
    app.state.monday["permission_engine"].grant(
        capability="files.write",
        scope=str(ws),
        mode=PermissionMode.ALWAYS_IN_SCOPE,
        access_level="write",
    )
    multi = client.post(
        "/api/v1/voice/command",
        json={"text": "Organize my workspace folder and then list my notes", "source": "text", "wait_for_completion": True},
    ).json()
    assert multi["task"]["state"] == "completed"
    assert multi["task"]["progress_total"] == 2
    assert (ws / "Text" / "draft.txt").exists()

    undone = client.post("/api/v1/workspace/undo").json()
    assert undone["task"]["state"] == "completed"
    assert undone["task"]["result"]["undone"] is True
    assert (ws / "draft.txt").exists()


def test_multilingual_wake_diagnostics_and_skill_toggle(tmp_path: Path):
    from app.state.voice_machine import VoiceStateMachine
    from app.core.events import EventBus
    from app.voice.wake_word import LocalWakeWordEngine

    # Devanagari + Hinglish wake phrases
    vm = VoiceStateMachine(EventBus())
    vm._wake_enabled = True
    we = LocalWakeWordEngine(vm, wake_word="Monday", sensitivity=0.65)
    assert we.score_transcript_fragment("मंडे खोलो chrome", vad_speech=True).triggered is True
    assert we.score_transcript_fragment("Monday open VS Code", vad_speech=True).triggered is True

    app, _ = _make_app(tmp_path)
    client = TestClient(app)

    # Trigger one command so latency metrics populate
    client.post("/api/v1/voice/command", json={"text": "What is 10 + 15", "source": "text"})

    diag = client.get("/api/v1/voice/diagnostics").json()
    assert "vad_sensitivity" in diag
    assert "noise_suppression" in diag
    assert "echo_cancellation" in diag
    assert diag["last_plan_ms"] is not None

    # Disable & re-enable modular skill cleanly
    off = client.post("/api/v1/tools/web.research/toggle", json={"enabled": False}).json()
    assert off["enabled"] is False
    on = client.post("/api/v1/tools/web.research/toggle", json={"enabled": True}).json()
    assert on["enabled"] is True


def test_v1_voice_loop_echo_prompt_leak_and_app_launcher_fixes(tmp_path: Path, monkeypatch):
    from app.voice.windows_voice_daemon import _collapse_stutter_loops, _is_mostly_echo
    from app.ai.gateway import AIGateway, sanitize_user_reply
    from app.tools.universal_control_tool import (
        _is_noise_entry,
        _launch_entry,
        control_window_any_app,
        match_any_app,
    )

    # 1. Whisper repetition loop & echo cancellation
    collapsed_mon, heavy_mon = _collapse_stutter_loops(" ".join(["Monday,"] * 25))
    assert heavy_mon is True
    assert collapsed_mon.lower().strip(", ") == "monday"

    collapsed_spam, heavy_spam = _collapse_stutter_loops(" ".join(["Adobe Premiere Pro 2027"] * 20))
    assert heavy_spam is True

    spoken = "Hey ANAND, I'm Monday. I'm right here with you—tell me what you need."
    assert _is_mostly_echo("Hey ANAND, I'm Monday", spoken) is True
    assert _is_mostly_echo("I'm right here with you", "", spoken) is True
    assert _is_mostly_echo("Monday stop", spoken) is False

    # 2. Prompt leak & raw tool JSON sanitization
    assert sanitize_user_reply("Based on the information provided, here are some key capabilities: windows.app_control") == ""
    assert sanitize_user_reply('{"tool": "monday_voice", "params": {"action": "stop"}}') == ""
    assert sanitize_user_reply("Sure, I opened Chrome for you.") == "Sure, I opened Chrome for you."

    # 3. Hinglish, trailing "app", shopping list, and tab closing intents
    gw = AIGateway()
    p_close = gw.parse_command("Close Outlook app")
    assert p_close.params["window_op"] == "close"
    assert p_close.params["app_name"] == "Outlook"

    p_kholo = gw.parse_command("Brave kholo")
    assert p_kholo.params["action"] == "open"
    assert p_kholo.params["app_name"] == "Brave"

    p_list = gw.parse_command("Make shopping list milk and eggs")
    assert p_list.tool_name == "notes.create"

    p_tab = gw.parse_command("Close Python tab")
    assert p_tab.tool_name == "windows.universal_control"
    assert p_tab.params["shortcut"] == "close tab"
    assert p_tab.params["tab_hint"] == "Python"

    # 4. App discovery noise filtering & fuzzy rejection of py.exe / wab.exe
    assert _is_noise_entry("NVIDIA Platform Controllers", "C:\\Program Files\\NVIDIA", "installed_dir") is True
    assert _is_noise_entry("Defragment and Optimize Drives", "dfrgui.exe", "startapp") is True
    sample_apps = [
        {"name": "Steam", "app_id": "{7C5A40EF-A0FB-4BFC-874A-C0F2E0B9FA8E}\\Steam\\Steam.exe", "kind": "startapp"},
        {"name": "Brave", "app_id": "C:\\Program Files\\BraveSoftware\\Brave.exe", "kind": "app_path"},
        {"name": "py", "app_id": "C:\\Windows\\py.exe", "kind": "app_path"},
        {"name": "wab", "app_id": "C:\\Program Files\\Windows Mail\\wab.exe", "kind": "app_path"},
    ]
    assert match_any_app("your own", sample_apps) == []
    assert match_any_app("YouTube tab", sample_apps) == []
    steam_hits = match_any_app("Steam Gaming App", sample_apps)
    assert steam_hits and steam_hits[0]["name"] == "Steam"

    # 5. GUID KnownFolder AppID MUST launch via explorer.exe shell:AppsFolder\..., NEVER cmd /c start!
    launched_cmds: list[list[str]] = []
    monkeypatch.setattr("subprocess.Popen", lambda args, **kw: launched_cmds.append(list(args)))
    res_launch = asyncio.run(_launch_entry(sample_apps[0]))
    monkeypatch.undo()
    assert res_launch["launched"] is True
    assert res_launch["method"] == "appsfolder"
    assert launched_cmds[0][0] == "explorer.exe"
    assert launched_cmds[0][1].startswith("shell:AppsFolder\\{7C5A40EF")

    # 6. Protected process close guard
    prot = asyncio.run(control_window_any_app("close", "monday"))
    assert prot["ok"] is False and prot["reason"] == "protected_process"

    # 7. Emergency stop clears pending_solutions + diagnostics endpoint returns telemetry
    app, _ = _make_app(tmp_path)
    client = TestClient(app)
    orch = app.state.monday["orchestrator"]
    orch.pending_solutions["sol-1"] = {
        "id": "sol-1",
        "task_id": "task-1",
        "conversation_id": "cid-1",
        "problem": "Test problem",
        "solutions": [{"id": "opt1", "label": "Launch Notepad", "tool": "windows.universal_control", "params": {"action": "open", "app_name": "Notepad"}}],
    }
    es = client.post("/api/v1/emergency-stop").json()
    assert es["stopped"] is True
    assert len(orch.pending_solutions) == 0

    diag_ev = client.get("/api/v1/diagnostics/events").json()
    assert "events" in diag_ev and "voice" in diag_ev and "latency" in diag_ev
    diag_exp = client.get("/api/v1/diagnostics/export").json()
    assert diag_exp["registered_tools_count"] > 10

    # 8. Stale solution prompt auto-dismisses when user issues an unrelated new command
    app.state.monday["permission_engine"].grant(
        capability="system.read",
        scope="local-desktop",
        mode=PermissionMode.ALLOW_SESSION,
        access_level="read",
    )
    orch.pending_solutions["sol-stale"] = {
        "id": "sol-stale",
        "task_id": es.get("cancelled_task_ids", ["task-stale"])[0] if es.get("cancelled_task_ids") else "task-stale",
        "conversation_id": "cid-stale",
        "problem": "Old unresolved prompt",
        "solutions": [{"id": "opt1", "label": "Open Defragment", "tool": "windows.universal_control", "params": {"action": "open", "app_name": "Defragment"}}],
    }
    sys_res = client.post("/api/v1/voice/command", json={"text": "What time is it?", "source": "voice", "wait_for_completion": True}).json()
    assert sys_res["task"]["state"] == "completed", f"intent={sys_res.get('intent')} err={sys_res['task'].get('error_message')} step={sys_res['task'].get('current_step_label')}"
    assert "sol-stale" not in orch.pending_solutions
