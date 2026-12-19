"""Managed Composio sign-in. Credentials and provider payloads stay in the sidecar."""

import os
import re
from hmac import compare_digest
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from fastapi import APIRouter, Header, HTTPException

from app.core.cred_store import read_secret, store_secret

router = APIRouter(prefix="/api/v1/managed-connections")
APPS = {"gmail", "google_calendar", "drive", "docs", "google_tasks", "outlook",
        "slack", "spotify", "notion", "linear", "jira", "x"}
BASE = "https://backend.composio.dev/api/v3.1/connected_accounts"


def require_desktop(channel: str) -> None:
    expected = os.getenv("MONDAY_CONNECTOR_CHANNEL")
    if not expected or not compare_digest(channel.encode(), expected.encode()):
        raise HTTPException(403, "Open connector setup in the MONDAY desktop app.")


def configuration(app_id: str, channel: str) -> tuple[str, str]:
    require_desktop(channel)
    if app_id not in APPS:
        raise HTTPException(404, "Managed setup is unavailable for this app.")
    config = os.getenv(f"MONDAY_COMPOSIO_{app_id.upper()}_AUTH_CONFIG")
    if not config:
        raise HTTPException(409, "Set up this app's Composio auth configuration first.")
    key = read_secret("composio/project")
    if not key:
        raise HTTPException(409, "Add the Composio project key to Windows Credential Manager first.")
    return config, key


def request(method: str, suffix: str, key: str, **kwargs) -> dict:
    try:
        result = httpx.request(method, BASE + suffix, headers={"x-api-key": key}, timeout=8, **kwargs)
        result.raise_for_status()
        data = result.json()
        if not isinstance(data, dict):
            raise ValueError()
        return data
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in {401, 403}:
            raise HTTPException(502, "Composio rejected the project credentials or permissions.") from None
        if exc.response.status_code == 429:
            raise HTTPException(503, "Composio rate limit reached. Try again later.") from None
        if method == "GET" and exc.response.status_code == 404:
            raise HTTPException(404, "Composio could not find this connection.") from None
        raise HTTPException(502, "Composio rejected the connection request.") from None
    except (httpx.RequestError, ValueError):
        raise HTTPException(502, "Unable to read the Composio response.") from None


@router.post("/{app_id}/link")
def create_link(app_id: str, x_monday_connector: str = Header(default="")) -> dict:
    config, key = configuration(app_id, x_monday_connector)
    user_id = read_secret("composio/user")
    if not user_id:
        user_id = str(uuid4())
        if not store_secret("composio/user", user_id):
            raise HTTPException(500, "Unable to save the local Composio identity.")
    account_key = f"composio/account/{app_id}"
    if read_secret(account_key) and connection_status(app_id, x_monday_connector)["status"] != "retryable":
        raise HTTPException(409, "A connection is already saved. Check its status first.")
    data = request("POST", "/link", key, json={"auth_config_id": config, "user_id": user_id})
    url, account = data.get("redirect_url"), data.get("connected_account_id")
    try:
        link = urlsplit(url) if isinstance(url, str) else None
    except ValueError:
        link = None
    if (not link or link.scheme != "https" or link.netloc != "connect.composio.dev"
            or not link.path.startswith("/link/") or not isinstance(account, str)
            or not re.fullmatch(r"ca_[A-Za-z0-9_-]+", account)):
        raise HTTPException(502, "Composio returned an invalid sign-in link.")
    if not store_secret(account_key, account):
        raise HTTPException(500, "Unable to save the Composio connection.")
    return {"redirect_url": url}


@router.get("/{app_id}/status")
def connection_status(app_id: str, x_monday_connector: str = Header(default="")) -> dict:
    config, key = configuration(app_id, x_monday_connector)
    account = read_secret(f"composio/account/{app_id}")
    user_id = read_secret("composio/user")
    if not account or not user_id or not re.fullmatch(r"ca_[A-Za-z0-9_-]+", account):
        return {"status": "not_started"}
    data = request("GET", f"/{account}", key)
    auth = data.get("auth_config")
    if data.get("user_id") != user_id or not isinstance(auth, dict) or auth.get("id") != config:
        raise HTTPException(502, "The saved Composio account does not match this setup.")
    status = data.get("status")
    if status in {"FAILED", "EXPIRED"}:
        return {"status": "retryable"}
    if status == "ACTIVE":
        return {"status": "unavailable" if data.get("is_disabled") else "active"}
    if status in {"INITIALIZING", "INITIATED"}:
        return {"status": "pending"}
    return {"status": "unavailable"}


@router.get("/manus/key-status")
def manus_key_status(x_monday_connector: str = Header(default="")) -> dict:
    require_desktop(x_monday_connector)
    key = read_secret("manus/api-key")
    if not key:
        raise HTTPException(409, "Add a Manus test API key to Windows Credential Manager first.")
    try:
        response = httpx.get("https://api.manus.ai/v2/user.me", headers={"x-manus-api-key": key}, timeout=8)
        response.raise_for_status()
        data = response.json()
        if isinstance(data, dict) and data.get("ok") is True and data.get("user_id"):
            return {"status": "key_verified"}
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in {401, 403}:
            raise HTTPException(502, "Manus rejected the API key.") from None
    except (httpx.RequestError, ValueError):
        pass
    raise HTTPException(502, "Unable to verify the Manus API key.")
