import asyncio
from pathlib import Path
import pytest

from app.core.events import EventBus
from app.db.database import Database
from app.permissions.engine import PermissionDeniedError, PermissionEngine, PermissionMode
from app.state.task_machine import TaskManager, TaskState


def test_default_deny_and_path_containment(tmp_path: Path):
    db = Database(tmp_path / "test.db")
    bus = EventBus()
    tm = TaskManager(db, bus)
    pe = PermissionEngine(db, bus, tm)

    # All optional folder permissions start ungranted
    folder = tmp_path / "authorized"
    folder.mkdir()
    dec = pe.check("files.write", str(folder), access_level="write")
    assert dec.allowed is False

    # Grant always_in_scope for authorized folder
    pe.grant(capability="files.write", scope=str(folder), mode=PermissionMode.ALWAYS_IN_SCOPE, access_level="write")

    # Inside scope allowed
    assert pe.check("files.write", str(folder / "sub" / "report.xlsx"), access_level="write").allowed is True
    # Outside scope denied
    outside = tmp_path / "other_folder"
    outside.mkdir()
    assert pe.check("files.write", str(outside / "secret.txt"), access_level="write").allowed is False
    # Path traversal explicitly blocked
    traversal = str(folder / ".." / "other_folder" / "secret.txt")
    assert pe.check("files.write", traversal, access_level="write").allowed is False


def test_ai_cannot_self_grant_and_allow_once_consumes(tmp_path: Path):
    db = Database(tmp_path / "test2.db")
    bus = EventBus()
    pe = PermissionEngine(db, bus)

    with pytest.raises(PermissionDeniedError):
        pe.grant(
            capability="terminal.execute",
            scope="*",
            mode=PermissionMode.ALWAYS_IN_SCOPE,
            actor="ai_model",
        )

    pe.grant(capability="spreadsheet.create", scope=str(tmp_path), mode=PermissionMode.ALLOW_ONCE, access_level="write")
    first = pe.check("spreadsheet.create", str(tmp_path / "a.xlsx"), access_level="write")
    second = pe.check("spreadsheet.create", str(tmp_path / "a.xlsx"), access_level="write")
    assert first.allowed is True
    assert second.allowed is False


def test_revocation_cancels_active_task_and_denial_isolates_unrelated(tmp_path: Path):
    async def _run():
        db = Database(tmp_path / "test3.db")
        bus = EventBus()
        tm = TaskManager(db, bus)
        pe = PermissionEngine(db, bus, tm)

        grant = pe.grant(
            capability="files.write",
            scope=str(tmp_path),
            mode=PermissionMode.ALWAYS_IN_SCOPE,
            access_level="write",
        )
        task = tm.create_task("Organize folder")
        ctrl = tm.get_control(task["id"])
        ctrl.required_permissions.add(("files.write", str(tmp_path.resolve())))
        await tm.update_task(task["id"], state=TaskState.EXECUTING)

        rev = await pe.revoke(grant["id"])
        assert task["id"] in rev["cancelled_tasks"]
        updated = tm.get_task(task["id"])
        assert updated["state"] == TaskState.CANCELLED.value

        # Unrelated built-in notes remain allowed
        assert pe.check("notes.write", "internal", access_level="write").allowed is True

    asyncio.run(_run())
