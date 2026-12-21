from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.desktop.windows_native import get_battery_status_fast, get_user_idle_seconds
from app.main import create_app


def _make_app(tmp_path: Path):
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    return create_app(
        Settings(
            repo_root=tmp_path,
            db_path=tmp_path / "monday_perf_unit.db",
            workspace_root=ws,
            backup_root=tmp_path / "backups",
            brand={},
        )
    )


def test_performance_mode_defaults_lazy_and_switches(tmp_path: Path):
    app = _make_app(tmp_path)
    client = TestClient(app)

    s = client.get("/api/v1/settings").json()
    assert s["performance_mode"] == "balanced"

    perf = client.get("/api/v1/system/performance").json()
    assert perf["performance_mode"] == "balanced"
    assert perf["idle_unload_sec"] == 900
    assert perf["models"]["speech_whisper"]["loaded"] is False
    assert perf["models"]["tuned_router"]["loaded"] is False
    assert perf["models"]["semantic_index"]["loaded"] is False
    assert perf["models"]["local_llm"]["loaded"] is False

    # Balanced keeps heavy neural embedders off at idle
    assert app.state.monday["tool_registry"].semantic_index.auto_neural_warmup is False
    assert app.state.monday["tuning_engine"].allow_neural is False

    # Switching to Fast allows warmup; switching to Light resets to 120s timeout
    p_fast = client.patch("/api/v1/settings", json={"performance_mode": "fast"}).json()
    assert p_fast["performance_mode"] == "fast"
    assert app.state.monday["tool_registry"].semantic_index.auto_neural_warmup is True
    assert app.state.monday["tuning_engine"].allow_neural is True

    p_light = client.patch("/api/v1/settings", json={"performance_mode": "light"}).json()
    assert p_light["performance_mode"] == "light"
    perf2 = client.get("/api/v1/system/performance").json()
    assert perf2["idle_unload_sec"] == 120
    assert app.state.monday["tool_registry"].semantic_index.auto_neural_warmup is False

    # Fast ctypes helpers do not crash or spawn processes
    bat = get_battery_status_fast()
    assert "percent" in bat and "battery_saver" in bat
    assert get_user_idle_seconds() >= 0.0

    # Window visibility hook updates notification service cleanly
    vis = client.post("/api/v1/desktop/window-visibility", json={"main_window_hidden": True}).json()
    assert vis["main_window_hidden"] is True
    assert app.state.monday["notif_service"].main_window_hidden is True
