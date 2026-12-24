from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.desktop.windows_native import _parse_hotkey_vks, _vk_pressed
from app.main import create_app


def _make_client(tmp_path: Path) -> TestClient:
    cfg = Settings(
        workspace_root=tmp_path / "ws",
        db_path=tmp_path / "monday.db",
    )
    app = create_app(cfg)
    return TestClient(app)


def test_sidepanel_preferences_and_conversation_crud(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        prefs = client.get("/api/v1/settings").json()
        assert prefs["side_panel_visibility"] == "show"
        assert prefs["side_panel_hidden_until"] == ""
        assert prefs["side_panel_positions_json"] == "{}"
        assert bool(prefs["side_panel_tips_dismissed"]) is False

        patched = client.patch(
            "/api/v1/settings",
            json={
                "side_panel_visibility": "hidden",
                "side_panel_hidden_until": "2099-01-01T00:00:00Z",
                "side_panel_positions_json": '{"487639118": 240}',
                "side_panel_tips_dismissed": True,
                "side_panel_locked": True,
                "shortcut_sidepanel": "Ctrl+Shift+H",
            },
        ).json()
        assert patched["side_panel_visibility"] == "hidden"
        assert patched["side_panel_hidden_until"] == "2099-01-01T00:00:00Z"
        assert patched["side_panel_positions_json"] == '{"487639118": 240}'
        assert bool(patched["side_panel_tips_dismissed"]) is True
        assert bool(patched["side_panel_locked"]) is True
        assert patched["shortcut_sidepanel"] == "Ctrl+Shift+H"

        created = client.post("/api/v1/conversations/new", json={"title": "Morning Brief"}).json()
        cid = created["id"]
        assert created["title"] == "Morning Brief"

        bad_rename = client.patch(f"/api/v1/conversations/{cid}", json={"title": "   "})
        assert bad_rename.status_code == 400

        renamed = client.patch(f"/api/v1/conversations/{cid}", json={"title": "Updated Brief"}).json()
        assert renamed["title"] == "Updated Brief"

        opened = client.post(f"/api/v1/conversations/{cid}/open").json()
        assert opened["id"] == cid
        assert opened["title"] == "Updated Brief"

        deleted = client.delete(f"/api/v1/conversations/{cid}").json()
        assert deleted["deleted"] is True

        missing = client.get(f"/api/v1/conversations/{cid}")
        assert missing.status_code == 404


def test_sidepanel_hotkey_vk_parsing_and_modifier_matching() -> None:
    assert _parse_hotkey_vks("Alt+`", (0x12, 0xC0)) == (0x12, 0xC0)
    assert _parse_hotkey_vks("Ctrl+Shift+H", (0x12, 0xC0)) == (0x11, 0x10, ord("H"))
    assert _vk_pressed({0xA4, 0xC0}, 0x12) is True  # LeftAlt satisfies Alt
    assert _vk_pressed({0xA5, 0xC0}, 0x12) is True  # RightAlt satisfies Alt
    assert _vk_pressed({0xA0}, 0x10) is True        # LeftShift satisfies Shift
    assert _vk_pressed({0xA3}, 0x11) is True        # RightCtrl satisfies Ctrl
    assert _vk_pressed({0xA4}, 0x11) is False
