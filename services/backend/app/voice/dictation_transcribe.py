from __future__ import annotations

import io
import math
import os
import re
import time
import wave
from dataclasses import dataclass
from typing import Any

import httpx
import numpy as np


_DEVANAGARI_RE = re.compile(r"[\u0900-\u097f]")

# Clean phonetic Devanagari -> readable Roman Hinglish transliteration map
_DEVA_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
    "ष": "sh", "स": "s", "ह": "h",
    "क़": "q", "ख़": "kh", "ग़": "gh", "ज़": "z", "ड़": "r", "ढ़": "rh", "फ़": "f",
}
_DEVA_VOWELS = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo",
    "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au",
}
_DEVA_MATRAS = {
    "ा": "aa", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo",
    "ृ": "ri", "े": "e", "ै": "ai", "ो": "o", "ौ": "au",
    "ं": "n", "ँ": "n", "ः": "h",
}
_DEVA_VIRAMA = "्"


def devanagari_to_roman_hinglish(text: str) -> str:
    """Convert Devanagari tokens to readable Roman Hinglish while keeping ASCII words untouched."""
    if not text or not _DEVANAGARI_RE.search(text):
        return text
    out: list[str] = []
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        # Handle nukta combined characters (base + \u093c)
        if i + 1 < n and text[i + 1] == "\u093c" and (ch + "\u093c") in _DEVA_CONSONANTS:
            ch = ch + "\u093c"
            i += 1
        if ch in _DEVA_VOWELS:
            out.append(_DEVA_VOWELS[ch])
        elif ch in _DEVA_CONSONANTS:
            base = _DEVA_CONSONANTS[ch]
            nxt = text[i + 1] if i + 1 < n else ""
            if nxt == _DEVA_VIRAMA:
                out.append(base)
                i += 1
            elif nxt in _DEVA_MATRAS:
                out.append(base + _DEVA_MATRAS[nxt])
                i += 1
            else:
                # Inherent 'a' unless word-final or followed by matra/punctuation
                is_word_end = (i + 1 >= n) or (not ("\u0900" <= nxt <= "\u097f"))
                out.append(base if is_word_end else base + "a")
        elif ch in _DEVA_MATRAS:
            out.append(_DEVA_MATRAS[ch])
        elif ch == "।":
            out.append(".")
        else:
            out.append(ch)
        i += 1
    return re.sub(r"\s+", " ", "".join(out)).strip()


def is_bluetooth_handsfree_device(device_name: str, default_rate: int = 48000) -> bool:
    """Detect Bluetooth HFP/Hands-Free audio profiles that drop mic quality."""
    low = (device_name or "").lower()
    if any(tok in low for tok in ("hands-free", "hands free", "hfp", "ag audio", "bt-hfp")):
        return True
    if ("bluetooth" in low or "airpods" in low or "buds" in low or "wh-1000" in low) and default_rate <= 16000:
        return True
    return False


def pcm16_to_wav_bytes(pcm: np.ndarray, sample_rate: int = 16000) -> bytes:
    arr = np.asarray(pcm, dtype=np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(arr.tobytes())
    return buf.getvalue()


def resample_to_16k(audio_f32: np.ndarray, src_rate: int) -> np.ndarray:
    arr = np.asarray(audio_f32, dtype=np.float32).reshape(-1)
    if arr.size == 0 or src_rate == 16000 or src_rate <= 0:
        return arr
    new_len = max(1, int(round(arr.size * 16000.0 / float(src_rate))))
    xp = np.linspace(0.0, 1.0, num=arr.size, endpoint=False)
    x = np.linspace(0.0, 1.0, num=new_len, endpoint=False)
    return np.interp(x, xp, arr).astype(np.float32)


def trim_silence_and_normalize(
    pcm_i16: np.ndarray,
    sample_rate: int = 16000,
    min_speech_ms: int = 300,
    noise_suppression: bool = False,
) -> tuple[np.ndarray, int, bool]:
    """
    Trim leading/trailing silence, drop <300ms speech, and apply gentle peak normalization
    without chopping quiet word endings. Returns (processed_i16, voiced_ms, has_enough_speech).
    """
    if pcm_i16.size == 0:
        return pcm_i16, 0, False

    arr = pcm_i16.astype(np.float32) / 32768.0
    frame_len = max(160, int(sample_rate * 0.02))  # 20ms frames
    hop = frame_len
    energies: list[float] = []
    for start in range(0, arr.size, hop):
        seg = arr[start : start + frame_len]
        if seg.size == 0:
            continue
        energies.append(float(np.sqrt(np.mean(seg * seg))))

    if not energies:
        return np.zeros(0, dtype=np.int16), 0, False

    noise_floor = float(np.percentile(energies, 20)) if len(energies) >= 5 else min(energies)
    thresh = max(0.008, noise_floor * 2.2)
    voiced_indices = [idx for idx, e in enumerate(energies) if e >= thresh]
    if not voiced_indices:
        return np.zeros(0, dtype=np.int16), 0, False

    voiced_ms = int(len(voiced_indices) * 20)
    if voiced_ms < min_speech_ms:
        return np.zeros(0, dtype=np.int16), voiced_ms, False

    # Keep 120ms pre- and post-speech pad so plosives and word endings stay intact
    pad_frames = 6
    first_f = max(0, voiced_indices[0] - pad_frames)
    last_f = min(len(energies) - 1, voiced_indices[-1] + pad_frames)
    s0 = first_f * hop
    s1 = min(arr.size, (last_f + 1) * hop)
    trimmed = arr[s0:s1]

    if noise_suppression and trimmed.size > 0 and noise_floor > 0:
        # Gentle soft-knee attenuation only well below speech floor
        quiet = np.abs(trimmed) < (noise_floor * 1.4)
        trimmed = np.where(quiet, trimmed * 0.45, trimmed)

    peak = float(np.max(np.abs(trimmed))) if trimmed.size else 0.0
    if 0.005 < peak < 0.70:
        gain = min(4.0, 0.70 / peak)  # gentle normalization to ~ -3 dBFS
        trimmed = np.clip(trimmed * gain, -0.98, 0.98)

    out_i16 = np.clip(trimmed * 32767.0, -32768, 32767).astype(np.int16)
    return out_i16, voiced_ms, True


def split_audio_at_pauses(pcm_i16: np.ndarray, sample_rate: int = 16000, max_chunk_sec: float = 25.0) -> list[np.ndarray]:
    """Split long recordings into <=25s chunks cleanly at low-energy pauses."""
    max_samples = int(max_chunk_sec * sample_rate)
    if pcm_i16.size <= max_samples:
        return [pcm_i16]
    chunks: list[np.ndarray] = []
    pos = 0
    win = int(sample_rate * 0.04)
    while pos < pcm_i16.size:
        end = min(pcm_i16.size, pos + max_samples)
        if end < pcm_i16.size:
            search_start = max(pos + int(max_samples * 0.65), pos)
            best_pos = end
            best_energy = float("inf")
            for p in range(search_start, end - win, win):
                seg = pcm_i16[p : p + win].astype(np.float32)
                e = float(np.mean(seg * seg))
                if e < best_energy:
                    best_energy = e
                    best_pos = p
            end = best_pos
        chunks.append(pcm_i16[pos:end])
        pos = end
    return chunks


@dataclass
class TranscribeResult:
    raw_text: str
    language: str
    confidence: float
    duration_ms: int
    transcribe_ms: float
    provider_used: str
    model_used: str
    fallback_reason: str = ""
    skipped_short: bool = False


class DictationTranscriber:
    """Step 1: Audio -> raw text with Groq Whisper (opt-in) and Local faster-whisper fallback."""

    GROQ_STT_URL = "https://api.groq.com/openai/v1/audio/transcriptions"

    def __init__(self, voice_daemon: Any = None) -> None:
        self.voice_daemon = voice_daemon
        self._groq_cooldown_until = 0.0

    def _build_prompt_hint(self, vocabulary: list[str], hindi_script: str) -> str:
        vocab_str = ", ".join(dict.fromkeys(v.strip() for v in vocabulary if v.strip())[:40])
        if hindi_script == "roman":
            base = "Kal meeting 3 baje hai, please check Gmail and Docs cleanly."
            return f"{base} {vocab_str}".strip()
        return vocab_str

    def transcribe_pcm(
        self,
        pcm_i16: np.ndarray,
        *,
        sample_rate: int = 16000,
        provider: str = "local",
        groq_model: str = "whisper-large-v3-turbo",
        groq_api_key: str = "",
        groq_consented: bool = False,
        private_blocked: bool = False,
        language_hint: str = "auto",
        hindi_script: str = "roman",
        vocabulary: list[str] | None = None,
        noise_suppression: bool = False,
    ) -> TranscribeResult:
        t0 = time.monotonic()
        if sample_rate != 16000 and pcm_i16.size > 0:
            f32 = resample_to_16k(pcm_i16.astype(np.float32) / 32768.0, sample_rate)
            pcm_i16 = np.clip(f32 * 32767.0, -32768, 32767).astype(np.int16)
            sample_rate = 16000

        processed, voiced_ms, ok_speech = trim_silence_and_normalize(
            pcm_i16,
            sample_rate=sample_rate,
            min_speech_ms=300,
            noise_suppression=noise_suppression,
        )
        duration_ms = int((processed.size / float(sample_rate)) * 1000.0) if processed.size else voiced_ms
        if not ok_speech:
            return TranscribeResult(
                raw_text="",
                language=language_hint,
                confidence=0.0,
                duration_ms=voiced_ms,
                transcribe_ms=round((time.monotonic() - t0) * 1000.0, 1),
                provider_used="local",
                model_used="none",
                skipped_short=True,
            )

        prompt_hint = self._build_prompt_hint(vocabulary or [], hindi_script)
        lang_param = language_hint if language_hint in ("en", "hi") else None
        chunks = split_audio_at_pauses(processed, sample_rate=sample_rate, max_chunk_sec=25.0)

        fallback_reason = ""
        use_groq = (
            provider == "groq"
            and groq_consented
            and bool(groq_api_key.strip())
            and not private_blocked
            and time.monotonic() >= self._groq_cooldown_until
        )
        if use_groq:
            try:
                texts: list[str] = []
                detected_lang = language_hint
                model_name = groq_model if groq_model in ("whisper-large-v3-turbo", "whisper-large-v3") else "whisper-large-v3-turbo"
                for ch in chunks:
                    wav_bytes = pcm16_to_wav_bytes(ch, sample_rate)
                    data: dict[str, Any] = {"model": model_name, "temperature": "0", "response_format": "verbose_json"}
                    if lang_param:
                        data["language"] = lang_param
                    if prompt_hint:
                        data["prompt"] = prompt_hint
                    with httpx.Client(timeout=4.0) as client:
                        resp = client.post(
                            self.GROQ_STT_URL,
                            headers={"Authorization": f"Bearer {groq_api_key.strip()}"},
                            data=data,
                            files={"file": ("dictation.wav", wav_bytes, "audio/wav")},
                        )
                    if resp.status_code == 429:
                        retry_after = float(resp.headers.get("retry-after", "10") or 10)
                        self._groq_cooldown_until = time.monotonic() + min(120.0, retry_after)
                        raise RuntimeError("Groq rate limit (429)")
                    resp.raise_for_status()
                    payload = resp.json()
                    txt = str(payload.get("text") or "").strip()
                    if txt:
                        texts.append(txt)
                    if payload.get("language"):
                        detected_lang = str(payload["language"])

                raw_out = " ".join(texts).strip()
                if hindi_script == "roman" and _DEVANAGARI_RE.search(raw_out):
                    raw_out = devanagari_to_roman_hinglish(raw_out)
                return TranscribeResult(
                    raw_text=raw_out,
                    language=detected_lang,
                    confidence=0.92 if raw_out else 0.0,
                    duration_ms=duration_ms,
                    transcribe_ms=round((time.monotonic() - t0) * 1000.0, 1),
                    provider_used="groq",
                    model_used=model_name,
                )
            except Exception as exc:
                fallback_reason = f"Groq STT fallback ({exc.__class__.__name__}: {exc})"

        # Local faster-whisper path (default, offline-safe, fallback)
        raw_parts: list[str] = []
        detected_lang = language_hint
        conf = 0.0
        local_model_label = "faster-whisper"
        if self.voice_daemon is not None and hasattr(self.voice_daemon, "transcribe_pcm_sync"):
            for ch in chunks:
                txt, lang, c, mname = self.voice_daemon.transcribe_pcm_sync(
                    ch,
                    sample_rate=sample_rate,
                    language_hint=language_hint,
                    prompt_hint=prompt_hint,
                )
                if txt:
                    raw_parts.append(txt)
                if lang:
                    detected_lang = lang
                conf = max(conf, float(c or 0.0))
                if mname:
                    local_model_label = mname

        raw_out = " ".join(raw_parts).strip()
        if hindi_script == "roman" and _DEVANAGARI_RE.search(raw_out):
            raw_out = devanagari_to_roman_hinglish(raw_out)
        return TranscribeResult(
            raw_text=raw_out,
            language=detected_lang,
            confidence=conf,
            duration_ms=duration_ms,
            transcribe_ms=round((time.monotonic() - t0) * 1000.0, 1),
            provider_used="local",
            model_used=local_model_label,
            fallback_reason=fallback_reason,
        )
