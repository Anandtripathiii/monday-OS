from __future__ import annotations

import asyncio
import collections
import json
import re
import statistics
import time
import uuid
from datetime import datetime
from typing import Any

from app.ai.gateway import AIGateway, IntentParseResult, PlannedStep, sanitize_user_reply, strip_wake_word
from app.core.config import Settings
from app.core.events import EventBus
from app.db.database import Database, utc_now_iso
from app.permissions.engine import PermissionDeniedError, PermissionEngine, PermissionMode
from app.state.task_machine import TaskCancelledError, TaskManager, TaskState
from app.state.voice_machine import VoiceState, VoiceStateMachine
from app.tools.registry import ExecutionContext, ToolRegistry
from app.voice.speech_io import SpeechService


# Zero-permission fast local tools that execute synchronously for immediate (<50ms) state feedback
INSTANT_LOCAL_TOOLS = {
    "voice.configure",
    "workspace.configure_appearance",
    "island.configure",
    "system.briefing",
    "notifications.configure",
}

_FRIENDLY_TOOL_NAMES = {
    "notes.create": "Note Saved",
    "notes.manage": "Notes Updated",
    "reminders.create": "Reminder Set",
    "reminders.manage": "Reminders Checked",
    "memory.manage": "Memory Updated",
    "desktop.system_status": "System Status",
    "desktop.launch": "Launcher",
    "windows.universal_control": "App Control",
    "windows.app_control": "App Control",
    "screen.inspect_context": "Screen Context",
    "voice.configure": "Voice Settings",
    "workspace.configure_appearance": "Appearance Settings",
    "island.configure": "Island Layout",
    "system.briefing": "Live Briefing",
    "notifications.manage": "Notifications",
    "notifications.configure": "Notification Settings",
    "notifications.reply": "Notification Reply",
    "calendar.manage": "Google Calendar",
    "tasks.personal": "Task Manager",
    "expenses.manage": "Expense Manager",
    "spreadsheet.create_expense_dashboard": "Spreadsheet Created",
    "documents.create_presentation": "Presentation Created",
    "documents.create_word": "Word Document Created",
    "documents.convert_to_pdf": "PDF Exported",
    "filesystem.organize": "Files Organized",
    "filesystem.search": "File Search",
    "workspace.undo": "Action Undone",
    "web.research": "Live Lookup",
    "assistant.write_draft": "Draft Saved",
}

_GENERIC_SOLUTION_TOKENS = {
    "open", "launch", "close", "switch", "focus", "start", "file", "app",
    "application", "window", "windows", "microsoft", "option", "instead", "first",
}


def friendly_tool_label(tool_name: str) -> str:
    return _FRIENDLY_TOOL_NAMES.get(tool_name, tool_name.replace(".", " ").replace("_", " ").title())


class Orchestrator:
    """
    Central AI orchestration loop coordinating:
    - Semantic capability retrieval & multi-step dependency planning (AIGateway + ToolRegistry)
    - Dual state machines (Voice + Task), working/short/long-term memory
    - Independent PermissionEngine checks & interactive problem-solution recovery
    - Real-time latency telemetry & dynamic natural response synthesis
    """

    def __init__(
        self,
        *,
        settings: Settings,
        db: Database,
        event_bus: EventBus,
        voice_machine: VoiceStateMachine,
        task_manager: TaskManager,
        permission_engine: PermissionEngine,
        tool_registry: ToolRegistry,
        ai_gateway: AIGateway,
        speech_service: SpeechService | None = None,
        notif_service: Any | None = None,
        tuning_engine: Any | None = None,
        tuned_router: Any | None = None,
    ) -> None:
        self.settings = settings
        self.db = db
        self.event_bus = event_bus
        self.voice_machine = voice_machine
        self.task_manager = task_manager
        self.permission_engine = permission_engine
        self.tool_registry = tool_registry
        self.ai_gateway = ai_gateway
        self.speech_service = speech_service
        self.notif_service = notif_service
        self.tuning_engine = tuning_engine
        self.tuned_router = tuned_router
        self._conversation_contexts: dict[str, dict[str, Any]] = {}
        self._recent_replies: dict[str, list[str]] = {}
        self._running_jobs: dict[str, asyncio.Task[Any]] = {}
        self._speak_tasks: set[asyncio.Task[Any]] = set()
        self.pending_solutions: dict[str, dict[str, Any]] = {}
        self.pending_previews: dict[str, dict[str, Any]] = {}
        self._perm_watch_task: asyncio.Task[Any] | None = None
        self._plan_latencies_ms: collections.deque[float] = collections.deque(maxlen=40)
        self._exec_latencies_ms: collections.deque[float] = collections.deque(maxlen=40)
        self.last_plan_ms: float | None = None
        self.last_exec_ms: float | None = None
        self.last_activity_ts: float = time.monotonic()
        self._diag_events: collections.deque[dict[str, Any]] = collections.deque(maxlen=250)

    def record_diagnostic(self, corr_id: str, stage: str, detail: dict[str, Any] | None = None, *, level: str = "info") -> None:
        safe_detail = {k: v for k, v in (detail or {}).items() if not any(s in k.lower() for s in ("key", "token", "secret", "password"))}
        self._diag_events.append({
            "ts": utc_now_iso(),
            "corr_id": corr_id,
            "stage": stage,
            "level": level,
            "detail": safe_detail,
        })

    def get_diagnostics_events(self, limit: int = 80) -> list[dict[str, Any]]:
        items = list(self._diag_events)
        return items[-max(1, min(250, limit)):]

    async def emergency_stop_all(self) -> dict[str, Any]:
        for t in list(self._speak_tasks):
            if not t.done():
                t.cancel()
        self._speak_tasks.clear()
        if self.speech_service:
            self.speech_service.request_immediate_stop()
            await self.speech_service.stop_speaking()
        for tid, job in list(self._running_jobs.items()):
            if not job.done():
                job.cancel()
        cancelled = await self.task_manager.cancel_all_active("Emergency stop triggered by user")
        cleared_sols = list(self.pending_solutions.keys())
        self.pending_solutions.clear()
        for cid_val in self._conversation_contexts:
            if self._conversation_contexts[cid_val].get("last_intent") == "documents.create_presentation_clarify":
                self._conversation_contexts[cid_val] = {}
        await self.event_bus.emit("solutions_cleared", {"cleared_ids": cleared_sols, "reason": "emergency_stop"})
        await self.event_bus.emit("thinking_step", {"phase": "done", "title": "Stopped", "detail": ""})
        self.record_diagnostic("emergency", "orchestrator.emergency_stop", {"cancelled_tasks": len(cancelled), "cleared_solutions": len(cleared_sols)})
        return {"cancelled_count": len(cancelled), "cancelled_task_ids": [t["id"] for t in cancelled], "cleared_solutions": len(cleared_sols)}

    def get_latency_metrics(self) -> dict[str, Any]:
        return {
            "last_plan_ms": self.last_plan_ms,
            "median_plan_ms": round(statistics.median(self._plan_latencies_ms), 1) if self._plan_latencies_ms else None,
            "last_exec_ms": self.last_exec_ms,
            "median_exec_ms": round(statistics.median(self._exec_latencies_ms), 1) if self._exec_latencies_ms else None,
        }

    def start_watchers(self) -> None:
        if self._perm_watch_task is None or self._perm_watch_task.done():
            self._perm_watch_task = asyncio.create_task(self._watch_permission_prompts())

    async def stop_watchers(self) -> None:
        if self._perm_watch_task and not self._perm_watch_task.done():
            self._perm_watch_task.cancel()

    async def _watch_permission_prompts(self) -> None:
        q = self.event_bus.subscribe_queue()
        try:
            while True:
                ev = await q.get()
                if ev.get("type") == "permission_requested":
                    p = ev["payload"]
                    t = self.task_manager.get_task(p["task_id"])
                    cid = (t or {}).get("conversation_id") or self._ensure_conversation(None)
                    msg = (
                        f"I need your permission to {p['reason']}. "
                        f"Why: {p.get('why', '')} "
                        f"How: {p.get('how', '')} "
                        "Say Allow, Allow Always, or Deny, or choose on the Island."
                    )
                    await self._emit_assistant_reply(
                        cid,
                        msg,
                        task_id=p["task_id"],
                        speak=True,
                        return_to_listening=True,
                    )
        except asyncio.CancelledError:
            pass
        finally:
            self.event_bus.unsubscribe_queue(q)

    async def _emit_thinking(self, phase: str, title: str, detail: str = "") -> None:
        await self.event_bus.emit(
            "thinking_step",
            {"phase": phase, "title": title, "detail": detail},
        )

    def _get_prefs(self) -> dict[str, Any]:
        return self.db.fetch_one("SELECT * FROM users_preferences WHERE id = 'default'") or {}

    def _ensure_conversation(self, conversation_id: str | None) -> str:
        cid = conversation_id or str(uuid.uuid4())
        if bool((self._get_prefs()).get("private_mode", 0)):
            return cid
        existing = self.db.fetch_one("SELECT id FROM conversations WHERE id = ?", (cid,))
        now = utc_now_iso()
        if not existing:
            self.db.execute(
                "INSERT INTO conversations (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (cid, "New Chat", now, now),
            )
        return cid

    def _record_message(self, conversation_id: str, role: str, content: str, language: str = "en", task_id: str | None = None) -> None:
        if bool((self._get_prefs()).get("private_mode", 0)):
            return
        now = utc_now_iso()
        self.db.execute(
            """
            INSERT INTO messages (id, conversation_id, role, content, language, task_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (str(uuid.uuid4()), conversation_id, role, content, language, task_id, now),
        )
        # Auto-title new conversations from the first user prompt
        if role == "user":
            conv = self.db.fetch_one("SELECT title FROM conversations WHERE id = ?", (conversation_id,))
            if conv and conv.get("title") in ("New Chat", "MONDAY Session", ""):
                auto_title = " ".join((content or "").strip().split()[:6])[:48] or "Chat"
                self.db.execute("UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?", (auto_title, now, conversation_id))
                return
        self.db.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conversation_id))

    async def _emit_assistant_reply(
        self,
        conversation_id: str,
        text: str,
        *,
        language: str = "en",
        task_id: str | None = None,
        speak: bool = True,
        return_to_listening: bool = False,
    ) -> None:
        if not text:
            return
        self._record_message(conversation_id, "assistant", text, language=language, task_id=task_id)
        hist = self._recent_replies.setdefault(conversation_id, [])
        hist.append(text)
        if len(hist) > 10:
            del hist[:-10]

        prefs = self._get_prefs()
        silent = bool(prefs.get("silent_execution", 0)) or not bool(prefs.get("spoken_replies_enabled", 1))
        should_speak = speak and not silent
        payload = {
            "conversation_id": conversation_id,
            "role": "assistant",
            "content": text,
            "language": language,
            "task_id": task_id,
            "speak": should_speak,
        }
        await self.event_bus.emit("assistant_message", payload)

        if should_speak and self.speech_service:
            speed_map = {"slow": 0.86, "normal": 1.0, "fast": 1.22}
            rate = speed_map.get(str(prefs.get("voice_speed") or "").lower(), float(prefs.get("speaking_rate", 1.0)))
            volume = float(prefs.get("voice_volume", 1.0) or 1.0)
            voice_name = str(prefs.get("voice_name", "sol"))
            stask = asyncio.create_task(
                self.speech_service.speak_local(
                    text,
                    rate=rate,
                    volume=volume,
                    voice_name=voice_name,
                    return_to_listening=return_to_listening,
                )
            )
            self._speak_tasks.add(stask)
            stask.add_done_callback(self._speak_tasks.discard)
        else:
            await self._finish_understanding(return_to_listening=return_to_listening)

    async def _finish_understanding(self, *, return_to_listening: bool = False) -> None:
        if self.voice_machine.state == VoiceState.UNDERSTANDING:
            if return_to_listening and not self.voice_machine.mic_muted:
                target = VoiceState.LISTENING
            elif not self.voice_machine.mic_muted:
                target = VoiceState.STANDBY
            else:
                target = VoiceState.DISABLED
            await self.voice_machine.transition(target, reason="Ready")
        await self._emit_thinking("done", "Ready", "")

    async def _expire_stale_solutions(self, max_age_sec: float = 90.0) -> None:
        now = time.monotonic()
        expired = [
            sid for sid, doc in list(self.pending_solutions.items())
            if (now - float(doc.get("created_ts", now))) > max_age_sec
        ]
        for sid in expired:
            await self.dismiss_solution(sid)

    async def _try_resolve_pending_by_voice(self, raw_text: str, cid: str, speak_enabled: bool) -> dict[str, Any] | None:
        clean = strip_wake_word(raw_text).lower().strip(" .!?")
        await self._expire_stale_solutions()

        pending_perms = self.permission_engine.list_pending_requests()
        if pending_perms:
            req = pending_perms[0]
            if any(k in clean for k in ["allow always", "always allow", "always", "every time allow"]):
                await self.permission_engine.resolve_request(req["id"], PermissionMode.ALWAYS_IN_SCOPE)
                reply = "Permission granted for this scope. Continuing now."
                await self._emit_assistant_reply(cid, reply, task_id=req["task_id"], speak=speak_enabled)
                return {"conversation_id": cid, "intent": "permission.voice_resolved", "reply": reply, "task": self.task_manager.get_task(req["task_id"])}
            if any(k in clean for k in ["allow session", "for this session"]):
                await self.permission_engine.resolve_request(req["id"], PermissionMode.ALLOW_SESSION)
                reply = "Allowed for this session. Proceeding now."
                await self._emit_assistant_reply(cid, reply, task_id=req["task_id"], speak=speak_enabled)
                return {"conversation_id": cid, "intent": "permission.voice_resolved", "reply": reply, "task": self.task_manager.get_task(req["task_id"])}
            if clean in ("yes", "yeah", "ok", "okay", "allow", "approve", "go ahead", "do it", "sure", "haan", "theek hai"):
                await self.permission_engine.resolve_request(req["id"], PermissionMode.ALLOW_ONCE)
                reply = "Allowed once. Executing now."
                await self._emit_assistant_reply(cid, reply, task_id=req["task_id"], speak=speak_enabled)
                return {"conversation_id": cid, "intent": "permission.voice_resolved", "reply": reply, "task": self.task_manager.get_task(req["task_id"])}
            if clean in ("no", "deny", "don't", "do not", "reject", "nope", "nahi", "mat karo"):
                await self.permission_engine.resolve_request(req["id"], PermissionMode.DENY)
                reply = "Permission denied. Skipping that step."
                await self._emit_assistant_reply(cid, reply, task_id=req["task_id"], speak=speak_enabled)
                return {"conversation_id": cid, "intent": "permission.voice_denied", "reply": reply, "task": self.task_manager.get_task(req["task_id"])}

        if self.pending_solutions:
            sol_id = next(iter(self.pending_solutions))
            sol_doc = self.pending_solutions[sol_id]
            options = sol_doc.get("solutions", [])
            chosen_idx: int | None = None
            if clean in ("no", "cancel", "never mind", "stop", "skip", "dismiss", "neither"):
                await self.dismiss_solution(sol_id)
                reply = "Cancelled that step. What should we do next?"
                await self._emit_assistant_reply(cid, reply, task_id=sol_doc["task_id"], speak=speak_enabled)
                return {"conversation_id": cid, "intent": "solution.cancelled", "reply": reply, "task": self.task_manager.get_task(sol_doc["task_id"])}

            if clean in ("yes", "yeah", "ok", "okay", "do it", "go ahead", "first", "first one", "option 1", "1", "open it", "open"):
                chosen_idx = 0
            elif clean in ("second", "second one", "option 2", "2"):
                chosen_idx = 1
            elif clean in ("third", "third one", "option 3", "3"):
                chosen_idx = 2
            else:
                # Only match distinctive non-generic tokens from option labels so new commands don't collide
                clean_words = set(re.findall(r"[a-z0-9]+", clean))
                for i, opt in enumerate(options):
                    lbl = opt["label"].lower()
                    distinct_words = [
                        w for w in re.findall(r"[a-z0-9]+", lbl)
                        if len(w) > 3 and w not in _GENERIC_SOLUTION_TOKENS
                    ]
                    if lbl in clean or (distinct_words and any(w in clean_words for w in distinct_words)):
                        chosen_idx = i
                        break

            if chosen_idx is not None and 0 <= chosen_idx < len(options):
                res = await self.resolve_solution(sol_id, options[chosen_idx]["id"], speak=speak_enabled)
                return {"conversation_id": cid, "intent": "solution.resolved", "reply": res.get("reply", ""), "task": res.get("task")}

            # User moved on to a clear new command instead of answering the old prompt -> dismiss stale prompt cleanly!
            is_new_command = bool(re.match(
                r"^(?:open|close|quit|exit|launch|start|switch|focus|search|create|make|write|what|how|check|show|kholo|band)\b",
                clean,
            ))
            if is_new_command or len(clean.split()) >= 3:
                await self.dismiss_solution(sol_id)

        return None

    async def resolve_solution(self, solution_id: str, option_id: str, *, speak: bool = True) -> dict[str, Any]:
        sol_doc = self.pending_solutions.pop(solution_id, None)
        if not sol_doc:
            raise KeyError(f"Solution prompt {solution_id} not found")
        option = next((o for o in sol_doc["solutions"] if o["id"] == option_id), None)
        if not option:
            raise KeyError(f"Solution option {option_id} not found")

        task_id = sol_doc["task_id"]
        cid = sol_doc["conversation_id"]
        await self.event_bus.emit("solution_resolved", {"id": solution_id, "task_id": task_id, "option_id": option_id})
        await self.task_manager.update_task(task_id, state=TaskState.EXECUTING, step_label=f"Applying solution: {option['label']}")

        job = asyncio.create_task(
            self._execute_steps_job(task_id, [PlannedStep(option["tool"], option["params"])], cid, "en", speak, "")
        )
        self._running_jobs[task_id] = job
        await job
        task = self.task_manager.get_task(task_id)
        return {"resolved": True, "task": task, "reply": f"Applied '{option['label']}'."}

    async def dismiss_solution(self, solution_id: str) -> dict[str, Any]:
        sol_doc = self.pending_solutions.pop(solution_id, None)
        if not sol_doc:
            return {"dismissed": False}
        await self.event_bus.emit("solution_resolved", {"id": solution_id, "task_id": sol_doc["task_id"], "option_id": "cancelled"})
        try:
            t = await self.task_manager.cancel_task(sol_doc["task_id"], reason="Cancelled by user at solution prompt")
        except KeyError:
            t = None
        return {"dismissed": True, "task": t}

    def _contextual_conversational_reply(self, cmd: str, lang: str, display_name: str, cid: str) -> str:
        """Human-like calibrated reply using semantic Q&A tuning pairs + live session context."""
        if self.tuning_engine is not None:
            hits = self.tuning_engine.retrieve_similar_pairs(cmd, top_k=1)
            if hits and hits[0][1] >= 0.42:
                pair, _score = hits[0]
                return str(pair["ideal_answer"])

        low = cmd.lower().strip(" .!?")
        if any(k in low for k in ["right back", "be back", "brb", "one sec", "one minute"]):
            return "Take your time—I'll be right here when you get back."
        if low in ("good", "nice", "cool", "okay", "ok", "fine", "great", "alright", "yeah", "yep", "nope", "nothing", "never mind", "good lord", "oh", "hmm"):
            return f"Got it{', ' + display_name if display_name else ''}. What's next whenever you're ready."
        if any(k in low for k in ["thank you", "thanks", "shukriya", "awesome", "great job", "good job"]):
            return "Anytime. What's next?"
        if any(k in low for k in ["how are you", "kaise ho", "how's it going", "what's up", "whats up"]):
            return f"Doing great here{', ' + display_name if display_name else ''}. Want to look at your day or jump right into something?"
        if any(k in low for k in ["tired", "stressed", "overwhelmed", "exhausted", "busy", "lot of work"]):
            return "Take a quick breather—tell me the one thing that can't wait and we'll knock that out first."
        if any(k in low for k in ["hello", "hi", "hey", "namaste", "who are you", "what can you do", "good morning", "good evening", "good night"]):
            return f"Hey{(' ' + display_name) if display_name else ''}! Ask me about your schedule, spending, tasks, notifications, or just talk things out."
        if lang == "hinglish":
            return "Batao kya scene hai—calendar dekhna hai, task add karna hai, kharcha check karein, ya bas baat karni hai?"
        if lang == "hi":
            return "जी बोलिए—कैलेंडर, टास्क, खर्च या किसी भी सवाल में क्या मदद करूँ?"
        return "I hear you. Want to talk that through, or should I put something on your calendar or task list?"

    async def handle_command(
        self,
        text: str,
        *,
        source: str = "text",
        conversation_id: str | None = None,
        target_device_id: str = "local-desktop",
        idempotency_key: str | None = None,
        wait_for_completion: bool = False,
        approved_preview: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        t_start = time.monotonic()
        self.last_activity_ts = t_start
        if len(self._conversation_contexts) > 30:
            for old_k in list(self._conversation_contexts.keys())[:-20]:
                self._conversation_contexts.pop(old_k, None)
        if len(self._recent_replies) > 30:
            for old_k in list(self._recent_replies.keys())[:-20]:
                self._recent_replies.pop(old_k, None)
        cid = self._ensure_conversation(conversation_id or self.voice_machine.snapshot().get("active_conversation_id"))
        prefs = self._get_prefs()
        timeout_sec = int(prefs.get("conversation_timeout_sec", 90) or 90)
        display_name = str(prefs.get("display_name") or "")
        wake_words = [prefs.get("wake_word", self.settings.default_wake_word)] + list(
            self.settings.brand.get("alternativeWakeWords", ["Monday", "Ok Monday", "Hey Monday"])
        )
        speak_enabled = source in ("voice", "island", "shortcut")
        norm_text = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\u0900-\u097f\s]", " ", (text or "").lower())).strip()
        if not norm_text or (source in ("voice", "island") and norm_text in {"hmm", "uh", "um", "ah", "er", "mm", "mhm", "huh"}):
            await self._finish_understanding(return_to_listening=False)
            return {"conversation_id": cid, "intent": "voice.ignored_empty", "reply": "", "task": None}

        spawned_job = False
        if source == "voice":
            await self.voice_machine.transition(
                VoiceState.UNDERSTANDING,
                reason="Understanding request",
                transcript=text,
                conversation_id=cid,
                followup_timeout_sec=timeout_sec,
            )

        try:
            voice_resolution = await self._try_resolve_pending_by_voice(text, cid, speak_enabled)
            if voice_resolution is not None:
                self._record_message(cid, "user", text, language="en")
                return voice_resolution

            base_ctx = dict(self._conversation_contexts.get(cid, {}))
            base_ctx["active_task_count"] = len(self.task_manager.active_tasks())
            base_ctx["pending_reminder_count"] = len(
                self.db.fetch_all("SELECT id FROM reminders WHERE status = 'pending'")
            )
            base_ctx["unread_notification_count"] = self.notif_service.unread_count() if self.notif_service else 0
            base_ctx["last_assistant_reply"] = (self._recent_replies.get(cid) or [""])[-1]

            # Handle pending reply confirmation cleanly without re-routing
            pending_reply = base_ctx.get("pending_reply")
            clean_low = strip_wake_word(text, wake_words).lower().strip(" .!?")
            if pending_reply and clean_low in ("confirm", "send", "send it", "yes", "yeah", "ok", "okay", "do it", "go ahead"):
                self._conversation_contexts[cid] = {k: v for k, v in base_ctx.items() if k != "pending_reply"}
                confirmed_step = PlannedStep("notifications.reply", {**pending_reply, "confirmed": True})
                task = self.task_manager.create_task(
                    raw_command=text,
                    intent="notifications.reply",
                    source_device_id="local-desktop",
                    target_device_id=target_device_id,
                    conversation_id=cid,
                )
                await self.task_manager.update_task(
                    task["id"],
                    state=TaskState.PLANNING,
                    progress_total=1,
                    step_label="Sending confirmed reply",
                )
                job = asyncio.create_task(self._execute_steps_job(task["id"], [confirmed_step], cid, "en", speak_enabled, text))
                self._running_jobs[task["id"]] = job
                spawned_job = True
                if wait_for_completion:
                    await job
                    task = self.task_manager.get_task(task["id"]) or task
                return {"conversation_id": cid, "intent": "notifications.reply", "reply": "", "task": task}
            if pending_reply and clean_low in ("cancel", "no", "nope", "never mind", "stop"):
                self._conversation_contexts[cid] = {k: v for k, v in base_ctx.items() if k != "pending_reply"}
                await self._emit_assistant_reply(cid, "Cancelled that reply.", speak=speak_enabled, return_to_listening=False)
                return {"conversation_id": cid, "intent": "notifications.reply_cancelled", "reply": "Cancelled that reply.", "task": None}

            memory_items = self.db.fetch_all("SELECT category, key, value FROM memory_items ORDER BY updated_at DESC LIMIT 12")
            history_rows = self.db.fetch_all(
                "SELECT role, content FROM messages WHERE conversation_id = ? ORDER BY created_at DESC LIMIT 8",
                (cid,),
            )
            history = [{"role": r["role"], "content": r["content"]} for r in reversed(history_rows)]

            parsed: IntentParseResult = await self.ai_gateway.plan_request(
                text,
                context=base_ctx,
                memory_items=memory_items,
                history=history,
                registry=self.tool_registry,
                wake_words=wake_words,
                prefs=prefs,
            )
            plan_ms = round((time.monotonic() - t_start) * 1000, 1)
            self.last_plan_ms = plan_ms
            self._plan_latencies_ms.append(plan_ms)
            corr_id = uuid.uuid4().hex[:10]
            self.record_diagnostic(corr_id, "orchestrator.planned", {
                "source": source,
                "intent": parsed.intent,
                "tool": parsed.tool_name,
                "plan_ms": plan_ms,
            })

            self._record_message(cid, "user", text, language=parsed.language)
            if not bool(prefs.get("private_mode", 0)):
                self.db.execute("UPDATE usage_counters SET agent_runs = agent_runs + 1, updated_at = ? WHERE id = 'weekly'", (utc_now_iso(),))

            # Consultation & guardrails with Fine-Tuned 4B/2B QLoRA Router
            from app.ai.tuned_router import apply_router_guardrails, enforce_confirmation_policy

            tuned_raw = None
            tuned_pred = None
            if self.tuned_router is not None and bool(prefs.get("feature_tuned_router", 1)):
                if hasattr(self.tuned_router, "ensure_started"):
                    await self.tuned_router.ensure_started(model_size=str(prefs.get("tuned_model_size") or "4b"))
                tuned_raw = await self.tuned_router.predict(text, history=history)
                if tuned_raw is not None:
                    tuned_pred = apply_router_guardrails(
                        tuned_raw,
                        text,
                        worker_responded=True,
                        parsed_tool=parsed.tool_name,
                        parsed_params=parsed.params,
                    )
                    # Invalid JSON or tool == "unknown" or missing email address/body or unclear -> ALWAYS ASK, never guess!
                    if tuned_pred.get("ask"):
                        q = str(tuned_pred["ask"])
                        await self._emit_assistant_reply(cid, q, language=parsed.language, speak=speak_enabled, return_to_listening=True)
                        return {"conversation_id": cid, "intent": f"tuned.{tuned_pred.get('reason', 'clarify')}", "reply": q, "task": None}

            # Respect per-action Agent switches cleanly
            if parsed.tool_name == "screen.inspect_context" and not bool(prefs.get("action_screen_ask", 1)):
                msg = "Screen inspection is turned off in Agent actions."
                await self._emit_assistant_reply(cid, msg, language=parsed.language, speak=speak_enabled, return_to_listening=False)
                return {"conversation_id": cid, "intent": "action.disabled", "reply": msg, "task": None}
            if parsed.tool_name in ("reminders.create", "reminders.manage") and not bool(prefs.get("action_reminders", 1)):
                msg = "Reminder actions are turned off in Agent settings."
                await self._emit_assistant_reply(cid, msg, language=parsed.language, speak=speak_enabled, return_to_listening=False)
                return {"conversation_id": cid, "intent": "action.disabled", "reply": msg, "task": None}
            if parsed.tool_name in ("desktop.launch", "windows.app_control") and not bool(prefs.get("action_app_launch", 1)):
                msg = "App launch control is turned off in Agent settings."
                await self._emit_assistant_reply(cid, msg, language=parsed.language, speak=speak_enabled, return_to_listening=False)
                return {"conversation_id": cid, "intent": "action.disabled", "reply": msg, "task": None}

            # Deterministic Python confirmation gate for send / delete / shutdown / restart / lock
            # NEVER trusts the model's "confirm" field!
            tuned_steps = (tuned_pred or {}).get("steps") or []
            deterministic_confirm = enforce_confirmation_policy(
                tuned_steps,
                parsed_tool=parsed.tool_name,
                parsed_params=parsed.params,
                raw_text=text,
            )
            preview_tool = parsed.tool_name or (str(tuned_steps[0].get("tool")) if tuned_steps else "assistant.action")
            preview_matches = approved_preview is not None and all((
                approved_preview.get("raw_command") == text,
                approved_preview.get("tool") == preview_tool,
                approved_preview.get("params") == parsed.params,
                approved_preview.get("tuned_steps") == tuned_steps,
            ))
            if deterministic_confirm and not preview_matches and (parsed.tool_name is not None or tuned_steps):
                p_id = str(uuid.uuid4())
                summary = f"{friendly_tool_label(preview_tool)}: {text}"
                preview_doc = {
                    "id": p_id,
                    "conversation_id": cid,
                    "raw_command": text,
                    "tool": preview_tool,
                    "params": parsed.params,
                    "summary": summary,
                    "tuned_steps": tuned_steps,
                    "created_at": utc_now_iso(),
                }
                self.pending_previews[p_id] = preview_doc
                await self.event_bus.emit("action_preview_requested", preview_doc)
                msg = f"Ready to {summary}. Confirm, Edit, or Cancel on the bar."
                await self._emit_assistant_reply(cid, msg, language=parsed.language, speak=speak_enabled, return_to_listening=False)
                return {"conversation_id": cid, "intent": "agent.preview_confirm", "reply": msg, "preview": preview_doc, "task": None}

            if parsed.control_action:
                reply = await self._handle_control_action(parsed, cid)
                keep_listening = parsed.control_action == "listen" and speak_enabled
                await self._emit_assistant_reply(cid, reply, language=parsed.language, speak=speak_enabled, return_to_listening=keep_listening)
                return {"conversation_id": cid, "intent": parsed.intent, "reply": reply, "task": None}

            if parsed.use_llm_fallback and parsed.intent == "assistant.general" and parsed.tool_name is None:
                cmd_clean = strip_wake_word(text, wake_words)
                few_shots: list[tuple[str, str]] = []
                sys_prompt = "You are MONDAY, a warm, genuinely human desktop companion."
                if self.tuning_engine is not None and bool(prefs.get("ai_human_tuning_enabled", 1)):
                    hits = self.tuning_engine.retrieve_similar_pairs(cmd_clean, top_k=3)
                    few_shots = [(h[0]["question"], h[0]["ideal_answer"]) for h in hits]
                    cal_cnt = len(self.db.fetch_all("SELECT id FROM calendar_events LIMIT 5"))
                    todo_cnt = len(self.db.fetch_all("SELECT id FROM user_tasks WHERE status != 'done'"))
                    sys_prompt = self.tuning_engine.build_human_system_prompt(
                        base_style=str(prefs.get("communication_style") or "natural"),
                        context_summary=f"{todo_cnt} pending tasks, {cal_cnt} calendar event(s)",
                    )
                llm_raw = await self.ai_gateway.generate_llm_reply(
                    cmd_clean,
                    history=history,
                    few_shot_examples=few_shots,
                    system_prompt=sys_prompt,
                    temperature=float(prefs.get("ai_temperature", 0.62) or 0.62),
                )
                llm_reply = sanitize_user_reply(llm_raw or "")
                if llm_reply and self.tuning_engine is not None:
                    llm_reply = self.tuning_engine.clean_robotic_tone(llm_reply)
                final_reply = llm_reply or self._contextual_conversational_reply(cmd_clean, parsed.language, display_name, cid)
                self._conversation_contexts[cid] = {"last_intent": "assistant.general", "last_params": {}}
                await self._emit_assistant_reply(
                    cid,
                    final_reply,
                    language=parsed.language,
                    speak=speak_enabled,
                    return_to_listening=False,
                )
                return {"conversation_id": cid, "intent": "assistant.llm" if llm_reply else "assistant.general", "reply": final_reply, "task": None}

            if parsed.tool_name is None:
                safe_resp = sanitize_user_reply(parsed.response_text) or self._contextual_conversational_reply(
                    strip_wake_word(text, wake_words), parsed.language, display_name, cid
                )
                self._conversation_contexts[cid] = {
                    "last_intent": parsed.intent,
                    "last_params": parsed.params,
                }
                await self._emit_assistant_reply(
                    cid,
                    safe_resp,
                    language=parsed.language,
                    speak=speak_enabled,
                    return_to_listening=bool(parsed.needs_clarification),
                )
                return {"conversation_id": cid, "intent": parsed.intent, "reply": safe_resp, "task": None}

            if target_device_id == "local-desktop" and parsed.target_hint == "android":
                phone = self.db.fetch_one(
                    "SELECT * FROM devices WHERE platform = 'android' AND status != 'revoked' ORDER BY last_seen_at DESC LIMIT 1"
                )
                if not phone:
                    msg = (
                        "No Android phone is paired yet. Open Connected Devices -> Pair Mobile Device for a 6-digit code, "
                        "or let me know if you want to run that on this PC instead."
                    )
                    await self._emit_assistant_reply(cid, msg, language=parsed.language, speak=speak_enabled, return_to_listening=False)
                    return {"conversation_id": cid, "intent": parsed.intent, "reply": msg, "task": None}
                target_device_id = phone["id"]

            if target_device_id != "local-desktop":
                dev = self.db.fetch_one("SELECT * FROM devices WHERE id = ?", (target_device_id,))
                if not dev or dev["status"] == "revoked":
                    msg = f"Target device '{target_device_id}' is not paired or has been revoked."
                    await self._emit_assistant_reply(cid, msg, language=parsed.language, speak=speak_enabled, return_to_listening=False)
                    return {"conversation_id": cid, "intent": parsed.intent, "reply": msg, "task": None}

            self._conversation_contexts[cid] = {
                "last_intent": parsed.intent,
                "last_params": parsed.params,
            }

            steps = parsed.steps or [PlannedStep(parsed.tool_name, parsed.params)]
            task = self.task_manager.create_task(
                raw_command=text,
                intent=parsed.intent,
                source_device_id="local-desktop",
                target_device_id=target_device_id,
                conversation_id=cid,
                idempotency_key=idempotency_key,
            )
            await self.task_manager.update_task(
                task["id"],
                state=TaskState.PLANNING,
                progress_total=len(steps),
                step_label=f"Planned {len(steps)} step{'s' if len(steps) > 1 else ''}: {', '.join(friendly_tool_label(s.tool_name) for s in steps)}",
                plan={"steps": [{"tool": s.tool_name, "params": s.params, "depends_on": s.depends_on} for s in steps]},
            )

            if target_device_id != "local-desktop":
                dev = self.db.fetch_one("SELECT * FROM devices WHERE id = ?", (target_device_id,))
                if dev and dev["status"] != "online":
                    queued = await self.task_manager.update_task(
                        task["id"],
                        state=TaskState.WAITING_FOR_DEVICE,
                        step_label=f"Device '{dev['name']}' is currently offline. Task queued until it reconnects.",
                    )
                    await self._finish_understanding(return_to_listening=False)
                    return {"conversation_id": cid, "intent": parsed.intent, "reply": f"{dev['name']} is offline, so I queued the task.", "task": queued}
                if dev:
                    queued = await self.task_manager.update_task(
                        task["id"],
                        state=TaskState.WAITING_FOR_DEVICE,
                        step_label=f"Dispatched to {dev['name']} — awaiting mobile execution.",
                    )
                    await self.event_bus.emit("device_task_queued", {"device_id": dev["id"], "task": queued})
                    await self._finish_understanding(return_to_listening=False)
                    return {"conversation_id": cid, "intent": parsed.intent, "reply": f"Dispatched to {dev['name']}.", "task": queued}

            # Instant synchronous path for zero-permission local state/settings tools (instant reply + verified DB update)
            if len(steps) == 1 and steps[0].tool_name in INSTANT_LOCAL_TOOLS:
                await self._execute_steps_job(task["id"], steps, cid, parsed.language, speak_enabled, text, suppress_reply=True)
                finished = self.task_manager.get_task(task["id"]) or task
                reply = self._format_completion_reply(steps[0].tool_name, finished.get("result") or {}, text, prefs, cid)
                await self._emit_assistant_reply(cid, reply, language=parsed.language, task_id=task["id"], speak=speak_enabled, return_to_listening=False)
                return {"conversation_id": cid, "intent": parsed.intent, "reply": reply, "task": finished}

            if len(steps) > 1 or steps[0].tool_name in ("spreadsheet.create_expense_dashboard", "documents.create_presentation", "documents.create_word", "filesystem.organize"):
                await self._emit_thinking("planning", f"Running {len(steps)} step(s)", ", ".join(friendly_tool_label(s.tool_name) for s in steps))

            job = asyncio.create_task(self._execute_steps_job(task["id"], steps, cid, parsed.language, speak_enabled, text))
            self._running_jobs[task["id"]] = job
            spawned_job = True

            if wait_for_completion:
                await job
                task = self.task_manager.get_task(task["id"]) or task
                recent = self._recent_replies.get(cid) or []
                if recent:
                    return {"conversation_id": cid, "intent": parsed.intent, "reply": recent[-1], "task": task}

            return {"conversation_id": cid, "intent": parsed.intent, "reply": parsed.response_text, "task": task}
        finally:
            if not spawned_job and not self._speak_tasks and self.voice_machine.state == VoiceState.UNDERSTANDING:
                await self._finish_understanding(return_to_listening=False)

    async def _handle_control_action(self, parsed: IntentParseResult, cid: str) -> str:
        action = parsed.control_action
        if action == "listen":
            await self.voice_machine.transition(VoiceState.LISTENING, reason="Wake acknowledged", conversation_id=cid, followup_timeout_sec=90)
            return parsed.response_text
        if action == "stop_listening":
            await self.voice_machine.set_wake_enabled(False)
            if self.speech_service:
                await self.speech_service.stop_speaking()
            return parsed.response_text
        if action == "be_quiet":
            self.db.execute("UPDATE users_preferences SET silent_execution = 1, updated_at = ? WHERE id = 'default'", (utc_now_iso(),))
            if self.speech_service:
                await self.speech_service.stop_speaking()
            return parsed.response_text
        if action == "pause":
            active = self.task_manager.active_tasks()
            if not active:
                return "There is no active task to pause right now."
            await self.task_manager.pause_task(active[0]["id"])
            return f"Paused '{active[0]['raw_command']}'."
        if action == "resume":
            paused = self.task_manager.list_tasks(limit=10, state=TaskState.PAUSED.value)
            if not paused:
                return "There is no paused task to continue."
            await self.task_manager.resume_task(paused[0]["id"])
            return f"Continuing '{paused[0]['raw_command']}'."
        if action == "cancel":
            active = self.task_manager.active_tasks()
            if not active:
                if self.speech_service:
                    await self.speech_service.stop_speaking()
                return "No running tasks to cancel."
            if parsed.target_hint:
                for t in active:
                    if parsed.target_hint in t["raw_command"].lower() or parsed.target_hint in (t.get("intent") or "").lower():
                        await self.task_manager.cancel_task(t["id"], reason=f"Cancelled {parsed.target_hint} task")
                        return f"Cancelled the {parsed.target_hint} task."
            await self.task_manager.cancel_task(active[0]["id"])
            return f"Cancelled '{active[0]['raw_command']}'."
        if action == "status":
            active = self.task_manager.active_tasks()
            if not active:
                recent = self.task_manager.list_tasks(limit=1)
                if recent:
                    r = recent[0]
                    return f"Nothing running right now. Your last task '{r['raw_command']}' finished with status {r['state']}."
                return "Standing by with no active tasks."
            lines = [f"{t['raw_command']} — {t['state']} ({t['progress_current']}/{t['progress_total']}: {t['current_step_label']})" for t in active]
            return "Currently running: " + "; ".join(lines)
        if action == "show_result":
            recent = self.task_manager.list_tasks(limit=1)
            if not recent:
                return "No completed tasks found yet."
            t = recent[0]
            fp = (t.get("result") or {}).get("file_path")
            return f"Latest result saved at {fp} ({t['state']})." if fp else f"Latest task '{t['raw_command']}' is {t['state']}."
        return parsed.response_text

    def _format_completion_reply(
        self,
        tool_name: str,
        result: dict[str, Any],
        user_text: str = "",
        prefs: dict[str, Any] | None = None,
        cid: str = "",
    ) -> str:
        prefs = prefs or self._get_prefs()
        name = str(prefs.get("display_name") or "").strip()

        if tool_name == "voice.configure":
            applied = result.get("applied") or {}
            vname = str(applied.get("voice_name") or (result.get("settings") or {}).get("voice_name") or "")
            if vname in ("male", "andrew"):
                return "Switched to Andrew's voice. Go ahead, I'm listening."
            if vname in ("female", "ava"):
                return "Switched to Ava's voice. Go ahead, I'm listening."
            return f"Updated voice settings ({', '.join(f'{k}={v}' for k, v in applied.items()) or 'saved'})."

        if tool_name == "workspace.configure_appearance":
            applied = result.get("applied") or {}
            return f"Updated appearance ({', '.join(f'{k}: {v}' for k, v in applied.items()) or 'saved'})."

        if tool_name == "island.configure":
            applied = {k: v for k, v in (result.get("applied") or {}).items() if v not in (None, 0, False) or isinstance(v, bool)}
            return f"Updated Island layout ({', '.join(f'{k}={v}' for k, v in applied.items()) or 'positioned'})."

        if tool_name == "system.briefing":
            devs = result.get("devices") or []
            online = [d["name"] for d in devs if d["status"] == "online"]
            offline = [d["name"] for d in devs if d["status"] != "online"]
            rems = result.get("pending_reminders") or []
            notes = result.get("recent_notes") or []
            parts = [f"{name + ', h' if name else 'H'}ere's your live update at {result.get('time')}."]
            if online:
                parts.append(f"Online devices: {', '.join(online)}.")
            if offline:
                parts.append(f"Offline devices: {', '.join(offline)}.")
            if rems:
                parts.append(f"{len(rems)} pending reminder(s), top: {rems[0]['title']}.")
            if result.get("unread_notifications"):
                parts.append(f"{result['unread_notifications']} unread notification(s).")
            if notes:
                parts.append(f"Latest note: {notes[0]['title']}.")
            return " ".join(parts)

        if tool_name == "notes.manage":
            if result.get("deleted"):
                return "Deleted that note."
            notes = result.get("notes") or []
            if not notes:
                return "No matching notes found."
            return f"You have {len(notes)} note(s); latest is '{notes[0]['title']}'."

        if tool_name == "reminders.manage":
            if result.get("completed"):
                return "Marked that reminder completed."
            rems = result.get("reminders") or []
            return f"Found {len(rems)} reminder(s)." if rems else "No reminders found."

        if tool_name == "memory.manage":
            op = result.get("operation")
            if op == "save":
                return f"Remembered {result.get('key')} as {result.get('value')}."
            if op == "delete":
                return f"Removed '{result.get('key')}' from memory."
            items = result.get("items") or []
            if not items:
                return "Nothing saved in personal memory yet."
            return "Remembered preferences: " + "; ".join(f"{i['key']}: {i['value']}" for i in items[:4]) + "."

        if tool_name == "calendar.manage":
            act = result.get("action")
            if act == "create":
                ev = result.get("event") or {}
                synced = " and synced to Google Calendar" if result.get("synced_to_google") else " cleanly in MONDAY Calendar"
                return f"Added '{ev.get('title', 'event')}'{synced}."
            if act == "sync":
                return f"Calendar synced—pushed {result.get('pushed', 0)} and pulled {result.get('pulled', 0)} event(s)."
            if act == "delete":
                return "Removed that event from your calendar." if result.get("deleted") else result.get("reason", "No matching event found.")
            evs = result.get("events") or []
            if not evs:
                return "Your calendar looks clear right now."
            return f"You have {len(evs)} upcoming event(s)—next is '{evs[0]['title']}'."

        if tool_name == "tasks.personal":
            act = result.get("action")
            if act == "create":
                t = result.get("task") or {}
                return f"Added '{t.get('title', 'task')}' to your tasks."
            if act == "complete":
                return "Nice—marked that task done." if result.get("completed") else result.get("reason", "Couldn't find that open task.")
            ts = result.get("tasks") or []
            return f"You have {len(ts)} open task(s)—top one is '{ts[0]['title']}'." if ts else "All clear—no open tasks right now."

        if tool_name == "expenses.manage":
            act = result.get("action")
            if act == "record":
                ex = result.get("expense") or {}
                return f"Logged {ex.get('currency', 'INR')} {ex.get('amount', 0)} at {ex.get('merchant', 'Merchant')} ({ex.get('category', 'Other')})." if result.get("recorded") else result.get("reason", "Could not log expense.")
            if act == "parse_messages":
                return f"Scanned messages and logged {result.get('imported', 0)} new transaction(s)."
            s = result.get("summary") or {}
            return f"Today's spend: {s.get('currency', 'INR')} {s.get('today_spend', 0)}. This month: {s.get('currency', 'INR')} {s.get('month_spend', 0)} across {s.get('total_transactions', 0)} transaction(s)."

        if tool_name == "notifications.manage":
            act = result.get("action")
            if act == "dismiss_all":
                return f"Cleared {result.get('dismissed_count', 0)} notification(s)."
            if act == "dismiss":
                return "Dismissed that notification." if result.get("dismissed") else result.get("reason", "No notification found.")
            if act == "snooze":
                return f"Snoozed that alert for {result.get('minutes', 15)} minutes." if result.get("snoozed") else result.get("reason", "Nothing to snooze.")
            if act == "mark_read":
                return "Marked notifications as read."
            if act == "open":
                return f"Opened {result.get('target', 'the app')}." if result.get("opened") else result.get("reason", "Couldn't open that notification.")
            return str(result.get("summary") or "No unread notifications.")

        if tool_name == "notifications.configure":
            if result.get("quiet_minutes"):
                return f"Quieted non-critical spoken notifications for {result['quiet_minutes']} minutes."
            if result.get("muted_apps") is not None:
                return f"Updated notification mute list ({len(result['muted_apps'])} muted app(s))."
            upd = result.get("updated") or {}
            return f"Updated notification settings ({', '.join(f'{k}={bool(v)}' for k, v in upd.items()) or 'saved'})."

        if tool_name == "notifications.reply":
            if result.get("needs_confirmation"):
                ctx_cur = self._conversation_contexts.setdefault(cid, {})
                ctx_cur["pending_reply"] = {
                    "source_app": result.get("target_app", ""),
                    "sender": result.get("sender", ""),
                    "reply_text": result.get("draft", ""),
                }
                return str(result.get("reason") or "Say Confirm to send your reply, or Cancel.")
            if result.get("needs_input"):
                return str(result.get("reason") or "What would you like to reply?")
            if result.get("sent"):
                return f"Focused {result.get('target_app') or 'the app'} with your reply to {result.get('sender') or 'the sender'}."
            return str(result.get("reason") or "Could not send reply.")

        if tool_name == "screen.inspect_context":
            ctrls = result.get("controls") or []
            return f"Active window is {result.get('app') or 'Unknown'} ({result.get('title') or 'untitled'}), with {len(ctrls)} accessible elements."

        if tool_name == "workspace.undo":
            if result.get("undone"):
                return f"Undid the last file organization and restored {result.get('restored_count', 0)} file(s)."
            return result.get("reason", "Nothing reversible found to undo.")

        if tool_name == "windows.universal_control":
            if result.get("clicked"):
                return f"Clicked '{result['clicked']}' in {result.get('app', 'the active app')}."
            if result.get("sent"):
                return f"Sent '{result['sent']}' to {result.get('app', 'the active window')}."
            if result.get("window_op"):
                return f"Ran {result['window_op']} on {result.get('app', 'that window')}."
            if result.get("controls") is not None:
                ctrls = result.get("controls") or []
                preview = ", ".join(f"{c['type']} {c['name']}" for c in ctrls[:5])
                return f"In {result.get('app', 'the active window')}, I see {len(ctrls)} controls" + (f": {preview}." if preview else ".")
            if result.get("url"):
                raw_url = str(result["url"])
                host = re.sub(r"^https?://(?:www\.)?", "", raw_url).split("/", 1)[0].split(".")[0].title() or raw_url
                target_app = result.get("app") or "your browser"
                if host.lower() == str(target_app).lower():
                    return f"Opened {host} in your browser."
                return f"Opened {host} in {target_app}."
            return f"Launched {result.get('app', 'the application')}."

        if tool_name == "windows.app_control":
            if result.get("tab_selected"):
                return f"Focused {result.get('focused_app')} on the '{result['tab_selected']}' tab."
            return f"Launched {result.get('app', 'the application')}."

        if tool_name == "desktop.system_status":
            parts = [f"It's {result.get('local_time')} on {result.get('local_date')}."]
            if result.get("battery_pct") is not None:
                parts.append(f"Battery {result['battery_pct']}%.")
            if result.get("cpu_pct") is not None:
                parts.append(f"CPU {result['cpu_pct']}%.")
            if result.get("ram_free_gb") is not None:
                parts.append(f"{result['ram_free_gb']}/{result.get('ram_total_gb')} GB RAM free.")
            return " ".join(parts)

        if tool_name == "app.navigate":
            return f"Opened {result.get('label', result.get('tab', 'page'))}."

        if tool_name == "desktop.media_play":
            return str(result.get("reply") or "Playing your requested media.")

        if tool_name == "web.open_destination":
            return str(result.get("reply") or f"Opened {result.get('destination') or 'page'}.")
        if tool_name == "web.open_search":
            return f"Opened web search for {result.get('query', 'your topic')}."

        if tool_name == "desktop.launch":
            if result.get("reply"):
                return str(result["reply"])
            return f"Opened {result.get('label', result.get('launched'))}."

        if tool_name == "web.research":
            ans = result.get("answer", "").strip()
            if ans:
                return ans[:420]
            return f"I didn't find a direct live answer for '{result.get('query', '')}'. Try rephrasing or opening a specific site."

        if tool_name == "assistant.write_draft":
            return f"Saved your {result.get('kind', 'draft')} to {result.get('file_path', 'workspace')}."

        if tool_name == "notes.create":
            title = result.get("title") or "your note"
            return f"Saved note: {title}."

        if tool_name == "reminders.create":
            title = result.get("title") or "your reminder"
            due = result.get("due_at")
            return f"Set reminder: {title}" + (f" ({due})." if due else ".")

        if tool_name == "filesystem.search":
            return f"Found {result.get('count', 0)} matching file(s) in workspace."

        if tool_name == "filesystem.organize":
            return f"Organized {result.get('count', 0)} file(s) into folders with a recoverable backup."

        file_path = result.get("file_path")
        if file_path:
            return f"Done and verified—saved to {file_path}."
        return f"Done: {friendly_tool_label(tool_name)}."

    async def _execute_steps_job(
        self,
        task_id: str,
        steps: list[PlannedStep],
        conversation_id: str,
        language: str,
        speak: bool,
        raw_user_text: str,
        *,
        suppress_reply: bool = False,
    ) -> None:
        t0 = time.monotonic()
        ctx = ExecutionContext(
            task_id=task_id,
            task_manager=self.task_manager,
            permission_engine=self.permission_engine,
            workspace_root=str(self.settings.workspace_root),
            backup_root=str(self.settings.backup_root),
        )
        completed_outputs: list[dict[str, Any]] = []
        last_result: dict[str, Any] = {}
        last_verification: dict[str, Any] = {}
        last_tool = steps[0].tool_name

        try:
            for idx, step in enumerate(steps):
                last_tool = step.tool_name
                params = dict(step.params)
                # Inject intermediate outputs from dependent earlier steps dynamically
                if step.depends_on and completed_outputs:
                    prev = completed_outputs[step.depends_on[-1]]
                    if step.tool_name == "documents.convert_to_pdf" and not params.get("source_path") and prev.get("file_path"):
                        params["source_path"] = prev["file_path"]
                    if step.tool_name in ("documents.create_word", "assistant.write_draft") and prev.get("matches"):
                        params.setdefault("topic", f"Summary of {len(prev['matches'])} matched files")
                        params.setdefault("content", json.dumps(prev["matches"][:10], indent=2))

                tool_def = self.tool_registry.get(step.tool_name)
                max_retries = int((tool_def.retry_policy or {}).get("max_retries", 0)) if tool_def else 0
                attempt = 0
                outcome: dict[str, Any] | None = None
                while True:
                    try:
                        outcome = await self.tool_registry.execute(step.tool_name, params, ctx)
                        break
                    except (TaskCancelledError, PermissionDeniedError):
                        raise
                    except Exception:
                        if attempt < max_retries:
                            attempt += 1
                            await asyncio.sleep(0.3)
                            continue
                        raise

                last_result = outcome["result"]
                last_verification = outcome["verification"]
                completed_outputs.append(last_result)

                if last_result.get("status") == "needs_solution":
                    sol_id = str(uuid.uuid4())
                    sol_doc = {
                        "id": sol_id,
                        "task_id": task_id,
                        "conversation_id": conversation_id,
                        "problem": last_result.get("problem", "I hit an issue with this step."),
                        "why": last_result.get("why", ""),
                        "how": last_result.get("how", ""),
                        "solutions": last_result.get("solutions", []),
                        "created_ts": time.monotonic(),
                    }
                    self.pending_solutions[sol_id] = sol_doc
                    await self.task_manager.update_task(
                        task_id,
                        state=TaskState.PAUSED,
                        step_label=f"Needs your decision: {sol_doc['problem']}",
                        result=last_result,
                        verification=last_verification,
                    )
                    await self.event_bus.emit("solution_requested", sol_doc)
                    sols = sol_doc.get("solutions") or []
                    if len(sols) == 1:
                        spoken_msg = f"{sol_doc['problem']} Say yes or no."
                    else:
                        opts_text = ", ".join(f"Option {i + 1}: {s['label']}" for i, s in enumerate(sols[:3]))
                        spoken_msg = f"{sol_doc['problem']} {opts_text}. Say the option number or cancel."
                    await self._emit_assistant_reply(conversation_id, spoken_msg, language=language, task_id=task_id, speak=speak, return_to_listening=True)
                    return

            if len(steps) > 1:
                final_payload = {"steps": [{"tool": s.tool_name, "result": r} for s, r in zip(steps, completed_outputs)], "file_path": last_result.get("file_path")}
                final_ver = {"verified": True, "steps_completed": len(steps), "last_verification": last_verification}
            else:
                final_payload = last_result
                final_ver = last_verification

            exec_ms = round((time.monotonic() - t0) * 1000, 1)
            self.last_exec_ms = exec_ms
            self._exec_latencies_ms.append(exec_ms)

            await self.task_manager.update_task(
                task_id,
                state=TaskState.COMPLETED,
                progress_current=len(steps),
                progress_total=len(steps),
                step_label="Verified and completed",
                result=final_payload,
                verification=final_ver,
            )
            self.db.log_audit("assistant", f"tool_execute:{last_tool}", str(final_payload.get("file_path", task_id)), "executed", final_ver)

            if not suppress_reply:
                if len(steps) > 1:
                    step_summaries = [self._format_completion_reply(s.tool_name, r, raw_user_text, None, conversation_id) for s, r in zip(steps, completed_outputs)]
                    summary = " ".join(step_summaries)
                else:
                    summary = self._format_completion_reply(last_tool, last_result, raw_user_text, None, conversation_id)
                await self._emit_thinking("done", "Completed", summary)
                await self._emit_assistant_reply(conversation_id, summary, language=language, task_id=task_id, speak=speak, return_to_listening=False)

            if self.notif_service and (time.monotonic() - t0) >= 3.0 and not last_tool.startswith("notifications."):
                await self.notif_service.ingest_notification(
                    source_app="MONDAY Tasks",
                    source_kind="task",
                    notif_type="task_completed",
                    title=friendly_tool_label(last_tool),
                    body_preview=f"Completed '{raw_user_text[:80]}' in {round(time.monotonic() - t0, 1)}s",
                    priority="normal",
                    suppress_speech=True,
                )

        except TaskCancelledError as exc:
            await self._emit_thinking("done", "Cancelled", str(exc))
            await self.task_manager.update_task(task_id, state=TaskState.CANCELLED, step_label=str(exc), error_message=str(exc))
            await self._emit_assistant_reply(conversation_id, str(exc), language=language, task_id=task_id, speak=speak)

        except PermissionDeniedError as exc:
            await self._emit_thinking("done", "Blocked", str(exc))
            await self.task_manager.update_task(task_id, state=TaskState.FAILED, step_label="Blocked by permission rule", error_message=str(exc))
            await self._emit_assistant_reply(conversation_id, f"Blocked by permission rule: {exc}", language=language, task_id=task_id, speak=speak)

        except Exception as exc:
            # Handle partial completion gracefully if earlier steps of a multi-step plan succeeded
            state_out = TaskState.PARTIALLY_COMPLETED if completed_outputs and len(steps) > 1 else TaskState.FAILED
            err_msg = str(exc)
            await self._emit_thinking("done", "Failed" if state_out == TaskState.FAILED else "Partially completed", err_msg)
            await self.task_manager.update_task(
                task_id,
                state=state_out,
                progress_current=len(completed_outputs),
                progress_total=len(steps),
                step_label=f"Error during {last_tool}",
                result={"partial_outputs": completed_outputs} if completed_outputs else {},
                error_message=err_msg,
            )
            prefix = f"Completed {len(completed_outputs)} of {len(steps)} steps, then hit an issue on {last_tool}: " if completed_outputs else "That hit an issue: "
            await self._emit_assistant_reply(conversation_id, f"{prefix}{err_msg}", language=language, task_id=task_id, speak=speak)
        finally:
            self._running_jobs.pop(task_id, None)
            if not self._speak_tasks and self.voice_machine.state == VoiceState.UNDERSTANDING:
                await self._finish_understanding(return_to_listening=False)
