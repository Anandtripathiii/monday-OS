from __future__ import annotations

import json
import time
import uuid
from typing import Any

import numpy as np

from app.core.cred_store import read_secret
from app.voice.dictation_cleanup import clean_dictation_text
from app.voice.dictation_format import format_dictation_text
from app.voice.dictation_transcribe import DictationTranscriber


def is_private_app(app_name: str, app_title: str, private_apps_json: str) -> bool:
    raw = (private_apps_json or "").strip()
    if not raw:
        items = ["1password", "bitwarden", "keepass", "dashlane", "lastpass"]
    else:
        try:
            parsed = json.loads(raw)
            items = parsed if isinstance(parsed, list) else ["1password", "bitwarden", "keepass", "dashlane", "lastpass"]
        except Exception:
            items = ["1password", "bitwarden", "keepass", "dashlane", "lastpass"]
    hay = f"{app_name or ''} {app_title or ''}".lower()
    return any(str(tok).lower().strip() in hay for tok in items if str(tok).strip())


class DictationPipeline:
    """
    Three-step rebuilt dictation pipeline:
    1. Transcribe (audio -> raw_text)
    2. Clean up (raw_text -> cleaned_text)
    3. Format (cleaned_text -> formatted_text for active destination app)
    4. Insert at target cursor + restore full clipboard
    """

    def __init__(self, db: Any, voice_daemon: Any = None, event_bus: Any = None) -> None:
        self.db = db
        self.event_bus = event_bus
        self.transcriber = DictationTranscriber(voice_daemon=voice_daemon)

    def run_text_steps(
        self,
        raw_text: str,
        *,
        prefs: dict[str, Any],
        app_name: str,
        app_title: str = "",
        style_override: str | None = None,
        level_override: str | None = None,
        spellings: list[tuple[str, str]] | None = None,
        phrases: list[tuple[str, str]] | None = None,
        local_llm: Any = None,
    ) -> dict[str, Any]:
        lvl = str(level_override or prefs.get("dictation_cleanup_level") or "light")
        private_blocked = bool(prefs.get("private_mode", 0)) or is_private_app(
            app_name, app_title, str(prefs.get("dictation_private_apps_json") or "")
        )
        provider = "local" if private_blocked else str(prefs.get("dictation_provider") or "local").lower()
        groq_consented = bool(prefs.get("dictation_groq_consent", 0))
        groq_key = read_secret("groq_api_key") if (provider == "groq" and groq_consented and not private_blocked) else ""

        clean_res = clean_dictation_text(
            raw_text,
            level=lvl,
            style=style_override or "casual",
            custom_spellings=spellings,
            use_cloud_llm=(provider == "groq" and groq_consented and bool(groq_key) and not private_blocked),
            groq_api_key=groq_key,
            context_hint=f"{app_name} {app_title}".strip(),
            local_llm=local_llm,
        )
        fmt_res = format_dictation_text(
            str(clean_res["cleaned"]),
            app_name=app_name,
            app_title=app_title,
            style=style_override or "casual",
            phrase_replacements=phrases,
        )
        return {
            "raw_text": raw_text,
            "cleaned_text": str(clean_res["cleaned"]),
            "formatted_text": str(fmt_res["formatted"]),
            "category": fmt_res["category"],
            "level": lvl,
            "cleanup_path": clean_res["cleanup_path"],
            "clean_ms": clean_res["clean_ms"],
            "format_ms": fmt_res["format_ms"],
            "private_blocked": private_blocked,
        }

    def run_audio_pipeline(
        self,
        pcm_i16: np.ndarray,
        *,
        sample_rate: int,
        prefs: dict[str, Any],
        app_name: str,
        app_title: str = "",
        style: str = "casual",
        spellings: list[tuple[str, str]] | None = None,
        phrases: list[tuple[str, str]] | None = None,
        vocabulary: list[str] | None = None,
        record_ms: float = 0.0,
    ) -> dict[str, Any]:
        private_blocked = bool(prefs.get("private_mode", 0)) or is_private_app(
            app_name, app_title, str(prefs.get("dictation_private_apps_json") or "")
        )
        req_provider = "local" if private_blocked else str(prefs.get("dictation_provider") or "local").lower()
        groq_consented = bool(prefs.get("dictation_groq_consent", 0))
        groq_key = read_secret("groq_api_key") if (req_provider == "groq" and groq_consented and not private_blocked) else ""

        stt = self.transcriber.transcribe_pcm(
            pcm_i16,
            sample_rate=sample_rate,
            provider=req_provider,
            groq_model=str(prefs.get("dictation_groq_model") or "whisper-large-v3-turbo"),
            groq_api_key=groq_key,
            groq_consented=groq_consented,
            private_blocked=private_blocked,
            language_hint=str(prefs.get("language") or "auto"),
            hindi_script=str(prefs.get("dictation_hindi_script") or "roman"),
            vocabulary=vocabulary,
            noise_suppression=bool(prefs.get("dictation_noise_suppression", 0)),
        )
        if stt.skipped_short or not stt.raw_text.strip():
            return {
                "skipped": True,
                "raw_text": "",
                "cleaned_text": "",
                "formatted_text": "",
                "provider_used": stt.provider_used,
                "model_used": stt.model_used,
                "private_blocked": private_blocked,
                "timings": {
                    "record_ms": round(record_ms, 1),
                    "transcribe_ms": stt.transcribe_ms,
                    "clean_ms": 0.0,
                    "format_ms": 0.0,
                    "insert_ms": 0.0,
                    "total_ms": round(record_ms + stt.transcribe_ms, 1),
                    "fallback_reason": stt.fallback_reason,
                },
            }

        steps = self.run_text_steps(
            stt.raw_text,
            prefs=prefs,
            app_name=app_name,
            app_title=app_title,
            style_override=style,
            spellings=spellings,
            phrases=phrases,
        )
        total_ms = round(stt.transcribe_ms + steps["clean_ms"] + steps["format_ms"], 1)
        return {
            "id": str(uuid.uuid4()),
            "skipped": False,
            "raw_text": stt.raw_text,
            "cleaned_text": steps["cleaned_text"],
            "formatted_text": steps["formatted_text"],
            "language": stt.language,
            "confidence": stt.confidence,
            "duration_ms": stt.duration_ms,
            "category": steps["category"],
            "level": steps["level"],
            "provider_used": stt.provider_used,
            "model_used": stt.model_used,
            "cleanup_path": steps["cleanup_path"],
            "private_blocked": private_blocked,
            "timings": {
                "record_ms": round(record_ms, 1),
                "transcribe_ms": stt.transcribe_ms,
                "clean_ms": steps["clean_ms"],
                "format_ms": steps["format_ms"],
                "insert_ms": 0.0,
                "total_ms": total_ms,
                "fallback_reason": stt.fallback_reason,
            },
        }
