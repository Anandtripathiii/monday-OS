import json
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path
import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "services" / "backend"))

from faster_whisper import WhisperModel
from app.voice.dictation_cleanup import clean_dictation_text


def synthesize_sapi_wav_16k(text: str, out_wav: Path) -> np.ndarray:
    """Synthesize clean offline spoken audio via Windows SAPI and load as 16kHz float32 PCM."""
    safe_txt = text.replace("'", " ")
    out_str = str(out_wav).replace("'", "''")
    ps = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono); "
        f"$s.SetOutputToWaveFile('{out_str}', $fmt); "
        f"$s.Speak('{safe_txt}'); "
        "$s.SetOutputToNull(); "
        "$s.Dispose();"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
    with wave.open(str(out_wav), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    return pcm


def main() -> None:
    t0 = time.monotonic()
    model = WhisperModel("base", device="cpu", compute_type="int8")
    load_ms = round((time.monotonic() - t0) * 1000.0, 1)

    samples = [
        ("gym_test", "Go to the gym at 7 AM tomorrow morning"),
        ("name_and_correction", "Hey Anand send this Tuesday, sorry, Friday please"),
        ("hinglish_mix", "Bhai mera calendar check karna for tomorrow meeting"),
    ]

    results = []
    with tempfile.TemporaryDirectory() as td:
        for tag, spoken_ref in samples:
            wav_file = Path(td) / f"{tag}.wav"
            pcm_16k = synthesize_sapi_wav_16k(spoken_ref, wav_file)
            ts = time.monotonic()
            segs, info = model.transcribe(
                pcm_16k,
                beam_size=1,
                vad_filter=True,
                initial_prompt="Monday, Anand, gym, calendar, WhatsApp, Gmail, Hinglish",
            )
            raw_hyp = " ".join(s.text.strip() for s in segs).strip()
            stt_ms = round((time.monotonic() - ts) * 1000.0, 1)
            cleaned = clean_dictation_text(
                raw_hyp,
                level="polished",
                style="casual",
                custom_spellings=[("jim", "gym"), ("anand", "Anand"), ("by", "bhai")],
            )
            results.append({
                "tag": tag,
                "reference": spoken_ref,
                "raw_whisper_base": raw_hyp,
                "cleaned_output": cleaned["cleaned"],
                "audio_dur_sec": round(len(pcm_16k) / 16000.0, 2),
                "stt_ms": stt_ms,
                "under_1500ms": stt_ms < 1500.0,
                "detected_lang": getattr(info, "language", "unknown"),
                "exact_match": raw_hyp.lower() == spoken_ref.lower(),
            })

    print(json.dumps({"whisper_load_ms": load_ms, "samples": results}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
