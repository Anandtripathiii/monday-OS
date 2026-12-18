from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("PYTHONIOENCODING", "utf-8")
os.environ.setdefault("UNSLOTH_LORA_BASE_INT8_FROM_4BIT", "0")

REPO = Path(__file__).resolve().parents[1]
FT_DIR = REPO / "fine_tuning"
sys.path.insert(0, str(REPO / "services" / "backend"))
sys.path.insert(0, str(FT_DIR))

from app.ai.tuned_router import apply_router_guardrails


def parse_command_line(line: str) -> tuple[list[dict[str, str]], str]:
    parts = [p.strip() for p in line.split("||") if p.strip()]
    if len(parts) <= 1:
        return [], parts[0]
    history = [{"role": "user", "content": p} for p in parts[:-1]]
    return history, parts[-1]


def main() -> None:
    import torch
    import unsloth  # noqa: F401
    from unsloth import FastLanguageModel
    from train_eval_unsloth import build_messages, extract_json_object

    cmd_file = Path(sys.argv[1]) if len(sys.argv) > 1 else (FT_DIR / "my_real_commands.txt")
    adapter_dir = FT_DIR / "outputs" / "adapter_qwen3_4b"
    raw_lines = [l.strip() for l in cmd_file.read_text(encoding="utf-8").splitlines() if l.strip() and not l.strip().startswith("#")]

    t0 = time.monotonic()
    model, tok = FastLanguageModel.from_pretrained(
        model_name=str(adapter_dir),
        max_seq_length=384,
        dtype=None,
        load_in_4bit=True,
    )
    FastLanguageModel.for_inference(model)
    print(f"Loaded 4B adapter from {adapter_dir} in {time.monotonic() - t0:.1f}s ({len(raw_lines)} commands)\n")

    for idx, line in enumerate(raw_lines, start=1):
        history, user_cmd = parse_command_line(line)
        msgs = build_messages({"user": user_cmd, "history": history}, include_answer=False)
        try:
            prompt = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)
        except TypeError:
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
        raw_decoded = tok.decode(out[0][inp["input_ids"].shape[1]:], skip_special_tokens=True).strip()
        infer_ms = round((time.monotonic() - t1) * 1000.0, 1)
        parsed = extract_json_object(raw_decoded)
        guarded = apply_router_guardrails(parsed, user_cmd, worker_responded=True)

        print(f"[{idx:02d}] CMD: {line} ({infer_ms} ms)")
        print(f"     Model JSON : {json.dumps(parsed, ensure_ascii=False)}")
        print(f"     Code Guard : confirm={guarded['confirm']} | ask={guarded['ask']} | steps={json.dumps(guarded['steps'], ensure_ascii=False)}")


if __name__ == "__main__":
    main()
