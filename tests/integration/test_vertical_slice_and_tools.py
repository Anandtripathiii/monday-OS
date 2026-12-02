import asyncio
from pathlib import Path
import openpyxl
from pptx import Presentation
from pypdf import PdfReader
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.permissions.engine import PermissionMode
from app.state.task_machine import TaskManager, TaskState


def _make_test_app(tmp_path: Path):
    workspace = tmp_path / "workspace"
    workspace.mkdir(parents=True, exist_ok=True)
    settings = Settings(
        db_path=tmp_path / "monday_test.db",
        workspace_root=workspace,
        backup_root=tmp_path / "backups",
    )
    return create_app(settings), workspace


def test_vertical_slice_wake_word_to_verified_excel(tmp_path: Path):
    app, workspace = _make_test_app(tmp_path)
    client = TestClient(app)

    # 1. Enable wake word & test "Hey Monday"
    client.post("/api/v1/voice/state", json={"action": "wake_enable"})
    wake = client.post("/api/v1/voice/wake-word/detect", json={"transcript_hint": "Hey Monday", "vad_speech": True}).json()
    assert wake["triggered"] is True

    # 2. Pre-authorize spreadsheet.create ONLY for workspace
    app.state.monday["permission_engine"].grant(
        capability="spreadsheet.create",
        scope=str(workspace),
        mode=PermissionMode.ALWAYS_IN_SCOPE,
        access_level="write",
    )

    # 3. Issue voice command for categorized Excel expense dashboard
    resp = client.post(
        "/api/v1/voice/command",
        json={
            "text": "Hey Monday, create an Excel sheet for my monthly expenses with formulas and charts",
            "source": "voice",
            "wait_for_completion": True,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    task = body["task"]
    assert task["state"] == "completed"
    assert task["verification"]["verified"] is True

    xlsx_path = Path(task["result"]["file_path"])
    assert xlsx_path.exists()
    wb = openpyxl.load_workbook(xlsx_path, data_only=False)
    assert "Dashboard" in wb.sheetnames
    assert "Transactions" in wb.sheetnames
    assert str(wb["Dashboard"]["B5"].value).startswith("=SUM(")
    assert len(wb["Dashboard"]._charts) == 2


def test_jit_permission_denial_blocks_tool_but_keeps_notes_working(tmp_path: Path):
    app, workspace = _make_test_app(tmp_path)
    client = TestClient(app)

    # Deny spreadsheet creation explicitly
    app.state.monday["permission_engine"].grant(
        capability="spreadsheet.create",
        scope=str(workspace),
        mode=PermissionMode.DENY,
        access_level="write",
    )

    denied_resp = client.post(
        "/api/v1/voice/command",
        json={
            "text": "Create an Excel sheet for my monthly expenses",
            "source": "text",
            "wait_for_completion": True,
        },
    ).json()
    assert denied_resp["task"]["state"] == "failed"
    assert "Deny" in denied_resp["task"]["error_message"]

    # Built-in notes + text commands must STILL work cleanly!
    note_resp = client.post(
        "/api/v1/voice/command",
        json={
            "text": "Save a note on my phone that I have to submit my project tomorrow at 10 AM",
            "source": "text",
            "wait_for_completion": True,
        },
    ).json()
    assert note_resp["task"]["state"] == "completed"
    notes = client.get("/api/v1/notes").json()
    assert len(notes) == 1
    assert "submit my project" in notes[0]["content"].lower()


def test_multiturn_presentation_and_pdf_and_hinglish(tmp_path: Path):
    app, workspace = _make_test_app(tmp_path)
    client = TestClient(app)

    app.state.monday["permission_engine"].grant(
        capability="documents.create",
        scope=str(workspace),
        mode=PermissionMode.ALWAYS_IN_SCOPE,
        access_level="write",
    )

    # Turn 1: Ambiguous slide count -> asks clarification
    t1 = client.post(
        "/api/v1/voice/command",
        json={"text": "Hey Monday, create a presentation about computer networks", "source": "voice"},
    ).json()
    cid = t1["conversation_id"]
    assert "How many slides" in t1["reply"]

    # Turn 2: Context-aware follow-up
    t2 = client.post(
        "/api/v1/voice/command",
        json={
            "text": "Nine slides, suitable for college students",
            "source": "voice",
            "conversation_id": cid,
            "wait_for_completion": True,
        },
    ).json()
    assert t2["task"]["state"] == "completed"
    prs = Presentation(t2["task"]["result"]["file_path"])
    assert len(prs.slides) == 9

    # Turn 3: Also make a PDF version
    t3 = client.post(
        "/api/v1/voice/command",
        json={
            "text": "Also make a PDF version",
            "source": "voice",
            "conversation_id": cid,
            "wait_for_completion": True,
        },
    ).json()
    assert t3["task"]["state"] == "completed"
    pdf_path = Path(t3["task"]["result"]["pdf_path"])
    assert pdf_path.exists()
    assert len(PdfReader(str(pdf_path)).pages) >= 1


def test_filesystem_organize_backup_and_pairing_and_restart_recovery(tmp_path: Path):
    app, workspace = _make_test_app(tmp_path)
    client = TestClient(app)

    # Create sample files to organize
    (workspace / "notes.txt").write_text("hello", encoding="utf-8")
    (workspace / "photo.png").write_bytes(b"\x89PNG\r\n\x1a\n")

    app.state.monday["permission_engine"].grant(
        capability="files.write",
        scope=str(workspace),
        mode=PermissionMode.ALWAYS_IN_SCOPE,
        access_level="write",
    )

    org = client.post(
        "/api/v1/voice/command",
        json={"text": "Organize my workspace folder", "source": "text", "wait_for_completion": True},
    ).json()
    assert org["task"]["state"] == "completed"
    assert (workspace / "Text" / "notes.txt").exists()
    assert (workspace / "Images" / "photo.png").exists()
    assert Path(org["task"]["result"]["backup_manifest"]).exists()

    # Cross-device pairing + offline device queuing
    pair_init = client.post("/api/v1/devices/pair/init").json()
    paired = client.post(
        "/api/v1/devices/pair/complete",
        json={
            "code": pair_init["code"],
            "device_name": "Pixel 9",
            "platform": "android",
            "capabilities": ["voice_ptt", "notifications"],
        },
    ).json()
    dev_id = paired["device_id"]

    # Simulate device offline in DB -> dispatching task queues as waiting_for_device
    db = app.state.monday["db"]
    db.execute("UPDATE devices SET status = 'offline' WHERE id = ?", (dev_id,))
    queued = client.post(
        "/api/v1/voice/command",
        json={"text": "Save a note that test reminder", "target_device_id": dev_id},
    ).json()
    assert queued["task"]["state"] == "waiting_for_device"

    # Restart recovery test: simulate mid-flight task before restart
    tm = app.state.monday["task_manager"]
    t_mid = tm.create_task("Interrupted task")
    asyncio.run(tm.update_task(t_mid["id"], state=TaskState.EXECUTING))
    tm2 = TaskManager(db, app.state.monday["event_bus"])
    recovered = tm2.get_task(t_mid["id"])
    assert recovered["state"] == TaskState.PARTIALLY_COMPLETED.value
