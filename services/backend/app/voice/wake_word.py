from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any

import numpy as np

from app.state.voice_machine import VoiceStateMachine


@dataclass
class WakeProbeResult:
    rms: float
    zcr: float
    vad_speech: bool
    confidence: float
    threshold: float
    triggered: bool
    matched_phrase: str | None
    suppressed_reason: str | None


class LocalWakeWordEngine:
    """
    Privacy-first local wake-word & VAD engine.
    - Processes only transient PCM frames or local keyword transcripts in memory.
    - Never persists or uploads pre-activation ambient audio.
    - Blocks self-activation while MONDAY is speaking (echo suppression window).
    """

    def __init__(
        self,
        voice_machine: VoiceStateMachine,
        wake_word: str = "Monday",
        alternative_words: list[str] | None = None,
        sensitivity: float = 0.65,
    ) -> None:
        self.voice_machine = voice_machine
        self.wake_word = wake_word
        self.alternative_words = alternative_words or ["Hey Monday", "Ok Monday"]
        self.sensitivity = max(0.1, min(0.95, sensitivity))

    @staticmethod
    def analyze_pcm16(pcm_samples: np.ndarray) -> tuple[float, float, bool]:
        if pcm_samples.size == 0:
            return 0.0, 0.0, False
        arr = pcm_samples.astype(np.float32) / 32768.0
        rms = float(math.sqrt(float(np.mean(arr * arr))))
        # Zero-crossing rate distinguishes voiced speech from DC hum or steady fan noise
        signs = np.signbit(arr)
        zcr = float(np.mean(signs[1:] != signs[:-1])) if arr.size > 1 else 0.0
        # Typical speech RMS > 0.015 and ZCR in [0.02, 0.35]
        vad_speech = rms >= 0.015 and 0.01 <= zcr <= 0.45
        return round(rms, 5), round(zcr, 4), vad_speech

    def score_transcript_fragment(self, transcript: str, vad_speech: bool = True) -> WakeProbeResult:
        threshold = round(1.0 - self.sensitivity * 0.65, 3)  # higher sensitivity => lower threshold
        if not self.voice_machine.wake_enabled:
            return WakeProbeResult(0.0, 0.0, vad_speech, 0.0, threshold, False, None, "wake_disabled")
        if self.voice_machine.mic_muted:
            return WakeProbeResult(0.0, 0.0, vad_speech, 0.0, threshold, False, None, "mic_muted")
        if self.voice_machine.is_self_echo_suppressed:
            return WakeProbeResult(0.0, 0.0, vad_speech, 0.0, threshold, False, None, "self_echo_suppressed")
        if not vad_speech:
            return WakeProbeResult(0.0, 0.0, False, 0.0, threshold, False, None, "no_speech_vad")

        norm = re.sub(r"[^a-z0-9\s\u0900-\u097f]", "", transcript.lower()).strip()
        # Collapse immediate repeated wake words (e.g. "monday monday open brave" -> "monday open brave")
        norm = re.sub(r"\b(\w+)(?:\s+\1){2,}\b", r"\1", norm)
        candidates = [self.wake_word.lower()] + [w.lower() for w in self.alternative_words] + ["मंडे", "मन्डे", "हे मंडे"]
        for cand in candidates:
            if cand and (norm == cand or norm.startswith(cand + " ") or f" {cand} " in f" {norm} "):
                conf = 0.94 if cand == self.wake_word.lower() else 0.88
                return WakeProbeResult(
                    rms=0.05,
                    zcr=0.1,
                    vad_speech=True,
                    confidence=conf,
                    threshold=threshold,
                    triggered=conf >= threshold,
                    matched_phrase=cand,
                    suppressed_reason=None,
                )

        # Near-phonetic & fuzzy match for Whisper / Indian-English / Hinglish variations
        phonetic_variants = (
            "hey mandy", "hey mande", "a monday", "hey mon day", "he monday",
            "hi monday", "ok monday", "okay monday", "hey munda", "hey mondi",
            "mande", "mandy", "mon day", "mondai",
        )
        for var in phonetic_variants:
            if var == norm or norm.startswith(var + " ") or f" {var} " in f" {norm} ":
                conf = 0.80
                triggered = conf >= threshold
                return WakeProbeResult(
                    rms=0.05,
                    zcr=0.1,
                    vad_speech=True,
                    confidence=conf,
                    threshold=threshold,
                    triggered=triggered,
                    matched_phrase=var if triggered else None,
                    suppressed_reason=None if triggered else "below_sensitivity_threshold",
                )

        from rapidfuzz import fuzz
        first_two = " ".join(norm.split()[:2])
        fuzzy_score = max(
            fuzz.partial_ratio(self.wake_word.lower(), norm),
            fuzz.ratio(self.wake_word.lower(), first_two),
        ) / 100.0
        if fuzzy_score >= 0.80 and len(norm) >= 5:
            triggered = fuzzy_score >= threshold
            return WakeProbeResult(
                rms=0.05,
                zcr=0.1,
                vad_speech=True,
                confidence=round(fuzzy_score, 3),
                threshold=threshold,
                triggered=triggered,
                matched_phrase=self.wake_word.lower() if triggered else None,
                suppressed_reason=None if triggered else "below_sensitivity_threshold",
            )

        return WakeProbeResult(0.04, 0.09, True, 0.12, threshold, False, None, "phrase_not_matched")

    def process_pcm_frame(self, pcm_bytes: bytes, transcript_hint: str = "") -> WakeProbeResult:
        samples = np.frombuffer(pcm_bytes, dtype=np.int16) if pcm_bytes else np.array([], dtype=np.int16)
        rms, zcr, vad_speech = self.analyze_pcm16(samples)
        if transcript_hint:
            res = self.score_transcript_fragment(transcript_hint, vad_speech=vad_speech)
            res.rms = rms
            res.zcr = zcr
            return res
        threshold = round(1.0 - self.sensitivity * 0.65, 3)
        reason = None
        if not self.voice_machine.wake_enabled:
            reason = "wake_disabled"
        elif self.voice_machine.mic_muted:
            reason = "mic_muted"
        elif self.voice_machine.is_self_echo_suppressed:
            reason = "self_echo_suppressed"
        elif not vad_speech:
            reason = "ambient_noise_rejected"
        return WakeProbeResult(
            rms=rms,
            zcr=zcr,
            vad_speech=vad_speech,
            confidence=min(0.45, rms * 3.0) if vad_speech else 0.0,
            threshold=threshold,
            triggered=False,
            matched_phrase=None,
            suppressed_reason=reason,
        )

    def to_dict(self, res: WakeProbeResult) -> dict[str, Any]:
        return {
            "rms": res.rms,
            "zcr": res.zcr,
            "vad_speech": res.vad_speech,
            "confidence": res.confidence,
            "threshold": res.threshold,
            "triggered": res.triggered,
            "matched_phrase": res.matched_phrase,
            "suppressed_reason": res.suppressed_reason,
        }
