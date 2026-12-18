from __future__ import annotations

import os
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
os.environ.setdefault("UNSLOTH_LORA_BASE_INT8_FROM_4BIT", "0")

import json
import random
import shutil
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import unsloth  # noqa: F401
from unsloth import FastLanguageModel
import torch
from trl import SFTConfig, SFTTrainer

from train_eval_unsloth import build_messages, make_hf_dataset, score_prediction


TARGET_FULL_CATS = {"cancel_or_impossible", "shutdown_restart", "bluetooth", "music", "camera", "email"}


def build_eval_slice(test_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Use 100% of target fixed/weak categories + stratified sample of followup & remaining categories
    so every category is checked for forgetting while keeping 6 GB laptop VRAM strictly un-paged.
    """
    by_cat: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in test_rows:
        by_cat[r["category"]].append(r)

    rng = random.Random(42)
    selected: list[dict[str, Any]] = []
    for cat in sorted(by_cat.keys()):
        items = list(by_cat[cat])
        if cat in TARGET_FULL_CATS:
            selected.extend(items)
        elif cat == "followup":
            selected.extend(rng.sample(items, min(60, len(items))))
        else:
            selected.extend(rng.sample(items, min(8, len(items))))

    # Sort shortest-to-longest prompt to minimize padding & stay strictly < 4.2 GB VRAM
    selected.sort(key=lambda r: len(r.get("user", "")) + sum(len(m.get("content", "")) for m in r.get("history") or []))
    return selected


def fast_eval_slice(
    model: Any,
    tokenizer: Any,
    rows: list[dict[str, Any]],
    *,
    batch_size: int = 8,
    max_new_tokens: int = 88,
    tag: str = "eval",
) -> dict[str, Any]:
    FastLanguageModel.for_inference(model)
    if getattr(model, "generation_config", None) is not None:
        model.generation_config.max_length = None
    tokenizer.padding_side = "left"
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    prompts: list[str] = []
    for r in rows:
        msgs = build_messages(r, include_answer=False)
        try:
            p = tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)
        except TypeError:
            p = tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        prompts.append(p)

    t0 = time.monotonic()
    total_valid = 0
    total_td = 0
    total_strict = 0
    cat_totals: dict[str, int] = defaultdict(int)
    cat_td: dict[str, int] = defaultdict(int)
    cat_strict: dict[str, int] = defaultdict(int)
    sample_failures: list[dict[str, Any]] = []

    total_batches = (len(prompts) + batch_size - 1) // batch_size
    for b_idx, start in enumerate(range(0, len(prompts), batch_size), start=1):
        batch_p = prompts[start : start + batch_size]
        batch_r = rows[start : start + batch_size]
        inputs = tokenizer(batch_p, return_tensors="pt", padding=True, truncation=True, max_length=384).to("cuda")
        with torch.inference_mode():
            out_ids = model.generate(
                **inputs,
                max_new_tokens=max_new_tokens,
                do_sample=False,
                use_cache=True,
                pad_token_id=tokenizer.pad_token_id,
                eos_token_id=tokenizer.eos_token_id,
            )
        prompt_len = inputs["input_ids"].shape[1]
        for idx, seq_ids in enumerate(out_ids):
            gen_txt = tokenizer.decode(seq_ids[prompt_len:], skip_special_tokens=True).strip()
            gold_row = batch_r[idx]
            res = score_prediction(gen_txt, gold_row["assistant_json"])
            cat = gold_row["category"]
            cat_totals[cat] += 1
            if res["valid_json"]:
                total_valid += 1
            if res["tool_device_match"]:
                total_td += 1
                cat_td[cat] += 1
            if res["strict_match"]:
                total_strict += 1
                cat_strict[cat] += 1
            elif len(sample_failures) < 12:
                sample_failures.append({
                    "id": gold_row.get("id"),
                    "category": cat,
                    "user": gold_row["user"],
                    "gold": gold_row["assistant_json"],
                    "pred_raw": gen_txt[:220],
                })
        if b_idx % 8 == 0 or b_idx == total_batches:
            torch.cuda.empty_cache()
            print(f"[{tag}] batch {b_idx}/{total_batches} ({round(time.monotonic() - t0, 1)}s)", flush=True)

    n = max(1, len(rows))
    per_cat = {
        cat: {
            "count": cat_totals[cat],
            "tool_device_acc_pct": round(100.0 * cat_td[cat] / cat_totals[cat], 1),
            "strict_acc_pct": round(100.0 * cat_strict[cat] / cat_totals[cat], 1),
        }
        for cat in sorted(cat_totals.keys())
    }
    return {
        "tag": tag,
        "evaluated": len(rows),
        "elapsed_sec": round(time.monotonic() - t0, 1),
        "valid_json_pct": round(100.0 * total_valid / n, 2),
        "tool_device_acc_pct": round(100.0 * total_td / n, 2),
        "strict_acc_pct": round(100.0 * total_strict / n, 2),
        "peak_vram_gb": round(torch.cuda.max_memory_allocated() / (1024**3), 3),
        "per_category": per_cat,
        "sample_failures": sample_failures,
    }


def main() -> None:
    ft_dir = Path(__file__).resolve().parent
    data_dir = ft_dir / "data"
    out_root = ft_dir / "outputs"
    out_root.mkdir(parents=True, exist_ok=True)

    train_rows = [json.loads(l) for l in (data_dir / "train.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    test_rows = [json.loads(l) for l in (data_dir / "test.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    eval_rows = build_eval_slice(test_rows)

    prev_adapter = out_root / "adapter_qwen3_4b"
    new_adapter = out_root / "adapter_qwen3_4b_v3"
    ckpt_dir = out_root / "ckpt_qwen3_4b_v3"
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    seq_len = 448
    torch.cuda.reset_peak_memory_stats()

    t0 = time.monotonic()
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=str(prev_adapter),
        max_seq_length=seq_len,
        dtype=None,
        load_in_4bit=True,
    )
    print(f"[4b_v3] Loaded adapter in {round(time.monotonic() - t0, 1)}s | eval_slice={len(eval_rows)} rows", flush=True)

    before_path = out_root / "v2_before_qwen3_4b.json"
    if before_path.exists():
        before_rep = json.loads(before_path.read_text(encoding="utf-8"))
        print("[4b_v3] Loaded cached BEFORE report", flush=True)
    else:
        before_rep = fast_eval_slice(model, tokenizer, eval_rows, batch_size=8, max_new_tokens=88, tag="qwen3_4b_v3_before")
        before_path.write_text(json.dumps(before_rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[4b_v3] BEFORE:", json.dumps({k: v for k, v in before_rep.items() if k not in ("per_category", "sample_failures")}, ensure_ascii=False), flush=True)

    torch.cuda.empty_cache()
    FastLanguageModel.for_training(model)
    train_ds = make_hf_dataset(train_rows, tokenizer)
    train_cfg = SFTConfig(
        output_dir=str(ckpt_dir),
        per_device_train_batch_size=2,
        gradient_accumulation_steps=8,
        warmup_steps=15,
        max_steps=200,
        learning_rate=1.2e-4,
        fp16=not torch.cuda.is_bf16_supported(),
        bf16=torch.cuda.is_bf16_supported(),
        logging_steps=20,
        optim="adamw_8bit",
        weight_decay=0.01,
        lr_scheduler_type="cosine",
        seed=77,
        dataset_text_field="text",
        max_length=seq_len,
        dataset_num_proc=1,
        report_to="none",
        save_strategy="no",
    )
    t_tr0 = time.monotonic()
    trainer = SFTTrainer(model=model, processing_class=tokenizer, train_dataset=train_ds, args=train_cfg)
    tr_out = trainer.train()
    train_sec = round(time.monotonic() - t_tr0, 1)
    train_loss = round(float(getattr(tr_out, "training_loss", 0.0)), 4)
    peak_vram = round(torch.cuda.max_memory_allocated() / (1024**3), 3)

    model.save_pretrained(str(new_adapter))
    tokenizer.save_pretrained(str(new_adapter))

    torch.cuda.empty_cache()
    after_rep = fast_eval_slice(model, tokenizer, eval_rows, batch_size=8, max_new_tokens=88, tag="qwen3_4b_v3_after")
    after_path = out_root / "v2_after_qwen3_4b.json"
    after_path.write_text(json.dumps(after_rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[4b_v3] AFTER:", json.dumps({k: v for k, v in after_rep.items() if k not in ("per_category", "sample_failures")}, ensure_ascii=False), flush=True)

    comp = {
        cat: {
            "count": stats_a["count"],
            "before_td": before_rep["per_category"].get(cat, {}).get("tool_device_acc_pct", 0.0),
            "after_td": stats_a["tool_device_acc_pct"],
            "before_strict": before_rep["per_category"].get(cat, {}).get("strict_acc_pct", 0.0),
            "after_strict": stats_a["strict_acc_pct"],
        }
        for cat, stats_a in after_rep["per_category"].items()
    }

    improved = (after_rep["strict_acc_pct"], after_rep["tool_device_acc_pct"]) >= (
        before_rep["strict_acc_pct"],
        before_rep["tool_device_acc_pct"],
    )
    if improved:
        backup_prev = out_root / "adapter_qwen3_4b_prev_backup"
        if backup_prev.exists():
            shutil.rmtree(backup_prev, ignore_errors=True)
        shutil.copytree(prev_adapter, backup_prev, dirs_exist_ok=True)
        shutil.copytree(new_adapter, prev_adapter, dirs_exist_ok=True)

    report = {
        "train_rows": len(train_rows),
        "eval_slice_rows": len(eval_rows),
        "total_test_pool": len(test_rows),
        "train_steps": 200,
        "train_sec": train_sec,
        "train_loss": train_loss,
        "peak_vram_gb": peak_vram,
        "promoted_to_adapter_qwen3_4b": improved,
        "before_overall": {k: before_rep[k] for k in ("valid_json_pct", "tool_device_acc_pct", "strict_acc_pct")},
        "after_overall": {k: after_rep[k] for k in ("valid_json_pct", "tool_device_acc_pct", "strict_acc_pct")},
        "category_comparison": comp,
    }
    comp_path = out_root / "report_qwen3_4b_v3.json"
    comp_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("V3_REPORT_SAVED", str(comp_path), "PROMOTED=", improved, flush=True)


if __name__ == "__main__":
    main()
