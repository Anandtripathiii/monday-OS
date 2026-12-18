import asyncio
from pathlib import Path
from docx import Document
import httpx
import openpyxl
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.permissions.engine import PermissionMode


def test_jit_permission_async_approval_and_hinglish_excel(tmp_path: Path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    app = create_app(
        Settings(
            db_path=tmp_path / "e2e.db",
            workspace_root=workspace,
            backup_root=tmp_path / "backups",
        )
    )

    # Verify WebSocket handshake works
    with TestClient(app) as ws_client:
        with ws_client.websocket_connect("/ws/events") as ws:
            hello = ws.receive_json()
            assert hello["type"] == "hello"

    async def _run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            res = (
                await client.post(
                    "/api/v1/voice/command",
                    json={
                        "text": "Hey Monday, mere monthly expenses ka Excel sheet banao charts ke saath",
                        "source": "voice",
                        "idempotency_key": "hinglish-excel-1",
                    },
                )
            ).json()
            task_id = res["task"]["id"]

            # Wait for pending permission request
            pending = []
            for _ in range(40):
                pending = (await client.get("/api/v1/permissions/requests")).json()
                if pending:
                    break
                await asyncio.sleep(0.03)
            assert len(pending) == 1
            req_id = pending[0]["id"]
            assert pending[0]["capability"] == "spreadsheet.create"

            # Resolve JIT permission as allow_once -> task resumes and completes with verification
            resolved = (
                await client.post(
                    f"/api/v1/permissions/requests/{req_id}/resolve",
                    json={"mode": PermissionMode.ALLOW_ONCE.value},
                )
            ).json()
            assert resolved["status"] == "approved"

            final_task = None
            for _ in range(60):
                t = (await client.get(f"/api/v1/tasks/{task_id}")).json()
                if t["state"] in ("completed", "failed", "cancelled"):
                    final_task = t
                    break
                await asyncio.sleep(0.05)

            assert final_task is not None
            assert final_task["state"] == "completed"
            assert final_task["verification"]["verified"] is True

            xlsx_path = Path(final_task["result"]["file_path"])
            assert xlsx_path.exists()
            wb = openpyxl.load_workbook(xlsx_path)
            assert len(wb["Dashboard"]._charts) == 2

            # Idempotency check: repeating same idempotency_key returns original task without duplicating
            dup = (
                await client.post(
                    "/api/v1/voice/command",
                    json={
                        "text": "Hey Monday, mere monthly expenses ka Excel sheet banao charts ke saath",
                        "source": "voice",
                        "idempotency_key": "hinglish-excel-1",
                    },
                )
            ).json()
            assert dup["task"]["id"] == task_id

    asyncio.run(_run())


def test_word_doc_status_query_and_emergency_stop(tmp_path: Path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    app = create_app(
        Settings(
            db_path=tmp_path / "e2e2.db",
            workspace_root=workspace,
            backup_root=tmp_path / "backups",
        )
    )
    client = TestClient(app)

    app.state.monday["permission_engine"].grant(
        capability="documents.create",
        scope=str(workspace),
        mode=PermissionMode.ALLOW_SESSION,
        access_level="write",
    )

    doc_res = client.post(
        "/api/v1/voice/command",
        json={
            "text": "Create a Word doc report on Network Security",
            "source": "text",
            "wait_for_completion": True,
        },
    ).json()
    assert doc_res["task"]["state"] == "completed"
    doc_path = Path(doc_res["task"]["result"]["file_path"])
    assert doc_path.exists()
    assert len(Document(doc_path).paragraphs) >= 2

    status = client.post("/api/v1/voice/command", json={"text": "What are you doing?", "source": "text"}).json()
    assert "last task" in status["reply"].lower() or "standby" in status["reply"].lower()

    stop = client.post("/api/v1/emergency-stop").json()
    assert stop["stopped"] is True


def test_desktop_tools_math_draft_and_voice_persona(tmp_path: Path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    app = create_app(
        Settings(
            db_path=tmp_path / "e2e3.db",
            workspace_root=workspace,
            backup_root=tmp_path / "backups",
        )
    )
    client = TestClient(app)

    # 1. Math evaluation
    m = client.post("/api/v1/voice/command", json={"text": "What is 15% of 2400", "source": "text"}).json()
    assert "360" in m["reply"]

    # 2. System status (time/date)
    st = client.post(
        "/api/v1/voice/command",
        json={"text": "What time is it?", "source": "text", "wait_for_completion": True},
    ).json()
    assert st["task"]["state"] == "completed"
    assert "local_time" in st["task"]["result"]

    # 3. Email draft creation
    em = client.post(
        "/api/v1/voice/command",
        json={"text": "Write an email about project milestone update", "source": "text", "wait_for_completion": True},
    ).json()
    assert em["task"]["state"] == "completed"
    assert (workspace / "Email_Draft.txt").exists()

    # 4. Switch voice persona to Male (Andrew) & Female (Ava)
    v_m = client.post("/api/v1/voice/command", json={"text": "Switch to male voice", "source": "text"}).json()
    assert "Andrew" in v_m["reply"]
    assert client.get("/api/v1/settings").json()["voice_name"] == "male"

    v_f = client.post("/api/v1/voice/command", json={"text": "Use female voice", "source": "text"}).json()
    assert "Ava" in v_f["reply"]
    assert client.get("/api/v1/settings").json()["voice_name"] == "female"

    # 4b. Natural human conversation, personalized Anand wake greeting & briefing
    client.patch("/api/v1/settings", json={"display_name": "Anand"})
    wake_hi = client.post("/api/v1/voice/command", json={"text": "Monday", "source": "voice"}).json()
    assert "anand" in wake_hi["reply"].lower()
    brief = client.post("/api/v1/voice/command", json={"text": "Update me on everything from phone and laptop", "source": "voice"}).json()
    assert "anand" in brief["reply"].lower() and "devices" in brief["reply"].lower()
    chat_how = client.post("/api/v1/voice/command", json={"text": "Hey Monday, how are you?", "source": "text"}).json()
    assert "great" in chat_how["reply"].lower()

    # 4c. Short remarks must reply naturally without triggering Wikipedia/web spam
    brb = client.post("/api/v1/voice/command", json={"text": "So, I'll be right back.", "source": "voice"}).json()
    assert brb["task"] is None and "right here" in brb["reply"].lower()
    gl = client.post("/api/v1/voice/command", json={"text": "Good Lord.", "source": "voice"}).json()
    assert gl["task"] is None and "got it" in gl["reply"].lower()

    # 4d. Barge-in immediate stop flag
    ss = app.state.monday["speech_service"]
    ss._stop_requested = False
    ss.request_immediate_stop()
    assert ss._stop_requested is True
    chat_tired = client.post("/api/v1/voice/command", json={"text": "I'm tired and have a lot of work", "source": "text"}).json()
    assert "breather" in chat_tired["reply"].lower() or "step by step" in chat_tired["reply"].lower()

    # 5. App control permission gate -> requires app.control permission when denied
    app.state.monday["permission_engine"].grant(
        capability="app.control",
        scope="desktop",
        mode=PermissionMode.DENY,
        access_level="execute",
    )
    blocked = client.post(
        "/api/v1/voice/command",
        json={"text": "Open Chrome", "source": "text", "wait_for_completion": True},
    ).json()
    assert blocked["task"]["state"] == "failed"
    assert "Deny" in blocked["task"]["error_message"]


def test_universal_app_tab_voice_approval_and_solution_loop(tmp_path: Path):
    from app.ai.gateway import AIGateway
    from app.tools.universal_control_tool import match_any_app

    # 1. Fuzzy matching across ANY installed PC app
    sample_apps = [
        {"name": "Brave", "app_id": "BraveSoftware.Brave", "kind": "startapp"},
        {"name": "Adobe Photoshop 2026", "app_id": "Adobe.PS", "kind": "startapp"},
        {"name": "Discord", "app_id": "Discord.Discord", "kind": "startapp"},
        {"name": "Visual Studio Code", "app_id": "VSCode.lnk", "kind": "shortcut"},
    ]
    assert match_any_app("brave", sample_apps)[0]["name"] == "Brave"
    assert match_any_app("photoshop", sample_apps)[0]["name"] == "Adobe Photoshop 2026"
    assert match_any_app("code", sample_apps)[0]["name"] == "Visual Studio Code"

    # 2. Universal intent routing (click, type, window, shortcut, inspect, and cross-device phone routing)
    gw = AIGateway()
    r_click = gw.parse_command("click Send button in WhatsApp")
    assert r_click.tool_name == "windows.universal_control" and r_click.params == {"action": "switch_or_click", "app_name": "WhatsApp", "element": "Send"}

    r_type = gw.parse_command("type Hello team and press enter in Discord")
    assert r_type.tool_name == "windows.universal_control" and r_type.params == {"action": "type", "text": "Hello team", "app_name": "Discord", "press_enter": True}

    r_win = gw.parse_command("minimize Spotify")
    assert r_win.tool_name == "windows.universal_control" and r_win.params == {"action": "window", "window_op": "minimize", "app_name": "Spotify"}

    r_sc = gw.parse_command("new tab in Brave")
    assert r_sc.tool_name == "windows.universal_control" and r_sc.params == {"action": "shortcut", "shortcut": "new tab", "app_name": "Brave"}

    r_insp = gw.parse_command("what's on my screen")
    assert r_insp.tool_name == "windows.universal_control" and r_insp.params == {"action": "inspect", "app_name": ""}

    r_phone = gw.parse_command("open WhatsApp on my phone")
    assert r_phone.tool_name == "windows.universal_control" and r_phone.params == {"action": "open", "app_name": "WhatsApp"}
    assert r_phone.target_hint == "android"

    # 3. Voice approval + collaborative problem-solution flow + cross-device phone dispatch
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    app = create_app(
        Settings(
            db_path=tmp_path / "e2e_uia.db",
            workspace_root=workspace,
            backup_root=tmp_path / "backups",
        )
    )

    async def _run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # Ask MONDAY to switch to a tab in Brave (app.control is ungranted -> asks with Why & How)
            res = (
                await client.post(
                    "/api/v1/voice/command",
                    json={"text": "Monday, go to YouTube tab of Brave", "source": "voice"},
                )
            ).json()
            task_id = res["task"]["id"]

            pending = []
            for _ in range(40):
                pending = (await client.get("/api/v1/permissions/requests")).json()
                if pending:
                    break
                await asyncio.sleep(0.03)
            assert len(pending) == 1
            assert pending[0]["capability"] == "app.control"

            # Approve by speaking "yes" -> orchestrator resolves permission and runs tool
            approve = (
                await client.post(
                    "/api/v1/voice/command",
                    json={"text": "Yes", "source": "voice"},
                )
            ).json()
            assert approve["intent"] == "permission.voice_resolved"

            # Wait until Brave tab check either completes or escalates to interactive solution
            for _ in range(80):
                t = (await client.get(f"/api/v1/tasks/{task_id}")).json()
                sols = (await client.get("/api/v1/solutions")).json()
                if sols or t["state"] in ("completed", "failed", "cancelled"):
                    break
                await asyncio.sleep(0.05)

            sols = (await client.get("/api/v1/solutions")).json()
            t = (await client.get(f"/api/v1/tasks/{task_id}")).json()
            if sols:
                assert sols[0]["problem"]
                assert sols[0]["why"]
                assert sols[0]["how"]
                assert len(sols[0]["solutions"]) >= 1
                cancel_res = (
                    await client.post(
                        "/api/v1/voice/command",
                        json={"text": "Cancel", "source": "voice"},
                    )
                ).json()
                assert cancel_res["intent"] == "solution.cancelled"
            else:
                assert t["state"] == "completed", f"Task failed unexpectedly: {t}"

            # Cross-device phone routing before pairing -> asks user to pair
            no_phone = (
                await client.post(
                    "/api/v1/voice/command",
                    json={"text": "Open WhatsApp on my phone", "source": "voice"},
                )
            ).json()
            assert "not paired" in no_phone["reply"].lower() or "pair" in no_phone["reply"].lower()

            # Pair an Android phone and dispatch "Open WhatsApp on my phone"
            pair_code = (await client.post("/api/v1/devices/pair/init")).json()["code"]
            paired = (
                await client.post(
                    "/api/v1/devices/pair/complete",
                    json={"code": pair_code, "device_name": "Anand Phone", "platform": "android", "capabilities": ["universal_app_launch"]},
                )
            ).json()
            phone_id = paired["device_id"]

            dispatched = (
                await client.post(
                    "/api/v1/voice/command",
                    json={"text": "Open WhatsApp on my phone", "source": "voice"},
                )
            ).json()
            assert dispatched["task"]["target_device_id"] == phone_id
            assert dispatched["task"]["state"] == "waiting_for_device"

            phone_pending = (await client.get(f"/api/v1/devices/{phone_id}/pending")).json()
            assert len(phone_pending) == 1
            assert phone_pending[0]["id"] == dispatched["task"]["id"]

            acked = (
                await client.post(
                    f"/api/v1/devices/{phone_id}/tasks/{phone_pending[0]['id']}/ack",
                    json={"ok": True, "message": "Launched WhatsApp on Anand Phone"},
                )
            ).json()
            assert acked["state"] == "completed"

    asyncio.run(_run())

def test_settings_update_event_and_restart_persistence(tmp_path: Path):
    settings = Settings(
        db_path=tmp_path / "settings.db",
        workspace_root=tmp_path / "workspace",
        backup_root=tmp_path / "backups",
    )
    patch = {"dictation_cleanup_level": "polished", "theme": "light"}
    with TestClient(create_app(settings)) as client:
        with client.websocket_connect("/ws/events") as socket:
            assert socket.receive_json()["type"] == "hello"
            updated = client.patch("/api/v1/settings", json=patch)
            assert updated.status_code == 200
            event = socket.receive_json()
            assert event["type"] == "settings_updated"
            assert all(event["payload"][key] == value for key, value in patch.items())

    with TestClient(create_app(settings)) as restarted:
        saved = restarted.get("/api/v1/settings").json()
        assert all(saved[key] == value for key, value in patch.items())
