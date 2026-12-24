from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.ai.gateway import AIGateway
from app.core.config import Settings
from app.intents.web_destinations import detect_installed_browsers
from app.main import create_app


COMMON_DESTINATION_CASES = [
    ("open google doc", "https://docs.google.com/document/", ""),
    ("OPEN GOOGLE DOC IN BRAVE", "https://docs.google.com/document/", "brave"),
    ("open gmail in chrome", "https://mail.google.com/", "chrome"),
    ("open youtube in edge", "https://www.youtube.com/", "edge"),
    ("open docs", "https://docs.google.com/document/", ""),
    ("open new google sheet", "https://docs.google.com/spreadsheets/create", ""),
    ("open github in firefox", "https://github.com/", "firefox"),
    ("open whatsapp web", "https://web.whatsapp.com/", ""),
    ("brave me google doc kholo", "https://docs.google.com/document/", "brave"),
    ("chrome mein gmail kholo", "https://mail.google.com/", "chrome"),
    ("google doc brave me kholo", "https://docs.google.com/document/", "brave"),
    ("open google slides", "https://docs.google.com/presentation/", ""),
    ("open new google doc", "https://docs.google.com/document/create", ""),
    ("open google drive", "https://drive.google.com/", ""),
    ("open google meet", "https://meet.google.com/", ""),
    ("open google keep", "https://keep.google.com/", ""),
    ("open google maps", "https://maps.google.com/", ""),
    ("open youtube music", "https://music.youtube.com/", ""),
    ("open chatgpt", "https://chatgpt.com/", ""),
    ("open claude", "https://claude.ai/", ""),
    ("open linkedin", "https://www.linkedin.com/", ""),
    ("open notion", "https://www.notion.so/", ""),
    ("open canvas", "https://canvas.instructure.com/", ""),
    ("open outlook web", "https://outlook.office.com/mail/", ""),
    ("open gemini in chrome", "https://gemini.google.com/", "chrome"),
    ("open perplexity in edge", "https://www.perplexity.ai/", "edge"),
    ("chatgpt kholo", "https://chatgpt.com/", ""),
]


def test_web_destinations_and_browsers_parsing():
    gw = AIGateway()
    for prompt, expected_url, expected_browser in COMMON_DESTINATION_CASES:
        res = gw.parse_command(prompt)
        assert res.tool_name == "web.open_destination", f"Prompt '{prompt}' routed to {res.tool_name}"
        assert res.params.get("url") == expected_url, f"Prompt '{prompt}' got {res.params.get('url')}"
        assert (res.params.get("browser") or "").lower() == expected_browser, f"Prompt '{prompt}' browser mismatch: {res.params}"


def test_open_in_installed_vs_missing_browser_and_exact_query(tmp_path: Path):
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    app = create_app(Settings(repo_root=tmp_path, db_path=tmp_path / "a1a2.db", workspace_root=ws, backup_root=tmp_path / "bk"))
    client = TestClient(app)

    fake_browsers = {
        "brave": {"id": "brave", "name": "Brave", "exe": "C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe", "source": "disk"},
        "chrome": {"id": "chrome", "name": "Google Chrome", "exe": "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe", "source": "disk"},
    }
    with patch("app.intents.web_destinations.detect_installed_browsers", return_value=fake_browsers):
        # 1. Open google doc in brave opens docs URL in Brave (never searches "BROWSER")
        r1 = client.post("/api/v1/voice/command", json={"text": "OPEN GOOGLE DOC IN BRAVE", "wait_for_completion": True})
        assert r1.status_code == 200
        d1 = r1.json()
        assert "Google Docs" in (d1.get("reply") or "")
        assert "Brave" in (d1.get("reply") or "")
        assert d1["task"]["result"]["launched"] == "https://docs.google.com/document/"

        # 2. Browser not installed -> honest prompt offering default browser
        r2 = client.post("/api/v1/voice/command", json={"text": "open github in firefox", "wait_for_completion": True})
        assert r2.status_code == 200
        sols = client.get("/api/v1/solutions").json()
        assert len(sols) >= 1
        assert "Firefox" in sols[0]["problem"]
        assert sols[0]["solutions"][0]["label"] == "Open in default browser"
        client.post(f"/api/v1/solutions/{sols[0]['id']}/resolve", json={"option_id": "cancel"})

    # 3. Unknown topic search preserves exact words (never replaces with BROWSER)
    r3 = client.post("/api/v1/voice/command", json={"text": "open quantum algorithms lecture notes", "wait_for_completion": True})
    assert r3.status_code == 200
    sols3 = client.get("/api/v1/solutions").json()
    assert len(sols3) >= 1
    assert sols3[0]["solutions"][0]["params"]["query"] == "quantum algorithms lecture notes"
    assert "BROWSER" not in sols3[0]["solutions"][0]["params"]["query"]


def test_detect_installed_browsers_returns_dict():
    detected = detect_installed_browsers(force_refresh=True)
    assert isinstance(detected, dict)
