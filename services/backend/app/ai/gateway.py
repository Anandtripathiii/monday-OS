from __future__ import annotations

import ast
import json
import operator
import os
import re
import threading
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import httpx


@dataclass
class PlannedStep:
    tool_name: str
    params: dict[str, Any] = field(default_factory=dict)
    depends_on: list[int] = field(default_factory=list)


@dataclass
class IntentParseResult:
    intent: str
    tool_name: str | None
    params: dict[str, Any]
    response_text: str
    language: str
    needs_clarification: bool = False
    clarification_question: str | None = None
    control_action: str | None = None
    target_hint: str | None = None
    use_llm_fallback: bool = False
    steps: list[PlannedStep] = field(default_factory=list)


def detect_language(text: str) -> str:
    if any("\u0900" <= ch <= "\u097f" for ch in text):
        return "hi"
    hinglish_markers = {
        "banao", "karo", "mera", "mere", "meri", "ka", "ke", "ki", "saath",
        "bhej", "kya", "ruko", "band", "kholo", "batao", "yaar", "bhai",
        "chalu", "samjhao", "likho", "dhundho", "hatao", "aur",
    }
    tokens = set(re.findall(r"[a-zA-Z]+", text.lower()))
    if len(tokens & hinglish_markers) >= 2 or (len(tokens & {"kholo", "banao", "batao", "ruko", "chup"}) >= 1):
        return "hinglish"
    return "en"


def strip_wake_word(text: str, wake_words: list[str] | None = None) -> str:
    cleaned = text.strip()
    phrases = sorted(wake_words or ["hey monday", "ok monday", "monday"], key=len, reverse=True)
    for phrase in phrases:
        pattern = rf"^\s*{re.escape(phrase)}[\s,:\.\!\?-]*"
        cleaned = re.sub(pattern, "", cleaned, flags=re.IGNORECASE).strip()
    cleaned = re.sub(r"^\s*(?:मंडे|मन्डे|हे मंडे)[\s,:\.\!\?-]*", "", cleaned).strip()
    return cleaned


_SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
    ast.USub: operator.neg,
}


def _safe_eval_math(expr: str) -> float | None:
    try:
        node = ast.parse(expr, mode="eval").body

        def _eval(n: ast.AST) -> float:
            if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
                return float(n.value)
            if isinstance(n, ast.BinOp) and type(n.op) in _SAFE_OPS:
                return _SAFE_OPS[type(n.op)](_eval(n.left), _eval(n.right))
            if isinstance(n, ast.UnaryOp) and type(n.op) in _SAFE_OPS:
                return _SAFE_OPS[type(n.op)](_eval(n.operand))
            raise ValueError("Unsupported math expression")

        return _eval(node)
    except Exception:
        return None


_LEAK_PATTERNS = (
    "based on the information provided",
    "here are some key capabilities",
    "top relevant capabilities",
    "\"tool\":",
    "\"params\":",
    "\"supported_operations\"",
    "windows.universal_control",
    "windows.app_control",
    "desktop.system_status",
    "system.briefing",
    "monday_voice",
)


def sanitize_user_reply(text: str) -> str:
    """
    Strip accidental raw JSON payloads, internal tool IDs, or capability schema recitations
    before returning text to the user or TTS.
    """
    cleaned = (text or "").strip()
    if not cleaned:
        return ""
    low = cleaned.lower()
    if cleaned.startswith("{") and ("\"tool\"" in low or "\"params\"" in low):
        return ""
    if any(pat in low for pat in _LEAK_PATTERNS):
        return ""
    # Strip fenced JSON tool blocks if an LLM included them alongside text
    cleaned = re.sub(r"```(?:json)?\s*\{.*?\}\s*```", "", cleaned, flags=re.DOTALL).strip()
    return cleaned


class LocalLLMRunner:
    """
    Lazy, thread-safe local Qwen2.5-Instruct runner using cached HuggingFace weights
    (models--Qwen--Qwen2.5-1.5B-Instruct / 0.5B-Instruct) with local_files_only=True.
    Zero network cost, zero API fees, and never loaded inside unit test runs.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tokenizer: Any = None
        self._model: Any = None
        self._model_id: str | None = None
        self._failed: bool = False
        self.last_load_sec: float | None = None
        self.was_unloaded: bool = False

    @property
    def is_ready(self) -> bool:
        return self._model is not None

    def unload(self) -> bool:
        with self._lock:
            had = self._model is not None or self._tokenizer is not None
            self._model = None
            self._tokenizer = None
            self._model_id = None
            if had:
                self.was_unloaded = True
                import gc
                gc.collect()
            return had

    def ensure_loaded(self) -> bool:
        if os.getenv("PYTEST_CURRENT_TEST") or os.getenv("MONDAY_LOCAL_LLM", "auto").lower() == "off":
            return False
        if self._model is not None:
            return True
        if self._failed:
            return False
        with self._lock:
            if self._model is not None:
                return True
            try:
                import time as _t
                t0 = _t.monotonic()
                from pathlib import Path
                from transformers import AutoModelForCausalLM, AutoTokenizer
                import torch

                torch.set_num_threads(min(12, max(4, (os.cpu_count() or 8))))
                adapter_file = Path(__file__).resolve().parents[2] / "data" / "adapters" / "monday_human_lora.pt"
                candidates = ("Qwen/Qwen2.5-0.5B-Instruct", "Qwen/Qwen2.5-1.5B-Instruct") if adapter_file.exists() else ("Qwen/Qwen2.5-1.5B-Instruct", "Qwen/Qwen2.5-0.5B-Instruct")
                for candidate in candidates:
                    try:
                        tok = AutoTokenizer.from_pretrained(candidate, local_files_only=True)
                        mdl = AutoModelForCausalLM.from_pretrained(candidate, local_files_only=True, dtype=torch.float32)
                        if adapter_file.exists():
                            try:
                                ckpt = torch.load(str(adapter_file), map_location="cpu")
                                if ckpt.get("base_model") == candidate and ckpt.get("state_dict"):
                                    from app.ai.trainer import LoRALinear
                                    LoRALinear.inject(mdl, rank=8, alpha=16.0, last_n_layers=1)
                                    mdl.load_state_dict(ckpt["state_dict"], strict=False)
                            except Exception:
                                pass
                        mdl.eval()
                        self._tokenizer = tok
                        self._model = mdl
                        self._model_id = candidate
                        self.last_load_sec = round(_t.monotonic() - t0, 2)
                        return True
                    except Exception:
                        continue
                self._failed = True
                return False
            except Exception:
                self._failed = True
                return False

    def generate(self, messages: list[dict[str, str]], max_new_tokens: int = 160, temperature: float = 0.62) -> str | None:
        if not self.ensure_loaded():
            return None
        try:
            import torch
            text = self._tokenizer.apply_chat_template(
                messages,
                tokenize=False,
                add_generation_prompt=True,
            )
            inputs = self._tokenizer([text], return_tensors="pt")
            use_sample = temperature > 0.05
            gen_kwargs: dict[str, Any] = {
                "max_new_tokens": max_new_tokens,
                "repetition_penalty": 1.18,
                "pad_token_id": self._tokenizer.eos_token_id,
            }
            if use_sample:
                gen_kwargs.update({"do_sample": True, "temperature": max(0.2, min(1.0, temperature)), "top_p": 0.9})
            else:
                gen_kwargs.update({"do_sample": False})
            with torch.no_grad():
                out = self._model.generate(**inputs, **gen_kwargs)
            gen_ids = out[0][inputs["input_ids"].shape[-1]:]
            return self._tokenizer.decode(gen_ids, skip_special_tokens=True).strip()
        except Exception:
            return None


class AIGateway:
    """
    Provider-independent, non-scripted Intelligence Engine.
    - Combines semantic capability retrieval (ToolRegistry), dynamic multi-step dependency planning,
      and contextual conversational synthesis across Ollama, Gemini, Anthropic, OpenAI-compatible, or local Qwen2.5.
    - Dynamically generates responses from real workspace context, retrieved memory, and verified execution outcomes.
    """

    def __init__(self, provider: str = "local", model: str = "gemini-2.5-flash") -> None:
        self.provider = provider
        self.model = model
        self.local_llm = LocalLLMRunner()

    def _extract_number(self, text: str) -> int | None:
        word_nums = {
            "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
            "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12,
            "do": 2, "teen": 3, "char": 4, "paanch": 5, "chhe": 6,
            "saat": 7, "aath": 8, "nau": 9, "das": 10,
        }
        m = re.search(r"\b(\d{1,2})\b", text)
        if m:
            return int(m.group(1))
        for w, val in word_nums.items():
            if re.search(rf"\b{w}\b", text.lower()):
                return val
        return None

    async def generate_llm_reply(
        self,
        prompt: str,
        *,
        history: list[dict[str, str]] | None = None,
        few_shot_examples: list[tuple[str, str]] | None = None,
        system_prompt: str = (
            "You are MONDAY, a warm, genuinely human desktop companion. "
            "Match the user's language (English, Hindi, or Hinglish), avoid robotic phrasing, "
            "never pretend to execute actions you didn't run, and keep spoken answers natural and concise."
        ),
        max_tokens: int = 200,
        temperature: float = 0.62,
    ) -> str | None:
        few_msgs: list[dict[str, str]] = []
        for q_ex, a_ex in (few_shot_examples or [])[:3]:
            few_msgs.append({"role": "user", "content": q_ex})
            few_msgs.append({"role": "assistant", "content": a_ex})

        # 1. Local Ollama if reachable
        try:
            async with httpx.AsyncClient(timeout=1.5) as client:
                tags = await client.get("http://127.0.0.1:11434/api/tags")
                if tags.status_code == 200:
                    models = (tags.json() or {}).get("models") or []
                    if models:
                        model_name = models[0]["name"]
                        msgs = [{"role": "system", "content": system_prompt}] + few_msgs
                        for h in (history or [])[-6:]:
                            msgs.append({"role": h["role"], "content": h["content"]})
                        msgs.append({"role": "user", "content": prompt})
                        async with httpx.AsyncClient(timeout=20.0) as chat_client:
                            resp = await chat_client.post(
                                "http://127.0.0.1:11434/api/chat",
                                json={"model": model_name, "messages": msgs, "stream": False},
                            )
                            if resp.status_code == 200:
                                content = ((resp.json() or {}).get("message") or {}).get("content", "").strip()
                                if content:
                                    return content
        except Exception:
            pass

        # 2. Google Gemini if GEMINI_API_KEY configured
        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        if gemini_key:
            try:
                from google import genai
                client = genai.Client(api_key=gemini_key)
                ex_txt = "\n".join(f"User: {q}\nAssistant: {a}" for q, a in (few_shot_examples or [])[:3])
                hist_txt = "\n".join(f"{h['role']}: {h['content']}" for h in (history or [])[-6:])
                blocks = [system_prompt]
                if ex_txt:
                    blocks.append("Tone examples:\n" + ex_txt)
                if hist_txt:
                    blocks.append(hist_txt)
                blocks.append(f"User: {prompt}")
                resp = client.models.generate_content(
                    model=self.model or "gemini-2.5-flash",
                    contents="\n\n".join(blocks),
                )
                if getattr(resp, "text", None):
                    return resp.text.strip()
            except Exception:
                pass

        # 3. Anthropic if ANTHROPIC_API_KEY configured
        anth_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
        if anth_key:
            try:
                import anthropic
                aclient = anthropic.Anthropic(api_key=anth_key)
                msgs = list(few_msgs) + [{"role": ("assistant" if h["role"] == "assistant" else "user"), "content": h["content"]} for h in (history or [])[-6:]]
                msgs.append({"role": "user", "content": prompt})
                msg = aclient.messages.create(
                    model="claude-3-5-haiku-latest",
                    max_tokens=max_tokens,
                    system=system_prompt,
                    messages=msgs,
                )
                if msg.content and hasattr(msg.content[0], "text"):
                    return msg.content[0].text.strip()
            except Exception:
                pass

        # 4. OpenAI / OpenAI-compatible if OPENAI_API_KEY configured
        openai_key = os.getenv("OPENAI_API_KEY", "").strip()
        if openai_key:
            try:
                base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
                msgs = [{"role": "system", "content": system_prompt}] + few_msgs + [
                    {"role": h["role"], "content": h["content"]} for h in (history or [])[-6:]
                ] + [{"role": "user", "content": prompt}]
                async with httpx.AsyncClient(timeout=18.0) as hc:
                    resp = await hc.post(
                        f"{base_url}/chat/completions",
                        headers={"Authorization": f"Bearer {openai_key}"},
                        json={"model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"), "messages": msgs, "max_tokens": max_tokens, "temperature": temperature},
                    )
                    if resp.status_code == 200:
                        choices = (resp.json() or {}).get("choices") or []
                        if choices:
                            return str(choices[0]["message"]["content"]).strip()
            except Exception:
                pass

        # 5. Local cached HuggingFace Qwen2.5 (with LoRA adapter + few-shot human examples)
        if self.local_llm.is_ready or (not os.getenv("PYTEST_CURRENT_TEST") and os.getenv("MONDAY_LOCAL_LLM", "auto") != "off"):
            import asyncio
            msgs = [{"role": "system", "content": system_prompt}] + few_msgs
            for h in (history or [])[-4:]:
                msgs.append({"role": h["role"], "content": h["content"]})
            msgs.append({"role": "user", "content": prompt})
            out = await asyncio.to_thread(self.local_llm.generate, msgs, min(max_tokens, 160), temperature)
            if out:
                return out

        return None

    def _dynamic_wake_response(self, *, display_name: str, context: dict[str, Any], lang: str) -> str:
        """Synthesize a non-repetitive, state-aware wake acknowledgement from real session state."""
        hour = datetime.now().hour
        part_of_day = "morning" if 5 <= hour < 12 else ("afternoon" if 12 <= hour < 17 else ("evening" if 17 <= hour < 22 else "night"))
        active_count = int(context.get("active_task_count", 0) or 0)
        pending_rem = int(context.get("pending_reminder_count", 0) or 0)
        unread_notif = int(context.get("unread_notification_count", 0) or 0)
        last_reply = str(context.get("last_assistant_reply", "")).lower()
        name_tag = f" {display_name}" if (display_name and display_name.lower() not in last_reply) else ""

        if active_count > 0:
            return f"Yes{name_tag}, I'm listening—{active_count} task running. What should I adjust or start?"
        if unread_notif > 0 and "notification" not in last_reply and "alert" not in last_reply:
            return f"I'm listening{name_tag}. You have {unread_notif} unread notification{'s' if unread_notif > 1 else ''}—want a summary or something else?"
        if pending_rem > 0 and "reminder" not in last_reply:
            return f"I'm here{name_tag}. You have {pending_rem} pending reminder{'s' if pending_rem > 1 else ''}; what do you need?"
        if "ready" not in last_reply and "listening" not in last_reply:
            return f"Ready{name_tag}. What's next?"
        if lang == "hinglish":
            return f"Haan{name_tag}, boliye—kya kaam karna hai?"
        if lang == "hi":
            return f"जी{name_tag}, बताइए क्या करना है?"
        return f"Go ahead{name_tag}—how can I help this {part_of_day}?"

    def _extract_tool_params(
        self,
        tool_name: str,
        cmd: str,
        lower: str,
        target_device_hint: str | None,
    ) -> dict[str, Any]:
        """Bind structured parameters dynamically based on a selected capability's schema."""
        if tool_name == "desktop.system_status":
            return {"query": lower}

        if tool_name == "notes.create":
            m = re.search(r"(?:that|about|of|:)\s*(.+)$", cmd, re.IGNORECASE)
            if m:
                content = m.group(1).strip()
            else:
                content = re.sub(r"^(?:save|add|create|take|write|make)\s+(?:me\s+)?(?:a\s+|an\s+|my\s+)?note\s*", "", cmd, flags=re.IGNORECASE).strip()
                content = re.sub(r"^(?:create|make|start|write|add)\s+(?:me\s+)?(?:a\s+|an\s+|my\s+)?", "", content, flags=re.IGNORECASE).strip()
            content = re.sub(r"\s+in\s+notes$", "", content, flags=re.IGNORECASE).strip() or cmd
            title = " ".join(content.split()[:5]).title()[:48] or "Quick Note"
            return {"title": title, "content": content}

        if tool_name == "notes.manage":
            if "delete" in lower or "remove" in lower:
                return {"operation": "delete", "query": cmd}
            q_match = re.search(r"(?:search|find|about)\s+(.+)$", cmd, re.IGNORECASE)
            return {"operation": "search" if q_match else "list", "query": q_match.group(1).strip() if q_match else ""}

        if tool_name == "reminders.create":
            alarm_m = re.search(r"(?:set\s+(?:an\s+|the\s+)?alarm\s+(?:for|at)|wake\s+me\s+(?:up\s+)?(?:at|for))\s+(.+)$", cmd, re.IGNORECASE)
            if alarm_m:
                due_val = alarm_m.group(1).strip().rstrip(".")
                return {"title": f"Alarm ({due_val})", "due_at": due_val}
            m = re.search(r"(?:remind me to|reminder to|reminder that|remind me about)\s+(.+)$", cmd, re.IGNORECASE)
            title = m.group(1).strip() if m else cmd
            due_m = re.search(r"\b(?:at|by|on)\s+(.+)$", title, re.IGNORECASE)
            return {"title": title, "due_at": due_m.group(1).strip() if due_m else ""}

        if tool_name == "reminders.manage":
            return {"operation": "list"}

        if tool_name == "spreadsheet.create_expense_dashboard":
            title = "Monthly Budget & Expense Tracker" if "budget" in lower else "Monthly Expense Dashboard"
            budget_match = re.search(r"(?:budget|under|limit)\s*(?:of)?\s*[₹$]?\s*(\d{3,7})", lower)
            budget = float(budget_match.group(1)) if budget_match else 45000.0
            return {"title": title, "filename": "Monthly_Expenses_Dashboard.xlsx", "monthly_budget": budget}

        if tool_name == "documents.create_presentation":
            topic_match = re.search(r"(?:about|on|for)\s+([a-zA-Z0-9\s\-&]+?)(?:\s+with|\s+for\s+college|\s+and|\s*$)", cmd, re.IGNORECASE)
            topic = topic_match.group(1).strip() if topic_match else "Project Overview"
            slides = self._extract_number(lower) or 9
            audience = "college students" if ("college" in lower or "student" in lower) else "general audience"
            return {"topic": topic, "slide_count": slides, "audience": audience, "also_pdf": "pdf" in lower}

        if tool_name == "documents.create_word":
            topic_match = re.search(r"(?:about|on|for)\s+(.+?)(?:\s+and\s+(?:convert|export|make)\s+.*pdf|$)", cmd, re.IGNORECASE)
            title = topic_match.group(1).strip().title() if topic_match else "Report"
            return {
                "title": title,
                "sections": [
                    {"heading": "Executive Summary", "body": f"Overview and key points covering {title}."},
                    {"heading": "Details & Recommendations", "bullets": ["Key findings", "Next practical steps"]},
                ],
                "filename": f"{title.replace(' ', '_')[:36]}.docx",
            }

        if tool_name == "documents.convert_to_pdf":
            m = re.search(r"(?:convert|export|turn)\s+([^\s]+)", cmd, re.IGNORECASE)
            return {"source_path": m.group(1) if m else ""}

        if tool_name == "filesystem.organize":
            return {}

        if tool_name == "filesystem.search":
            q_match = re.search(r"(?:for|named|called|matching)\s+(.+?)(?:\s+in\s+(.+))?$", cmd, re.IGNORECASE)
            query = q_match.group(1).strip() if q_match else re.sub(r"^(?:find|search|locate|look for)\s+(?:the\s+)?(?:files?\s+)?", "", cmd, flags=re.IGNORECASE).strip()
            return {"query": query.rstrip(".")}

        if tool_name == "workspace.configure_appearance":
            p: dict[str, Any] = {}
            if "dark" in lower:
                p["theme"] = "dark"
            elif "light" in lower:
                p["theme"] = "light"
            if "reduce motion" in lower or "reduced motion" in lower:
                p["reduced_motion"] = True
            elif "full animation" in lower:
                p["reduced_motion"] = False
                p["animation_intensity"] = "full"
            blur_m = re.search(r"blur\s+(?:to\s+)?(\d{1,2})", lower)
            if blur_m:
                p["blur_intensity"] = int(blur_m.group(1))
            if "bigger text" in lower or "larger text" in lower or "increase text" in lower:
                p["font_scale"] = 1.15
            elif "smaller text" in lower:
                p["font_scale"] = 0.92
            return p

        if tool_name == "island.configure":
            p = {}
            for pos in ("top", "bottom", "left", "right", "center"):
                if re.search(rf"\b{pos}\b", lower):
                    p["position"] = pos
                    break
            for sz in ("compact", "medium", "large"):
                if sz in lower:
                    p["size"] = sz
                    break
            if "expand" in lower or "open island" in lower:
                p["expanded"] = True
            elif "collapse" in lower or "minimize island" in lower or "shrink island" in lower:
                p["expanded"] = False
            if "hide island" in lower:
                p["visible"] = False
            elif "show island" in lower:
                p["visible"] = True
            if "auto hide" in lower or "autohide" in lower:
                p["auto_hide"] = "disable" not in lower and "off" not in lower
            return p

        if tool_name == "voice.configure":
            p = {}
            for v in ("ava", "andrew", "neerja", "prabhat", "emma", "aria"):
                if v in lower:
                    p["voice_name"] = v
                    break
            if not p.get("voice_name"):
                if any(k in lower for k in ("female voice", "woman voice", "girl voice")):
                    p["voice_name"] = "female"
                elif any(k in lower for k in ("male voice", "man voice", "boy voice")):
                    p["voice_name"] = "male"
            if any(k in lower for k in ("faster", "speed up", "speak quick")):
                p["speaking_rate"] = 1.2
            elif any(k in lower for k in ("slower", "slow down")):
                p["speaking_rate"] = 0.85
            if any(k in lower for k in ("louder", "volume up")):
                p["voice_volume"] = 1.25
            elif any(k in lower for k in ("quieter", "softer", "volume down")):
                p["voice_volume"] = 0.70
            if "hindi" in lower:
                p["language"] = "hi"
            elif "hinglish" in lower:
                p["language"] = "hinglish"
            elif "english" in lower:
                p["language"] = "en"
            elif "auto language" in lower or "multilingual" in lower:
                p["language"] = "auto"
            if "concise" in lower or "brief" in lower or "short" in lower:
                p["communication_style"] = "concise"
            elif "detailed" in lower:
                p["communication_style"] = "detailed"
            return p

        if tool_name == "memory.manage":
            if "forget" in lower or "delete" in lower:
                key = re.sub(r"^(?:forget|delete memory|remove memory)\s+(?:that\s+|about\s+)?", "", cmd, flags=re.IGNORECASE).strip()
                return {"operation": "delete", "key": key}
            rem_m = re.search(r"remember\s+(?:that\s+)?(?:my\s+)?(.+?)\s+is\s+(.+)$", cmd, re.IGNORECASE)
            if rem_m:
                return {"operation": "save", "category": "preference", "key": rem_m.group(1).strip(), "value": rem_m.group(2).strip()}
            rem_simple = re.search(r"remember\s+(?:that\s+)?(.+)$", cmd, re.IGNORECASE)
            if rem_simple:
                val = rem_simple.group(1).strip()
                return {"operation": "save", "category": "user_fact", "key": " ".join(val.split()[:4]), "value": val}
            return {"operation": "list"}

        if tool_name == "workspace.undo":
            return {}

        if tool_name == "screen.inspect_context":
            return {}

        if tool_name == "system.briefing":
            return {}

        if tool_name == "assistant.write_draft":
            kind = "email" if "email" in lower else ("code" if ("python" in lower or "script" in lower) else "draft")
            topic_match = re.search(r"(?:about|on|for)\s+(.+)$", cmd, re.IGNORECASE)
            topic = topic_match.group(1).strip() if topic_match else cmd
            if kind == "email":
                filename = "Email_Draft.txt"
                content = f"Subject: {topic.title()}\n\nHi,\n\nSharing a quick update regarding {topic}.\n\nBest regards,\n"
            elif kind == "code":
                filename = "generated_script.py"
                content = f"# Generated by MONDAY\n# Topic: {topic}\n\ndef main() -> None:\n    print('Ready: {topic}')\n\nif __name__ == '__main__':\n    main()\n"
            else:
                filename = "draft_output.txt"
                content = f"# Draft: {topic.title()}\n\nPrepared regarding {topic}.\n"
            return {"kind": kind, "topic": topic, "content": content, "filename": filename}

        if tool_name == "web.research":
            return {"query": cmd}

        return {"raw_command": cmd}

    def _split_compound_clauses(self, cmd: str) -> list[str]:
        if re.match(
            r"^(?:open|launch|go to)\s+(?:youtube|yt|spotify|youtube music|google)\s+and\s+(?:play|listen|stream|search)\b",
            cmd.strip(),
            re.IGNORECASE,
        ):
            return [cmd.strip()]
        parts = re.split(
            r"\s*(?:\band\s+then\b|\bthen\b|\bafter\s+that\b|\baur\s+phir\b|;|,\s+and\s+|\band\s+(?=(?:start|open|launch|call|play|close|focus|search|go\s+to|switch|type|click|run|create|set|write|make\s+(?!it\b))\b))\s*",
            cmd,
            flags=re.IGNORECASE,
        )
        clauses = [p.strip(" ,.") for p in parts if p.strip(" ,.")]
        return clauses if clauses else [cmd]

    def _parse_single_clause(
        self,
        cmd: str,
        *,
        ctx: dict[str, Any],
        lang: str,
        display_name: str,
        registry: Any | None = None,
        target_device_hint: str | None = None,
    ) -> IntentParseResult:
        lower = cmd.lower().strip()

        # Self-correction detection: "no, open edge instead", "wait make it 6 slides", "actually ..."
        corr_match = re.match(r"^(?:no[, ]+actually|actually|wait[, ]+(?:actually|make it)|instead[, ]+|i meant)\s+(.+)$", cmd, re.IGNORECASE)
        if corr_match:
            cmd = corr_match.group(1).strip()
            lower = cmd.lower()

        # Immediate voice / task control transitions (must respond deterministically in <20ms)
        if any(p in lower for p in ["stop listening", "sunna band", "band karo listening", "go to sleep", "standby"]):
            return IntentParseResult("control.stop_listening", None, {}, "Stopping background listening.", lang, control_action="stop_listening")

        if any(p in lower for p in ["be quiet", "mute voice", "silent mode", "chup", "shant"]):
            return IntentParseResult("control.be_quiet", None, {}, "Switched to silent mode.", lang, control_action="be_quiet")

        if re.search(r"\b(pause music|pause song|pause video|pause playback)\b", lower):
            params = {"action": "pause"}
            return IntentParseResult("desktop.media_play", "desktop.media_play", params, "", lang, steps=[PlannedStep("desktop.media_play", params)])

        if re.search(r"\b(pause|ruko|hold on)\b", lower):
            return IntentParseResult("control.pause", None, {}, "Pausing the current task.", lang, control_action="pause")

        if re.search(r"\b(continue|resume|aage badho|chalu karo)\b", lower) and len(lower.split()) <= 5:
            return IntentParseResult("control.resume", None, {}, "Resuming the paused task.", lang, control_action="resume")

        if any(p in lower for p in ["what are you doing", "task status", "progress", "how much work is remaining", "kya kar rahe", "kitna kaam"]):
            return IntentParseResult("control.status", None, {}, "", lang, control_action="status")

        if "show me the result" in lower or "show result" in lower or "open result" in lower:
            return IntentParseResult("control.show_result", None, {}, "", lang, control_action="show_result")

        if re.search(r"\b(cancel|abort)\b", lower) or lower in ("stop", "stop task", "stop everything"):
            target = None
            for kw in ["excel", "spreadsheet", "presentation", "powerpoint", "word", "pdf", "organize", "file"]:
                if kw in lower:
                    target = kw
                    break
            return IntentParseResult(
                "control.cancel",
                None,
                {"target": target},
                f"Cancelling {'the ' + target + ' task' if target else 'active work'}.",
                lang,
                control_action="cancel",
                target_hint=target,
            )

        # Voice configuration intents (unified voice + settings capability)
        if any(p in lower for p in ["female voice", "male voice", "use ava", "use andrew", "use neerja", "use prabhat", "use emma", "use aria", "use zira", "use david", "use guy", "use brian", "speak faster", "speak slower", "change voice", "voice speed", "voice volume", "louder", "quieter"]):
            vp = self._extract_tool_params("voice.configure", cmd, lower, target_device_hint)
            return IntentParseResult("voice.configure", "voice.configure", vp, "", lang, steps=[PlannedStep("voice.configure", vp)])

        # In-app navigation & compound two-part commands ("go to dashboard and ...")
        def _parse_nav_phrase(raw_phrase: str) -> tuple[str, str] | None:
            p = re.sub(r"\s+", " ", raw_phrase.strip().lower()).rstrip(".")
            if p.startswith("the "):
                p = p[4:].strip()
            p = re.sub(r"\s+(?:page|tab|view|screen)$", "", p).strip()
            sett_m = re.match(r"^settings\s*(?:>|/|in|->)?\s*(general|appearance|account|advanced)$", p)
            if sett_m:
                return ("settings", sett_m.group(1))
            nav_map = {
                "dashboard": ("home", ""),
                "home": ("home", ""),
                "insights": ("insights", ""),
                "history": ("history", ""),
                "dictation": ("dictation", ""),
                "agent": ("agent", ""),
                "apps": ("apps", ""),
                "app store": ("apps", ""),
                "calendar": ("calendar", ""),
                "tasks": ("tasks", ""),
                "expenses": ("expenses", ""),
                "notifications": ("notifications", ""),
                "notes": ("notes", ""),
                "notes & files": ("notes", ""),
                "notes and files": ("notes", ""),
                "files": ("notes", ""),
                "settings": ("settings", ""),
            }
            return nav_map.get(p)

        compound_nav = re.match(r"^(?:go to|open|switch to|show)\s+(.+?)\s+(?:and|then|,)\s+(.+)$", cmd, re.IGNORECASE)
        if compound_nav:
            nav_target = _parse_nav_phrase(compound_nav.group(1))
            if nav_target:
                nav_tab, nav_sub = nav_target
                nav_step = PlannedStep("app.navigate", {"tab": nav_tab, "settings_subtab": nav_sub})
                rest_cmd = compound_nav.group(2).strip()
                sub_res = self._parse_single_clause(
                    rest_cmd,
                    ctx=ctx,
                    lang=lang,
                    display_name=display_name,
                    registry=registry,
                    target_device_hint=target_device_hint,
                )
                merged_steps = [nav_step] + list(sub_res.steps or [])
                return IntentParseResult(
                    sub_res.intent or "app.navigate",
                    sub_res.tool_name or "app.navigate",
                    sub_res.params,
                    sub_res.response_text,
                    lang,
                    target_hint=sub_res.target_hint,
                    steps=merged_steps,
                )

        single_nav = re.match(r"^(?:go to|open|switch to|show)\s+(.+)$", cmd, re.IGNORECASE)
        if single_nav:
            nav_target = _parse_nav_phrase(single_nav.group(1))
            if nav_target:
                nav_tab, nav_sub = nav_target
                params = {"tab": nav_tab, "settings_subtab": nav_sub}
                return IntentParseResult("app.navigate", "app.navigate", params, "", lang, steps=[PlannedStep("app.navigate", params)])

        # Contextual follow-up refinement on prior presentation / task
        last_intent = ctx.get("last_intent")
        last_params = ctx.get("last_params") or {}
        if last_intent in ("documents.create_presentation", "documents.create_presentation_clarify"):
            if "pdf" in lower and ("also" in lower or "version" in lower or "bhi" in lower or "convert" in lower):
                merged = {**last_params, "also_pdf": True}
                return IntentParseResult("documents.create_presentation", "documents.create_presentation", merged, "", lang, steps=[PlannedStep("documents.create_presentation", merged)])
            if "slide" in lower or "student" in lower or "college" in lower or "professional" in lower or re.fullmatch(r"(?:make it )?\d{1,2}(?: slides?)?", lower):
                slides = self._extract_number(lower) or last_params.get("slide_count", 9)
                audience = "college students" if ("college" in lower or "student" in lower) else last_params.get("audience", "general audience")
                merged = {**last_params, "slide_count": slides, "audience": audience}
                return IntentParseResult("documents.create_presentation", "documents.create_presentation", merged, "", lang, steps=[PlannedStep("documents.create_presentation", merged)])

        # Notification management, summarization, voice configuration, and reply confirmation
        if re.search(r"\b(notifications?|alerts?)\b", lower) or any(
            p in lower for p in ["what did i miss", "did i miss anything", "do not disturb", "dnd", "gaming mode", "presentation mode", "quiet mode"]
        ):
            if any(p in lower for p in ["do not disturb", "dnd"]):
                off = any(w in lower for w in ("off", "disable", "stop", "exit", "turn off"))
                params = {"notif_dnd": not off}
                return IntentParseResult("notifications.configure", "notifications.configure", params, "", lang, steps=[PlannedStep("notifications.configure", params)])
            if "gaming mode" in lower:
                off = any(w in lower for w in ("off", "disable", "stop", "exit", "turn off"))
                params = {"notif_gaming_mode": not off}
                return IntentParseResult("notifications.configure", "notifications.configure", params, "", lang, steps=[PlannedStep("notifications.configure", params)])
            if "presentation mode" in lower:
                off = any(w in lower for w in ("off", "disable", "stop", "exit", "turn off"))
                params = {"notif_presentation_mode": not off}
                return IntentParseResult("notifications.configure", "notifications.configure", params, "", lang, steps=[PlannedStep("notifications.configure", params)])
            if any(p in lower for p in ["spoken alert", "spoken notification", "read alert", "announcing notification", "announcing alert"]):
                off = any(w in lower for w in ("off", "disable", "stop", "don't", "do not", "turn off"))
                params = {"notif_spoken_enabled": not off}
                return IntentParseResult("notifications.configure", "notifications.configure", params, "", lang, steps=[PlannedStep("notifications.configure", params)])
            mute_m = re.search(r"(?:mute|silence)\s+(?:notifications?\s+(?:from\s+)?)?([a-zA-Z0-9\s\.\-]+?)(?:\s+notifications?|\s+alerts?)?$", cmd, re.IGNORECASE)
            if mute_m and ("mute" in lower or "silence" in lower) and "unmute" not in lower:
                app_t = re.sub(r"^(?:all|my|the)\s+", "", mute_m.group(1).strip(), flags=re.IGNORECASE).strip()
                if app_t and app_t.lower() not in ("it", "them", "notifications", "alerts"):
                    params = {"mute_app": app_t}
                    return IntentParseResult("notifications.configure", "notifications.configure", params, "", lang, steps=[PlannedStep("notifications.configure", params)])
            unmute_m = re.search(r"unmute\s+(?:notifications?\s+(?:from\s+)?)?([a-zA-Z0-9\s\.\-]+?)(?:\s+notifications?|\s+alerts?)?$", cmd, re.IGNORECASE)
            if unmute_m:
                app_t = re.sub(r"^(?:all|my|the)\s+", "", unmute_m.group(1).strip(), flags=re.IGNORECASE).strip()
                if app_t:
                    params = {"unmute_app": app_t}
                    return IntentParseResult("notifications.configure", "notifications.configure", params, "", lang, steps=[PlannedStep("notifications.configure", params)])
            if "quiet" in lower or "for " in lower and "minute" in lower:
                mins = self._extract_number(lower) or 30
                params = {"quiet_minutes": mins}
                return IntentParseResult("notifications.configure", "notifications.configure", params, "", lang, steps=[PlannedStep("notifications.configure", params)])
            if any(w in lower for w in ("dismiss all", "clear all", "clear notifications", "clear alerts")):
                return IntentParseResult("notifications.manage", "notifications.manage", {"action": "dismiss_all"}, "", lang, steps=[PlannedStep("notifications.manage", {"action": "dismiss_all"})])
            if "dismiss" in lower or "clear" in lower:
                return IntentParseResult("notifications.manage", "notifications.manage", {"action": "dismiss"}, "", lang, steps=[PlannedStep("notifications.manage", {"action": "dismiss"})])
            if "snooze" in lower:
                mins = self._extract_number(lower) or 15
                return IntentParseResult("notifications.manage", "notifications.manage", {"action": "snooze", "minutes": mins}, "", lang, steps=[PlannedStep("notifications.manage", {"action": "snooze", "minutes": mins})])
            if any(w in lower for w in ("mark read", "mark all read", "read all")):
                return IntentParseResult("notifications.manage", "notifications.manage", {"action": "mark_read"}, "", lang, steps=[PlannedStep("notifications.manage", {"action": "mark_read"})])
            if re.search(r"\b(open|launch)\b", lower):
                return IntentParseResult("notifications.manage", "notifications.manage", {"action": "open"}, "", lang, steps=[PlannedStep("notifications.manage", {"action": "open"})])
            return IntentParseResult("notifications.manage", "notifications.manage", {"action": "summarize"}, "", lang, steps=[PlannedStep("notifications.manage", {"action": "summarize"})])

        reply_notif_m = re.search(r"^(?:reply|respond)\s+(?:to\s+)?(?:the\s+notification\s+(?:from\s+)?)?([a-zA-Z0-9\s\.\-]+?)(?:\s+(?:saying|with|that)\s+(.+))?$", cmd, re.IGNORECASE)
        if reply_notif_m and ("reply" in lower or "respond" in lower):
            sender_or_app = reply_notif_m.group(1).strip()
            msg_body = (reply_notif_m.group(2) or "").strip().strip("\"'")
            params = {"sender": "" if sender_or_app.lower() in ("notification", "alert", "that", "it", "last one") else sender_or_app, "reply_text": msg_body, "confirmed": False}
            return IntentParseResult("notifications.reply", "notifications.reply", params, "", lang, steps=[PlannedStep("notifications.reply", params)])

        # Personal Calendar, Task Manager, and Message-Aware Expense Manager
        has_custom_cal_tool = bool(
            registry is not None
            and any(t.name.startswith("calendar.") and t.name != "calendar.manage" for t in registry._tools.values())
        )
        if any(k in lower for k in ["google calendar", "calendar", "schedule", "appointment", "meeting"]) and "presentation" not in lower and not (has_custom_cal_tool and "google" not in lower):
            if "sync" in lower:
                return IntentParseResult("calendar.manage", "calendar.manage", {"action": "sync"}, "", lang, steps=[PlannedStep("calendar.manage", {"action": "sync"})])
            cal_del = re.search(r"^(?:delete|remove|cancel)\s+(?:calendar\s+)?(?:event|meeting|appointment)\s+(.+)$", cmd, re.IGNORECASE)
            if cal_del:
                params = {"action": "delete", "title": cal_del.group(1).strip()}
                return IntentParseResult("calendar.manage", "calendar.manage", params, "", lang, steps=[PlannedStep("calendar.manage", params)])
            cal_add = re.search(
                r"^(?:add|schedule|book|put|create)\s+(?:a\s+|an\s+|to\s+(?:my\s+)?calendar\s+)?(.+?)(?:\s+(?:to|on|in)\s+(?:google\s+)?calendar)?$",
                cmd,
                re.IGNORECASE,
            )
            if cal_add and any(w in lower for w in ("add", "schedule", "book", "put", "create")) and not any(q in lower for q in ("what", "show", "list", "check", "my calendar")):
                raw_title = re.sub(r"^(?:calendar event|event|meeting|appointment)\s+", "", cal_add.group(1).strip(), flags=re.IGNORECASE).strip()
                time_m = re.search(r"\bat\s+(\d{1,2}(?::\d{2})?\s*(?:am|pm)?)\b", raw_title, re.IGNORECASE)
                start_iso = ""
                if time_m:
                    from datetime import timedelta
                    now_l = datetime.now().astimezone()
                    base_d = now_l + timedelta(days=1) if "tomorrow" in lower else now_l
                    t_raw = time_m.group(1).strip().upper()
                    for fmt in ("%I:%M %p", "%I %p", "%H:%M", "%H"):
                        try:
                            pt = datetime.strptime(t_raw, fmt)
                            start_iso = base_d.replace(hour=pt.hour, minute=pt.minute, second=0, microsecond=0).isoformat()
                            break
                        except ValueError:
                            continue
                    raw_title = re.sub(r"\s*(?:tomorrow|today)?\s*\bat\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?", "", raw_title, flags=re.IGNORECASE).strip()
                params = {"action": "create", "title": raw_title or "Event", "start_at": start_iso}
                return IntentParseResult("calendar.manage", "calendar.manage", params, "", lang, steps=[PlannedStep("calendar.manage", params)])
            return IntentParseResult("calendar.manage", "calendar.manage", {"action": "list"}, "", lang, steps=[PlannedStep("calendar.manage", {"action": "list"})])

        if any(k in lower for k in ["spent", "expense", "expenses", "kharcha", "budget", "debited", "transaction"]) and "excel" not in lower and "spreadsheet" not in lower:
            if any(w in lower for w in ("how much", "summary", "total", "show", "check", "list", "breakdown")):
                return IntentParseResult("expenses.manage", "expenses.manage", {"action": "summary"}, "", lang, steps=[PlannedStep("expenses.manage", {"action": "summary"})])
            amt_m = re.search(r"(?:rs\.?|inr|₹|\$|usd)?\s*(\d+(?:,\d+)*(?:\.\d{1,2})?)", cmd, re.IGNORECASE)
            if amt_m and any(w in lower for w in ("spent", "paid", "debited", "add", "log", "expense")):
                merch_m = re.search(r"\b(?:at|on|to|for)\s+([a-zA-Z0-9\s&\.\-]{2,30})$", cmd, re.IGNORECASE)
                merchant = merch_m.group(1).strip() if merch_m else "Expense"
                params = {"action": "record", "amount": float(amt_m.group(1).replace(",", "")), "merchant": merchant, "raw_text": cmd}
                return IntentParseResult("expenses.manage", "expenses.manage", params, "", lang, steps=[PlannedStep("expenses.manage", params)])
            return IntentParseResult("expenses.manage", "expenses.manage", {"action": "summary"}, "", lang, steps=[PlannedStep("expenses.manage", {"action": "summary"})])

        if re.search(r"\b(?:to-?do|my tasks|add (?:a )?task|new task|complete task|mark task)\b", lower):
            if any(w in lower for w in ("complete", "finish", "done", "mark")):
                tm = re.sub(r"^(?:complete|finish|mark)\s+(?:task\s+)?", "", cmd, flags=re.IGNORECASE)
                tm = re.sub(r"\s+(?:as\s+)?done$", "", tm, flags=re.IGNORECASE).strip()
                params = {"action": "complete", "title": tm}
                return IntentParseResult("tasks.personal", "tasks.personal", params, "", lang, steps=[PlannedStep("tasks.personal", params)])
            if any(w in lower for w in ("add", "create", "new")):
                tm = re.sub(r"^(?:add|create|new)\s+(?:a\s+)?(?:to-?do|task)\s*", "", cmd, flags=re.IGNORECASE).strip()
                params = {"action": "create", "title": tm or cmd}
                return IntentParseResult("tasks.personal", "tasks.personal", params, "", lang, steps=[PlannedStep("tasks.personal", params)])
            return IntentParseResult("tasks.personal", "tasks.personal", {"action": "list"}, "", lang, steps=[PlannedStep("tasks.personal", {"action": "list"})])

        # Live system / cross-device briefing & hardware metrics
        if any(p in lower for p in ["update me", "what's new", "whats new", "my day", "daily briefing", "from phone", "from my phone", "phone and laptop", "laptop and phone", "what's happening", "anything pending"]):
            return IntentParseResult("system.briefing", "system.briefing", {}, "", lang, steps=[PlannedStep("system.briefing", {})])

        if any(k in lower for k in ["what time", "current time", "what's the time", "time is it", "kitne baje", "today's date", "what date", "battery", "cpu usage", "ram usage", "memory usage", "system status"]):
            return IntentParseResult("desktop.system_status", "desktop.system_status", {"query": lower}, "", lang, steps=[PlannedStep("desktop.system_status", {"query": lower})])

        # Island & Appearance direct workspace control
        if "island" in lower and any(k in lower for k in ["move", "position", "top", "bottom", "left", "right", "center", "compact", "medium", "large", "expand", "collapse", "hide", "show", "auto hide"]):
            ip = self._extract_tool_params("island.configure", cmd, lower, target_device_hint)
            return IntentParseResult("island.configure", "island.configure", ip, "", lang, steps=[PlannedStep("island.configure", ip)])

        if any(k in lower for k in ["dark mode", "light mode", "dark theme", "light theme", "reduced motion", "reduce motion", "glass opacity", "blur", "text size", "bigger text", "smaller text"]):
            ap = self._extract_tool_params("workspace.configure_appearance", cmd, lower, target_device_hint)
            return IntentParseResult("workspace.configure_appearance", "workspace.configure_appearance", ap, "", lang, steps=[PlannedStep("workspace.configure_appearance", ap)])

        # Universal OS / UI Automation Actions (open/switch/click/type/shortcut/window/inspect)
        inspect_match = re.search(
            r"^(?:what(?:'s| is) on (?:my )?screen|what am i looking at|inspect (?:active )?(?:window|screen|controls)|list (?:buttons|controls|tabs)(?:\s+(?:in|of|on)\s+(.+))?|inspect\s+(.+))$",
            cmd,
            re.IGNORECASE,
        )
        if inspect_match:
            target_app = (inspect_match.group(1) or inspect_match.group(2) or "").strip().rstrip(".")
            if not target_app and registry and registry.get("screen.inspect_context"):
                return IntentParseResult("screen.inspect_context", "screen.inspect_context", {}, "", lang, target_hint=target_device_hint, steps=[PlannedStep("screen.inspect_context", {})])
            params = {"action": "inspect", "app_name": target_app}
            return IntentParseResult("windows.universal_control", "windows.universal_control", params, "", lang, target_hint=target_device_hint, steps=[PlannedStep("windows.universal_control", params)])

        tab_match = re.search(r"(?:go to|switch to|open|focus|show)\s+(?:the\s+)?(.+?)\s+tab\s+(?:of|in|on)\s+([a-zA-Z0-9\s\.\-]+)$", cmd, re.IGNORECASE)
        if tab_match:
            params = {"action": "switch_or_click", "app_name": tab_match.group(2).strip().rstrip("."), "element": tab_match.group(1).strip()}
            return IntentParseResult("windows.universal_control", "windows.universal_control", params, "", lang, target_hint=target_device_hint, steps=[PlannedStep("windows.universal_control", params)])

        click_match = re.search(r"^(?:click|press|select|tap|hit)\s+(?:the\s+|on\s+)?(.+?)(?:\s+(?:in|on|inside|of)\s+([a-zA-Z0-9\s\.\-]+))?$", cmd, re.IGNORECASE)
        if click_match and not re.search(r"^(?:new tab|close tab|switch tab|close window|play pause|save|copy|paste|undo|select all|find)$", click_match.group(1).strip(), re.IGNORECASE):
            el_name = re.sub(r"\s+(?:button|tab|menu|option|link|item)$", "", click_match.group(1).strip(), flags=re.IGNORECASE)
            app_name = (click_match.group(2) or "").strip().rstrip(".")
            params = {"action": "switch_or_click", "app_name": app_name, "element": el_name}
            return IntentParseResult("windows.universal_control", "windows.universal_control", params, "", lang, target_hint=target_device_hint, steps=[PlannedStep("windows.universal_control", params)])

        type_match = re.search(r"^(?:(?:type|enter text|input)\s+(.+?)|write\s+(.+?)\s+(?:in|into|inside)\s+([a-zA-Z0-9\s\.\-]+))$", cmd, re.IGNORECASE)
        if type_match:
            raw_txt = (type_match.group(1) or type_match.group(2) or "").strip()
            target_app = (type_match.group(3) or "").strip().rstrip(".")
            if not target_app:
                in_app_t = re.search(r"^(.+?)\s+(?:in|into|inside)\s+([a-zA-Z0-9\s\.\-]+)$", raw_txt, re.IGNORECASE)
                if in_app_t:
                    raw_txt, target_app = in_app_t.group(1).strip(), in_app_t.group(2).strip().rstrip(".")
            press_enter = bool(re.search(r"\s+(?:and\s+(?:press\s+)?enter|and\s+send|and\s+submit)$", raw_txt, re.IGNORECASE))
            raw_txt = re.sub(r"\s+(?:and\s+(?:press\s+)?enter|and\s+send|and\s+submit)$", "", raw_txt, flags=re.IGNORECASE).strip().strip("\"'")
            params = {"action": "type", "text": raw_txt, "app_name": target_app, "press_enter": press_enter}
            return IntentParseResult("windows.universal_control", "windows.universal_control", params, "", lang, target_hint=target_device_hint, steps=[PlannedStep("windows.universal_control", params)])

        sc_match = re.search(r"^(?:press|hit|do|send|trigger)?\s*(new tab|close tab|switch tab|close window|play pause|pause video|resume video|save file|save|copy that|copy|paste that|paste|undo that|undo|select all|find on page)\b(?:\s+(?:in|on)\s+([a-zA-Z0-9\s\.\-]+))?$", cmd, re.IGNORECASE)
        if sc_match:
            sc_raw = sc_match.group(1).lower()
            sc_norm = {"pause video": "play pause", "resume video": "play pause", "save file": "save", "copy that": "copy", "paste that": "paste", "undo that": "undo", "find on page": "find"}.get(sc_raw, sc_raw)
            params = {"action": "shortcut", "shortcut": sc_norm, "app_name": (sc_match.group(2) or "").strip().rstrip(".")}
            return IntentParseResult("windows.universal_control", "windows.universal_control", params, "", lang, target_hint=target_device_hint, steps=[PlannedStep("windows.universal_control", params)])

        win_all_match = re.search(r"^(?:close|quit|exit)\s+all\s+(.+?)\s*$", cmd, re.IGNORECASE)
        if win_all_match:
            target_app = re.sub(r"\s+(?:apps?|applications?|windows?|programs?|tabs?)$", "", win_all_match.group(1).strip().rstrip("."), flags=re.IGNORECASE).strip()
            if target_app and target_app.lower() not in ("listening", "talking", "speaking", "task", "tasks"):
                params = {"action": "window", "window_op": "close", "app_name": target_app, "close_all": True}
                return IntentParseResult("windows.universal_control", "windows.universal_control", params, "", lang, target_hint=target_device_hint, steps=[PlannedStep("windows.universal_control", params)])

        close_tab_match = re.search(r"^(?:close|shut)\s+(?:the\s+)?(.+?)\s+tab(?:\s+(?:of|in|on)\s+([a-zA-Z0-9\s\.\-]+))?$", cmd, re.IGNORECASE)
        if close_tab_match:
            tab_title = close_tab_match.group(1).strip()
            app_name = (close_tab_match.group(2) or "").strip().rstrip(".")
            params = {"action": "shortcut", "shortcut": "close tab", "app_name": app_name, "tab_hint": tab_title}
            return IntentParseResult("windows.universal_control", "windows.universal_control", params, "", lang, target_hint=target_device_hint, steps=[PlannedStep("windows.universal_control", params)])

        hinglish_close_match = re.search(r"^(.+?)\s+(?:band\s+karo|band\s+kar\s+do|close\s+karo)$", cmd, re.IGNORECASE)
        if hinglish_close_match:
            target_app = re.sub(r"\s+(?:app|application|window|program)$", "", hinglish_close_match.group(1).strip().rstrip("."), flags=re.IGNORECASE).strip()
            if target_app:
                params = {"action": "window", "window_op": "close", "app_name": target_app}
                return IntentParseResult("windows.universal_control", "windows.universal_control", params, "", lang, target_hint=target_device_hint, steps=[PlannedStep("windows.universal_control", params)])

        win_match = re.search(r"^(minimize|maximize|restore|focus|bring up|close|quit|exit)\s+(?:the\s+)?(.+)$", cmd, re.IGNORECASE)
        if win_match:
            op_raw = win_match.group(1).lower()
            target_app = win_match.group(2).strip().rstrip(".")
            target_app = re.sub(r"\s+(?:app|application|window|program)$", "", target_app, flags=re.IGNORECASE).strip()
            target_app = re.sub(r"^(?:my|the)\s+", "", target_app, flags=re.IGNORECASE).strip()
            win_op = {"bring up": "focus", "quit": "close", "exit": "close"}.get(op_raw, op_raw)
            if target_app and target_app.lower() not in ("listening", "talking", "speaking", "task", "tasks", "tab"):
                params = {"action": "window", "window_op": win_op, "app_name": target_app}
                return IntentParseResult("windows.universal_control", "windows.universal_control", params, "", lang, target_hint=target_device_hint, steps=[PlannedStep("windows.universal_control", params)])

        create_doc_m = re.match(
            r"^(?:create|make|start)\s+(?:a\s+)?new\s+(?:google\s+)?doc(?:ument)?\s+(?:called|named|titled)\s+(.+)$",
            cmd,
            re.IGNORECASE,
        )
        if create_doc_m:
            doc_title = create_doc_m.group(1).strip().strip("\"'")
            params = {
                "target": "new google doc",
                "destination_name": "Google Docs",
                "url": "https://docs.google.com/document/create",
                "create_doc_title": doc_title,
            }
            return IntentParseResult("web.open_destination", "web.open_destination", params, "", lang, target_hint=target_device_hint, steps=[PlannedStep("web.open_destination", params)])

        from app.intents.web_destinations import parse_open_in_browser, parse_web_destination_command, resolve_target_url

        browser_open = parse_open_in_browser(cmd)
        if browser_open:
            url, label, _known = resolve_target_url(browser_open["target"])
            params = {
                "target": browser_open["target"],
                "destination_name": label,
                "url": url,
                "browser": browser_open["browser"],
            }
            return IntentParseResult("web.open_destination", "web.open_destination", params, "", lang, target_hint=target_device_hint, steps=[PlannedStep("web.open_destination", params)])

        web_dest = parse_web_destination_command(cmd)
        if web_dest:
            params = {
                "target": web_dest["raw_target"],
                "destination_name": web_dest["destination_name"],
                "url": web_dest["url"],
            }
            return IntentParseResult("web.open_destination", "web.open_destination", params, "", lang, target_hint=target_device_hint, steps=[PlannedStep("web.open_destination", params)])

        in_app_match = re.search(r"^(?:open|launch|go to)\s+(.+?)\s+(?:in|on|inside)\s+([a-zA-Z0-9\s\.\-]+)$", cmd, re.IGNORECASE)
        if in_app_match:
            target_site = in_app_match.group(1).strip()
            app_name = in_app_match.group(2).strip().rstrip(".")
            params = {"action": "switch_or_click", "app_name": app_name, "element": target_site}
            return IntentParseResult("windows.universal_control", "windows.universal_control", params, "", lang, target_hint=target_device_hint, steps=[PlannedStep("windows.universal_control", params)])

        # Media playback & controls (clean query + YouTube watch / Spotify play / pause / next)
        if lower in ("pause", "pause music", "pause song", "pause video", "resume", "resume music"):
            act = "resume" if "resume" in lower else "pause"
            params = {"action": act}
            return IntentParseResult("desktop.media_play", "desktop.media_play", params, "", lang, steps=[PlannedStep("desktop.media_play", params)])
        if lower in ("next", "next song", "next track", "skip", "skip song", "skip track"):
            params = {"action": "next"}
            return IntentParseResult("desktop.media_play", "desktop.media_play", params, "", lang, steps=[PlannedStep("desktop.media_play", params)])

        yt_match = re.search(r"(?:open youtube and play|play .* on youtube|play .* on spotify|search youtube for|youtube search|play)\s+(.+)$", cmd, re.IGNORECASE)
        if ("youtube" in lower and ("play" in lower or yt_match)) or ("spotify" in lower and "play" in lower) or lower.startswith("play "):
            from app.tools.desktop_tool import clean_media_query
            plat = "spotify" if "spotify" in lower else ("youtube" if "youtube" in lower else "")
            q = clean_media_query(cmd)
            params = {"action": "play", "query": q, "platform": plat}
            return IntentParseResult("desktop.media_play", "desktop.media_play", params, "", lang, target_hint=target_device_hint, steps=[PlannedStep("desktop.media_play", params)])

        google_match = re.search(r"^(?:google|search google for|search web for|search the web for|open google and search)\s+(.+)$", cmd, re.IGNORECASE)
        if google_match:
            params = {"query": google_match.group(1).strip()}
            return IntentParseResult("web.open_search", "web.open_search", params, "", lang, target_hint=target_device_hint, steps=[PlannedStep("web.open_search", params)])

        hinglish_open_match = re.search(r"^(.+?)\s+(?:kholo|khol\s+do|kulu|chalu\s+karo|open\s+karo)$", cmd, re.IGNORECASE)
        open_match = re.search(r"^(?:open|launch|start|switch to|focus|kholo)\s+(.+)$", cmd, re.IGNORECASE)
        if open_match or hinglish_open_match:
            from app.tools.universal_control_tool import looks_like_non_app_query
            target = (open_match.group(1) if open_match else hinglish_open_match.group(1)).strip().rstrip(".")  # type: ignore[union-attr]
            target = re.sub(r"\s+(?:please|right now|for me|app|application|window|program)$", "", target, flags=re.IGNORECASE).strip()
            # Clean speech-noise tails like "WhatsApp and take us" -> "WhatsApp" when user trails off
            target = re.sub(r"\s+(?:and\s+(?:take|bring|show|go)\s+(?:us|me))$", "", target, flags=re.IGNORECASE).strip()
            call_m = re.match(r"^(?:a\s+)?call\s+(?:with|to)\s+(.+)$", target, re.IGNORECASE)
            if call_m:
                contact = call_m.group(1).strip()
                params = {"action": "switch_or_click", "app_name": "", "element": contact}
                return IntentParseResult("windows.universal_control", "windows.universal_control", params, "", lang, target_hint=target_device_hint, steps=[PlannedStep("windows.universal_control", params)])
            if target_device_hint != "android" and target.lower() in ("downloads", "documents", "desktop", "browser", "web browser", "internet"):
                norm_target = "browser" if target.lower() in ("browser", "web browser", "internet") else target
                params = {"target": norm_target}
                return IntentParseResult("desktop.launch", "desktop.launch", params, "", lang, steps=[PlannedStep("desktop.launch", params)])
            if target.lower() in ("the game", "game"):
                return IntentParseResult("assistant.general", None, {"raw_command": cmd}, "Ready when you pick a game.", lang)
            if target and looks_like_non_app_query(target):
                params = {"query": target}
                return IntentParseResult("web.suggest_search", "web.suggest_search", params, "", lang, target_hint=target_device_hint, steps=[PlannedStep("web.suggest_search", params)])
            if target:
                params = {"action": "open", "app_name": target}
                return IntentParseResult("windows.universal_control", "windows.universal_control", params, "", lang, target_hint=target_device_hint, steps=[PlannedStep("windows.universal_control", params)])

        # Math fast evaluation
        pct_match = re.search(r"(\d+(?:\.\d+)?)\s*%\s*of\s*(\d+(?:\.\d+)?)", lower)
        if pct_match:
            val = (float(pct_match.group(1)) / 100.0) * float(pct_match.group(2))
            return IntentParseResult("assistant.math", None, {}, f"{pct_match.group(1)}% of {pct_match.group(2)} is {val:g}.", lang)

        math_candidate = re.sub(r"^(?:what is|calculate|compute|solve)\s+", "", lower).replace("x", "*").strip(" ?.")
        if re.fullmatch(r"[\d\s\+\-\*/\(\)\.]+", math_candidate) and any(op in math_candidate for op in "+-*/"):
            val = _safe_eval_math(math_candidate)
            if val is not None:
                return IntentParseResult("assistant.math", None, {}, f"The answer is {val:g}.", lang)

        # Spreadsheet / Presentation Clarification Guard
        if any(k in lower for k in ["powerpoint", "presentation", "slides", "ppt", "स्लाइड"]):
            slides = self._extract_number(lower)
            if slides is None and not params_has_slides(ctx):
                topic_match = re.search(r"(?:about|on|for)\s+([a-zA-Z0-9\s\-&]+?)(?:\s+with|\s+for\s+college|\s+and|$)", cmd, re.IGNORECASE)
                topic = topic_match.group(1).strip() if topic_match else "Project Overview"
                audience = "college students" if ("college" in lower or "student" in lower) else "general audience"
                return IntentParseResult(
                    "documents.create_presentation_clarify",
                    None,
                    {"topic": topic, "audience": audience, "also_pdf": "pdf" in lower},
                    f"I'll prepare a presentation on {topic}. How many slides would you prefer?",
                    lang,
                    needs_clarification=True,
                    clarification_question="How many slides would you prefer?",
                )

        # Notes & Reminders creation (including natural shopping / todo / in-notes lists & alarms)
        is_note_list_create = (
            any(k in lower for k in ["save a note", "add a note", "create a note", "take a note", "note that", "write a note", "shopping list", "grocery list", "todo list", "to-do list", "make a list", "in notes"])
            or bool(re.search(r"\b(?:make|create|add|save|take|write)\s+(?:me\s+)?(?:a\s+|an\s+)?(?:[\w-]+\s+)?(?:note|list)\b", lower))
        )
        if is_note_list_create and not any(k in lower for k in ["list my notes", "list notes", "show notes", "show my notes", "read notes", "delete note"]):
            np_params = self._extract_tool_params("notes.create", cmd, lower, target_device_hint)
            return IntentParseResult("notes.create", "notes.create", np_params, "", lang, steps=[PlannedStep("notes.create", np_params)])

        if any(k in lower for k in ["remind me", "set a reminder", "create a reminder", "add reminder", "set alarm", "set an alarm", "set the alarm", "alarm for", "wake me at"]):
            rp_params = self._extract_tool_params("reminders.create", cmd, lower, target_device_hint)
            return IntentParseResult("reminders.create", "reminders.create", rp_params, "", lang, steps=[PlannedStep("reminders.create", rp_params)])

        # Memory management ("remember that my preferred browser is Brave", "what do you remember")
        if re.search(r"\b(remember that|remember my|what do you remember|list memories|forget memory)\b", lower):
            mp_params = self._extract_tool_params("memory.manage", cmd, lower, target_device_hint)
            return IntentParseResult("memory.manage", "memory.manage", mp_params, "", lang, steps=[PlannedStep("memory.manage", mp_params)])

        # Undo reversible workspace operations
        if re.search(r"\b(undo|revert|rollback)\b", lower) and any(k in lower for k in ["file", "organize", "last", "action", "change", "restore"]):
            return IntentParseResult("workspace.undo", "workspace.undo", {}, "", lang, steps=[PlannedStep("workspace.undo", {})])

        # Well-structured productivity tools before generic semantic tie-breaking
        if any(k in lower for k in ["excel", "spreadsheet", "expense", "budget", "kharch", "एक्सेल"]):
            sp = self._extract_tool_params("spreadsheet.create_expense_dashboard", cmd, lower, target_device_hint)
            return IntentParseResult("spreadsheet.create_expense_dashboard", "spreadsheet.create_expense_dashboard", sp, "", lang, steps=[PlannedStep("spreadsheet.create_expense_dashboard", sp)])
        if any(k in lower for k in ["powerpoint", "presentation", "slides", "ppt", "स्लाइड"]):
            pp = self._extract_tool_params("documents.create_presentation", cmd, lower, target_device_hint)
            return IntentParseResult("documents.create_presentation", "documents.create_presentation", pp, "", lang, steps=[PlannedStep("documents.create_presentation", pp)])
        if any(k in lower for k in ["word doc", "docx", "resume", "letter", "report", "assignment document"]):
            wp = self._extract_tool_params("documents.create_word", cmd, lower, target_device_hint)
            return IntentParseResult("documents.create_word", "documents.create_word", wp, "", lang, steps=[PlannedStep("documents.create_word", wp)])
        if any(k in lower for k in ["organize", "sort files", "clean up folder", "group files"]):
            return IntentParseResult("filesystem.organize", "filesystem.organize", {}, "", lang, steps=[PlannedStep("filesystem.organize", {})])
        if any(k in lower for k in ["find files", "search files", "locate file", "find report", "find project"]):
            fp = self._extract_tool_params("filesystem.search", cmd, lower, target_device_hint)
            return IntentParseResult("filesystem.search", "filesystem.search", fp, "", lang, steps=[PlannedStep("filesystem.search", fp)])
        if any(k in lower for k in ["write a script", "write python", "write an email", "draft an email", "write a summary", "draft a summary"]):
            dp = self._extract_tool_params("assistant.write_draft", cmd, lower, target_device_hint)
            return IntentParseResult("assistant.write_draft", "assistant.write_draft", dp, "", lang, steps=[PlannedStep("assistant.write_draft", dp)])

        # Conversational remarks bypass semantic tool trigger
        is_chitchat = any(k in lower for k in ("how are you", "who are you", "what can you do", "thank you", "thanks", "right back", "be back", "good morning", "good evening", "tired", "stressed")) or lower.strip(" .!?") in ("good", "nice", "cool", "okay", "ok", "fine", "great", "good lord", "hello", "hi", "hey")

        # Semantic Capability Retrieval over EVERY registered tool (extensible to any newly added capability!)
        if registry is not None and not is_chitchat:
            ranked = registry.retrieve(cmd, top_k=3)
            if ranked:
                best_tool, score = ranked[0]
                if score >= 0.55 and best_tool.name not in ("web.research", "windows.app_control"):
                    params = self._extract_tool_params(best_tool.name, cmd, lower, target_device_hint)
                    return IntentParseResult(
                        best_tool.name,
                        best_tool.name,
                        params,
                        "",
                        lang,
                        target_hint=target_device_hint,
                        steps=[PlannedStep(best_tool.name, params)],
                    )

        # Explicit live web lookup vs natural human conversation (do not send casual human chat to web scraper)
        explicit_web = any(
            lower.startswith(p) or f" {p}" in lower
            for p in ("search ", "look up ", "google ", "latest ", "news ", "weather ", "stock price", "score of ", "who is ", "what is the capital", "what is the population", "define ")
        )
        if explicit_web:
            return IntentParseResult("assistant.general", "web.research", {"query": cmd}, "", lang, use_llm_fallback=True, steps=[PlannedStep("web.research", {"query": cmd})])

        return IntentParseResult("assistant.general", None, {"raw_command": cmd}, "", lang, use_llm_fallback=True)

    def parse_command(
        self,
        raw_text: str,
        *,
        context: dict[str, Any] | None = None,
        wake_words: list[str] | None = None,
        display_name: str = "",
        registry: Any | None = None,
    ) -> IntentParseResult:
        ctx = context or {}
        cmd = strip_wake_word(raw_text, wake_words)
        lower = cmd.lower().strip()
        lang = detect_language(cmd or raw_text)

        if not lower:
            return IntentParseResult(
                intent="wake_ack",
                tool_name=None,
                params={},
                response_text=self._dynamic_wake_response(display_name=display_name, context=ctx, lang=lang),
                language=lang,
                control_action="listen",
            )

        target_device_hint: str | None = None
        phone_suffix = re.search(r"\s+(?:on|in)\s+(?:my\s+)?(?:phone|mobile|android)\s*[.!?]*$", cmd, re.IGNORECASE)
        if phone_suffix:
            target_device_hint = "android"
            cmd = cmd[:phone_suffix.start()].strip()

        clauses = self._split_compound_clauses(cmd)
        if len(clauses) == 1:
            return self._parse_single_clause(
                clauses[0],
                ctx=ctx,
                lang=lang,
                display_name=display_name,
                registry=registry,
                target_device_hint=target_device_hint,
            )

        # Multi-step dynamic composition across clauses with dependency links
        steps: list[PlannedStep] = []
        first_res: IntentParseResult | None = None
        for idx, cl in enumerate(clauses):
            res = self._parse_single_clause(
                cl,
                ctx=ctx,
                lang=lang,
                display_name=display_name,
                registry=registry,
                target_device_hint=target_device_hint,
            )
            if first_res is None:
                first_res = res
            if res.tool_name:
                deps = [len(steps) - 1] if steps else []
                steps.append(PlannedStep(res.tool_name, res.params, depends_on=deps))

        if steps and first_res is not None:
            return IntentParseResult(
                intent="workflow.composed" if len(steps) > 1 else first_res.intent,
                tool_name=steps[0].tool_name,
                params=steps[0].params,
                response_text="",
                language=lang,
                target_hint=target_device_hint,
                steps=steps,
            )

        return self._parse_single_clause(cmd, ctx=ctx, lang=lang, display_name=display_name, registry=registry, target_device_hint=target_device_hint)

    async def plan_request(
        self,
        raw_text: str,
        *,
        context: dict[str, Any] | None = None,
        memory_items: list[dict[str, Any]] | None = None,
        history: list[dict[str, str]] | None = None,
        registry: Any | None = None,
        wake_words: list[str] | None = None,
        prefs: dict[str, Any] | None = None,
    ) -> IntentParseResult:
        """
        Full dynamic planning pipeline:
        Semantic retrieval (top-K) -> structured multi-step planner -> schema-validated fallback.
        """
        prefs = prefs or {}
        display_name = str(prefs.get("display_name") or "")
        parsed = self.parse_command(
            raw_text,
            context=context,
            wake_words=wake_words,
            display_name=display_name,
            registry=registry,
        )

        # If deterministic/semantic match resolved concrete tool steps, or control action, run directly
        if parsed.control_action or parsed.needs_clarification or parsed.steps or parsed.tool_name is not None:
            return parsed

        # Pure conversational or novel phrasing: separate internal tool selection from clean conversational generation
        cmd = strip_wake_word(raw_text, wake_words)
        candidates = registry.retrieve(cmd, top_k=4) if registry is not None else []
        top_score = candidates[0][1] if candidates else 0.0
        mem_txt = ", ".join(f"{m['key']}={m['value']}" for m in (memory_items or [])[:6])
        style = str(prefs.get("communication_style", "natural"))

        # Stage 1 (internal only): classify whether a concrete tool fits — NEVER returned directly to the user!
        if candidates and top_score >= 0.42:
            tool_summaries = [
                {"name": t.name, "description": t.description[:120], "params": list((t.input_schema.get("properties") or {}).keys())}
                for t, _ in candidates[:3]
            ]
            cls_sys = (
                "You are an internal action router. Return ONLY strict JSON: "
                "{\"tool\": \"<exact_tool_name_or_none>\", \"params\": {...}}. Never include prose or explanations."
            )
            cls_prompt = f"Command: {cmd}\nTools: {json.dumps(tool_summaries)}"
            cls_out = await self.generate_llm_reply(cls_prompt, system_prompt=cls_sys, max_tokens=110)
            if cls_out and registry is not None:
                m_json = re.search(r"\{.*\}", cls_out, flags=re.DOTALL)
                if m_json:
                    try:
                        data = json.loads(m_json.group(0))
                        tname = str(data.get("tool", "")).strip()
                        if tname and tname.lower() != "none" and registry.get(tname):
                            tparams = data.get("params") if isinstance(data.get("params"), dict) else {}
                            if not tparams:
                                tparams = self._extract_tool_params(tname, cmd, cmd.lower(), parsed.target_hint)
                            return IntentParseResult(tname, tname, tparams, "", parsed.language, steps=[PlannedStep(tname, tparams)])
                    except Exception:
                        pass

        # Stage 2 (clean user-facing voice/chat reply — zero internal tool schemas in prompt!)
        chat_sys = (
            "You are MONDAY, a calm, capable personal desktop AI assistant speaking naturally with "
            f"{display_name or 'the user'}. Style: {style}. Known preferences: [{mem_txt or 'none'}]. "
            "Respond concisely in 1-2 natural spoken sentences matching the user's language (English/Hindi/Hinglish). "
            "Never mention internal tools, JSON schemas, capability lists, or pretend to execute an action you did not run."
        )
        llm_out = await self.generate_llm_reply(cmd, history=history, system_prompt=chat_sys, max_tokens=150)
        safe_out = sanitize_user_reply(llm_out or "")
        if safe_out:
            return IntentParseResult("assistant.llm", None, {"raw_command": cmd}, safe_out, parsed.language)

        return parsed

    async def compose_dynamic_reply(
        self,
        *,
        user_text: str,
        outcome_facts: dict[str, Any],
        language: str = "en",
        style: str = "natural",
        recent_replies: list[str] | None = None,
        display_name: str = "",
    ) -> str:
        """
        Generate natural spoken feedback grounded strictly in verified outcome facts
        and avoiding repetitive phrasing across recent turns.
        """
        # Keep concise direct phrasing for rapid local commands while allowing LLM enrichment if already hot
        facts_json = json.dumps(outcome_facts, ensure_ascii=False, default=str)[:900]
        if self.local_llm.is_ready or os.getenv("GEMINI_API_KEY") or os.getenv("ANTHROPIC_API_KEY") or os.getenv("OPENAI_API_KEY"):
            avoid = " | ".join((recent_replies or [])[-3:])
            sys_p = (
                "You are MONDAY. Summarize ONLY the verified execution outcome facts naturally in 1-2 short spoken sentences. "
                f"Style: {style}. Language: {language}. Never invent file paths, numbers, or actions not in the facts. "
                f"Avoid repeating phrasing from recent replies: [{avoid}]."
            )
            gen = await self.generate_llm_reply(f"User asked: {user_text}\nVerified outcome: {facts_json}", system_prompt=sys_p, max_tokens=120)
            if gen and not gen.startswith("{"):
                return gen

        return ""


def params_has_slides(ctx: dict[str, Any]) -> bool:
    return bool((ctx.get("last_params") or {}).get("slide_count"))
