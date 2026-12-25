from __future__ import annotations

import hashlib
import json
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from app.core.events import EventBus
from app.db.database import Database, utc_now_iso


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class DeviceManager:
    """Manages paired devices, short-lived pairing codes, capability discovery, and revocation."""

    def __init__(self, db: Database, event_bus: EventBus) -> None:
        self.db = db
        self.event_bus = event_bus
        self._failed_pair_attempts = 0
        self._pair_locked_until = 0.0

    def list_devices(self) -> list[dict[str, Any]]:
        rows = self.db.fetch_all("SELECT id, name, platform, capabilities_json, status, last_seen_at, paired_at FROM devices ORDER BY paired_at ASC")
        for r in rows:
            r["capabilities"] = json.loads(r.pop("capabilities_json") or "[]")
        return rows

    def init_pairing(self, created_by_device: str = "local-desktop") -> dict[str, Any]:
        code = f"{secrets.randbelow(900000) + 100000}"
        expires_at = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
        self.db.execute(
            "INSERT OR REPLACE INTO pairing_codes (code, expires_at, used, created_by_device) VALUES (?, ?, 0, ?)",
            (code, expires_at, created_by_device),
        )
        self.db.log_audit("user", "device_pair_init", created_by_device, "allowed", {"expires_at": expires_at})
        return {
            "code": code,
            "expires_at": expires_at,
            "qr_payload": json.dumps({"app": "MONDAY", "code": code, "expires_at": expires_at}),
        }

    async def complete_pairing(
        self,
        *,
        code: str,
        device_name: str,
        platform: str,
        capabilities: list[str],
    ) -> dict[str, Any]:
        now_mono = time.monotonic()
        if now_mono < self._pair_locked_until:
            raise ValueError("Too many failed pairing attempts. Please wait 60 seconds.")
        row = self.db.fetch_one("SELECT * FROM pairing_codes WHERE code = ?", (code,))
        if not row or row["used"]:
            self._failed_pair_attempts += 1
            if self._failed_pair_attempts >= 5:
                self._pair_locked_until = now_mono + 60.0
                self._failed_pair_attempts = 0
            raise ValueError("Invalid or already used pairing code")
        if datetime.fromisoformat(row["expires_at"]) < datetime.now(timezone.utc):
            raise ValueError("Pairing code has expired")
        self._failed_pair_attempts = 0

        device_id = f"{platform}-{uuid.uuid4().hex[:8]}"
        raw_token = secrets.token_urlsafe(32)
        now = utc_now_iso()

        self.db.execute("UPDATE pairing_codes SET used = 1 WHERE code = ?", (code,))
        self.db.execute(
            """
            INSERT INTO devices (id, name, platform, capabilities_json, status, token_hash, last_seen_at, paired_at)
            VALUES (?, ?, ?, ?, 'online', ?, ?, ?)
            """,
            (device_id, device_name, platform, json.dumps(capabilities), _hash_token(raw_token), now, now),
        )
        self.db.log_audit("user", "device_pair_complete", device_id, "allowed", {"platform": platform, "name": device_name})
        await self.event_bus.emit("device_updated", {"device_id": device_id, "status": "online", "name": device_name})
        return {
            "device_id": device_id,
            "device_token": raw_token,
            "name": device_name,
            "platform": platform,
            "capabilities": capabilities,
        }

    async def revoke_device(self, device_id: str) -> dict[str, Any]:
        if device_id == "local-desktop":
            raise ValueError("Cannot revoke the primary local desktop host")
        self.db.execute(
            "UPDATE devices SET status = 'revoked', token_hash = NULL WHERE id = ?",
            (device_id,),
        )
        self.db.log_audit("user", "device_revoke", device_id, "revoked", {})
        await self.event_bus.emit("device_updated", {"device_id": device_id, "status": "revoked"})
        return {"device_id": device_id, "status": "revoked"}

    def verify_token(self, raw_token: str) -> dict[str, Any] | None:
        tok = (raw_token or "").strip()
        if not tok:
            return None
        row = self.db.fetch_one(
            "SELECT id, name, platform, capabilities_json, status FROM devices WHERE token_hash = ? AND status != 'revoked'",
            (_hash_token(tok),),
        )
        if not row:
            return None
        self.db.execute("UPDATE devices SET last_seen_at = ? WHERE id = ?", (utc_now_iso(), row["id"]))
        row["capabilities"] = json.loads(row.pop("capabilities_json") or "[]")
        return row
