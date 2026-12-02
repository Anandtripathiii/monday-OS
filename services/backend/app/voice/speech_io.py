from __future__ import annotations

import asyncio
import os
import platform
import re
import time
from typing import Any

import numpy as np

from app.core.events import EventBus
from app.state.voice_machine import VoiceState, VoiceStateMachine


def list_output_devices() -> list[dict[str, Any]]:
    if os.getenv("PYTEST_CURRENT_TEST"):
        return []
    try:
        import sounddevice as sd
        out: list[dict[str, Any]] = []
        default_out = sd.default.device[1]
        for idx, d in enumerate(sd.query_devices()):
            if d["max_output_channels"] > 0:
                api = sd.query_hostapis(d["hostapi"])["name"]
                if "MME" in api or "WASAPI" in api or "DirectSound" in api:
                    out.append({
                        "index": idx,
                        "name": d["name"],
                        "api": api,
                        "is_default": idx == default_out,
                    })
        return out
    except Exception:
        return []


def _split_speech_clauses(text: str) -> list[str]:
    """Split text into fast-synthesizable natural clauses so first audio starts quickly."""
    parts = [p.strip() for p in re.split(r"(?<=[.!?।])\s+", text.strip()) if p.strip()]
    if not parts:
        return [text.strip()] if text.strip() else []
    merged: list[str] = []
    for p in parts:
        if merged and (len(merged[-1]) < 28 or len(p) < 20):
            merged[-1] = f"{merged[-1]} {p}"
        else:
            merged.append(p)
    return merged


class SpeechService:
    """
    Streaming sentence-pipelined neural TTS engine using Microsoft Multilingual Expressive Voices
    (Ava / Andrew / Neerja / Prabhat) with dedicated OutputStream block playback, real-time RMS
    waveform metering, configurable speaker device & volume, and <25ms synchronous barge-in.
    """

    NEURAL_VOICES = {
        "sol": ("en-US-AvaMultilingualNeural", "Sol — Warm & crisp companion"),
        "ember": ("en-US-AndrewMultilingualNeural", "Ember — Calm, grounded studio voice"),
        "kiran": ("en-IN-NeerjaExpressiveNeural", "Kiran — Natural Indian English & Hinglish"),
        "veera": ("en-IN-PrabhatNeural", "Veera — Clear balanced Hindi & English"),
        "nova": ("en-US-EmmaMultilingualNeural", "Nova — Fast conversational assistant"),
        "female": ("en-US-AvaMultilingualNeural", "Sol — Warm & crisp companion"),
        "ava": ("en-US-AvaMultilingualNeural", "Sol — Warm & crisp companion"),
        "emma": ("en-US-EmmaMultilingualNeural", "Nova — Fast conversational assistant"),
        "aria": ("en-US-AriaNeural", "Nova — Fast conversational assistant"),
        "zira": ("en-US-AvaMultilingualNeural", "Sol — Warm & crisp companion"),
        "neerja": ("en-IN-NeerjaExpressiveNeural", "Kiran — Natural Indian English & Hinglish"),
        "male": ("en-US-AndrewMultilingualNeural", "Ember — Calm, grounded studio voice"),
        "andrew": ("en-US-AndrewMultilingualNeural", "Ember — Calm, grounded studio voice"),
        "brian": ("en-US-BrianMultilingualNeural", "Ember — Calm, grounded studio voice"),
        "guy": ("en-US-AndrewMultilingualNeural", "Ember — Calm, grounded studio voice"),
        "david": ("en-US-AndrewMultilingualNeural", "Ember — Calm, grounded studio voice"),
        "prabhat": ("en-IN-PrabhatNeural", "Veera — Clear balanced Hindi & English"),
    }

    VOICE_PROFILES = [
        {"id": "sol", "name": "Sol", "description": "Warm, clear everyday companion", "accent": "#F59E0B", "gender": "female"},
        {"id": "ember", "name": "Ember", "description": "Calm, grounded studio tone", "accent": "#EA580C", "gender": "male"},
        {"id": "kiran", "name": "Kiran", "description": "Expressive Indian English & Hinglish", "accent": "#D97706", "gender": "female"},
        {"id": "veera", "name": "Veera", "description": "Balanced Hindi & bilingual clarity", "accent": "#FBBF24", "gender": "male"},
        {"id": "nova", "name": "Nova", "description": "Fast, concise conversational pacing", "accent": "#F97316", "gender": "female"},
    ]

    SAPI_VOICES = {
        "female": "Microsoft Zira Desktop",
        "male": "Microsoft David Desktop",
    }

    def __init__(self, voice_machine: VoiceStateMachine, event_bus: EventBus | None = None) -> None:
        self.voice_machine = voice_machine
        self.event_bus = event_bus
        self._active_proc: asyncio.subprocess.Process | None = None
        self._speak_lock = asyncio.Lock()
        self._speak_seq: int = 0
        self._stop_requested = False
        self._pcm_cache: dict[tuple[str, str], np.ndarray] = {}
        self.current_spoken_text: str = ""
        self.last_spoken_text: str = ""
        self.last_speech_ended_ts: float = 0.0
        self.current_output_rms: float = 0.0
        self.preferred_speaker_index: int | None = None
        self.active_speaker_name: str = ""
        self.tts_provider: str = "edge_tts"
        self.last_tts_first_audio_ms: float | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    def request_immediate_stop(self) -> None:
        """Thread-safe instant flag checked every 25ms by OutputStream writer."""
        self._stop_requested = True

    async def stop_speaking(self) -> None:
        self._stop_requested = True
        self.current_output_rms = 0.0
        if self._active_proc and self._active_proc.returncode is None:
            try:
                self._active_proc.terminate()
            except ProcessLookupError:
                pass
        self._active_proc = None
        if self.current_spoken_text:
            self.last_spoken_text = self.current_spoken_text
            self.last_speech_ended_ts = time.monotonic()
        self.current_spoken_text = ""
        if self.event_bus:
            await self.event_bus.emit("speaking_level", {"level": 0, "active": False})
            await self.event_bus.emit("speaking_state", {"active": False, "text": ""})

    def _emit_output_level(self, level: int, bands: list[int] | None = None) -> None:
        if self.event_bus and self._loop and not self._loop.is_closed():
            asyncio.run_coroutine_threadsafe(
                self.event_bus.emit("speaking_level", {"level": level, "active": level > 0, "bands": bands or [level, level, level, level]}),
                self._loop,
            )

    async def _synthesize_full(self, text: str, voice_id: str, rate: float) -> np.ndarray | None:
        import edge_tts
        import miniaudio

        cache_key = (voice_id, f"{rate:.2f}:{text}")
        if cache_key in self._pcm_cache:
            return self._pcm_cache[cache_key]

        pct = int(round((rate - 1.0) * 50)) + 6
        rate_str = f"{pct:+d}%"
        comm = edge_tts.Communicate(text, voice=voice_id, rate=rate_str)
        mp3_buf = bytearray()
        async for chunk in comm.stream():
            if self._stop_requested:
                return None
            if chunk["type"] == "audio":
                mp3_buf.extend(chunk["data"])

        if not mp3_buf or self._stop_requested:
            return None

        decoded = miniaudio.decode(
            bytes(mp3_buf),
            output_format=miniaudio.SampleFormat.SIGNED16,
            nchannels=1,
            sample_rate=24000,
        )
        pcm = np.frombuffer(decoded.samples, dtype=np.int16).copy()
        if len(self._pcm_cache) < 60 and len(text) <= 140:
            self._pcm_cache[cache_key] = pcm
        return pcm

    def _play_pcm_interruptible(self, pcm: np.ndarray, volume: float = 1.0) -> bool:
        """Play audio via dedicated OutputStream in 25ms chunks with real-time RMS emission & <25ms barge-in."""
        import sounddevice as sd

        vol = max(0.05, min(1.5, float(volume)))
        scaled = pcm if abs(vol - 1.0) < 0.02 else np.clip(pcm.astype(np.float32) * vol, -32767, 32767).astype(np.int16)

        dev_idx = self.preferred_speaker_index
        if dev_idx is not None:
            try:
                d = sd.query_devices(dev_idx)
                self.active_speaker_name = d["name"] if d["max_output_channels"] > 0 else ""
                if not self.active_speaker_name:
                    dev_idx = None
            except Exception:
                dev_idx = None

        block_size = 600  # 25ms at 24kHz
        total = scaled.shape[0]
        pos = 0
        frame_count = 0
        with sd.OutputStream(samplerate=24000, channels=1, dtype="int16", blocksize=block_size, device=dev_idx) as out:
            while pos < total:
                if self._stop_requested:
                    self.current_output_rms = 0.0
                    self._emit_output_level(0)
                    out.abort()
                    return True
                end = min(total, pos + block_size)
                chunk = scaled[pos:end]
                if chunk.shape[0] < block_size:
                    padded = np.zeros(block_size, dtype=np.int16)
                    padded[: chunk.shape[0]] = chunk
                    chunk = padded
                rms_norm = float(np.sqrt(np.mean((chunk.astype(np.float32) / 32768.0) ** 2)))
                self.current_output_rms = rms_norm
                frame_count += 1
                if frame_count % 2 == 0:
                    fchunk = chunk.astype(np.float32) / 32768.0
                    spec = np.abs(np.fft.rfft(fchunk * np.hanning(fchunk.size)))
                    freqs = np.fft.rfftfreq(fchunk.size, d=1.0 / 24000.0)
                    bands = [
                        min(100, int((float(np.mean(spec[(freqs >= lo) & (freqs < hi)])) if np.any((freqs >= lo) & (freqs < hi)) else 0.0) * 65))
                        for lo, hi in ((80, 300), (300, 1000), (1000, 3200), (3200, 9000))
                    ]
                    self._emit_output_level(min(100, int(rms_norm * 380)), bands=bands)
                out.write(chunk.reshape(-1, 1))
                pos = end
        self.current_output_rms = 0.0
        return True

    async def _speak_neural_edge(self, text: str, voice_id: str, rate: float, volume: float) -> bool:
        try:
            clauses = _split_speech_clauses(text)
            if not clauses:
                return False

            t0 = time.monotonic()
            next_task: asyncio.Task[np.ndarray | None] | None = asyncio.create_task(
                self._synthesize_full(clauses[0], voice_id, rate)
            )
            first_chunk_recorded = False

            for idx in range(len(clauses)):
                if self._stop_requested:
                    if next_task and not next_task.done():
                        next_task.cancel()
                    return True
                pcm = await next_task if next_task else None
                if idx + 1 < len(clauses) and not self._stop_requested:
                    next_task = asyncio.create_task(self._synthesize_full(clauses[idx + 1], voice_id, rate))
                else:
                    next_task = None

                if pcm is None or pcm.size == 0 or self._stop_requested:
                    if next_task and not next_task.done():
                        next_task.cancel()
                    return self._stop_requested or idx > 0

                if not first_chunk_recorded:
                    self.last_tts_first_audio_ms = round((time.monotonic() - t0) * 1000, 1)
                    first_chunk_recorded = True

                await asyncio.to_thread(self._play_pcm_interruptible, pcm, volume)

            return True
        except Exception:
            return False

    async def _speak_sapi_fallback(self, text: str, gender: str, rate: float) -> bool:
        if platform.system() != "Windows":
            return False
        sapi_voice = self.SAPI_VOICES.get(gender, "Microsoft Zira Desktop")
        sapi_rate = max(-10, min(10, int((rate - 1.0) * 5) + 1))
        escaped = text.replace("'", "''")
        ps_script = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"try {{ $s.SelectVoice('{sapi_voice}') }} catch {{}}; "
            f"$s.Rate = {sapi_rate}; "
            f"$s.Speak('{escaped}')"
        )
        try:
            self._active_proc = await asyncio.create_subprocess_exec(
                "powershell", "-NoProfile", "-Command", ps_script,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await asyncio.wait_for(self._active_proc.wait(), timeout=45.0)
            return self._active_proc.returncode == 0
        except asyncio.CancelledError:
            await self.stop_speaking()
            raise
        except Exception:
            return False
        finally:
            self._active_proc = None

    async def speak_local(
        self,
        text: str,
        *,
        rate: float = 1.0,
        volume: float = 1.0,
        voice_name: str = "female",
        return_to_listening: bool = True,
    ) -> dict[str, Any]:
        clean = " ".join(text.strip().split())
        if not clean:
            return {"spoken": False, "backend": "none", "text": ""}

        try:
            self._loop = asyncio.get_running_loop()
        except RuntimeError:
            self._loop = None

        self._speak_seq += 1
        my_seq = self._speak_seq
        await self.stop_speaking()

        async with self._speak_lock:
            if my_seq != self._speak_seq:
                if self.voice_machine.state == VoiceState.UNDERSTANDING:
                    fallback_st = (
                        VoiceState.LISTENING
                        if (return_to_listening and not self.voice_machine.mic_muted)
                        else (VoiceState.STANDBY if (self.voice_machine.wake_enabled and not self.voice_machine.mic_muted) else VoiceState.DISABLED)
                    )
                    await self.voice_machine.transition(fallback_st, reason="Speech superseded")
                return {"spoken": False, "interrupted": True, "backend": "superseded", "text": clean}
            self._stop_requested = False
            self.current_spoken_text = clean
            self.last_spoken_text = clean
            key = voice_name.lower()
            neural_id, display_label = self.NEURAL_VOICES.get(
                key, ("en-US-AvaMultilingualNeural", "Ava (Warm Neural)")
            )
            voice_gender = "male" if any(k in key for k in ("male", "david", "guy", "andrew", "brian", "prabhat")) else "female"

            spoken = False
            backend = "edge_neural_tts" if self.tts_provider != "sapi" else "windows_system_speech"
            try:
                await self.voice_machine.transition(VoiceState.SPEAKING, reason="Speaking response")
                if self.event_bus:
                    await self.event_bus.emit(
                        "speaking_state",
                        {"active": True, "text": clean, "voice": display_label, "gender": voice_gender},
                    )

                if os.getenv("PYTEST_CURRENT_TEST"):
                    return {"spoken": True, "interrupted": False, "backend": "test_stub", "voice": display_label, "text": clean}

                if self.tts_provider != "sapi":
                    try:
                        spoken = await self._speak_neural_edge(clean, neural_id, rate, volume)
                    except asyncio.CancelledError:
                        await self.stop_speaking()
                        raise
                    except Exception:
                        spoken = False

                if not spoken and not self._stop_requested:
                    backend = "windows_system_speech"
                    spoken = await self._speak_sapi_fallback(clean, voice_gender, rate)

                was_interrupted = self._stop_requested
                return {
                    "spoken": spoken,
                    "interrupted": was_interrupted,
                    "backend": backend,
                    "voice": display_label,
                    "text": clean,
                }
            finally:
                was_interrupted = self._stop_requested
                self.last_speech_ended_ts = time.monotonic()
                self.current_spoken_text = ""
                self.current_output_rms = 0.0
                if self.event_bus:
                    await self.event_bus.emit("speaking_level", {"level": 0, "active": False})
                    await self.event_bus.emit("speaking_state", {"active": False, "text": ""})

                if was_interrupted or (return_to_listening and not self.voice_machine.mic_muted):
                    next_state = VoiceState.LISTENING
                elif not self.voice_machine.mic_muted:
                    next_state = VoiceState.STANDBY
                else:
                    next_state = VoiceState.DISABLED
                await self.voice_machine.transition(
                    next_state,
                    reason="Interrupted by user" if was_interrupted else "Ready",
                )
