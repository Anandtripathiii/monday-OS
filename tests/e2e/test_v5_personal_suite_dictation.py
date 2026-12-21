from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def _make_app(tmp_path: Path):
    ws = tmp_path / "workspace"
    ws.mkdir()
    return create_app(
        Settings(
            db_path=tmp_path / "v5_test.db",
            workspace_root=ws,
            backup_root=tmp_path / "backups",
        )
    )


def test_dictation_cleanup_rules_styles_and_private_mode(tmp_path: Path):
    app = _make_app(tmp_path)
    client = TestClient(app)

    # A fresh profile starts empty. Add explicit spelling and replacement fixtures.
    rules = client.get("/api/v1/dictation/rules").json()
    assert rules == []
    added_spelling = client.post(
        "/api/v1/dictation/rules",
        json={"kind": "spelling", "source_text": "jim", "target_text": "gym"},
    )
    assert added_spelling.status_code == 200

    added_p = client.post(
        "/api/v1/dictation/rules",
        json={"kind": "phrase", "source_text": "my link", "target_text": "https://cal.com/anand"},
    ).json()
    assert added_p["id"]

    # 2. Clean-up levels: none vs light vs polished + self-correction
    raw_msg = "umm the the meeting is Tuesday, sorry, Friday share my link before 5"
    none_res = client.post("/api/v1/dictation/cleanup", json={"raw_text": raw_msg, "level": "none"}).json()
    assert none_res["cleaned"] == raw_msg

    light_res = client.post("/api/v1/dictation/cleanup", json={"raw_text": raw_msg, "level": "light"}).json()
    assert "umm" not in light_res["cleaned"].lower()
    assert "the the" not in light_res["cleaned"].lower()

    pol_res = client.post(
        "/api/v1/dictation/cleanup",
        json={"raw_text": raw_msg, "level": "polished", "app_name": "Gmail", "style": "formal"},
    ).json()
    assert "Friday" in pol_res["cleaned"]
    assert "Tuesday" not in pol_res["cleaned"]
    assert "https://cal.com/anand" in pol_res["cleaned"]

    # 3. Commit dictation -> saved to history + insights counters updated
    commit = client.post(
        "/api/v1/dictation/commit",
        json={"raw_text": "umm going to jim with anand", "level": "polished", "app_name": "WhatsApp", "inject_cursor": False},
    ).json()
    assert "gym" in commit["cleaned_text"]
    assert "Anand" in commit["cleaned_text"]
    assert commit["process_ms"] < 1500.0

    insights = client.get("/api/v1/insights").json()
    assert insights["words_dictated"] >= commit["word_count"]
    assert insights["sessions"] == 1
    assert insights["unlocked"] is False  # < 100 sessions blurred lock

    # 4. Private mode ("save nothing") prevents DB persistence
    client.patch("/api/v1/settings", json={"private_mode": True})
    client.post(
        "/api/v1/dictation/commit",
        json={"raw_text": "secret temporary note", "level": "light", "inject_cursor": False},
    )
    hist = client.get("/api/v1/history").json()
    assert hist["total"] == 1  # secret note was NOT saved
    client.patch("/api/v1/settings", json={"private_mode": False})

    # 5. History flag + delete
    item_id = hist["items"][0]["id"]
    flagged = client.post(f"/api/v1/history/{item_id}/flag", json={"note": "Check spelling"}).json()
    assert flagged["flagged_wrong"] is True
    client.delete(f"/api/v1/history/{item_id}")
    assert client.get("/api/v1/history").json()["total"] == 0


def test_apps_hub_voices_credentials_and_account_wipe(tmp_path: Path):
    app = _make_app(tmp_path)
    client = TestClient(app)

    # 1. Apps hub has all 21 official apps + supports adding custom apps
    official = client.get("/api/v1/apps-hub?category=official").json()
    assert len(official) == 21
    custom = client.post("/api/v1/apps-hub/custom", json={"name": "My Webhook", "description": "Local script"}).json()
    assert custom["category"] == "custom"

    # 2. Five custom voices
    voices = client.get("/api/v1/voices").json()
    assert [v["id"] for v in voices] == ["sol", "ember", "kiran", "veera", "nova"]

    # 3. Conversations new + auto-title + side panel lookup
    c_new = client.post("/api/v1/conversations/new", json={}).json()
    assert c_new["id"]
    client.post("/api/v1/voice/command", json={"text": "what time is it right now", "source": "text", "conversation_id": c_new["id"], "wait_for_completion": True})
    fetched = client.get(f"/api/v1/conversations/{c_new['id']}").json()
    assert fetched["title"] != "New Chat"
    assert len(fetched["messages"]) >= 2

    # 4. Credentials saved securely without leaking tokens + wiped cleanly on sign-out / delete
    saved = client.post(
        "/api/v1/account/credentials",
        json={"provider": "gmail_oauth", "email": "fixture-user@example.test", "access_token": "top-secret-token-123"},
    ).json()
    assert saved["gmail_connected"] is True
    assert "top-secret-token-123" not in str(saved)
    assert "top-secret-token-123" not in str(client.get("/api/v1/settings").json())

    so = client.post("/api/v1/account/sign-out").json()
    assert so["signed_out"] is True
    assert client.get("/api/v1/account/credentials").json()["gmail_connected"] is False

    upd = client.post("/api/v1/account/check-updates").json()
    assert upd["current_version"] == "0.1.0"

    deleted = client.delete("/api/v1/account").json()
    assert deleted["deleted"] is True


def test_risky_action_preview_confirm_edit_cancel(tmp_path: Path):
    app = _make_app(tmp_path)
    client = TestClient(app)

    orch = app.state.monday["orchestrator"]
    # Stub tuned_router to flag a risky command needing confirmation
    class _FakeTuned:
        async def predict(self, text: str, history=None):
            return {"steps": [{"tool": "shutdown", "args": {"action": "shutdown"}, "device": "pc"}], "ask": None, "confirm": True}

    orch.tuned_router = _FakeTuned()
    res = client.post(
        "/api/v1/voice/command",
        json={"text": "delete old test files from folder", "source": "agent"},
    ).json()
    assert res["intent"] == "agent.preview_confirm"
    prev_id = res["preview"]["id"]

    resolved = client.post(
        f"/api/v1/agent/previews/{prev_id}/resolve",
        json={"action": "cancel"},
    ).json()
    assert resolved["status"] == "cancelled"

def test_agent_memory_edits_and_sensitive_values(tmp_path: Path):
    client = TestClient(_make_app(tmp_path))
    result = client.post("/api/v1/memory", json={"key": "Role", "value": "Developer"})
    assert result.status_code == 200
    endpoint = f"/api/v1/memory/{result.json()['id']}"
    result = client.patch(endpoint, json={"key": "Role", "value": "Designer"})
    assert result.status_code == 200
    assert result.json()["value"] == "Designer"
    assert client.patch(endpoint, json={"key": "Password", "value": "synthetic"}).status_code == 400
    assert client.post("/api/v1/memory", json={"key": "Payment", "value": "0000 0000 0000 0000"}).status_code == 400
    assert [item["value"] for item in client.get("/api/v1/memory").json()] == ["Designer"]

def test_google_calendar_callback_validates_state_and_waits_for_exchange(tmp_path: Path, monkeypatch):
    import httpx
    from urllib.parse import parse_qs, urlsplit

    from app.auth.google_account import GoogleAccountService

    calls = []

    def exchange(service, **kwargs):
        calls.append(kwargs["code"])
        service._flow_status = {"state": "error", "app_id": kwargs.get("app_id", "google_calendar"), "error": "fixture exchange failure"}
        return False, "Google Calendar authorization failed. Return to MONDAY."

    monkeypatch.setattr(GoogleAccountService, "_complete_exchange", exchange)
    client = TestClient(_make_app(tmp_path))
    client.post("/api/v1/calendar/google/credentials", json={"client_id": "fixture-desktop-client"})
    settings = client.get("/api/v1/settings").json()
    assert not {"google_cal_client_secret", "google_cal_access_token", "google_cal_refresh_token"} & settings.keys()
    result = client.post("/api/v1/calendar/google/connect").json()
    state = parse_qs(urlsplit(result["auth_url"]).query)["state"][0]
    callback = result["redirect_uri"]
    with httpx.Client(trust_env=False) as local_browser:
        assert local_browser.get(callback, params={"code": "fixture-code", "state": "wrong"}).status_code == 400
        assert calls == []
        response = local_browser.get(callback, params={"code": "fixture-code", "state": state})
        assert response.status_code == 400
        assert "authorization failed" in response.text
        assert calls == ["fixture-code"]


def test_apps_hub_cannot_claim_connection_without_authorization(tmp_path: Path):
    client = TestClient(_make_app(tmp_path))
    custom = client.post("/api/v1/apps-hub/custom", json={"name": "fixture app"}).json()
    assert custom["is_connected"] is False
    result = client.post(f"/api/v1/apps-hub/{custom['id']}/toggle", json={"is_connected": True})
    assert result.status_code == 409
    assert client.get("/api/v1/apps-hub?connected_only=true").json() == []
