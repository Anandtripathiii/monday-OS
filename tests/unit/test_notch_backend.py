from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.database import Database
from app.main import create_app


def _make_app(tmp_path: Path):
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    cfg = Settings(
        repo_root=tmp_path,
        db_path=tmp_path / "monday_notch.db",
        workspace_root=ws,
        backup_root=tmp_path / "backups",
        brand={},
    )
    return create_app(cfg)


def test_notch_settings_migration_and_context(tmp_path: Path):
    db_path = tmp_path / "legacy_caps.db"
    db = Database(db_path)
    # Simulate legacy user who had hide_top_capsule enabled before notch migration
    db.execute("UPDATE users_preferences SET hide_top_capsule = 1, hide_top_notch = 0 WHERE id = 'default'")

    cfg = Settings(repo_root=tmp_path, db_path=db_path, workspace_root=tmp_path, backup_root=tmp_path / "backups", brand={})
    app = create_app(cfg)
    client = TestClient(app)

    # Patch using legacy key migrates cleanly to hide_top_notch without crashing
    res = client.patch("/api/v1/settings", json={
        "hide_top_capsule": True,
        "pill_only_while_dictating": True,
        "capsule_style": "solid",
        "island_position": "top",
    })
    assert res.status_code == 200
    assert res.json()["hide_top_notch"] == 1

    res2 = client.patch("/api/v1/settings", json={"hide_top_notch": False, "shortcut_agent": "Ctrl+Shift+K"})
    assert res2.status_code == 200
    assert res2.json()["hide_top_notch"] == 0
    assert res2.json()["shortcut_agent"] == "Ctrl+Shift+K"

    # Top notch 3-state visibility mode: hover (default), always, hidden
    assert res2.json().get("top_notch_mode") in (None, "hover")
    for mode, expected_hide in (("always", 0), ("hidden", 1), ("hover", 0)):
        r_mode = client.patch("/api/v1/settings", json={"top_notch_mode": mode})
        assert r_mode.status_code == 200
        assert r_mode.json()["top_notch_mode"] == mode
        assert r_mode.json()["hide_top_notch"] == expected_hide

    ctx = client.get("/api/v1/desktop/notch-context")
    assert ctx.status_code == 200
    body = ctx.json()
    assert "fullscreen" in body and "monitor" in body
