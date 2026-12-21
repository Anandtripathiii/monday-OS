from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
import uuid
from pathlib import Path
from typing import Any

RISKY_CONFIRM_ACTIONS = {"send", "delete", "shutdown", "restart", "lock", "overwrite"}
EMAIL_ADDR_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def is_valid_router_json(obj: Any) -> bool:
    if not isinstance(obj, dict):
        return False
    if set(obj.keys()) != {"steps", "ask", "confirm"}:
        return False
    steps = obj.get("steps")
    if not isinstance(steps, list):
        return False
    if obj.get("ask") is not None and not isinstance(obj.get("ask"), str):
        return False
    for s in steps:
        if not isinstance(s, dict) or not isinstance(s.get("tool"), str) or not s.get("tool"):
            return False
        if s.get("args") is not None and not isinstance(s.get("args"), dict):
            return False
    return True


def enforce_confirmation_policy(
    steps: list[dict[str, Any]] | None = None,
    *,
    parsed_tool: str | None = None,
    parsed_params: dict[str, Any] | None = None,
    raw_text: str = "",
) -> bool:
    """
    Deterministic safety policy in Python: NEVER trust the LLM/QLoRA 'confirm' field.
    Always require explicit confirmation before send, delete, shutdown, restart, or lock.
    """
    for s in steps or []:
        if not isinstance(s, dict):
            continue
        tool = str(s.get("tool") or "").lower().strip()
        args = s.get("args") or {}
        action = str(args.get("action") or "").lower().strip()
        if action in RISKY_CONFIRM_ACTIONS:
            return True
        if tool == "shutdown_restart" and action in ("shutdown", "restart", "lock"):
            return True
        if tool == "email" and action == "send":
            return True
        if tool == "messages" and action in ("send", "forward", "reply"):
            return True
        if tool in ("files", "notes", "reminders", "calendar") and action == "delete":
            return True

    if parsed_tool:
        pt = parsed_tool.lower()
        pp = parsed_params or {}
        p_act = str(pp.get("action") or "").lower().strip()
        if p_act in RISKY_CONFIRM_ACTIONS:
            return True
        if pt in ("connectors.gmail", "connectors.outlook") and p_act in ("send", "send_mail"):
            return True
        if pt == "connectors.obsidian" and p_act in ("write", "append", "delete"):
            return True
        if pt == "connectors.coding_cli":
            return True
        if pt == "calendar.manage" and p_act == "delete":
            return True
        if pt in ("desktop.shutdown", "desktop.restart", "desktop.lock", "shutdown_restart") and p_act != "sleep":
            return True

    low = f" {(raw_text or '').lower()} "
    if re.search(r"\b(?:shut\s?down|power\s?off|restart|reboot|lock\s+(?:my\s+|the\s+)?(?:pc|computer|laptop|screen|desktop))\b", low):
        if not re.search(r"\b(?:don't|dont|do not|cancel|abort|never\s?mind|mat\s+kar|rehne\s+do|नहीं|मत)\b", low):
            return True
    if re.search(r"\b(?:delete|remove|wipe|erase)\b", low) and re.search(r"\b(?:file|folder|note|reminder|event|email|document)\b", low):
        if not re.search(r"\b(?:don't|dont|do not|cancel|abort|never\s?mind|mat\s+kar|नहीं|मत)\b", low):
            return True
    return False


def enforce_email_safety(steps: list[dict[str, Any]], raw_text: str) -> str | None:
    """
    Ensure email steps never hallucinate recipients without '@' and never invent unprompted body text.
    Returns a clarifying question if missing required real inputs, else None.
    """
    for s in steps:
        if str(s.get("tool") or "").lower() != "email":
            continue
        args = s.get("args") or {}
        action = str(args.get("action") or "").lower()
        if action not in ("send", "draft"):
            continue
        to_val = str(args.get("to") or "").strip()
        if not EMAIL_ADDR_RE.match(to_val):
            name_hint = f"{to_val}'s" if to_val else "the recipient's"
            return f"What is {name_hint} real email address?"
        body_val = str(args.get("body") or "").strip()
        if body_val:
            b_low = body_val.lower()
            # Reject invented filler templates when not spoken in user's prompt
            if (b_low not in (raw_text or "").lower()) and (
                b_low.startswith("sharing ") or ("please see" in b_low and b_low.startswith("hi "))
            ):
                args.pop("body", None)
                return f"What should the email body say for {to_val}?"
        elif action == "send" and not args.get("attachment"):
            return f"What message body should I include in the email to {to_val}?"
    return None


def apply_router_guardrails(
    raw_obj: dict[str, Any] | None,
    raw_text: str,
    *,
    worker_responded: bool = True,
    parsed_tool: str | None = None,
    parsed_params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Apply deterministic guardrails: invalid JSON/unknown -> ask; email safety; mandatory confirm."""
    if raw_obj is None:
        return {
            "valid": not worker_responded,
            "steps": [],
            "ask": "I couldn't parse that clearly. Could you rephrase what you'd like me to do?" if worker_responded else None,
            "confirm": False,
            "reason": "invalid_json",
        }
    if not is_valid_router_json(raw_obj):
        return {
            "valid": False,
            "steps": [],
            "ask": "I couldn't understand the command structure cleanly. What action should I take?",
            "confirm": False,
            "reason": "invalid_json",
        }

    steps = list(raw_obj.get("steps") or [])
    ask = raw_obj.get("ask")

    # Never guess when tool is "unknown"
    if any(str(s.get("tool") or "").lower() == "unknown" for s in steps):
        return {
            "valid": True,
            "steps": [],
            "ask": str(ask).strip() if ask else "I'm not sure which tool can handle that or if it's supported. What would you like me to do instead?",
            "confirm": False,
            "reason": "unknown_tool",
        }

    email_ask = enforce_email_safety(steps, raw_text)
    if email_ask:
        return {
            "valid": True,
            "steps": [],
            "ask": email_ask,
            "confirm": False,
            "reason": "email_clarify",
        }

    # Strip/ignore raw_obj["confirm"] completely — compute purely from Python policy!
    must_confirm = enforce_confirmation_policy(
        steps,
        parsed_tool=parsed_tool,
        parsed_params=parsed_params,
        raw_text=raw_text,
    )
    return {
        "valid": True,
        "steps": steps if not (ask and str(ask).strip()) else [],
        "ask": str(ask).strip() if (ask and str(ask).strip()) else None,
        "confirm": must_confirm,
        "reason": "ok",
    }


class TunedCommandRouter:
    """
    Connects MONDAY's Python 3.14 backend seamlessly to our fine-tuned 4B/2B QLoRA
    adapters running in fine_tuning/.venv_unsloth (CUDA RTX 4050) over JSON-lines RPC.
    Only spawns when explicitly started/enabled so default startup remains light & fast.
    """

    def __init__(self, repo_root: Path) -> None:
        self.repo_root = repo_root
        self.ft_dir = repo_root / "fine_tuning"
        self.venv_py = self.ft_dir / ".venv_unsloth" / "Scripts" / "python.exe"
        self.worker_py = self.ft_dir / "worker_rpc.py"
        self._proc: subprocess.Popen[str] | None = None
        self._ready = False
        self._lock = asyncio.Lock()
        self.active_size = "4b"
        self.last_load_sec: float | None = None
        self.last_infer_ms: float | None = None
        self.last_error: str | None = None
        self.was_unloaded: bool = False

    def available_adapters(self) -> dict[str, bool]:
        out = self.ft_dir / "outputs"
        return {
            "4b": (out / "adapter_qwen3_4b" / "adapter_model.safetensors").exists(),
            "2b": (out / "adapter_qwen3_2b" / "adapter_model.safetensors").exists(),
            "cuda_venv": self.venv_py.exists() and self.worker_py.exists(),
        }

    def status(self) -> dict[str, Any]:
        return {
            "running": self._proc is not None and self._proc.poll() is None and self._ready,
            "active_size": self.active_size,
            "last_load_sec": self.last_load_sec,
            "last_infer_ms": self.last_infer_ms,
            "last_error": self.last_error,
            **self.available_adapters(),
        }

    async def start(self, model_size: str = "4b") -> bool:
        if os.getenv("PYTEST_CURRENT_TEST"):
            return False
        avail = self.available_adapters()
        if not avail.get("cuda_venv"):
            self.last_error = "Unsloth CUDA venv missing"
            return False
        chosen = "4b" if model_size == "4b" and avail.get("4b") else ("2b" if avail.get("2b") else "")
        if not chosen:
            self.last_error = "No saved fine-tuned QLoRA adapter found"
            return False
        async with self._lock:
            if self._proc and self._proc.poll() is None and self.active_size == chosen and self._ready:
                return True
            await self._stop_unlocked()
            adapter_path = self.ft_dir / "outputs" / ("adapter_qwen3_4b" if chosen == "4b" else "adapter_qwen3_2b")
            self.active_size = chosen
            try:
                self._proc = subprocess.Popen(
                    [str(self.venv_py), str(self.worker_py), str(adapter_path)],
                    cwd=str(self.ft_dir),
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                line = await asyncio.wait_for(asyncio.to_thread(self._proc.stdout.readline), timeout=65.0)  # type: ignore[union-attr]
                info = json.loads(line.strip()) if line else {}
                if info.get("ready"):
                    self._ready = True
                    self.last_load_sec = float(info.get("load_sec", 0.0))
                    self.last_error = None
                    return True
                self.last_error = "Worker failed to initialize"
            except Exception as exc:
                self.last_error = str(exc)
            await self._stop_unlocked()
            return False

    async def _stop_unlocked(self) -> None:
        self._ready = False
        if self._proc is not None:
            try:
                if self._proc.poll() is None and self._proc.stdin:
                    self._proc.stdin.write(json.dumps({"cmd": "quit"}) + "\n")
                    self._proc.stdin.flush()
                    self._proc.wait(timeout=2.0)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
            self._proc = None

    async def stop(self) -> None:
        async with self._lock:
            if self._proc is not None:
                self.was_unloaded = True
            await self._stop_unlocked()

    async def ensure_started(self, model_size: str = "4b") -> bool:
        if not self._proc or self._proc.poll() is not None or not self._ready:
            return await self.start(model_size=model_size)
        return True

    async def predict(self, text: str, history: list[dict[str, str]] | None = None) -> dict[str, Any] | None:
        if not self._proc or self._proc.poll() is not None or not self._ready:
            return None
        async with self._lock:
            if not self._proc or self._proc.poll() is None and (not self._proc.stdin or not self._proc.stdout):
                return None
            try:
                req = {"id": uuid.uuid4().hex[:8], "text": text, "history": history or []}
                assert self._proc.stdin and self._proc.stdout
                self._proc.stdin.write(json.dumps(req, ensure_ascii=False) + "\n")
                self._proc.stdin.flush()
                line = await asyncio.wait_for(asyncio.to_thread(self._proc.stdout.readline), timeout=18.0)
                if not line:
                    return None
                res = json.loads(line.strip())
                if res.get("infer_ms"):
                    self.last_infer_ms = float(res["infer_ms"])
                if res.get("ok") and isinstance(res.get("parsed"), dict):
                    return apply_router_guardrails(res["parsed"], text, worker_responded=True)
                # Model emitted invalid/unparseable JSON -> ask user instead of guessing!
                return apply_router_guardrails(None, text, worker_responded=True)
            except Exception as exc:
                self.last_error = str(exc)
            return None
