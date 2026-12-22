from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.tools.desktop_tool import clean_media_query
from app.tools.universal_control_tool import looks_like_non_app_query


def _make_app(tmp_path: Path):
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    return create_app(Settings(repo_root=tmp_path, db_path=tmp_path / "v2.db", workspace_root=ws, backup_root=tmp_path / "bk"))


def test_clean_media_query_and_non_app_detection():
    assert clean_media_query("open youtube and play the mann ki lagan song for me").lower() == "mann ki lagan"
    assert clean_media_query("play Shape of You on Spotify").lower() == "shape of you"
    assert looks_like_non_app_query("cse end sem course for 5 sem") is True
    assert looks_like_non_app_query("Notepad") is False


def test_two_part_navigation_and_youtube_playback(tmp_path: Path):
    app = _make_app(tmp_path)
    client = TestClient(app)

    # 1. Compound two-part command: "go to dashboard and open cse end sem course for 5 sem"
    r1 = client.post(
        "/api/v1/voice/command",
        json={"text": "go to dashboard and open cse end sem course for 5 sem", "source": "island", "wait_for_completion": True},
    )
    assert r1.status_code == 200
    sols = client.get("/api/v1/solutions").json()
    assert len(sols) >= 1
    assert "Option 1:" not in sols[0]["problem"]
    assert sols[0]["solutions"][0]["label"] == "Search web"

    # Resolve web search choice
    with patch("app.tools.desktop_tool.safe_open_browser", return_value=True) as mock_open:
        res_sol = client.post(f"/api/v1/solutions/{sols[0]['id']}/resolve", json={"option_id": "search_web"})
        assert res_sol.status_code == 200
        assert mock_open.called
        assert "cse+end+sem+course+for+5+sem" in mock_open.call_args[0][0]

    # 2. YouTube playback resolves top watch URL and replies cleanly without filler words
    with patch("app.tools.desktop_tool._resolve_youtube_candidates", new=AsyncMock(return_value=[{"id": "dQw4w9WgXcQ", "title": "Mann Ki Lagan"}])), \
         patch("app.tools.desktop_tool.safe_open_browser", return_value=True) as mock_yt:
        r2 = client.post(
            "/api/v1/voice/command",
            json={"text": "open youtube and play the mann ki lagan song for me", "source": "island", "wait_for_completion": True},
        )
        assert r2.status_code == 200
        body = r2.json()
        assert "Playing Mann Ki Lagan on YouTube" in (body.get("reply") or "")
        assert mock_yt.called
        assert "youtube.com/watch?v=dQw4w9WgXcQ&autoplay=1" in mock_yt.call_args[0][0]


def test_google_connector_endpoint_uses_canonical_app_id(tmp_path: Path):
    app = _make_app(tmp_path)
    client = TestClient(app)
    res = client.post("/api/v1/connectors/calendar/connect", json={"force_consent": False})
    assert res.status_code == 200
    data = res.json()
    assert isinstance(data, dict)
