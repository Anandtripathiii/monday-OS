from __future__ import annotations

import json
import uuid
from typing import Any

from app.db.database import Database, utc_now_iso
from app.tools.registry import ExecutionContext, ToolDefinition


def build_notes_reminders_tools(db: Database) -> list[ToolDefinition]:
    async def save_note(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        note_id = str(uuid.uuid4())
        title = params.get("title") or "Quick Note"
        content = params.get("content", "").strip()
        if not content:
            raise ValueError("Note content cannot be empty")
        now = utc_now_iso()
        tags = params.get("tags") or []
        await ctx.progress(1, 1, "Saving note to MONDAY workspace")
        db.execute(
            """
            INSERT INTO notes (id, title, content, source_device_id, tags_json, synced, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (note_id, title, content, ctx.device_id, json.dumps(tags), now, now),
        )
        return {"id": note_id, "title": title, "content": content, "synced": True}

    async def verify_note(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        row = db.fetch_one("SELECT id, title, content FROM notes WHERE id = ?", (result["id"],))
        return {"verified": row is not None, "note_id": result["id"]}

    async def create_reminder(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        rem_id = str(uuid.uuid4())
        title = params.get("title", "").strip()
        if not title:
            raise ValueError("Reminder title cannot be empty")
        due_at = params.get("due_at") or ""
        await ctx.progress(1, 1, "Saving reminder")
        db.execute(
            """
            INSERT INTO reminders (id, title, due_at, status, source_device_id, created_at)
            VALUES (?, ?, ?, 'pending', ?, ?)
            """,
            (rem_id, title, due_at, ctx.device_id, utc_now_iso()),
        )
        return {"id": rem_id, "title": title, "due_at": due_at, "status": "pending"}

    async def verify_reminder(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        row = db.fetch_one("SELECT id FROM reminders WHERE id = ?", (result["id"],))
        return {"verified": row is not None, "reminder_id": result["id"]}

    return [
        ToolDefinition(
            name="notes.create",
            description="Save a note inside MONDAY's built-in synced notes store.",
            input_schema={"type": "object", "properties": {"title": {"type": "string"}, "content": {"type": "string"}}},
            output_schema={"type": "object", "properties": {"id": {"type": "string"}, "synced": {"type": "boolean"}}},
            required_permissions=[{"capability": "notes.write", "access_level": "write", "scope": "internal"}],
            supported_platforms=["windows", "android", "web", "macos", "linux", "ios"],
            risk_level="low",
            timeout_sec=10,
            cancellation_behavior="instant",
            verification_method="Verify note record persisted in SQLite",
            retry_policy={"max_retries": 1},
            handler=save_note,
            verifier=verify_note,
        ),
        ToolDefinition(
            name="reminders.create",
            description="Create a reminder in MONDAY's built-in reminders store.",
            input_schema={"type": "object", "properties": {"title": {"type": "string"}, "due_at": {"type": "string"}}},
            output_schema={"type": "object", "properties": {"id": {"type": "string"}}},
            required_permissions=[{"capability": "reminders.write", "access_level": "write", "scope": "internal"}],
            supported_platforms=["windows", "android", "web", "macos", "linux", "ios"],
            risk_level="low",
            timeout_sec=10,
            cancellation_behavior="instant",
            verification_method="Verify reminder record persisted in SQLite",
            retry_policy={"max_retries": 1},
            handler=create_reminder,
            verifier=verify_reminder,
        ),
    ]
