from __future__ import annotations

import asyncio
import json
import uuid
from enum import Enum
from typing import Any

from app.core.events import EventBus
from app.db.database import Database, utc_now_iso


class TaskState(str, Enum):
    RECEIVED = "received"
    PLANNING = "planning"
    WAITING_FOR_PERMISSION = "waiting_for_permission"
    QUEUED = "queued"
    EXECUTING = "executing"
    WAITING_FOR_DEVICE = "waiting_for_device"
    WAITING_FOR_EXTERNAL_SERVICE = "waiting_for_external_service"
    PAUSED = "paused"
    VERIFYING = "verifying"
    COMPLETED = "completed"
    PARTIALLY_COMPLETED = "partially_completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


TERMINAL_STATES = {
    TaskState.COMPLETED.value,
    TaskState.PARTIALLY_COMPLETED.value,
    TaskState.FAILED.value,
    TaskState.CANCELLED.value,
}


class TaskCancelledError(Exception):
    """Raised when a running task is cancelled by user or permission revocation."""


class TaskRuntimeControl:
    """In-memory pause/cancel synchronization handles for an active task."""

    def __init__(self) -> None:
        self.cancel_requested = False
        self.pause_event = asyncio.Event()
        self.pause_event.set()  # set = running, clear = paused
        self.permission_event = asyncio.Event()
        self.permission_approved: bool = False
        self.required_permissions: set[tuple[str, str]] = set()


class TaskManager:
    """Durable task execution & checkpoint manager backed by SQLite + EventBus."""

    def __init__(self, db: Database, event_bus: EventBus) -> None:
        self.db = db
        self.event_bus = event_bus
        self._controls: dict[str, TaskRuntimeControl] = {}
        self.recover_interrupted_tasks()

    def recover_interrupted_tasks(self) -> int:
        """Mark tasks left mid-flight from a prior crash/restart cleanly."""
        in_flight = (
            TaskState.RECEIVED.value,
            TaskState.PLANNING.value,
            TaskState.EXECUTING.value,
            TaskState.VERIFYING.value,
            TaskState.WAITING_FOR_PERMISSION.value,
        )
        placeholders = ",".join("?" for _ in in_flight)
        rows = self.db.fetch_all(
            f"SELECT id, state FROM tasks WHERE state IN ({placeholders})",
            in_flight,
        )
        now = utc_now_iso()
        for row in rows:
            self.db.execute(
                """
                UPDATE tasks
                SET state = ?, current_step_label = ?, error_message = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    TaskState.PARTIALLY_COMPLETED.value,
                    "Interrupted by application restart",
                    "Task was interrupted when MONDAY restarted before verification completed.",
                    now,
                    row["id"],
                ),
            )
            self.db.log_audit("system", "task_recovery", row["id"], "recovered", {"prior_state": row["state"]})
        return len(rows)

    def create_task(
        self,
        raw_command: str,
        *,
        intent: str = "",
        source_device_id: str = "local-desktop",
        target_device_id: str = "local-desktop",
        conversation_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        if idempotency_key:
            existing = self.db.fetch_one(
                "SELECT * FROM tasks WHERE idempotency_key = ?",
                (idempotency_key,),
            )
            if existing:
                return existing

        task_id = str(uuid.uuid4())
        now = utc_now_iso()
        self.db.execute(
            """
            INSERT INTO tasks (
                id, idempotency_key, source_device_id, target_device_id, conversation_id,
                raw_command, intent, state, progress_current, progress_total, current_step_label,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 1, ?, ?, ?)
            """,
            (
                task_id,
                idempotency_key,
                source_device_id,
                target_device_id,
                conversation_id,
                raw_command,
                intent,
                TaskState.RECEIVED.value,
                "Command received",
                now,
                now,
            ),
        )
        self._controls[task_id] = TaskRuntimeControl()
        return self.get_task(task_id)  # type: ignore[return-value]

    def get_control(self, task_id: str) -> TaskRuntimeControl:
        if task_id not in self._controls:
            self._controls[task_id] = TaskRuntimeControl()
        return self._controls[task_id]

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        row = self.db.fetch_one("SELECT * FROM tasks WHERE id = ?", (task_id,))
        if not row:
            return None
        row["plan"] = json.loads(row.pop("plan_json") or "{}")
        row["result"] = json.loads(row.pop("result_json") or "{}")
        row["verification"] = json.loads(row.pop("verification_json") or "{}")
        row["checkpoints"] = self.db.fetch_all(
            "SELECT * FROM task_checkpoints WHERE task_id = ? ORDER BY id ASC",
            (task_id,),
        )
        return row

    def list_tasks(self, limit: int = 50, state: str | None = None) -> list[dict[str, Any]]:
        if state:
            rows = self.db.fetch_all(
                "SELECT * FROM tasks WHERE state = ? ORDER BY created_at DESC LIMIT ?",
                (state, limit),
            )
        else:
            rows = self.db.fetch_all(
                "SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?",
                (limit,),
            )
        for row in rows:
            row["plan"] = json.loads(row.pop("plan_json") or "{}")
            row["result"] = json.loads(row.pop("result_json") or "{}")
            row["verification"] = json.loads(row.pop("verification_json") or "{}")
        return rows

    def active_tasks(self) -> list[dict[str, Any]]:
        placeholders = ",".join("?" for _ in TERMINAL_STATES)
        rows = self.db.fetch_all(
            f"SELECT * FROM tasks WHERE state NOT IN ({placeholders}) ORDER BY created_at DESC",
            tuple(TERMINAL_STATES),
        )
        for row in rows:
            row["plan"] = json.loads(row.pop("plan_json") or "{}")
            row["result"] = json.loads(row.pop("result_json") or "{}")
            row["verification"] = json.loads(row.pop("verification_json") or "{}")
        return rows

    async def update_task(
        self,
        task_id: str,
        *,
        state: TaskState | None = None,
        intent: str | None = None,
        progress_current: int | None = None,
        progress_total: int | None = None,
        step_label: str | None = None,
        plan: dict[str, Any] | None = None,
        result: dict[str, Any] | None = None,
        verification: dict[str, Any] | None = None,
        error_message: str | None = None,
    ) -> dict[str, Any]:
        current = self.db.fetch_one("SELECT * FROM tasks WHERE id = ?", (task_id,))
        if not current:
            raise KeyError(f"Task {task_id} not found")

        now = utc_now_iso()
        new_state = state.value if state else current["state"]
        completed_at = now if new_state in TERMINAL_STATES else current["completed_at"]

        self.db.execute(
            """
            UPDATE tasks SET
                state = ?,
                intent = ?,
                progress_current = ?,
                progress_total = ?,
                current_step_label = ?,
                plan_json = ?,
                result_json = ?,
                verification_json = ?,
                error_message = ?,
                updated_at = ?,
                completed_at = ?
            WHERE id = ?
            """,
            (
                new_state,
                intent if intent is not None else current["intent"],
                progress_current if progress_current is not None else current["progress_current"],
                progress_total if progress_total is not None else current["progress_total"],
                step_label if step_label is not None else current["current_step_label"],
                json.dumps(plan) if plan is not None else current["plan_json"],
                json.dumps(result) if result is not None else current["result_json"],
                json.dumps(verification) if verification is not None else current["verification_json"],
                error_message if error_message is not None else current["error_message"],
                now,
                completed_at,
                task_id,
            ),
        )
        updated = self.get_task(task_id)
        assert updated is not None
        await self.event_bus.emit("task_updated", updated)
        return updated

    async def add_checkpoint(
        self,
        task_id: str,
        step_index: int,
        step_name: str,
        status: str,
        output: dict[str, Any] | None = None,
    ) -> None:
        self.db.execute(
            """
            INSERT INTO task_checkpoints (task_id, step_index, step_name, status, output_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (task_id, step_index, step_name, status, json.dumps(output or {}), utc_now_iso()),
        )

    async def check_pause_or_cancel(self, task_id: str) -> None:
        ctrl = self.get_control(task_id)
        if ctrl.cancel_requested:
            raise TaskCancelledError("Task cancelled by user or security policy")
        await ctrl.pause_event.wait()
        if ctrl.cancel_requested:
            raise TaskCancelledError("Task cancelled by user or security policy")

    async def pause_task(self, task_id: str) -> dict[str, Any]:
        task = self.get_task(task_id)
        if not task:
            raise KeyError(task_id)
        if task["state"] in TERMINAL_STATES:
            return task
        ctrl = self.get_control(task_id)
        ctrl.pause_event.clear()
        return await self.update_task(task_id, state=TaskState.PAUSED, step_label="Paused by user")

    async def resume_task(self, task_id: str) -> dict[str, Any]:
        task = self.get_task(task_id)
        if not task:
            raise KeyError(task_id)
        ctrl = self.get_control(task_id)
        ctrl.pause_event.set()
        if task["state"] == TaskState.PAUSED.value:
            return await self.update_task(task_id, state=TaskState.EXECUTING, step_label="Resumed by user")
        return task

    async def cancel_task(self, task_id: str, reason: str = "Cancelled by user") -> dict[str, Any]:
        task = self.get_task(task_id)
        if not task:
            raise KeyError(task_id)
        if task["state"] in TERMINAL_STATES:
            return task
        ctrl = self.get_control(task_id)
        ctrl.cancel_requested = True
        ctrl.pause_event.set()
        ctrl.permission_approved = False
        ctrl.permission_event.set()
        self.db.log_audit("user", "task_cancel", task_id, "cancelled", {"reason": reason})
        return await self.update_task(
            task_id,
            state=TaskState.CANCELLED,
            step_label=reason,
            error_message=reason,
        )

    async def cancel_all_active(self, reason: str = "Emergency stop triggered") -> list[dict[str, Any]]:
        cancelled: list[dict[str, Any]] = []
        for task in self.active_tasks():
            cancelled.append(await self.cancel_task(task["id"], reason=reason))
        return cancelled
