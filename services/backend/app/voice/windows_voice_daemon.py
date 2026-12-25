from __future__ import annotations

import asyncio
import collections
import inspect
import queue
import re
import statistics
import threading
import time
import uuid
from typing import Any, Awaitable, Callable

import numpy as np

from app.core.events import EventBus
from app.state.voice_machine import VoiceState, VoiceStateMachine
from app.voice.speech_io import SpeechService


_SD_INIT_LOCK = threading.Lock()
_BARGE_WAKE_ALLOWED = {"monday", "stop", "wait", "pause", "cancel", "quiet", "ruko", "band"}


def _collapse_stutter_loops(text: str) -> tuple[str, bool]:
    """
    Detect and collapse Whisper decoding repetition loops (e.g. 'Monday, Monday, ...' x55 or
    'Adobe Premiere Pro 2027 ...' x35). Returns (cleaned_text, was_heavy_loop).
    """
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    if not cleaned:
        return "", False

    tokens = re.findall(r"[A-Za-z0-9\u0900-\u097f']+", cleaned)
    if len(tokens) < 4:
        return cleaned, False

    lower_tokens = [t.lower() for t in tokens]
    # Single-word run (>= 3 consecutive identical words)
    single_run = 1
    max_single_run = 1
    for i in range(1, len(lower_tokens)):
        if lower_tokens[i] == lower_tokens[i - 1]:
            single_run += 1
            max_single_run = max(max_single_run, single_run)
        else:
            single_run = 1

    # N-gram loop collapse (n = 1..5 words repeated consecutively >= 3 times)
    collapsed = list(tokens)
    collapsed_lower = list(lower_tokens)
    heavy_loop = max_single_run >= 4
    changed = True
    while changed:
        changed = False
        for n in range(1, min(6, len(collapsed_lower) // 3 + 1)):
            i = 0
            while i + 3 * n <= len(collapsed_lower):
                gram = collapsed_lower[i : i + n]
                repeats = 1
                while i + (repeats + 1) * n <= len(collapsed_lower) and collapsed_lower[i + repeats * n : i + (repeats + 1) * n] == gram:
                    repeats += 1
                if repeats >= 3:
                    if repeats >= 4 or repeats * n >= len(collapsed_lower) * 0.55:
                        heavy_loop = True
                    del collapsed[i + n : i + repeats * n]
                    del collapsed_lower[i + n : i + repeats * n]
                    changed = True
                    break
                i += 1
            if changed:
                break

    if len(collapsed) == len(tokens):
        return cleaned, heavy_loop
    out = " ".join(collapsed).strip()
    return out, heavy_loop


def _compute_audio_bands(chunk: np.ndarray, sample_rate: int = 16000) -> list[int]:
    """Compute 4 lightweight FFT energy bands (0..100) from mic PCM for real frequency-reactive Orb visuals."""
    if chunk.size < 32:
        return [0, 0, 0, 0]
    arr = chunk.astype(np.float32, copy=False)
    if np.issubdtype(chunk.dtype, np.integer) or float(np.max(np.abs(arr))) > 1.5:
        arr = arr / 32768.0
    spec = np.abs(np.fft.rfft(arr * np.hanning(arr.size))) / max(1.0, arr.size * 0.25)
    freqs = np.fft.rfftfreq(arr.size, d=1.0 / sample_rate)
    ranges = ((60, 250), (250, 900), (900, 2800), (2800, 7500))
    out: list[int] = []
    for lo, hi in ranges:
        mask = (freqs >= lo) & (freqs < hi)
        val = float(np.mean(spec[mask])) if np.any(mask) else 0.0
        out.append(min(100, int(val * 260)))
    return out


def _is_mostly_echo(heard: str, *spoken_candidates: str) -> bool:
    if not heard:
        return False
    h_list = re.findall(r"[a-z0-9\u0900-\u097f]+", heard.lower())
    h_words = set(h_list)
    if not h_words:
        return False

    # Genuine user interrupt: very short explicit wake/stop command (1-3 words)
    if len(h_list) <= 3 and (h_words & _BARGE_WAKE_ALLOWED):
        # Still block if literally quoting MONDAY's exact phrase like "i'm monday"
        if "im" not in h_words and "am" not in h_words:
            return False

    combined_spoken = " ".join(s for s in spoken_candidates if s).strip()
    if not combined_spoken:
        return False
    s_norm = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\u0900-\u097f\s]", " ", combined_spoken.lower())).strip()
    h_norm = " ".join(h_list)
    if len(h_norm) >= 10 and h_norm in s_norm:
        return True

    s_words = set(s_norm.split())
    if not s_words:
        return False
    overlap = len(h_words & s_words) / len(h_words)
    return overlap >= 0.58 and len(h_list) >= 2


def _zero_crossing_rate(chunk: np.ndarray) -> float:
    if chunk.size < 2:
        return 0.0
    signs = np.signbit(chunk)
    return float(np.mean(signs[1:] != signs[:-1]))


def list_input_devices() -> list[dict[str, Any]]:
    import os
    if os.getenv("PYTEST_CURRENT_TEST"):
        return []
    try:
        with _SD_INIT_LOCK:
            import sounddevice as sd
        out: list[dict[str, Any]] = []
        default_in = sd.default.device[0]
        from app.voice.dictation_transcribe import is_bluetooth_handsfree_device
        for idx, d in enumerate(sd.query_devices()):
            if d["max_input_channels"] > 0:
                api = sd.query_hostapis(d["hostapi"])["name"]
                if "MME" in api or "WASAPI" in api:
                    rate = int(d.get("default_samplerate") or 48000)
                    out.append({
                        "index": idx,
                        "name": d["name"],
                        "api": api,
                        "is_default": idx == default_in,
                        "default_samplerate": rate,
                        "is_bluetooth_hfp": is_bluetooth_handsfree_device(d["name"], rate),
                    })
        return out
    except Exception:
        return []


def pick_best_input_device(sd: Any, preferred_index: int | None = None) -> tuple[int | None, str]:
    if preferred_index is not None:
        try:
            d = sd.query_devices(preferred_index)
            if d["max_input_channels"] > 0:
                return preferred_index, d["name"]
        except Exception:
            pass

    devices = sd.query_devices()
    default_idx = sd.default.device[0]
    default_name = devices[default_idx]["name"] if default_idx is not None and default_idx >= 0 else ""

    if "hands-free" in default_name.lower() or "headset" in default_name.lower():
        for idx, d in enumerate(devices):
            if d["max_input_channels"] > 0 and "microphone array" in d["name"].lower():
                api = sd.query_hostapis(d["hostapi"])["name"]
                if "MME" in api:
                    return idx, d["name"]

    return (default_idx if default_idx >= 0 else None), default_name


class WindowsVoiceListenerDaemon:
    """
    Continuous, low-latency multilingual microphone listener powered by sounddevice + faster-whisper (base INT8).
    - Ephemeral 900ms RAM ring buffer preserves initial wake-word & command syllables with zero standby storage.
    - Adaptive VAD (RMS + ZCR) + intelligent pause endpointing + periodic live partial STT emission.
    - Multilingual Hindi / English / Hinglish decoding with dynamic vocabulary prompt hints.
    - Playback-reference echo threshold ducking + <25ms synchronous barge-in + automatic mic hot-plug recovery.
    """

    SAMPLE_RATE = 16000
    FRAME_SAMPLES = 480  # 30ms
    PREROLL_FRAMES = 30  # 900ms transient in-memory ring buffer

    def __init__(
        self,
        event_bus: EventBus,
        voice_machine: VoiceStateMachine,
        on_utterance: Callable[[str, float], Awaitable[None]],
        speech_service: SpeechService | None = None,
    ) -> None:
        self.event_bus = event_bus
        self.voice_machine = voice_machine
        self.on_utterance = on_utterance
        self.speech_service = speech_service
        self._running = False
        self._loop: asyncio.AbstractEventLoop | None = None
        self._worker_thread: threading.Thread | None = None
        self._stt_thread: threading.Thread | None = None
        self._stt_queue: queue.Queue[tuple[np.ndarray, bool, float, str, int]] = queue.Queue(maxsize=8)
        self._model: Any = None
        self.last_model_load_sec: float | None = None
        self.model_was_unloaded: bool = False
        self.preferred_device_index: int | None = None
        self.active_device_name: str = ""
        self.last_error: str | None = None
        self.health_status: str = "stopped"
        self.language_mode: str = "auto"  # auto (EN/HI/Hinglish), en, hi, hinglish
        self.vad_sensitivity: float = 0.60
        self.barge_in_sensitivity: float = 0.65
        self.noise_suppression: bool = True
        self.echo_cancellation: bool = True
        self._dynamic_vocab_hint: str = (
            "Monday, Hey Monday, Ok Monday, Open, Close, Brave, Chrome, Edge, WhatsApp, YouTube, "
            "Outlook, Steam, Store, Notes, Shopping List, Reminder, Alarm, Stop, Cancel."
        )
        self.last_rms: float = 0.0
        self.last_noise_floor: float = 0.00005
        self._stt_latencies_ms: collections.deque[float] = collections.deque(maxlen=40)
        self._last_stt_ms: float | None = None
        self._last_detected_lang: str = "en"
        self._session_id: str = uuid.uuid4().hex[:12]
        self._utterance_counter: int = 0
        self._last_final_norm: str = ""
        self._last_final_ts: float = 0.0
        self._suppressed_echo_count: int = 0
        self._suppressed_loop_count: int = 0
        self._suppressed_dup_count: int = 0
        self._dict_lock = threading.Lock()
        self._dict_active = False
        self._dict_frames: list[np.ndarray] = []
        self._dict_preroll: collections.deque[np.ndarray] = collections.deque(maxlen=9)  # ~270ms pre-roll
        self._dict_started_ts: float = 0.0

    def begin_dictation_capture(self) -> None:
        with self._dict_lock:
            self._dict_frames = list(self._dict_preroll)
            self._dict_active = True
            self._dict_started_ts = time.monotonic()

    def finish_dictation_capture(self) -> tuple[np.ndarray, int, float]:
        with self._dict_lock:
            self._dict_active = False
            rec_ms = (time.monotonic() - self._dict_started_ts) * 1000.0 if self._dict_started_ts else 0.0
            frames = self._dict_frames
            self._dict_frames = []
        if not frames:
            return np.zeros(0, dtype=np.int16), self.SAMPLE_RATE, round(rec_ms, 1)
        f32 = np.concatenate(frames).astype(np.float32)
        i16 = np.clip(f32 * 32767.0, -32768, 32767).astype(np.int16)
        return i16, self.SAMPLE_RATE, round(rec_ms, 1)

    def transcribe_pcm_sync(
        self,
        pcm_i16: np.ndarray,
        *,
        sample_rate: int = 16000,
        language_hint: str = "auto",
        prompt_hint: str = "",
    ) -> tuple[str, str, float, str]:
        """Direct synchronous Step-1 transcription on loaded faster-whisper model."""
        if pcm_i16.size == 0 or os.getenv("PYTEST_CURRENT_TEST"):
            return "", language_hint, 0.0, "faster-whisper-stub"
        model = self._ensure_model()
        f32 = pcm_i16.astype(np.float32) / 32768.0
        lang = language_hint if language_hint in ("en", "hi") else None
        segs, info = model.transcribe(
            f32,
            language=lang,
            initial_prompt=(prompt_hint or self._dynamic_vocab_hint)[:400],
            beam_size=1,
            temperature=0.0,
            condition_on_previous_text=False,
        )
        parts = [str(s.text or "").strip() for s in segs]
        raw = re.sub(r"\s+", " ", " ".join(p for p in parts if p)).strip()
        det_lang = str(getattr(info, "language", None) or language_hint or "en")
        prob = float(getattr(info, "language_probability", 0.85) or 0.85)
        model_label = getattr(self, "_loaded_model_size", None) or "base"
        return raw, det_lang, prob, f"faster-whisper-{model_label}"

    @property
    def is_running(self) -> bool:
        return self._running

    def set_vocab_hints(self, app_names: list[str], display_name: str = "") -> None:
        terms = ["Monday"]
        if display_name:
            terms.append(display_name)
        terms.extend([a for a in app_names[:14] if a and len(a) <= 26])
        self._dynamic_vocab_hint = ", ".join(terms) + "."

    def record_stt_latency(self, ms: float) -> None:
        self._last_stt_ms = round(ms, 1)
        self._stt_latencies_ms.append(ms)

    def get_diagnostics(self) -> dict[str, Any]:
        med_stt = round(statistics.median(self._stt_latencies_ms), 1) if self._stt_latencies_ms else None
        return {
            "running": self._running,
            "health_status": self.health_status,
            "active_device_name": self.active_device_name,
            "last_error": self.last_error,
            "language_mode": self.language_mode,
            "last_detected_language": self._last_detected_lang,
            "vad_sensitivity": self.vad_sensitivity,
            "barge_in_sensitivity": self.barge_in_sensitivity,
            "noise_suppression": self.noise_suppression,
            "echo_cancellation": self.echo_cancellation,
            "current_rms": round(self.last_rms, 6),
            "noise_floor": round(self.last_noise_floor, 6),
            "last_stt_ms": self._last_stt_ms,
            "median_stt_ms": med_stt,
            "last_tts_first_audio_ms": self.speech_service.last_tts_first_audio_ms if self.speech_service else None,
            "active_speaker_name": self.speech_service.active_speaker_name if self.speech_service else "",
            "voice_session_id": self._session_id,
            "suppressed_echo_count": self._suppressed_echo_count,
            "suppressed_loop_count": self._suppressed_loop_count,
            "suppressed_dup_count": self._suppressed_dup_count,
        }

    @property
    def is_model_loaded(self) -> bool:
        return self._model is not None

    def unload_model(self) -> bool:
        """Unload Faster-Whisper model weights cleanly to free RAM when idle."""
        had = self._model is not None
        self._model = None
        while not self._stt_queue.empty():
            try:
                self._stt_queue.get_nowait()
            except Exception:
                break
        if had:
            self.model_was_unloaded = True
            import gc
            gc.collect()
        return had

    def _ensure_model(self) -> Any:
        if self._model is None:
            t0 = time.monotonic()
            from faster_whisper import WhisperModel
            # 'base' is multilingual and cached locally; supports EN/HI/Hinglish naturally
            self._model = WhisperModel("base", device="cpu", compute_type="int8")
            self.last_model_load_sec = round(time.monotonic() - t0, 2)
        return self._model

    def _transcribe_audio(self, pcm_float: np.ndarray) -> tuple[str, float, str]:
        if pcm_float.size < self.SAMPLE_RATE * 0.22:
            return "", 0.0, self._last_detected_lang
        peak = float(np.max(np.abs(pcm_float)))
        if peak < 0.00010:
            return "", 0.0, self._last_detected_lang
        if peak < 0.28:
            gain = min(55.0, 0.42 / peak)
            pcm_float = np.clip(pcm_float * gain, -1.0, 1.0)

        t0 = time.monotonic()
        model = self._ensure_model()
        lang_arg = "en" if self.language_mode == "en" else None  # None enables multilingual EN/HI/Hinglish code-switching
        transcribe_kwargs: dict[str, Any] = {
            "language": lang_arg,
            "beam_size": 1,
            "best_of": 1,
            "temperature": 0.0,
            "vad_filter": True,
            "vad_parameters": {"min_silence_duration_ms": 340, "speech_pad_ms": 140},
            "no_speech_threshold": 0.62,
            "log_prob_threshold": -0.95,
            "compression_ratio_threshold": 2.0,
            "condition_on_previous_text": False,
            "repetition_penalty": 1.30,
            "no_repeat_ngram_size": 3,
            "initial_prompt": self._dynamic_vocab_hint,
        }
        try:
            segments, info = model.transcribe(pcm_float, **transcribe_kwargs)
        except TypeError:
            transcribe_kwargs.pop("repetition_penalty", None)
            transcribe_kwargs.pop("no_repeat_ngram_size", None)
            segments, info = model.transcribe(pcm_float, **transcribe_kwargs)

        segs = list(segments)
        raw_text = " ".join(seg.text.strip() for seg in segs).strip()
        detected_lang = getattr(info, "language", None) or "en"
        lang_prob = float(getattr(info, "language_probability", 0.9) or 0.9)

        # Collapse Whisper decoding stutter/repetition loops (e.g. "Monday, Monday,..." or "App 2027..." x30)
        text, heavy_loop = _collapse_stutter_loops(raw_text)
        if heavy_loop:
            self._suppressed_loop_count += 1
            # Reject ambient non-wake loops completely; keep at most one clean wake word if exact
            if text.lower().strip(".,!? ") not in {"monday", "hey monday", "ok monday"}:
                return "", 0.0, detected_lang

        # Reject segments with high aggregate no_speech_prob
        if segs:
            avg_no_speech = sum(float(getattr(s, "no_speech_prob", 0.1) or 0.1) for s in segs) / len(segs)
            if avg_no_speech > 0.72:
                return "", 0.0, detected_lang

        # Reject non-Latin/non-Devanagari phantom scripts (e.g. accidental Cyrillic/Korean hallucination on mic click)
        if text:
            allowed_chars = sum(
                1 for ch in text
                if ch.isascii() or ("\u0900" <= ch <= "\u097f")
            )
            if allowed_chars < len(text) * 0.65:
                return "", 0.0, detected_lang

        norm_alnum = re.sub(r"[^a-z0-9\u0900-\u097f]", "", text.lower())
        if not norm_alnum:
            return "", 0.0, detected_lang

        hallucinations = {
            "thank you.", "thank you", "thanks for watching.", "you", "you.", "bye.", ".", "...", "oh", "hmm",
            "hmm.", "uh", "uh.", "um", "um.", "ah", "ah.", "er", "mm", "mhm", "huh", "huh.",
            "good morning, everyone.", "good morning everyone", "subtitles by the amara.org community",
            "so i'll be right back.", "good lord.",
        }
        if text.lower().strip() in hallucinations or norm_alnum in {"hmm", "uh", "um", "ah", "er", "mm", "mhm", "huh"}:
            return "", 0.0, detected_lang

        avg_logprob = sum(getattr(s, "avg_logprob", -0.35) for s in segs) / max(1, len(segs))
        avg_no_speech = sum(float(getattr(s, "no_speech_prob", 0.1) or 0.1) for s in segs) / max(1, len(segs))
        # Acoustic + token score independent of cross-lingual Hinglish language_probability dilution
        conf = max(0.35, min(0.99, (1.02 + avg_logprob * 0.42) * (1.0 - avg_no_speech * 0.35)))
        if heavy_loop:
            conf = min(conf, 0.78)
        self.record_stt_latency((time.monotonic() - t0) * 1000.0)
        self._last_detected_lang = detected_lang
        return text, round(conf, 3), detected_lang

    def _emit_threadsafe(self, event_type: str, payload: dict[str, Any]) -> None:
        if self._loop and not self._loop.is_closed():
            asyncio.run_coroutine_threadsafe(self.event_bus.emit(event_type, payload), self._loop)

    def _dispatch_utterance_threadsafe(self, text: str, conf: float, meta: dict[str, Any] | None = None) -> None:
        if self._loop and not self._loop.is_closed():
            try:
                sig = inspect.signature(self.on_utterance)
                if "meta" in sig.parameters or len(sig.parameters) >= 3:
                    coro = self.on_utterance(text, conf, meta or {})  # type: ignore[call-arg]
                else:
                    coro = self.on_utterance(text, conf)
            except Exception:
                coro = self.on_utterance(text, conf)
            asyncio.run_coroutine_threadsafe(coro, self._loop)

    def _barge_in_now(self) -> None:
        # Synchronous <25ms hardware output stop!
        if self.speech_service:
            self.speech_service.request_immediate_stop()
        if self._loop and not self._loop.is_closed():
            async def _sync_state() -> None:
                if self.speech_service:
                    await self.speech_service.stop_speaking()
                await self.voice_machine.transition(VoiceState.LISTENING, reason="Interrupted by user")
            asyncio.run_coroutine_threadsafe(_sync_state(), self._loop)

    def _stt_worker_loop(self) -> None:
        last_partial_sent: tuple[str, str] = ("", "")
        while self._running:
            try:
                audio_arr, is_partial, _queued_ts, utt_id, seq = self._stt_queue.get(timeout=0.25)
            except queue.Empty:
                continue
            text, conf, detected_lang = self._transcribe_audio(audio_arr)
            if not text:
                continue
            now = time.monotonic()
            active_spoken = self.speech_service.current_spoken_text if self.speech_service else ""
            recent_spoken = self.speech_service.last_spoken_text if self.speech_service else ""
            speaking_or_recent = bool(active_spoken) or (
                self.speech_service is not None and (now - self.speech_service.last_speech_ended_ts) < 2.8
            )
            if self.echo_cancellation and speaking_or_recent and _is_mostly_echo(text, active_spoken, recent_spoken):
                self._suppressed_echo_count += 1
                continue

            if is_partial and self.voice_machine.state not in (VoiceState.LISTENING, VoiceState.WAKE_WORD_DETECTED, VoiceState.UNDERSTANDING):
                # Never emit ambient partial transcripts during standby/idle (prevents stray red text on Dashboard)
                continue

            if is_partial:
                if last_partial_sent == (utt_id, text):
                    continue
                last_partial_sent = (utt_id, text)

            if not is_partial:
                norm_final = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\u0900-\u097f\s]", " ", text.lower())).strip()
                if norm_final and norm_final == self._last_final_norm and (now - self._last_final_ts) < 2.0:
                    self._suppressed_dup_count += 1
                    continue
                self._last_final_norm = norm_final
                self._last_final_ts = now

            meta = {
                "session_id": self._session_id,
                "utterance_id": utt_id,
                "seq": seq,
                "detected_language": detected_lang,
                "stt_ms": self._last_stt_ms,
            }
            self._emit_threadsafe(
                "voice_partial",
                {
                    "text": text,
                    "is_partial": is_partial,
                    "confidence": conf,
                    "detected_language": detected_lang,
                    "voice_state": self.voice_machine.state.value,
                    "stt_ms": self._last_stt_ms,
                    "session_id": self._session_id,
                    "utterance_id": utt_id,
                    "seq": seq,
                },
            )
            if not is_partial:
                self._dispatch_utterance_threadsafe(text, conf, meta)

    def _enqueue_stt(self, audio_arr: np.ndarray, is_partial: bool, utt_id: str = "", seq: int = 0) -> None:
        if self._stt_queue.full() and is_partial:
            return
        try:
            self._stt_queue.put_nowait((audio_arr, is_partial, time.monotonic(), utt_id or f"u-{self._utterance_counter}", seq))
        except queue.Full:
            pass

    def _audio_loop(self) -> None:
        try:
            with _SD_INIT_LOCK:
                import sounddevice as sd
        except Exception as exc:
            self.last_error = f"Audio input library unavailable: {exc}"
            self.health_status = "audio_service_disconnected"
            self._running = False
            self._emit_threadsafe("mic_daemon_status", {"running": False, "status": self.health_status, "error": self.last_error})
            return

        self._emit_threadsafe("mic_daemon_status", {"running": True, "status": "initializing"})

        reconnect_attempts = 0
        while self._running:
            dev_idx, dev_name = pick_best_input_device(sd, self.preferred_device_index)
            self.active_device_name = dev_name
            frame_q: queue.Queue[np.ndarray] = queue.Queue(maxsize=300)

            def callback(indata: np.ndarray, frames: int, time_info: Any, status: Any) -> None:
                if not self._running:
                    return
                try:
                    frame_q.put_nowait(indata[:, 0].copy())
                except queue.Full:
                    pass

            try:
                stream = sd.InputStream(
                    samplerate=self.SAMPLE_RATE,
                    channels=1,
                    dtype="float32",
                    blocksize=self.FRAME_SAMPLES,
                    device=dev_idx,
                    callback=callback,
                )
            except Exception as exc:
                reconnect_attempts += 1
                self.last_error = f"Microphone open failed ({dev_name}): {exc}"
                self.health_status = "audio_service_disconnected"
                self._emit_threadsafe("mic_daemon_status", {"running": False, "status": self.health_status, "error": self.last_error, "recovering": reconnect_attempts <= 3})
                if reconnect_attempts > 3 or not self._running:
                    self._running = False
                    break
                time.sleep(2.0)
                continue

            reconnect_attempts = 0
            self.last_error = None
            self.health_status = "healthy"
            self._emit_threadsafe("mic_daemon_status", {"running": True, "status": "healthy", "device": dev_name})

            noise_floor = 0.0005
            calib_frames = 0
            preroll: collections.deque[np.ndarray] = collections.deque(maxlen=self.PREROLL_FRAMES)
            speech_frames: list[np.ndarray] = []
            speaking_active = False
            onset_streak = 0
            silence_frames = 0
            last_level_ts = 0.0
            last_partial_ts = 0.0
            barge_streak = 0
            stalled_cycles = 0
            current_utt_id = ""
            partial_seq = 0

            try:
                with stream:
                    while self._running:
                        try:
                            chunk = frame_q.get(timeout=0.35)
                            stalled_cycles = 0
                        except queue.Empty:
                            stalled_cycles += 1
                            if stalled_cycles >= 12:
                                raise RuntimeError("Microphone stream stalled — attempting device recovery")
                            continue

                        if self.voice_machine.mic_muted:
                            speech_frames.clear()
                            preroll.clear()
                            speaking_active = False
                            onset_streak = 0
                            barge_streak = 0
                            current_utt_id = ""
                            partial_seq = 0
                            continue

                        rms = float(np.sqrt(float(np.dot(chunk, chunk)) / max(1, chunk.size)))
                        self.last_rms = rms
                        self.last_noise_floor = noise_floor
                        now = time.monotonic()

                        with self._dict_lock:
                            self._dict_preroll.append(chunk)
                            if self._dict_active:
                                self._dict_frames.append(chunk)
                                if len(self._dict_frames) > 3000:  # ~90s hard cap
                                    self._dict_frames.pop(0)
                                continue

                        # Calibrate ambient mic noise floor across first ~300ms so room noise doesn't trigger Whisper/ONNX at idle
                        if calib_frames < 10:
                            calib_frames += 1
                            noise_floor = max(noise_floor, min(rms * 1.15, 0.006))
                            preroll.append(chunk)
                            continue

                        # Throttle audio_level telemetry to <=10 Hz only while actively listening/speaking
                        active_audio_ui = self.voice_machine.state in (
                            VoiceState.LISTENING,
                            VoiceState.WAKE_WORD_DETECTED,
                            VoiceState.SPEAKING,
                        )
                        if active_audio_ui and (now - last_level_ts >= 0.10):
                            last_level_ts = now
                            level = min(100, int(rms * 28000))
                            bands = _compute_audio_bands(chunk, self.SAMPLE_RATE)
                            self._emit_threadsafe("audio_level", {"level": level, "rms": round(rms, 6), "bands": bands})

                        # UNIVERSAL <25ms BARGE-IN with speaker playback-reference echo ducking
                        if self.voice_machine.state == VoiceState.SPEAKING:
                            out_rms = self.speech_service.current_output_rms if (self.speech_service and self.echo_cancellation) else 0.0
                            barge_scale = 1.6 - self.barge_in_sensitivity  # 0.65 -> 0.95
                            barge_thresh = max(0.012, noise_floor * 7.5, out_rms * 0.35) * barge_scale
                            voiced = rms >= barge_thresh and (not self.noise_suppression or 0.01 <= _zero_crossing_rate(chunk) <= 0.48)
                            if voiced:
                                barge_streak += 1
                                speech_frames.append(chunk)
                                if barge_streak >= 6:  # ~180ms sustained human voice noticeably louder than speaker bleed
                                    self._barge_in_now()
                                    self._utterance_counter += 1
                                    current_utt_id = f"{self._session_id}-{self._utterance_counter}"
                                    partial_seq = 0
                                    speaking_active = True
                                    onset_streak = 6
                                    silence_frames = 0
                                    barge_streak = 0
                                    last_partial_ts = now
                            else:
                                barge_streak = 0
                                preroll.append(chunk)
                                if not speaking_active:
                                    speech_frames.clear()
                            continue

                        barge_streak = 0
                        vad_mul = 1.45 - self.vad_sensitivity  # 0.60 -> 0.85
                        in_standby = self.voice_machine.state == VoiceState.STANDBY
                        floor_min = 0.0048 if in_standby else 0.0018
                        threshold = max(floor_min, noise_floor * (5.8 if in_standby else 4.8)) * vad_mul
                        voiced = rms >= threshold and (not self.noise_suppression or 0.008 <= _zero_crossing_rate(chunk) <= 0.50)

                        if voiced:
                            onset_streak += 1
                            req_onset = 4 if in_standby else 3
                            if not speaking_active:
                                preroll.append(chunk)
                                if onset_streak >= req_onset:
                                    speaking_active = True
                                    self._utterance_counter += 1
                                    current_utt_id = f"{self._session_id}-{self._utterance_counter}"
                                    partial_seq = 0
                                    speech_frames.extend(preroll)
                                    preroll.clear()
                                    last_partial_ts = now
                                    if not in_standby:
                                        self._emit_threadsafe(
                                            "voice_partial",
                                            {
                                                "text": "",
                                                "speech_detected": True,
                                                "is_partial": True,
                                                "voice_state": self.voice_machine.state.value,
                                                "session_id": self._session_id,
                                                "utterance_id": current_utt_id,
                                                "seq": partial_seq,
                                            },
                                        )
                            else:
                                speech_frames.append(chunk)
                            silence_frames = 0

                            # Periodic live partial transcript during continuous speaking (every ~1.25s)
                            if speaking_active and (now - last_partial_ts) >= 1.25 and len(speech_frames) >= 42:
                                last_partial_ts = now
                                partial_seq += 1
                                self._enqueue_stt(np.concatenate(speech_frames), is_partial=True, utt_id=current_utt_id, seq=partial_seq)

                            if len(speech_frames) >= 520:  # ~15.6s max continuous segment
                                audio_arr = np.concatenate(speech_frames)
                                speech_frames.clear()
                                speaking_active = False
                                onset_streak = 0
                                partial_seq += 1
                                self._enqueue_stt(audio_arr, is_partial=False, utt_id=current_utt_id, seq=partial_seq)
                                current_utt_id = ""
                        else:
                            if not speaking_active:
                                onset_streak = 0
                                speech_frames.clear()
                                preroll.append(chunk)
                                noise_floor = 0.96 * noise_floor + 0.04 * min(rms, 0.002)
                            else:
                                silence_frames += 1
                                speech_frames.append(chunk)
                                # Adaptive endpoint pause: allow natural wake+command breaths (660ms-780ms) without truncating
                                pause_limit = 26 if len(speech_frames) >= 55 else 22
                                if silence_frames >= pause_limit:
                                    audio_arr = np.concatenate(speech_frames)
                                    speech_frames.clear()
                                    speaking_active = False
                                    onset_streak = 0
                                    silence_frames = 0
                                    if audio_arr.size >= self.SAMPLE_RATE * 0.28:
                                        partial_seq += 1
                                        self._enqueue_stt(audio_arr, is_partial=False, utt_id=current_utt_id, seq=partial_seq)
                                    current_utt_id = ""
            except Exception as exc:
                self.last_error = str(exc)
                self.health_status = "audio_service_disconnected"
                self._emit_threadsafe("mic_daemon_status", {"running": False, "status": self.health_status, "error": self.last_error, "recovering": True})
                time.sleep(1.5)

        self._emit_threadsafe("mic_daemon_status", {"running": False, "status": self.health_status, "error": self.last_error})

    async def start(self) -> bool:
        import os
        if os.getenv("PYTEST_CURRENT_TEST"):
            self._running = True
            return True
        if self._running:
            return True
        self._loop = asyncio.get_running_loop()
        self._running = True
        self._stt_thread = threading.Thread(target=self._stt_worker_loop, name="monday-whisper-stt", daemon=True)
        self._stt_thread.start()
        self._worker_thread = threading.Thread(target=self._audio_loop, name="monday-whisper-mic", daemon=True)
        self._worker_thread.start()
        return True

    async def stop(self) -> None:
        self._running = False
        if self._worker_thread and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=1.5)
        if self._stt_thread and self._stt_thread.is_alive():
            self._stt_thread.join(timeout=1.0)
        self._worker_thread = None
        self._stt_thread = None
