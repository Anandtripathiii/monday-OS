from __future__ import annotations

import os
os.environ["UNSLOTH_LORA_BASE_INT8_FROM_4BIT"] = "0"

import json
import sys
import time
from pathlib import Path

import torch
import unsloth  # noqa: F401
from unsloth import FastLanguageModel

from train_eval_unsloth import build_messages, extract_json_object


def main() -> None:
    adapter_arg = sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).resolve().parent / "outputs" / "adapter_qwen3_4b")
    t0 = time.monotonic()
    model, tok = FastLanguageModel.from_pretrained(
        model_name=adapter_arg,
        max_seq_length=384,
        dtype=None,
        load_in_4bit=True,
    )
    FastLanguageModel.for_inference(model)
    if getattr(model, "generation_config", None) is not None:
        model.generation_config.max_length = None

    print(json.dumps({"ready": True, "adapter": adapter_arg, "load_sec": round(time.monotonic() - t0, 2)}), flush=True)

    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            if req.get("cmd") == "quit":
                break
            msgs = build_messages(
                {"user": str(req.get("text", "")), "history": req.get("history") or []},
                include_answer=False,
            )
            prompt = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
            inp = tok([prompt], return_tensors="pt").to("cuda")
            t1 = time.monotonic()
            with torch.inference_mode():
                out = model.generate(
                    **inp,
                    max_new_tokens=110,
                    do_sample=False,
                    use_cache=True,
                    pad_token_id=tok.pad_token_id,
                    eos_token_id=tok.eos_token_id,
                )
            decoded = tok.decode(out[0][inp["input_ids"].shape[1]:], skip_special_tokens=True)
            parsed = extract_json_object(decoded)
            print(
                json.dumps(
                    {
                        "id": req.get("id"),
                        "ok": parsed is not None,
                        "parsed": parsed,
                        "raw": decoded[:300],
                        "infer_ms": round((time.monotonic() - t1) * 1000, 1),
                    },
                    ensure_ascii=False,
                ),
                flush=True,
            )
        except Exception as exc:
            print(json.dumps({"ok": False, "error": str(exc)}), flush=True)


if __name__ == "__main__":
    main()
