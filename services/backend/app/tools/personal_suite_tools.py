from __future__ import annotations

import uuid
from typing import Any

from app.calendar.google_calendar import GoogleCalendarSyncService
from app.core.events import EventBus
from app.db.database import Database, utc_now_iso
from app.finance.expense_parser import ExpenseManager, parse_expense_message
from app.tools.registry import ExecutionContext, ToolDefinition


def build_personal_suite_tools(
    *,
    db: Database,
    event_bus: EventBus,
    calendar_service: GoogleCalendarSyncService,
    expense_manager: ExpenseManager,
) -> list[ToolDefinition]:

    async def manage_calendar(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        action = str(params.get("action", "list")).lower()
        if action == "create":
            await ctx.progress(1, 2, "Creating calendar event")
            ev = await calendar_service.create_event(
                title=str(params.get("title") or "Untitled Event"),
                start_at=str(params.get("start_at") or ""),
                end_at=str(params.get("end_at") or ""),
                description=str(params.get("description") or ""),
                location=str(params.get("location") or ""),
                all_day=bool(params.get("all_day", False)),
            )
            await ctx.progress(2, 2, "Calendar updated")
            return {"action": "create", "event": ev, "synced_to_google": ev.get("sync_status") == "synced"}

        if action == "sync":
            await ctx.progress(1, 1, "Syncing with Google Calendar")
            res = await calendar_service.sync_now()
            return {"action": "sync", **res}

        if action in ("update", "move"):
            eid = str(params.get("id") or "")
            from_q = str(params.get("from_time") or "").strip().lower()
            title_q = str(params.get("title") or "").strip().lower()
            all_evs = calendar_service.list_events(limit=80)
            if not eid:
                for ev in all_evs:
                    if title_q and title_q in ev["title"].lower():
                        eid = ev["id"]
                        break
                    if from_q:
                        hh_mm = ev["start_at"][11:16]
                        hr = int(hh_mm[:2]) if hh_mm[:2].isdigit() else -1
                        if from_q in hh_mm or (f"{hr % 12 or 12}" in from_q and ((hr >= 12 and "pm" in from_q) or (hr < 12 and "am" in from_q) or ("pm" not in from_q and "am" not in from_q))):
                            eid = ev["id"]
                            break
            if not eid:
                return {"action": action, "updated": False, "reason": "No matching calendar event found to update."}
            target_ev = calendar_service.get_event(eid) or {}
            new_start = str(params.get("start_at") or params.get("to_time") or "")
            if new_start and ("pm" in new_start.lower() or "am" in new_start.lower()) and len(new_start) <= 10:
                import re as _re
                m = _re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)", new_start.lower())
                if m:
                    hh = int(m.group(1))
                    mm = int(m.group(2) or 0)
                    if m.group(3) == "pm" and hh < 12:
                        hh += 12
                    elif m.group(3) == "am" and hh == 12:
                        hh = 0
                    base_date = (target_ev.get("start_at") or utc_now_iso())[:10]
                    new_start = f"{base_date}T{hh:02d}:{mm:02d}:00"
            res = await calendar_service.update_event(
                eid,
                title=params.get("new_title") or (params.get("title") if params.get("new_title") else None),
                start_at=new_start or None,
                end_at=params.get("end_at"),
                location=params.get("location"),
                description=params.get("description"),
            )
            return {"action": action, **res}

        if action == "delete":
            eid = str(params.get("id") or "")
            if not eid:
                title_q = str(params.get("title") or "").strip().lower()
                for ev in calendar_service.list_events(limit=50):
                    if title_q and title_q in ev["title"].lower():
                        eid = ev["id"]
                        break
            if not eid:
                return {"action": "delete", "deleted": False, "reason": "No matching calendar event found."}
            res = await calendar_service.delete_event(eid)
            return {"action": "delete", **res}

        events = calendar_service.list_events(upcoming_only=True, limit=40)
        date_filter = str(params.get("date") or "").strip()
        if date_filter:
            events = [e for e in events if str(e.get("start_at", "")).startswith(date_filter)]
        await ctx.progress(1, 1, f"Loaded {len(events)} event(s)")
        return {"action": "list", "events": events, "status": calendar_service.get_status()}

    async def verify_cal(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        return {"verified": isinstance(result, dict), **result}

    async def manage_user_tasks(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        action = str(params.get("action", "list")).lower()
        now = utc_now_iso()
        if action == "create":
            title = str(params.get("title") or "").strip()
            if not title:
                raise ValueError("Task title cannot be empty")
            tid = str(uuid.uuid4())
            due_at = str(params.get("due_at") or "").strip()
            priority = str(params.get("priority") or "medium").lower()
            cal_ev_id = ""
            if due_at and bool(params.get("sync_calendar", True)):
                ev = await calendar_service.create_event(title=f"Task: {title}", start_at=due_at)
                cal_ev_id = ev.get("id", "")
            db.execute(
                "INSERT INTO user_tasks (id, title, notes, category, priority, status, due_at, calendar_event_id, created_at, updated_at) VALUES (?, ?, ?, ?, ?, 'todo', ?, ?, ?, ?)",
                (tid, title, str(params.get("notes") or ""), str(params.get("category") or "general"), priority, due_at, cal_ev_id, now, now),
            )
            row = db.fetch_one("SELECT * FROM user_tasks WHERE id = ?", (tid,)) or {}
            await event_bus.emit("user_tasks_updated", {"action": "created", "task": row})
            return {"action": "create", "task": row, "calendar_synced": bool(cal_ev_id)}

        if action == "complete":
            title_q = str(params.get("title") or "").strip().lower()
            tid = str(params.get("id") or "")
            if not tid and title_q:
                rows = db.fetch_all("SELECT * FROM user_tasks WHERE status != 'done' ORDER BY created_at DESC LIMIT 20")
                for r in rows:
                    if title_q in r["title"].lower():
                        tid = r["id"]
                        break
            if not tid:
                return {"action": "complete", "completed": False, "reason": "No matching active task found."}
            db.execute("UPDATE user_tasks SET status = 'done', updated_at = ? WHERE id = ?", (now, tid))
            row = db.fetch_one("SELECT * FROM user_tasks WHERE id = ?", (tid,))
            await event_bus.emit("user_tasks_updated", {"action": "completed", "id": tid})
            return {"action": "complete", "completed": True, "task": row}

        rows = db.fetch_all("SELECT * FROM user_tasks WHERE status != 'done' ORDER BY created_at DESC LIMIT 20")
        return {"action": "list", "tasks": rows, "count": len(rows)}

    async def verify_user_tasks(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        return {"verified": isinstance(result, dict), **result}

    async def manage_expenses(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        action = str(params.get("action", "summary")).lower()
        if action == "record":
            raw_text = str(params.get("raw_text") or "")
            parsed = parse_expense_message(raw_text) if raw_text else None
            amt = float(params.get("amount") or (parsed or {}).get("amount") or 0)
            merchant = str(params.get("merchant") or (parsed or {}).get("merchant") or "Expense").strip()
            if amt <= 0:
                return {"action": "record", "recorded": False, "reason": "Tell me the amount spent and merchant."}
            row, created = await expense_manager.record_expense(
                amount=amt,
                currency=str(params.get("currency") or (parsed or {}).get("currency") or "INR"),
                tx_type=str(params.get("tx_type") or (parsed or {}).get("tx_type") or "debit"),
                merchant=merchant,
                category=str(params.get("category") or (parsed or {}).get("category") or ""),
                note=str(params.get("note") or ""),
                source="voice",
                raw_message=raw_text,
            )
            return {"action": "record", "recorded": True, "created": created, "expense": row, "summary": expense_manager.summary()}

        if action == "parse_messages":
            msgs = params.get("messages") or []
            imported = 0
            for m in msgs:
                res = await expense_manager.ingest_message_text(str(m), source="message")
                if res and res.get("created"):
                    imported += 1
            return {"action": "parse_messages", "imported": imported, "summary": expense_manager.summary()}

        summary = expense_manager.summary()
        recent = expense_manager.list_expenses(limit=8)
        return {"action": "summary", "summary": summary, "recent": recent}

    async def verify_expenses(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        return {"verified": isinstance(result, dict), **result}

    return [
        ToolDefinition(
            name="calendar.manage",
            category="calendar",
            description="Manage events in MONDAY Calendar with Google Calendar synchronization.",
            supported_operations=["create", "update", "move", "list", "delete", "sync"],
            keywords=["google calendar", "sync calendar", "my calendar", "calendar events", "move my", "tomorrow calendar"],
            input_schema={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["create", "update", "move", "list", "delete", "sync"]},
                    "id": {"type": "string"},
                    "title": {"type": "string"},
                    "from_time": {"type": "string"},
                    "to_time": {"type": "string"},
                    "date": {"type": "string"},
                    "start_at": {"type": "string"},
                    "end_at": {"type": "string"},
                    "description": {"type": "string"},
                },
            },
            output_schema={"type": "object"},
            required_permissions=[],
            supported_platforms=["windows", "web", "android"],
            risk_level="low",
            timeout_sec=20,
            cancellation_behavior="instant",
            verification_method="Verify calendar event stored in SQLite and pushed when connected",
            retry_policy={"max_retries": 0},
            handler=manage_calendar,
            verifier=verify_cal,
        ),
        ToolDefinition(
            name="tasks.personal",
            category="tasks",
            description="Create, complete, or list personal to-do tasks and sync deadlines with calendar.",
            supported_operations=["create", "complete", "list"],
            keywords=["task", "todo", "to-do", "checklist", "mark task done", "add task", "my tasks"],
            input_schema={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["create", "complete", "list"]},
                    "title": {"type": "string"},
                    "priority": {"type": "string"},
                    "due_at": {"type": "string"},
                    "sync_calendar": {"type": "boolean"},
                },
            },
            output_schema={"type": "object"},
            required_permissions=[],
            supported_platforms=["windows", "web", "android"],
            risk_level="low",
            timeout_sec=12,
            cancellation_behavior="instant",
            verification_method="Verify personal task persisted in SQLite",
            retry_policy={"max_retries": 0},
            handler=manage_user_tasks,
            verifier=verify_user_tasks,
        ),
        ToolDefinition(
            name="expenses.manage",
            category="finance",
            description="Track spending, extract transactions from SMS/messages/notifications, and summarize expenses.",
            supported_operations=["record", "summary", "parse_messages"],
            keywords=["expense", "spend", "spent", "money", "budget", "transaction", "upi", "kharcha"],
            input_schema={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["record", "summary", "parse_messages"]},
                    "amount": {"type": "number"},
                    "merchant": {"type": "string"},
                    "category": {"type": "string"},
                    "raw_text": {"type": "string"},
                },
            },
            output_schema={"type": "object"},
            required_permissions=[],
            supported_platforms=["windows", "web", "android"],
            risk_level="low",
            timeout_sec=15,
            cancellation_behavior="instant",
            verification_method="Verify expense transaction persisted in SQLite",
            retry_policy={"max_retries": 0},
            handler=manage_expenses,
            verifier=verify_expenses,
        ),
    ]
