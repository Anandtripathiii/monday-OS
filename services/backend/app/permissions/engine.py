from __future__ import annotations

import uuid
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from app.core.events import EventBus
from app.db.database import Database, utc_now_iso
from app.state.task_machine import TaskManager, TaskState


class PermissionMode(str, Enum):
    ALLOW_ONCE = "allow_once"
    ALLOW_SESSION = "allow_session"
    ALWAYS_IN_SCOPE = "always_in_scope"
    ASK_EVERY_TIME = "ask_every_time"
    DENY = "deny"


class AccessLevel(str, Enum):
    READ = "read"
    WRITE = "write"
    EXECUTE = "execute"


# Internal safe capabilities allowed by default (scoped solely to MONDAY's own DB)
INTERNAL_DEFAULT_CAPABILITIES = {
    "notes.read",
    "notes.write",
    "reminders.read",
    "reminders.write",
}

PATH_SCOPED_CAPABILITIES = {
    "files.read",
    "files.write",
    "files.delete",
    "spreadsheet.create",
    "documents.create",
    "terminal.execute",
}

CAPABILITY_DESCRIPTIONS = {
    "microphone.active": "Listen to your voice command after activation",
    "wake_word.background": "Run local 'Hey Monday' wake-word detection in the background",
    "files.read": "Read files within the selected folder",
    "files.write": "Create, rename, or move files within the selected folder",
    "files.delete": "Permanently delete files within the selected folder",
    "spreadsheet.create": "Create and verify Excel spreadsheets in the selected folder",
    "documents.create": "Create Word, PowerPoint, or PDF documents in the selected folder",
    "app.launch": "Open an application or website on your device",
    "app.control": "Find, focus, or switch tabs inside applications on your Windows PC",
    "terminal.execute": "Run approved terminal commands in a project folder",
    "browser.automate": "Open and extract data from websites in an isolated browser",
    "remote.execute": "Send authenticated commands to another paired device",
    "cloud_ai.external": "Send command context to an external AI provider",
    "screen.capture": "Inspect your active foreground window title and visible UI controls on demand",
    "memory.write": "Save and manage your editable preferences inside MONDAY personal memory",
    "notifications.read": "Read, summarize, and manage incoming notifications inside MONDAY",
    "notifications.content": "Display notification message previews in MONDAY Notification Center",
    "notifications.speak_details": "Read notification message previews aloud (subject to OTP/secret redaction)",
    "notifications.reply": "Send a user-confirmed reply to an incoming notification through the source app",
}

CAPABILITY_HOW_WHY = {
    "notifications.read": {
        "why": "Notification metadata can reveal who is messaging you or what apps are active, so MONDAY asks before reading or summarizing your alerts.",
        "how": "1) Read normalized alerts from supported sources in MONDAY's local store, 2) Keep OTPs/passwords redacted, 3) Summarize without executing untrusted notification text.",
    },
    "notifications.speak_details": {
        "why": "Spoken previews can be overheard nearby, so MONDAY keeps spoken previews off unless you grant explicit permission.",
        "how": "1) Redact OTPs/tokens/PINs automatically, 2) Announce sender and safe preview only outside Quiet/DND/Fullscreen suppression.",
    },
    "notifications.reply": {
        "why": "Sending a reply posts externally to another app and contact, so MONDAY requires permission and explicit confirmation.",
        "how": "1) Draft your requested reply, 2) Confirm recipient and text, 3) Focus the source app window to send cleanly.",
    },
    "app.control": {
        "why": "Windows isolates each application window for security, so MONDAY asks before switching focus or reading open tab names.",
        "how": "1) Find the matching installed or open app on your PC, 2) Bring its window to focus, 3) Select the requested tab or open it if missing.",
    },
    "screen.capture": {
        "why": "Reading your active window exposes what you are looking at right now, so MONDAY only reads foreground metadata on request.",
        "how": "1) Query Windows UI Automation for the active window, 2) Redact private/password windows automatically, 3) Return visible control labels.",
    },
    "memory.write": {
        "why": "Personal memory stores preferences like your favorite browser or project folders across sessions, and remains fully editable.",
        "how": "1) Save only explicit user preferences into MONDAY's local SQLite memory table, 2) Expose edit/delete controls in Memory.",
    },
    "app.launch": {
        "why": "Launching apps or URLs changes what is active on your screen.",
        "how": "1) Resolve the safe app alias or URL, 2) Start the application cleanly via Windows.",
    },
    "spreadsheet.create": {
        "why": "Saving a new Excel workbook writes a file into your selected folder.",
        "how": "1) Build categorized sheets, formulas, and charts, 2) Save the .xlsx file, 3) Re-open and verify every formula and chart.",
    },
    "documents.create": {
        "why": "Saving a Word, PowerPoint, or PDF file writes into your selected folder.",
        "how": "1) Structure slides/pages, 2) Write the document file, 3) Verify readability and page/slide count.",
    },
    "files.write": {
        "why": "Organizing or moving files changes your folder layout.",
        "how": "1) Save a recoverable backup manifest first, 2) Group files into subfolders, 3) Verify every destination file exists.",
    },
}


@dataclass
class PermissionDecision:
    allowed: bool
    mode: str
    reason: str
    permission_id: str | None = None


class PermissionDeniedError(PermissionError):
    """Raised when execution is blocked by PermissionEngine."""


class PermissionEngine:
    """
    Independent Permission Enforcement Point (PEP).
    Enforces permissions inside the execution engine, never solely in UI or AI prompts.
    """

    def __init__(self, db: Database, event_bus: EventBus, task_manager: TaskManager | None = None) -> None:
        self.db = db
        self.event_bus = event_bus
        self.task_manager = task_manager
        self._session_grants: dict[tuple[str, str, str], dict[str, Any]] = {}
        self._once_grants: dict[tuple[str, str, str], str] = {}

    @staticmethod
    def canonicalize_scope(capability: str, scope: str) -> str:
        if capability in PATH_SCOPED_CAPABILITIES and scope and scope != "*":
            return str(Path(scope).resolve())
        return scope or "*"

    @staticmethod
    def _scope_matches(capability: str, granted_scope: str, requested_scope: str) -> bool:
        if granted_scope == "*":
            return True
        if capability in PATH_SCOPED_CAPABILITIES:
            try:
                g_path = Path(granted_scope).resolve()
                r_path = Path(requested_scope).resolve()
                return r_path == g_path or g_path in r_path.parents
            except Exception:
                return False
        return granted_scope == requested_scope

    @staticmethod
    def _access_satisfies(granted_level: str, requested_level: str) -> bool:
        hierarchy = {"read": 1, "write": 2, "execute": 3}
        return hierarchy.get(granted_level, 0) >= hierarchy.get(requested_level, 1)

    def check(
        self,
        capability: str,
        scope: str = "*",
        access_level: str = "read",
        device_id: str = "local-desktop",
        consume_once: bool = True,
    ) -> PermissionDecision:
        norm_scope = self.canonicalize_scope(capability, scope)

        # Prevent path traversal tricks
        if capability in PATH_SCOPED_CAPABILITIES and ".." in Path(scope).parts:
            self.db.log_audit("system", "permission_check", f"{capability}:{scope}", "denied", {"reason": "Path traversal blocked"})
            return PermissionDecision(False, PermissionMode.DENY.value, "Path traversal is not permitted")

        if capability in INTERNAL_DEFAULT_CAPABILITIES:
            return PermissionDecision(True, PermissionMode.ALWAYS_IN_SCOPE.value, "Built-in MONDAY workspace capability")

        # 1. Check one-time grants
        for (cap, g_scope, dev), req_id in list(self._once_grants.items()):
            if cap == capability and dev == device_id and self._scope_matches(capability, g_scope, norm_scope):
                if consume_once:
                    del self._once_grants[(cap, g_scope, dev)]
                self.db.log_audit("user", "permission_check", f"{capability}:{norm_scope}", "allowed", {"mode": "allow_once"})
                return PermissionDecision(True, PermissionMode.ALLOW_ONCE.value, "One-time approval granted", req_id)

        # 2. Check session grants
        for (cap, g_scope, dev), grant in list(self._session_grants.items()):
            if (
                cap == capability
                and dev == device_id
                and self._scope_matches(capability, g_scope, norm_scope)
                and self._access_satisfies(grant["access_level"], access_level)
            ):
                self.db.log_audit("user", "permission_check", f"{capability}:{norm_scope}", "allowed", {"mode": "allow_session"})
                return PermissionDecision(True, PermissionMode.ALLOW_SESSION.value, "Session approval active", grant["id"])

        # 3. Check persistent grants in SQLite
        rows = self.db.fetch_all(
            """
            SELECT * FROM permissions
            WHERE capability = ? AND device_id = ? AND revoked_at IS NULL
            ORDER BY granted_at DESC
            """,
            (capability, device_id),
        )
        for row in rows:
            if not self._scope_matches(capability, row["scope"], norm_scope):
                continue
            mode = row["mode"]
            if mode == PermissionMode.DENY.value:
                self.db.log_audit("system", "permission_check", f"{capability}:{norm_scope}", "denied", {"mode": "deny"})
                return PermissionDecision(False, PermissionMode.DENY.value, "Permission explicitly denied by user", row["id"])
            if mode == PermissionMode.ALWAYS_IN_SCOPE.value and self._access_satisfies(row["access_level"], access_level):
                self.db.log_audit("system", "permission_check", f"{capability}:{norm_scope}", "allowed", {"mode": "always_in_scope"})
                return PermissionDecision(True, PermissionMode.ALWAYS_IN_SCOPE.value, "Granted within approved scope", row["id"])

        return PermissionDecision(False, PermissionMode.ASK_EVERY_TIME.value, "User approval required")

    def grant(
        self,
        *,
        capability: str,
        scope: str,
        mode: PermissionMode,
        access_level: str = "write",
        device_id: str = "local-desktop",
        actor: str = "user",
    ) -> dict[str, Any]:
        # AI model is strictly prohibited from self-granting permissions
        if actor == "ai_model":
            self.db.log_audit(actor, "permission_grant", f"{capability}:{scope}", "denied", {"reason": "AI cannot self-grant permissions"})
            raise PermissionDeniedError("AI models cannot grant themselves permissions")

        norm_scope = self.canonicalize_scope(capability, scope)
        perm_id = str(uuid.uuid4())
        now = utc_now_iso()

        if mode == PermissionMode.ALLOW_ONCE:
            self._once_grants[(capability, norm_scope, device_id)] = perm_id
            self.db.log_audit(actor, "permission_grant", f"{capability}:{norm_scope}", "allowed", {"mode": mode.value, "access_level": access_level})
            return {"id": perm_id, "capability": capability, "scope": norm_scope, "mode": mode.value, "access_level": access_level}

        if mode == PermissionMode.ALLOW_SESSION:
            record = {
                "id": perm_id,
                "capability": capability,
                "scope": norm_scope,
                "mode": mode.value,
                "access_level": access_level,
                "device_id": device_id,
                "granted_at": now,
            }
            self._session_grants[(capability, norm_scope, device_id)] = record
            self.db.log_audit(actor, "permission_grant", f"{capability}:{norm_scope}", "allowed", {"mode": mode.value, "access_level": access_level})
            return record

        # Persist always_in_scope / deny / ask_every_time; revoke older active rules for exact tuple
        self.db.execute(
            """
            UPDATE permissions SET revoked_at = ?
            WHERE capability = ? AND scope = ? AND device_id = ? AND revoked_at IS NULL
            """,
            (now, capability, norm_scope, device_id),
        )
        self.db.execute(
            """
            INSERT INTO permissions (id, capability, scope, mode, access_level, device_id, granted_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (perm_id, capability, norm_scope, mode.value, access_level, device_id, now),
        )
        self.db.log_audit(actor, "permission_grant", f"{capability}:{norm_scope}", "allowed", {"mode": mode.value, "access_level": access_level})
        return {
            "id": perm_id,
            "capability": capability,
            "scope": norm_scope,
            "mode": mode.value,
            "access_level": access_level,
            "device_id": device_id,
            "granted_at": now,
        }

    async def revoke(self, permission_id: str) -> dict[str, Any]:
        now = utc_now_iso()
        revoked_cap: str | None = None
        revoked_scope: str | None = None

        # Check session grants
        for key, grant in list(self._session_grants.items()):
            if grant["id"] == permission_id:
                revoked_cap, revoked_scope, _ = key
                del self._session_grants[key]
                break

        row = self.db.fetch_one("SELECT * FROM permissions WHERE id = ?", (permission_id,))
        if row:
            revoked_cap = row["capability"]
            revoked_scope = row["scope"]
            self.db.execute("UPDATE permissions SET revoked_at = ? WHERE id = ?", (now, permission_id))

        self.db.log_audit("user", "permission_revoke", f"{revoked_cap}:{revoked_scope}", "revoked", {"permission_id": permission_id})

        # Stop affected active tasks if any
        cancelled_tasks: list[str] = []
        if self.task_manager and revoked_cap:
            for active in self.task_manager.active_tasks():
                ctrl = self.task_manager.get_control(active["id"])
                for req_cap, req_scope in ctrl.required_permissions:
                    if req_cap == revoked_cap and (revoked_scope is None or self._scope_matches(req_cap, revoked_scope, req_scope)):
                        await self.task_manager.cancel_task(
                            active["id"],
                            reason=f"Stopped safely because '{revoked_cap}' permission was revoked",
                        )
                        cancelled_tasks.append(active["id"])
                        break

        await self.event_bus.emit(
            "permission_revoked",
            {"permission_id": permission_id, "capability": revoked_cap, "cancelled_tasks": cancelled_tasks},
        )
        return {"revoked": True, "permission_id": permission_id, "cancelled_tasks": cancelled_tasks}

    def list_permissions(self) -> list[dict[str, Any]]:
        rows = self.db.fetch_all(
            "SELECT * FROM permissions WHERE revoked_at IS NULL ORDER BY granted_at DESC"
        )
        for grant in self._session_grants.values():
            rows.append({**grant, "revoked_at": None})
        return rows

    def list_pending_requests(self) -> list[dict[str, Any]]:
        return self.db.fetch_all(
            "SELECT * FROM permission_requests WHERE status = 'pending' ORDER BY created_at DESC"
        )

    async def request_and_wait(
        self,
        *,
        task_id: str,
        capability: str,
        scope: str,
        access_level: str = "write",
        reason: str = "",
        device_id: str = "local-desktop",
        timeout_sec: float = 120.0,
    ) -> PermissionDecision:
        norm_scope = self.canonicalize_scope(capability, scope)

        if self.task_manager:
            ctrl = self.task_manager.get_control(task_id)
            ctrl.required_permissions.add((capability, norm_scope))

        # Check existing policy first
        decision = self.check(capability, norm_scope, access_level=access_level, device_id=device_id)
        if decision.allowed:
            return decision
        if decision.mode == PermissionMode.DENY.value:
            raise PermissionDeniedError(
                f"Action blocked: '{capability}' for '{norm_scope}' is set to Deny. You can update this in Permissions."
            )

        # Create contextual just-in-time request
        req_id = str(uuid.uuid4())
        explanation = reason or CAPABILITY_DESCRIPTIONS.get(capability, f"Allow {capability} on {norm_scope}")
        self.db.execute(
            """
            INSERT INTO permission_requests (id, task_id, capability, scope, access_level, reason, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)
            """,
            (req_id, task_id, capability, norm_scope, access_level, explanation, utc_now_iso()),
        )

        if self.task_manager:
            ctrl = self.task_manager.get_control(task_id)
            ctrl.permission_approved = False
            ctrl.permission_event.clear()
            await self.task_manager.update_task(
                task_id,
                state=TaskState.WAITING_FOR_PERMISSION,
                step_label=f"Waiting for your permission: {explanation}",
            )

        how_why = CAPABILITY_HOW_WHY.get(capability, {})
        await self.event_bus.emit(
            "permission_requested",
            {
                "id": req_id,
                "task_id": task_id,
                "capability": capability,
                "scope": norm_scope,
                "access_level": access_level,
                "reason": explanation,
                "why": how_why.get("why", f"MONDAY only accesses '{capability}' when you explicitly authorize it."),
                "how": how_why.get("how", f"Execute the requested {capability} step within scope '{norm_scope}' and verify the outcome."),
                "device_id": device_id,
            },
        )

        if self.task_manager:
            ctrl = self.task_manager.get_control(task_id)
            try:
                import asyncio
                await asyncio.wait_for(ctrl.permission_event.wait(), timeout=timeout_sec)
            except Exception as exc:
                self.db.execute(
                    "UPDATE permission_requests SET status = 'denied', resolved_at = ? WHERE id = ?",
                    (utc_now_iso(), req_id),
                )
                raise PermissionDeniedError("Permission request timed out") from exc

            if ctrl.cancel_requested or not ctrl.permission_approved:
                raise PermissionDeniedError(f"Permission '{capability}' was denied by user")

            return self.check(capability, norm_scope, access_level=access_level, device_id=device_id)

        raise PermissionDeniedError("Permission approval required")

    async def resolve_request(self, request_id: str, mode: PermissionMode, actor: str = "user") -> dict[str, Any]:
        req = self.db.fetch_one("SELECT * FROM permission_requests WHERE id = ?", (request_id,))
        if not req:
            raise KeyError(f"Permission request {request_id} not found")

        now = utc_now_iso()
        approved = mode != PermissionMode.DENY
        status = "approved" if approved else "denied"
        self.db.execute(
            "UPDATE permission_requests SET status = ?, granted_mode = ?, resolved_at = ? WHERE id = ?",
            (status, mode.value, now, request_id),
        )

        if approved:
            self.grant(
                capability=req["capability"],
                scope=req["scope"],
                mode=mode,
                access_level=req["access_level"],
                actor=actor,
            )
        else:
            self.db.log_audit(actor, "permission_request_denied", f"{req['capability']}:{req['scope']}", "denied", {"request_id": request_id})

        if self.task_manager:
            ctrl = self.task_manager.get_control(req["task_id"])
            ctrl.permission_approved = approved
            ctrl.permission_event.set()

        await self.event_bus.emit(
            "permission_resolved",
            {"request_id": request_id, "task_id": req["task_id"], "approved": approved, "mode": mode.value},
        )
        return {"request_id": request_id, "status": status, "mode": mode.value}
