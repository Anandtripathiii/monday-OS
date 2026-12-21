from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "services" / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ai.tuned_router import enforce_confirmation_policy
from app.auth.google_account import ALLOWED_GOOGLE_SCOPES, GoogleAccountService
from app.auth.google_signin import GoogleSignInService
from app.auth.microsoft_account import MS_SCOPES, MicrosoftAccountService
from app.calendar.google_calendar import GoogleCalendarSyncService
from app.core import cred_store
from app.core.events import EventBus
from app.db.database import Database
from app.integrations.connector_hub import ConnectorHubService

EXPECTED_GOOGLE_APP_SCOPES = {
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/documents",
    "https://www.googleapis.com/auth/tasks",
    "https://www.googleapis.com/auth/drive.file",
}


def test_only_allowed_google_scopes_in_codebase() -> None:
    """Fail if any Google OAuth scope outside the strict allowed list appears anywhere in source code."""
    scope_rx = re.compile(r"https://www\.googleapis\.com/auth/[A-Za-z0-9._-]+")
    found: set[str] = set()
    scan_dirs = [ROOT / "services", ROOT / "apps" / "desktop" / "src", ROOT / "apps" / "desktop" / "electron"]
    for base in scan_dirs:
        for p in base.rglob("*"):
            if not p.is_file():
                continue
            if any(part in ("node_modules", "dist", "__pycache__", ".venv") for part in p.parts):
                continue
            if p.suffix not in (".py", ".ts", ".tsx", ".js", ".cjs"):
                continue
            txt = p.read_text(encoding="utf-8", errors="ignore")
            found.update(scope_rx.findall(txt))

    disallowed = found - EXPECTED_GOOGLE_APP_SCOPES
    assert not disallowed, f"Disallowed Google scopes found in source code: {sorted(disallowed)}"
    assert EXPECTED_GOOGLE_APP_SCOPES.issubset(ALLOWED_GOOGLE_SCOPES)


@pytest.fixture
def mem_creds(monkeypatch: pytest.MonkeyPatch):
    vault: dict[str, str] = {}

    def _store(service_suffix: str, secret_value: str, username: str = "monday") -> bool:
        vault[service_suffix] = secret_value
        return True

    def _read(service_suffix: str) -> str | None:
        return vault.get(service_suffix)

    def _del(service_suffix: str) -> bool:
        vault.pop(service_suffix, None)
        return True

    import app.auth.google_account as ga_mod
    import app.auth.google_signin as gs_mod
    import app.auth.microsoft_account as ms_mod
    import app.integrations.connector_hub as ch_mod

    for mod in (cred_store, ga_mod, gs_mod, ms_mod, ch_mod):
        if hasattr(mod, "store_secret"):
            monkeypatch.setattr(mod, "store_secret", _store)
        if hasattr(mod, "read_secret"):
            monkeypatch.setattr(mod, "read_secret", _read)
        if hasattr(mod, "delete_secret"):
            monkeypatch.setattr(mod, "delete_secret", _del)
    return vault


def test_unified_google_account_incremental_consent_and_api_errors(tmp_path: Path, mem_creds: dict[str, str]) -> None:
    cfg_path = tmp_path / "connectors" / "connectors.config.json"
    os.environ["MONDAY_CONNECTORS_CONFIG"] = str(cfg_path)
    try:
        db = Database(tmp_path / "monday.db")
        bus = EventBus()
        signin = GoogleSignInService(db=db, event_bus=bus, repo_root=tmp_path)
        signin.save_client_config(client_id="123456-test.apps.googleusercontent.com", client_secret="sec_dummy_123")
        db.switch_to_google_profile(
            sub="sub_user_1",
            name="Anand Test",
            email="anand.test@example.com",
        )

        g_acct = GoogleAccountService(
            db=db,
            event_bus=bus,
            signin_service=signin,
            token_exchanger=lambda payload: {
                "access_token": "ya29.test_access",
                "refresh_token": "1//0g_test_refresh",
                "expires_in": 3600,
                "scope": "openid email profile https://www.googleapis.com/auth/calendar.events",
            },
        )
        # 1. Reuses saved Desktop client with login_hint & include_granted_scopes=true & prompt=consent (no refresh yet)
        url1 = g_acct.build_incremental_consent_url(
            app_id="google_calendar",
            redirect_uri="http://127.0.0.1:50000/callback",
            state="st1",
            code_challenge="ch1",
        )
        assert "include_granted_scopes=true" in url1
        assert "login_hint=anand.test%40example.com" in url1
        assert "prompt=consent" in url1
        assert "calendar.events" in url1
        assert "userinfo.email" not in url1

        # Simulate storing bundle with refresh token -> subsequent consent omits prompt=consent
        g_acct._write_bundle(
            "sub_user_1",
            {
                "email": "anand.test@example.com",
                "access_token": "ya29.ok",
                "refresh_token": "1//refresh_saved",
                "expires_at": 9999999999,
                "granted_scopes": [
                    "https://www.googleapis.com/auth/calendar.events",
                    "https://www.googleapis.com/auth/gmail.readonly",
                    "https://www.googleapis.com/auth/gmail.compose",
                    "https://www.googleapis.com/auth/gmail.send",
                    "https://www.googleapis.com/auth/documents",
                ],
                "status": "connected",
            },
        )
        url2 = g_acct.build_incremental_consent_url(
            app_id="drive",
            redirect_uri="http://127.0.0.1:50000/callback",
            state="st2",
            code_challenge="ch2",
        )
        assert "prompt=consent" not in url2
        assert "drive.file" in url2

        # 2. Docs harmless 404 check passes when API enabled; 403 SERVICE_DISABLED shows friendly Cloud API message
        def mock_http(method: str, url: str, **kwargs: Any) -> httpx.Response:
            if "docs.googleapis.com" in url:
                return httpx.Response(404, json={"error": {"status": "NOT_FOUND", "message": "Requested entity was not found."}})
            if "gmail.googleapis.com" in url:
                return httpx.Response(
                    403,
                    json={"error": {"code": 403, "message": "Gmail API has not been used in project 123 or is disabled.", "errors": [{"reason": "accessNotConfigured"}]}},
                )
            return httpx.Response(200, json={"items": []})

        g_acct._http_requester = mock_http
        docs_res = g_acct.test_app_sync("docs")
        assert docs_res["ok"] is True

        gmail_res = g_acct.test_app_sync("gmail")
        assert gmail_res["ok"] is False
        assert gmail_res["code"] == "api_disabled"
        assert "Enable the Gmail API in Google Cloud" in gmail_res["message"]
        assert "gmail.googleapis.com" in gmail_res["console_url"]

        # 3. Expired access token + invalid_grant marks reconnect_needed cleanly
        g_acct._write_bundle(
            "sub_user_1",
            {
                "email": "anand.test@example.com",
                "access_token": "old",
                "refresh_token": "1//revoked",
                "expires_at": 1,
                "granted_scopes": ["https://www.googleapis.com/auth/calendar.events"],
                "status": "connected",
            },
        )
        g_acct._token_exchanger = lambda payload: {"error": "invalid_grant", "error_description": "Token has been expired or revoked."}
        tok = g_acct.get_valid_access_token_sync("google_calendar")
        assert tok is None
        st = g_acct.get_app_status("google_calendar")
        assert st["reconnect_needed"] is True
        assert st["state"] == "reconnect_needed"
    finally:
        os.environ.pop("MONDAY_CONNECTORS_CONFIG", None)


def test_calendar_synctoken_twoway_and_microsoft_and_hub(tmp_path: Path, mem_creds: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio

    async def _run() -> None:
        cfg_path = tmp_path / "connectors" / "connectors.config.json"
        os.environ["MONDAY_CONNECTORS_CONFIG"] = str(cfg_path)
        try:
            db = Database(tmp_path / "monday.db")
            bus = EventBus()
            signin = GoogleSignInService(db=db, event_bus=bus, repo_root=tmp_path)
            signin.save_client_config(client_id="cid-123", client_secret="csec-123")
            g_acct = GoogleAccountService(db=db, event_bus=bus, signin_service=signin)
            g_acct._write_bundle(
                "default",
                {
                    "email": "u@example.com",
                    "access_token": "tok_ok",
                    "refresh_token": "ref_ok",
                    "expires_at": 9999999999,
                    "granted_scopes": ["https://www.googleapis.com/auth/calendar.events"],
                    "status": "connected",
                },
            )
            ms_acct = MicrosoftAccountService(db=db, event_bus=bus, repo_root=tmp_path)
            ms_acct.save_client_config("ms-client-id-123")
            ms_url = ms_acct.build_auth_url(redirect_uri="http://localhost:50001/callback", state="ms1", code_challenge="msc1")
            assert "login.microsoftonline.com" in ms_url
            for sc in MS_SCOPES:
                assert sc.replace(" ", "%20") in ms_url or sc in ms_url

            cal = GoogleCalendarSyncService(db=db, event_bus=bus, google_account=g_acct, microsoft_account=ms_acct)

            class MockAsyncClient:
                def __init__(self, *a: Any, **kw: Any) -> None:
                    pass

                async def __aenter__(self) -> "MockAsyncClient":
                    return self

                async def __aexit__(self, *a: Any) -> None:
                    return None

                async def get(self, url: str, headers: dict[str, str] | None = None, params: dict[str, Any] | None = None) -> httpx.Response:
                    if params and params.get("syncToken") == "expired_tok":
                        return httpx.Response(410, json={"error": {"message": "Sync token expired"}})
                    if params and params.get("syncToken") == "sync_tok_1":
                        return httpx.Response(200, json={
                            "items": [{"id": "g_ev_1", "status": "cancelled"}],
                            "nextSyncToken": "sync_tok_2",
                        })
                    return httpx.Response(200, json={
                        "items": [{
                            "id": "g_ev_1",
                            "summary": "Dentist",
                            "start": {"dateTime": "2026-12-23T16:00:00+05:30"},
                            "end": {"dateTime": "2026-12-23T17:00:00+05:30"},
                        }],
                        "nextSyncToken": "sync_tok_1",
                    })

                async def patch(self, url: str, headers: dict[str, str] | None = None, json: dict[str, Any] | None = None) -> httpx.Response:
                    return httpx.Response(200, json={"id": "g_ev_1"})

            monkeypatch.setattr(httpx, "AsyncClient", MockAsyncClient)

            r1 = await cal.sync_now()
            assert r1["ok"] is True and r1["pulled"] == 1 and r1["mode"] == "full"
            evs = cal.list_events()
            assert len(evs) == 1 and evs[0]["title"] == "Dentist"

            upd = await cal.update_event(evs[0]["id"], start_at="2026-12-23T17:00:00+05:30")
            assert upd["updated"] is True and "17:00" in upd["start_at"]

            r2 = await cal.sync_now()
            assert r2["mode"] == "incremental_sync_token" and r2["removed"] == 1
            assert len(cal.list_events()) == 0

            cal._update_cal_prefs({"google_cal_sync_token": "expired_tok"})
            r3 = await cal.sync_now()
            assert r3["ok"] is True and len(cal.list_events()) == 1

            loc_ev = await cal.create_event(title="Local Note", start_at="2026-12-24T10:00:00+05:30", source="local")
            assert loc_ev["source"] == "local" and loc_ev["sync_status"] == "local_only"

            vault_dir = tmp_path / "MyVault"
            vault_dir.mkdir()
            (vault_dir / "Daily.md").write_text("# Today\nTest note", encoding="utf-8")
            hub = ConnectorHubService(db=db, event_bus=bus, repo_root=tmp_path, google_account=g_acct, microsoft_account=ms_acct)
            obs = hub.save_obsidian_vault(str(vault_dir))
            assert obs["connected"] is True and obs["note_count"] == 1
            cue = hub.get_connector_detail("cue")
            assert cue["state"] == "no_public_api"

            assert enforce_confirmation_policy([], parsed_tool="connectors.gmail", parsed_params={"action": "send"}) is True
            assert enforce_confirmation_policy([], parsed_tool="connectors.gmail", parsed_params={"action": "list"}) is False
            assert enforce_confirmation_policy([], parsed_tool="connectors.outlook", parsed_params={"action": "send_mail"}) is True
            assert enforce_confirmation_policy([], parsed_tool="connectors.obsidian", parsed_params={"action": "write"}) is True
            assert enforce_confirmation_policy([], parsed_tool="connectors.coding_cli", parsed_params={"prompt": "fix"}) is True
            assert enforce_confirmation_policy([], parsed_tool="calendar.manage", parsed_params={"action": "delete"}) is True
        finally:
            os.environ.pop("MONDAY_CONNECTORS_CONFIG", None)

    asyncio.run(_run())
