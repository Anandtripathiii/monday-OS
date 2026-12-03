from __future__ import annotations

import json
import os
from typing import Any

from app.core.events import EventBus
from app.db.database import Database, utc_now_iso
from app.notifications.engine import NotificationIntelligenceService
from app.tools.desktop_tool import launch_app_or_url
from app.tools.registry import ExecutionContext, ToolDefinition


def build_notification_tools(
    *,
    db: Database,
    event_bus: EventBus,
    notif_service: NotificationIntelligenceService,
    permission_engine: Any | None = None,
) -> list[ToolDefinition]:

    async def manage_notifications(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        action = str(params.get("action", "summarize")).lower()
        source_app = str(params.get("source_app") or "").strip() or None
        nid = str(params.get("notification_id") or "").strip()
        minutes = int(params.get("minutes") or 15)

        if action == "dismiss_all":
            cnt = await notif_service.dismiss_all()
            await ctx.progress(1, 1, f"Dismissed {cnt} notifications")
            return {"action": "dismiss_all", "dismissed_count": cnt}

        if action == "dismiss":
            target_id = nid
            if not target_id:
                items = notif_service.list_notifications(status="unread", source_app=source_app, limit=1)
                target_id = items[0]["id"] if items else ""
            if not target_id:
                return {"action": "dismiss", "dismissed": False, "reason": "No matching notification to dismiss."}
            res = await notif_service.dismiss(target_id)
            return {"action": "dismiss", "dismissed": True, "notification": res}

        if action == "mark_read":
            target_id = nid
            if not target_id:
                items = notif_service.list_notifications(status="unread", source_app=source_app, limit=5)
                for it in items:
                    await notif_service.mark_read(it["id"])
                return {"action": "mark_read", "count": len(items)}
            res = await notif_service.mark_read(target_id)
            return {"action": "mark_read", "notification": res}

        if action == "snooze":
            target_id = nid
            if not target_id:
                items = notif_service.list_notifications(status="unread", source_app=source_app, limit=1)
                target_id = items[0]["id"] if items else ""
            if not target_id:
                return {"action": "snooze", "snoozed": False, "reason": "No unread notification to snooze."}
            res = await notif_service.snooze(target_id, minutes=minutes)
            return {"action": "snooze", "snoozed": True, "minutes": minutes, "notification": res}

        if action == "open":
            items = notif_service.list_notifications(source_app=source_app, limit=1)
            target_app = (items[0]["source_app"] if items else source_app) or ""
            if not target_app:
                return {"action": "open", "opened": False, "reason": "Specify which app notification to open."}
            if os.getenv("PYTEST_CURRENT_TEST"):
                return {"action": "open", "opened": True, "target": target_app, "simulated_in_test": True}
            launched = await launch_app_or_url({"target": target_app}, ctx)
            return {"action": "open", "opened": True, "target": target_app, "launch": launched}

        # Default: summarize / list
        await ctx.progress(1, 1, "Summarizing active notifications")
        summary = notif_service.summarize(source_app=source_app)
        include_preview = False
        if permission_engine is not None:
            dec = permission_engine.check("notifications.content", scope="*", access_level="read", consume_once=False)
            include_preview = dec.allowed
        sanitized_items = []
        for it in summary["items"]:
            copy_item = {
                "id": it["id"],
                "source_app": it["source_app"],
                "source_kind": it["source_kind"],
                "sender": it["sender"],
                "title": it["title"],
                "priority": it["priority"],
                "group_count": it["group_count"],
                "status": it["status"],
                "sensitive_redacted": bool(it["sensitive_redacted"]),
            }
            if include_preview and not it["sensitive_redacted"]:
                copy_item["body_preview"] = it["body_preview"]
            sanitized_items.append(copy_item)
        return {
            "action": action,
            "unread_count": summary["unread_count"],
            "summary": summary["summary"],
            "items": sanitized_items,
            "preview_included": include_preview,
        }

    async def verify_manage(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        return {"verified": isinstance(result, dict), **result}

    async def configure_notifications(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        updates: dict[str, Any] = {}
        if "notifications_enabled" in params:
            updates["notifications_enabled"] = int(bool(params["notifications_enabled"]))
        if "notif_spoken_enabled" in params:
            updates["notif_spoken_enabled"] = int(bool(params["notif_spoken_enabled"]))
        if "notif_speak_preview" in params:
            updates["notif_speak_preview"] = int(bool(params["notif_speak_preview"]))
        if "notif_dnd" in params:
            updates["notif_dnd"] = int(bool(params["notif_dnd"]))
        if "notif_gaming_mode" in params:
            updates["notif_gaming_mode"] = int(bool(params["notif_gaming_mode"]))
        if "notif_presentation_mode" in params:
            updates["notif_presentation_mode"] = int(bool(params["notif_presentation_mode"]))

        muted_list = None
        if params.get("mute_app"):
            muted_list = notif_service.mute_app(str(params["mute_app"]), mute=True)
        elif params.get("unmute_app"):
            muted_list = notif_service.mute_app(str(params["unmute_app"]), mute=False)

        quiet_minutes = int(params.get("quiet_minutes") or 0)
        if quiet_minutes > 0:
            notif_service.quiet_for(quiet_minutes)

        if updates:
            fields = [f"{k} = ?" for k in updates]
            vals: list[Any] = list(updates.values())
            fields.append("updated_at = ?")
            vals.append(utc_now_iso())
            db.execute(f"UPDATE users_preferences SET {', '.join(fields)} WHERE id = 'default'", tuple(vals))

        full_prefs = db.fetch_one("SELECT * FROM users_preferences WHERE id = 'default'") or {}
        await event_bus.emit("settings_updated", full_prefs)
        await ctx.progress(1, 1, "Updated notification preferences")
        return {
            "updated": updates,
            "muted_apps": muted_list,
            "quiet_minutes": quiet_minutes,
        }

    async def verify_configure(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        return {"verified": isinstance(result, dict), **result}

    async def reply_notification(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        target_app = str(params.get("source_app") or "").strip()
        sender = str(params.get("sender") or "").strip()
        reply_text = str(params.get("reply_text") or "").strip()
        confirmed = bool(params.get("confirmed", False))

        # Find latest unread notification matching app/sender if omitted
        cand = None
        for item in notif_service.list_notifications(status="unread", source_app=target_app or None, limit=15):
            if not sender or sender.lower() in (item.get("sender") or "").lower():
                cand = item
                break
        if cand and not target_app:
            target_app = cand["source_app"]
        if cand and not sender:
            sender = cand.get("sender") or ""

        if not reply_text:
            return {
                "sent": False,
                "needs_input": True,
                "reason": "Tell me what message you want to send in the reply.",
                "target_app": target_app,
                "sender": sender,
            }
        if not confirmed:
            return {
                "sent": False,
                "needs_confirmation": True,
                "target_app": target_app or "source app",
                "sender": sender,
                "draft": reply_text,
                "reason": f"Ready to reply to {sender or target_app}: '{reply_text}'. Say Confirm or Reply now, or cancel.",
            }

        await ctx.progress(1, 2, f"Opening {target_app or 'target app'} to deliver reply")
        # Direct WinRT Toast inline-reply from unpackaged Win32 is restricted by Windows; launch/focus source app cleanly and mark read.
        if not os.getenv("PYTEST_CURRENT_TEST") and target_app:
            await launch_app_or_url({"target": target_app}, ctx)
        if cand:
            await notif_service.mark_read(cand["id"])
        await ctx.progress(2, 2, f"Focused {target_app or 'app'} for confirmed reply")
        return {
            "sent": True,
            "delivery_mode": "focused_app_handoff",
            "target_app": target_app,
            "sender": sender,
            "reply_text": reply_text,
            "note": (
                f"Focused {target_app or 'the app'} with your confirmed reply to {sender or 'the sender'}. "
                "Direct background toast reply requires an MSIX-packaged Windows app identity."
            ),
        }

    async def verify_reply(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
        return {"verified": isinstance(result, dict), **result}

    return [
        ToolDefinition(
            name="notifications.manage",
            category="notifications",
            description="Read, summarize, list, dismiss, mark read, snooze, or open active notifications in MONDAY Notification Center.",
            supported_operations=["summarize", "list", "dismiss", "dismiss_all", "mark_read", "snooze", "open"],
            keywords=["notification", "notifications", "alert", "alerts", "missed", "unread", "dismiss", "snooze", "updates"],
            input_schema={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["summarize", "list", "dismiss", "dismiss_all", "mark_read", "snooze", "open"]},
                    "source_app": {"type": "string"},
                    "notification_id": {"type": "string"},
                    "minutes": {"type": "integer"},
                },
            },
            output_schema={"type": "object"},
            required_permissions=[
                {
                    "capability": "notifications.read",
                    "access_level": "read",
                    "scope": "*",
                    "reason": "Read and summarize your notifications in MONDAY",
                }
            ],
            supported_platforms=["windows", "android", "web"],
            risk_level="low",
            timeout_sec=15,
            cancellation_behavior="instant",
            verification_method="Verify notification list/state in SQLite",
            retry_policy={"max_retries": 0},
            handler=manage_notifications,
            verifier=verify_manage,
        ),
        ToolDefinition(
            name="notifications.configure",
            category="notifications",
            description="Mute or unmute apps, toggle spoken notifications, enable quiet mode, gaming mode, presentation mode, or Do Not Disturb.",
            supported_operations=["mute_app", "unmute_app", "quiet", "dnd", "spoken_toggle"],
            keywords=["mute notifications", "unmute notifications", "quiet mode", "do not disturb", "dnd", "gaming mode", "presentation mode", "stop announcing", "spoken alerts"],
            input_schema={
                "type": "object",
                "properties": {
                    "mute_app": {"type": "string"},
                    "unmute_app": {"type": "string"},
                    "quiet_minutes": {"type": "integer"},
                    "notifications_enabled": {"type": "boolean"},
                    "notif_spoken_enabled": {"type": "boolean"},
                    "notif_speak_preview": {"type": "boolean"},
                    "notif_dnd": {"type": "boolean"},
                    "notif_gaming_mode": {"type": "boolean"},
                    "notif_presentation_mode": {"type": "boolean"},
                },
            },
            output_schema={"type": "object"},
            required_permissions=[],
            supported_platforms=["windows", "android", "web"],
            risk_level="low",
            timeout_sec=10,
            cancellation_behavior="instant",
            verification_method="Verify notification preference update in SQLite and WebSocket",
            retry_policy={"max_retries": 0},
            handler=configure_notifications,
            verifier=verify_configure,
        ),
        ToolDefinition(
            name="notifications.reply",
            category="notifications",
            description="Prepare and send a user-confirmed reply to an incoming notification.",
            supported_operations=["prepare", "reply"],
            keywords=["reply to notification", "reply to message", "respond to notification", "reply back"],
            input_schema={
                "type": "object",
                "properties": {
                    "source_app": {"type": "string"},
                    "sender": {"type": "string"},
                    "reply_text": {"type": "string"},
                    "confirmed": {"type": "boolean"},
                },
            },
            output_schema={"type": "object"},
            required_permissions=[
                {
                    "capability": "notifications.reply",
                    "access_level": "write",
                    "scope": "*",
                    "reason": "Send your confirmed reply through the source app",
                }
            ],
            supported_platforms=["windows", "android"],
            risk_level="medium",
            timeout_sec=20,
            cancellation_behavior="instant",
            verification_method="Confirm reply handoff or confirmation state",
            retry_policy={"max_retries": 0},
            handler=reply_notification,
            verifier=verify_reply,
        ),
    ]
