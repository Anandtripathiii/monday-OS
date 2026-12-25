from __future__ import annotations

import json
import os
import subprocess
import time
import wave
from pathlib import Path

import numpy as np
import pytest

from app.db.database import Database
from app.voice.dictation_cleanup import clean_dictation_text
from app.voice.dictation_format import format_dictation_text
from app.voice.dictation_pipeline import DictationPipeline
from app.voice.dictation_transcribe import DictationTranscriber


REPO_ROOT = Path(__file__).resolve().parents[4]
PROOF_DIR = REPO_ROOT / "docs" / "proof" / "error4" / "dictation"


def _synthesize_wav_sapi(text: str, out_wav: Path) -> bool:
    """Generate a real spoken 16kHz mono PCM WAV via Windows SAPI for offline fixture benchmarking."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    ps = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono); "
        f"$s.SetOutputToWaveFile('{str(out_wav).replace(chr(39), chr(39)*2)}', $fmt); "
        f"$s.Speak('{text.replace(chr(39), chr(39)*2)}'); "
        "$s.SetOutputToNull(); $s.Dispose()"
    )
    res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=20)
    return res.returncode == 0 and out_wav.exists() and out_wav.stat().st_size > 100


def _read_wav_pcm16(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate()
        frames = wf.readframes(wf.getnframes())
    return np.frombuffer(frames, dtype=np.int16), sr


def _word_error_rate(expected: str, actual: str) -> float:
    import re
    ref = re.findall(r"[\w']+", expected.lower())
    hyp = re.findall(r"[\w']+", actual.lower())
    if not ref:
        return 0.0 if not hyp else 1.0
    dp = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        prev = dp[0]
        dp[0] = i
        for j, h in enumerate(hyp, 1):
            cur = dp[j]
            dp[j] = prev if r == h else 1 + min(prev, dp[j], dp[j - 1])
            prev = cur
    return round(dp[-1] / len(ref), 4)


def test_c9_pipeline_stages_privacy_and_clipboard(tmp_path: Path):
    # 1. Step 2 (Light) and Step 3 (Format) latency & correctness
    t2 = time.monotonic()
    c = clean_dictation_text("umm Tuesday, sorry, Friday send my link pls", level="light")
    step2_ms = (time.monotonic() - t2) * 1000.0
    assert "Friday" in c["cleaned"]
    assert "Tuesday" not in c["cleaned"]
    assert step2_ms < 25.0

    t3 = time.monotonic()
    f = format_dictation_text(c["cleaned"], app_name="Gmail")
    step3_ms = (time.monotonic() - t3) * 1000.0
    assert step3_ms < 25.0
    assert f["formatted"].endswith(".")

    # 2. Private App forces local even if groq consented
    db = Database(tmp_path / "c9_test.db")
    pipe = DictationPipeline(db)
    res = pipe.run_text_steps(
        "umm open password manager",
        prefs={"dictation_provider": "groq", "dictation_groq_consent": 1, "dictation_cleanup_level": "light"},
        app_name="1Password",
        app_title="1Password Vault",
    )
    assert res["private_blocked"] is True
    assert res["cleanup_path"] != "cloud"

    # 3. Short clip (<300ms) skipped cleanly
    tr = DictationTranscriber()
    short_pcm = np.zeros(1600, dtype=np.int16)  # 100ms
    s_res = tr.transcribe_pcm(short_pcm, sample_rate=16000)
    assert s_res.skipped_short is True
    assert s_res.raw_text == ""


def test_c9_local_whisper_real_audio_benchmark():
    try:
        from faster_whisper import WhisperModel
        import ctranslate2
    except Exception:
        pytest.skip("faster_whisper not installed in this Python environment")

    hf_cache = Path.home() / ".cache" / "huggingface" / "hub"
    has_base = (hf_cache / "models--Systran--faster-whisper-base").exists()
    has_tiny = (hf_cache / "models--Systran--faster-whisper-tiny.en").exists()
    if not (has_base or has_tiny):
        pytest.skip("No local faster-whisper model cached on disk")

    model_name = "base" if has_base else "tiny.en"
    cuda_status = "not_available"
    device = "cpu"
    compute_type = "int8"
    if ctranslate2.get_cuda_device_count() > 0:
        try:
            _gpu_m = WhisperModel(model_name, device="cuda", compute_type="float16", local_files_only=True)
            list(_gpu_m.transcribe(np.zeros(16000, dtype=np.float32), beam_size=1)[0])
            device = "cuda"
            compute_type = "float16"
            cuda_status = "ok"
        except Exception as exc:
            cuda_status = f"fallback_to_cpu: {exc}"

    t_load0 = time.monotonic()
    model = WhisperModel(model_name, device=device, compute_type=compute_type, local_files_only=True)
    load_ms = round((time.monotonic() - t_load0) * 1000.0, 1)

    samples = [
        ("en_01", "Open Gmail and send the report before 3 PM."),
        ("en_02", "Set a reminder for Friday at 10 AM."),
        ("en_03", "Calculate 15 percent of 2400."),
    ]
    results = []
    for sid, expected in samples:
        wav_path = PROOF_DIR / f"{sid}.wav"
        if not wav_path.exists():
            ok = _synthesize_wav_sapi(expected, wav_path)
            if not ok:
                pytest.skip("Windows SAPI synthesis unavailable")

        pcm, sr = _read_wav_pcm16(wav_path)
        audio_f32 = pcm.astype(np.float32) / 32768.0

        t1 = time.monotonic()
        segs, info = model.transcribe(audio_f32, beam_size=1, vad_filter=True)
        raw_text = " ".join(s.text.strip() for s in segs if s.text).strip()
        step1_ms = round((time.monotonic() - t1) * 1000.0, 1)

        t2 = time.monotonic()
        cleaned = clean_dictation_text(raw_text, level="light")["cleaned"]
        step2_ms = round((time.monotonic() - t2) * 1000.0, 2)

        t3 = time.monotonic()
        formatted = format_dictation_text(cleaned, app_name="Notepad")["formatted"]
        step3_ms = round((time.monotonic() - t3) * 1000.0, 2)

        wer = _word_error_rate(expected, formatted)
        results.append({
            "id": sid,
            "expected": expected,
            "raw": raw_text,
            "final": formatted,
            "wer": wer,
            "step1_ms": step1_ms,
            "step2_ms": step2_ms,
            "step3_ms": step3_ms,
            "total_ms": round(step1_ms + step2_ms + step3_ms, 1),
        })

    # Warm-run averages (exclude cold first-run JIT/cuBLAS warmup if >1 sample)
    warm = results[1:] if len(results) > 1 else results
    avg_step1 = round(sum(r["step1_ms"] for r in warm) / len(warm), 1)
    avg_total = round(sum(r["total_ms"] for r in warm) / len(warm), 1)
    avg_wer = round(sum(r["wer"] for r in results) / len(results), 4)

    report = {
        "model": f"faster-whisper-{model_name}",
        "device": device,
        "compute_type": compute_type,
        "cuda_status": cuda_status,
        "model_load_ms": load_ms,
        "warm_avg_step1_ms": avg_step1,
        "warm_avg_total_ms": avg_total,
        "avg_wer": avg_wer,
        "samples": results,
    }
    PROOF_DIR.mkdir(parents=True, exist_ok=True)
    (PROOF_DIR / "c9_benchmark_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    assert all(r["raw"] for r in results)
    assert avg_wer < 0.45
