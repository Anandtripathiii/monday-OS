from __future__ import annotations

import base64
import hashlib
import json
import os
import socket
import time
import urllib.parse
from pathlib import Path

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from google.auth import crypt as google_crypt
from google.auth import jwt as google_jwt

from app.auth.google_signin import GoogleSignInService, generate_pkce_pair
from app.core.config import Settings
from app.core.cred_store import read_secret, store_secret
from app.db.database import Database
from app.core.events import EventBus
from app.main import create_app


def _make_rsa_keypair_and_jwks(kid: str = "test-kid-1"):
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv_pem = priv.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_nums = priv.public_key().public_numbers()

    def _int_b64(n: int) -> str:
        raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
        return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")

    jwks = {
        "keys": [
            {
                "kty": "RSA",
                "alg": "RS256",
                "use": "sig",
                "kid": kid,
                "n": _int_b64(pub_nums.n),
                "e": _int_b64(pub_nums.e),
            }
        ]
    }
    signer = google_crypt.RSASigner.from_string(priv_pem, key_id=kid)
    return signer, jwks


def _sign_id_token(signer, claims: dict) -> str:
    raw = google_jwt.encode(signer, claims)
    return raw.decode("ascii") if isinstance(raw, bytes) else str(raw)


def test_pkce_generation_and_id_token_validation_cases(tmp_path: Path):
    verifier, challenge = generate_pkce_pair()
    assert len(verifier) >= 43
    expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).decode("ascii").rstrip("=")
    assert challenge == expected

    signer, jwks = _make_rsa_keypair_and_jwks("test-kid-1")
    wrong_signer, _ = _make_rsa_keypair_and_jwks("test-kid-1")

    db = Database(tmp_path / "auth.db")
    svc = GoogleSignInService(
        db=db,
        event_bus=EventBus(),
        repo_root=tmp_path,
        jwks_fetcher=lambda: jwks,
    )

    now = int(time.time())
    client_id = "test-desktop-client.apps.googleusercontent.com"
    base_claims = {
        "iss": "https://accounts.google.com",
        "aud": client_id,
        "sub": "google-sub-12345",
        "email": "user@example.test",
        "email_verified": True,
        "name": "Example User",
        "nonce": "nonce-abc-123",
        "iat": now,
        "exp": now + 3600,
    }

    # 1. Valid RSA-signed token passes
    valid_tok = _sign_id_token(signer, base_claims)
    claims = svc.validate_id_token(valid_tok, client_id=client_id, expected_nonce="nonce-abc-123")
    assert claims["sub"] == "google-sub-12345"
    assert claims["email"] == "user@example.test"

    # 2. Bad signature fails
    bad_sig_tok = _sign_id_token(wrong_signer, base_claims)
    with pytest.raises(ValueError):
        svc.validate_id_token(bad_sig_tok, client_id=client_id, expected_nonce="nonce-abc-123")

    # 3. Wrong audience fails
    wrong_aud_tok = _sign_id_token(signer, {**base_claims, "aud": "other-client.apps.googleusercontent.com"})
    with pytest.raises(ValueError):
        svc.validate_id_token(wrong_aud_tok, client_id=client_id, expected_nonce="nonce-abc-123")

    # 4. Expired token fails
    expired_tok = _sign_id_token(signer, {**base_claims, "iat": now - 7200, "exp": now - 120})
    with pytest.raises(ValueError, match="expired"):
        svc.validate_id_token(expired_tok, client_id=client_id, expected_nonce="nonce-abc-123")

    # 5. Wrong issuer fails
    wrong_iss_tok = _sign_id_token(signer, {**base_claims, "iss": "https://evil.example.test"})
    with pytest.raises(ValueError, match="issuer"):
        svc.validate_id_token(wrong_iss_tok, client_id=client_id, expected_nonce="nonce-abc-123")

    # 6. Wrong nonce fails
    with pytest.raises(ValueError, match="nonce"):
        svc.validate_id_token(valid_tok, client_id=client_id, expected_nonce="different-nonce")

    # 7. Unverified email fails
    unverified_tok = _sign_id_token(signer, {**base_claims, "email_verified": False})
    with pytest.raises(ValueError, match="unverified"):
        svc.validate_id_token(unverified_tok, client_id=client_id, expected_nonce="nonce-abc-123")


def test_loopback_flow_state_timeout_shutdown_and_account_separation(tmp_path: Path, monkeypatch):
    cfg_file = tmp_path / "connectors" / "connectors.config.json"
    monkeypatch.setenv("MONDAY_CONNECTORS_CONFIG", str(cfg_file))

    signer, jwks = _make_rsa_keypair_and_jwks("test-kid-loop")
    db = Database(tmp_path / "flow.db")

    # Legacy random connector identity before Google sign-in
    store_secret("composio/user", "legacy-uuid-999")

    seen_token_payloads: list[dict[str, str]] = []

    def fake_exchange(payload: dict[str, str]) -> dict:
        seen_token_payloads.append(payload)
        now = int(time.time())
        sub = "sub-user-alpha" if payload["code"] == "code-alpha" else "sub-user-beta"
        email = "alpha@example.test" if sub == "sub-user-alpha" else "beta@example.test"
        name = "Alpha User" if sub == "sub-user-alpha" else "Beta User"
        nonce = svc._last_test_pkce["nonce"]
        tok = _sign_id_token(signer, {
            "iss": "https://accounts.google.com",
            "aud": payload["client_id"],
            "sub": sub,
            "email": email,
            "email_verified": True,
            "name": name,
            "nonce": nonce,
            "iat": now,
            "exp": now + 3600,
        })
        return {"id_token": tok, "access_token": "ephemeral-access-never-saved"}

    svc = GoogleSignInService(
        db=db,
        event_bus=EventBus(),
        repo_root=tmp_path,
        timeout_seconds=1,
        jwks_fetcher=lambda: jwks,
        token_exchanger=fake_exchange,
    )
    svc.save_client_config(client_id="desktop-cid-123.apps.googleusercontent.com", client_secret="synthetic-test-secret-12345")

    # Secret must NOT be in connectors.config.json or redacted logs
    cfg_json = json.loads(cfg_file.read_text(encoding="utf-8"))
    assert cfg_json["google_signin"]["client_id"] == "desktop-cid-123.apps.googleusercontent.com"
    assert "client_secret" not in cfg_json["google_signin"]

    # 1. Timeout shuts server down & sets plain error
    res_to = svc.start_pkce_flow()
    assert res_to["started"] is True
    parsed_url = urllib.parse.urlparse(res_to["auth_url"])
    q = urllib.parse.parse_qs(parsed_url.query)
    assert set(q["scope"][0].split()) == {"openid", "email", "profile"}
    assert "access_type" not in q
    assert q["prompt"][0] == "select_account"
    assert q["code_challenge_method"][0] == "S256"

    cb_port = urllib.parse.urlparse(res_to["redirect_uri"]).port
    time.sleep(1.35)
    assert svc.get_status()["state"] == "error"
    assert svc.get_status()["code"] == "browser_closed"
    with pytest.raises(OSError):
        with socket.create_connection(("127.0.0.1", cb_port), timeout=0.5):
            pass

    # 2. Invalid state rejected cleanly & server shuts down
    res_bad_state = svc.start_pkce_flow()
    bad_r = httpx.get(f"{res_bad_state['redirect_uri']}?code=xyz&state=wrong_state", timeout=3.0, trust_env=False)
    assert bad_r.status_code == 400
    assert svc.get_status()["code"] == "invalid_state"
    time.sleep(0.2)
    with pytest.raises(OSError):
        with socket.create_connection(("127.0.0.1", urllib.parse.urlparse(res_bad_state["redirect_uri"]).port), timeout=0.5):
            pass

    # 3. Valid PKCE flow for Alpha User -> saves profile, discards tokens, migrates legacy sub
    res_ok = svc.start_pkce_flow()
    state_ok = svc._last_test_pkce["state"]
    ok_r = httpx.get(f"{res_ok['redirect_uri']}?code=code-alpha&state={state_ok}", timeout=3.0, trust_env=False)
    assert ok_r.status_code == 200
    assert "You're signed in, return to MONDAY" in ok_r.text
    st = svc.get_status()
    assert st["signed_in"] is True
    assert st["profile"]["email"] == "alpha@example.test"
    assert st["profile"]["sub"] == "sub-user-alpha"
    assert read_secret("composio/user") == "sub-user-alpha"
    assert "legacy-uuid-999" in db.resolve_connector_user_ids("sub-user-alpha")

    # Verify tokens & client secret never leak to logs or DB
    all_logs = json.dumps(st["logs"])
    assert "synthetic-test-secret" not in all_logs
    assert "ephemeral-access-never-saved" not in all_logs
    assert "code-alpha" not in all_logs

    # Alpha writes a private note
    db.execute("INSERT INTO notes (id, title, content, created_at, updated_at) VALUES ('n-alpha', 'Alpha Secret Note', 'alpha only', '2026-01-01', '2026-01-01')")

    # 4. Sign out without disconnecting apps -> Beta signs in -> Alpha data isolated!
    svc.sign_out(disconnect_apps=False)
    res_beta = svc.start_pkce_flow()
    state_b = svc._last_test_pkce["state"]
    httpx.get(f"{res_beta['redirect_uri']}?code=code-beta&state={state_b}", timeout=3.0, trust_env=False)
    assert svc.get_status()["profile"]["email"] == "beta@example.test"
    assert db.fetch_all("SELECT * FROM notes") == []

    # 5. Sign back in Alpha -> Alpha note restored cleanly!
    res_a2 = svc.start_pkce_flow()
    state_a2 = svc._last_test_pkce["state"]
    httpx.get(f"{res_a2['redirect_uri']}?code=code-alpha&state={state_a2}", timeout=3.0, trust_env=False)
    restored = db.fetch_all("SELECT * FROM notes")
    assert len(restored) == 1 and restored[0]["title"] == "Alpha Secret Note"


def test_calendar_login_hint_and_signout_disconnect_options(tmp_path: Path, monkeypatch):
    cfg_file = tmp_path / "connectors" / "connectors.config.json"
    monkeypatch.setenv("MONDAY_CONNECTORS_CONFIG", str(cfg_file))
    cfg = Settings(repo_root=tmp_path, db_path=tmp_path / "app.db", workspace_root=tmp_path, backup_root=tmp_path / "backups", brand={})
    app = create_app(cfg)
    client = TestClient(app)

    db = app.state.monday["db"]
    db.switch_to_google_profile(sub="sub-hint-1", name="Hint User", email="hint@example.test")
    client.post("/api/v1/calendar/google/credentials", json={"client_id": "cal-cid-test", "email": "hint@example.test"})
    cal_start = client.post("/api/v1/calendar/google/connect").json()
    assert cal_start["started"] is True
    assert "login_hint=hint%40example.test" in cal_start["auth_url"]

    # Sign out keeping apps preserves calendar connected flag if set
    db.execute("UPDATE users_preferences SET google_cal_connected = 1 WHERE id = 'default'")
    so_keep = client.post("/api/v1/account/sign-out", json={"disconnect_apps": False}).json()
    assert so_keep["signed_out"] is True and so_keep["disconnected_apps"] is False

    # Missing config -> API returns missing_setup cleanly (never fake success)
    if cfg_file.exists():
        cfg_file.unlink()
    res_missing = client.post("/api/v1/account/google/start").json()
    assert res_missing["started"] is False and res_missing["missing_setup"] is True
