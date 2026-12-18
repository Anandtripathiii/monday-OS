from __future__ import annotations

import os
os.environ["UNSLOTH_LORA_BASE_INT8_FROM_4BIT"] = "0"

import json
import time
from pathlib import Path

import torch
import unsloth  # noqa: F401
from unsloth import FastLanguageModel

from train_eval_unsloth import build_messages, extract_json_object


def test_config(adapter_dir: Path, stt_device: str) -> dict[str, object]:
    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats()
    res: dict[str, object] = {"adapter": adapter_dir.name, "stt_device": stt_device, "fits_6gb": False}
    try:
        from faster_whisper import WhisperModel
    except Exception:
        WhisperModel = None

    whisper = None
    stt_vram_gb = 0.0
    if WhisperModel is not None:
        t0 = time.monotonic()
        whisper = WhisperModel("base", device=stt_device, compute_type="float16" if stt_device == "cuda" else "int8", local_files_only=True)
        res["whisper_load_sec"] = round(time.monotonic() - t0, 2)
        if stt_device == "cuda":
            stt_vram_gb = round(torch.cuda.memory_allocated() / (1024**3), 3)
    else:
        res["whisper_note"] = "faster_whisper not in venv_unsloth (estimate: base float16 ~0.35GB GPU, int8 0.0GB CPU)"

    t1 = time.monotonic()
    model, tok = FastLanguageModel.from_pretrained(
        model_name=str(adapter_dir),
        max_seq_length=384,
        dtype=None,
        load_in_4bit=True,
    )
    FastLanguageModel.for_inference(model)
    if getattr(model, "generation_config", None) is not None:
        model.generation_config.max_length = None

    msgs = build_messages({"user": "umm remind me to go to gym tomorrow at 7 am", "history": []}, include_answer=False)
    prompt = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
    inp = tok([prompt], return_tensors="pt").to("cuda")
    t2 = time.monotonic()
    with torch.inference_mode():
        out = model.generate(**inp, max_new_tokens=96, do_sample=False, use_cache=True, pad_token_id=tok.pad_token_id, eos_token_id=tok.eos_token_id)
    gen_ms = round((time.monotonic() - t2) * 1000, 1)
    peak_gb = round(torch.cuda.max_memory_allocated() / (1024**3), 3)
    decoded = tok.decode(out[0][inp["input_ids"].shape[1]:], skip_special_tokens=True)
    res.update({
        "load_sec": round(time.monotonic() - t1, 2),
        "single_infer_ms": gen_ms,
        "stt_vram_gb": stt_vram_gb,
        "peak_vram_gb": peak_gb,
        "fits_6gb": peak_gb < 5.3,
        "parsed_ok": extract_json_object(decoded) is not None,
        "output": extract_json_object(decoded),
    })
    del model, tok, whisper
    torch.cuda.empty_cache()
    return res


if __name__ == "__main__":
    root = Path(__file__).resolve().parent / "outputs"
    out = [
        test_config(root / "adapter_qwen3_4b", "cpu"),
        test_config(root / "adapter_qwen3_2b", "cpu"),
    ]
    print("COEXIST_RESULT", json.dumps(out, ensure_ascii=False, indent=2))
