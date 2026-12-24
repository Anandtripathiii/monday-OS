from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from app.auth.google_account import GOOGLE_APP_SCOPES, GoogleAccountService
from app.auth.google_signin import GoogleSignInService
from app.core.config import Settings
from app.core.cred_store import _TEST_MEMORY_VAULT
from app.core.events import EventBus
from app.db.database import Database
from app.main import create_app


def _fake_http(calendar_enabled: bool = True):
    def _req(method: str, url: str, **kwargs) -> httpx.Response:
        if "calendarList" in url:
            if calendar_enabled:
                return httpx.Response(200, json={"items": [{"id": "primary", "summary": "Primary"}]})
            return httpx.Response(
                403,
                json={"error": {"status": "PERMISSION_DENIED", "errors": [{"reason": "accessNotConfigured"}], "message": "Google Calendar API has not been used in project"}},
            )
        if "profile" in url:
            return httpx.Response(200, json={"emailAddress": "anand@example.com"})
        if "drive/v3/about" in url:
            return httpx.Response(200, json={"user": {"emailAddress": "anand@example.com"}})
        if "tasks/v1" in url:
            return httpx.Response(200, json={"items": [{"id": "t1"}]})
        if "docs.googleapis.com" in url:
            return httpx.Response(404, json={})
        return httpx.Response(200, json={})

    return _req


def test_five_google_apps_consent_calendar_debug_and_crud(tmp_path: Path):
    _TEST_MEMORY_VAULT.clear()
    db = Database(tmp_path / "a3.db")
    bus = EventBus()
    signin = GoogleSignInService(db=db, event_bus=bus, repo_root=tmp_path)
    signin.save_client_config(client_id="test-client-id.apps.googleusercontent.com", client_secret="test-secret")
    db.execute(
        "INSERT OR REPLACE INTO account_profiles (sub, email, name, signed_in_at, last_active_at) VALUES (?, ?, ?, ?, ?)",
        ("sub_a3", "anand@example.com", "Anand", "2026-12-25T00:00:00Z", "2026-12-25T00:00:00Z"),
    )
    db.execute("UPDATE users_preferences SET active_account_sub = ? WHERE id = 'default'", ("sub_a3",))

    all_five = ("gmail", "drive", "docs", "google_tasks", "google_calendar")
    all_scopes = " ".join(s for aid in all_five for s in GOOGLE_APP_SCOPES[aid])

    svc = GoogleAccountService(
        db=db,
        event_bus=bus,
        signin_service=signin,
        token_exchanger=lambda payload: {
            "access_token": "tok_" + ("x" * 240),
            "refresh_token": "ref_" + ("y" * 160),
            "expires_in": 3600,
            "scope": all_scopes,
        },
        http_requester=_fake_http(calendar_enabled=True),
    )

    ok, msg, console_link = svc._complete_exchange(
        app_id="google_calendar",
        code="auth_code",
        verifier="verif",
        redirect_uri="http://127.0.0.1:9999/callback",
    )
    assert ok is True
    assert msg == "Calendar connected. You can return to MONDAY."
    assert console_link == ""

    st = svc.get_app_status("google_calendar")
    assert st["connected"] is True
    assert st["state"] == "connected"

    dbg = svc.get_debug_report()
    assert dbg["apps"]["google_calendar"]["scope_granted"] is True
    assert dbg["apps"]["google_calendar"]["token_present"] is True
    assert dbg["apps"]["google_calendar"]["api_enabled"] is True
    assert dbg["apps"]["google_calendar"]["last_test_result"] == "ok"

    # When Calendar API is disabled in Google Cloud, return honest API enable link & debug report
    svc_disabled = GoogleAccountService(
        db=db,
        event_bus=bus,
        signin_service=signin,
        token_exchanger=lambda payload: {
            "access_token": "tok_z",
            "refresh_token": "ref_z",
            "expires_in": 3600,
            "scope": all_scopes,
        },
        http_requester=_fake_http(calendar_enabled=False),
    )
    ok_d, msg_d, url_d = svc_disabled._complete_exchange(
        app_id="google_calendar",
        code="auth_code",
        verifier="verif",
        redirect_uri="http://127.0.0.1:9999/callback",
    )
    assert ok_d is False
    assert "Google Calendar API" in msg_d
    assert "calendar-json.googleapis.com" in url_d
    dbg_dis = svc_disabled.get_debug_report()
    assert dbg_dis["apps"]["google_calendar"]["api_enabled"] is False
    assert dbg_dis["apps"]["google_calendar"]["last_test_result"] == "api_disabled"


def test_google_debug_endpoint_and_calendar_event_roundtrip(tmp_path: Path):
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    app = create_app(Settings(repo_root=tmp_path, db_path=tmp_path / "a3_ep.db", workspace_root=ws, backup_root=tmp_path / "bk"))
    client = TestClient(app)

    dbg_res = client.get("/api/v1/connectors/google/debug")
    assert dbg_res.status_code == 200
    dbg_json = dbg_res.json()
    assert "google_calendar" in dbg_json["apps"]
    assert "token" not in str(dbg_json["apps"]["google_calendar"]).replace("token_present", "")

    # Create -> Move -> Delete "MONDAY test"
    c = client.post("/api/v1/calendar/events", json={"title": "MONDAY test", "start_at": "2026-12-26T10:00:00Z", "source": "local"})
    assert c.status_code == 200
    ev_id = c.json().get("id") or c.json().get("event", {}).get("id")
    assert ev_id
    m = client.patch(f"/api/v1/calendar/events/{ev_id}", json={"start_at": "2026-12-27T11:00:00Z"})
    assert m.status_code == 200
    d = client.delete(f"/api/v1/calendar/events/{ev_id}")
    assert d.status_code == 200
