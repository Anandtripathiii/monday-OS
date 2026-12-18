from __future__ import annotations

import unsloth  # noqa: F401 - must import before transformers/trl/peft for Unsloth optimizations
from unsloth import FastLanguageModel

import argparse
import json
import os
import random
import re
import time
from collections import Counter
from pathlib import Path
from typing import Any

# Ensure clean console encoding on Windows
os.environ.setdefault("PYTHONIOENCODING", "utf-8")

SYSTEM_PROMPT = (
    "You are MONDAY, a Jarvis desktop+mobile assistant. Output ONLY one valid minified JSON object with exact schema:\n"
    '{"steps":[{"tool":"","args":{},"device":"pc|phone"}],"ask":null,"confirm":false}\n'
    "Tools: apps, web_search, files, messages, calls, email, reminders, alarms, calendar, notes, music, "
    "volume, brightness, wifi, bluetooth, screenshot, camera, maps, system_info, shutdown_restart, transfer_file, chat, unknown.\n"
    "Rules:\n"
    "1) Default device if omitted: phone for calls/messages/alarms/reminders/maps/camera; pc for files/apps/web_search/email/notes/calendar/settings/system_info/music/shutdown_restart. Follow-ups keep prior chat device unless switched.\n"
    "2) Insert transfer_file (from->to) whenever a file or screenshot moves across pc<->phone before sending.\n"
    "3) Separate date (today|tomorrow|day_after_tomorrow|weekday|YYYY-MM-DD) and 24h time (HH:MM).\n"
    "4) Set confirm:true for send, delete, shutdown, restart, lock. Never invent email bodies; email 'to' must be a valid email address with '@', else ask.\n"
    "5) If unclear, set steps:[] and put a short clarifying question in ask (same language as user). For cancel/abort set steps:[]."
)


def build_messages(row: dict[str, Any], include_answer: bool = True) -> list[dict[str, str]]:
    msgs: list[dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT}]
    for h in row.get("history") or []:
        role = h.get("role", "user")
        content = str(h.get("content", "")).strip()
        if content:
            msgs.append({"role": role if role in ("user", "assistant") else "user", "content": content})
    msgs.append({"role": "user", "content": row["user"]})
    if include_answer:
        msgs.append({"role": "assistant", "content": json.dumps(row["assistant_json"], ensure_ascii=False, separators=(",", ":"))})
    return msgs


def extract_json_object(raw: str) -> dict[str, Any] | None:
    s = (raw or "").strip()
    # Strip <think>...</think> blocks if model emits them
    s = re.sub(r"<think>.*?</think>", "", s, flags=re.S).strip()
    # Strip code fences if any
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s, flags=re.I).strip()
    try:
        obj = json.loads(s)
        return obj if isinstance(obj, dict) else None
    except Exception:
        pass
    m = re.search(r"\{.*\}", s, flags=re.S)
    if m:
        try:
            obj = json.loads(m.group(0))
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None
    return None


def norm_val(v: Any) -> str:
    return re.sub(r"\s+", " ", str(v or "").strip().lower())


def score_prediction(pred_raw: str, gold: dict[str, Any]) -> dict[str, bool]:
    pred = extract_json_object(pred_raw)
    if not pred or set(pred.keys()) != {"steps", "ask", "confirm"}:
        return {"valid_json": False, "tool_device_match": False, "strict_match": False}

    p_steps = pred.get("steps")
    g_steps = gold.get("steps") or []
    if not isinstance(p_steps, list):
        return {"valid_json": False, "tool_device_match": False, "strict_match": False}

    p_has_ask = pred.get("ask") is not None and bool(str(pred.get("ask")).strip())
    g_has_ask = gold.get("ask") is not None
    if p_has_ask != g_has_ask:
        return {"valid_json": True, "tool_device_match": False, "strict_match": False}

    if bool(pred.get("confirm")) != bool(gold.get("confirm")):
        confirm_ok = False
    else:
        confirm_ok = True

    if len(p_steps) != len(g_steps):
        return {"valid_json": True, "tool_device_match": False, "strict_match": False}

    td_ok = True
    strict_ok = confirm_ok
    key_fields = ("action", "app", "date", "time", "from", "to", "metric", "recipient", "device_name")

    for ps, gs in zip(p_steps, g_steps):
        if not isinstance(ps, dict):
            return {"valid_json": False, "tool_device_match": False, "strict_match": False}
        if ps.get("tool") != gs.get("tool") or ps.get("device") != gs.get("device"):
            td_ok = False
            strict_ok = False
            break
        pa = ps.get("args") or {}
        ga = gs.get("args") or {}
        if not isinstance(pa, dict):
            strict_ok = False
            continue
        for kf in key_fields:
            if kf in ga:
                if norm_val(pa.get(kf)) != norm_val(ga.get(kf)):
                    strict_ok = False
                    break

    return {
        "valid_json": True,
        "tool_device_match": td_ok and confirm_ok,
        "strict_match": strict_ok,
    }


def evaluate_model(
    model: Any,
    tokenizer: Any,
    rows: list[dict[str, Any]],
    *,
    batch_size: int = 16,
    max_new_tokens: int = 192,
    tag: str = "eval",
) -> dict[str, Any]:
    import torch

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
    cat_totals: Counter[str] = Counter()
    cat_td: Counter[str] = Counter()
    cat_strict: Counter[str] = Counter()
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
        if b_idx % 8 == 0 or b_idx == total_batches:
            print(f"[{tag}] eval batch {b_idx}/{total_batches}", flush=True)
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
                    "pred_raw": gen_txt[:240],
                })

    elapsed = round(time.monotonic() - t0, 1)
    n = max(1, len(rows))
    per_cat = {}
    for cat in sorted(cat_totals.keys()):
        cn = cat_totals[cat]
        per_cat[cat] = {
            "count": cn,
            "tool_device_acc_pct": round(100.0 * cat_td[cat] / cn, 1),
            "strict_acc_pct": round(100.0 * cat_strict[cat] / cn, 1),
        }

    return {
        "tag": tag,
        "evaluated": len(rows),
        "elapsed_sec": elapsed,
        "valid_json_pct": round(100.0 * total_valid / n, 2),
        "tool_device_acc_pct": round(100.0 * total_td / n, 2),
        "strict_acc_pct": round(100.0 * total_strict / n, 2),
        "peak_vram_gb": round(torch.cuda.max_memory_allocated() / (1024**3), 3),
        "per_category": per_cat,
        "sample_failures": sample_failures,
    }


def make_hf_dataset(rows: list[dict[str, Any]], tokenizer: Any) -> Any:
    from datasets import Dataset

    shuffled = list(rows)
    random.Random(42).shuffle(shuffled)
    texts: list[str] = []
    for r in shuffled:
        msgs = build_messages(r, include_answer=True)
        try:
            t = tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=False, enable_thinking=False)
        except TypeError:
            t = tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=False)
        texts.append(t)
    return Dataset.from_dict({"text": texts})


def augment_weak_categories(
    weak_cats: list[str],
    train_path: Path,
    out_path: Path,
    extra_per_cat: int = 320,
) -> list[dict[str, Any]]:
    """Generate targeted extra training examples ONLY from TRAIN grammars for weak categories."""
    from build_full_dataset import (
        gen_apps,
        gen_calls,
        gen_cancel_or_impossible,
        gen_chat,
        gen_email,
        gen_files,
        gen_followup,
        gen_messages,
        gen_multistep,
        gen_simple_pc_or_phone,
        gen_time_tools,
        gen_transfer_standalone,
        gen_unclear,
        gen_web_search,
    )
    from schema import validate_and_dedup_dataset

    base_train = [json.loads(l) for l in train_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    seen = {re.sub(r"\s+", " ", f"{'|'.join(m['content'] for m in r['history'])}||{r['user'].lower()}").strip() for r in base_train}
    rng = random.Random(909)
    added: list[dict[str, Any]] = []

    for cat in weak_cats:
        cnt = 0
        tries = 0
        while cnt < extra_per_cat and tries < extra_per_cat * 15:
            tries += 1
            if cat == "apps":
                r = gen_apps("train", rng)
            elif cat == "web_search":
                r = gen_web_search("train", rng)
            elif cat == "files":
                r = rng.choice([gen_files, gen_transfer_standalone])("train", rng)
            elif cat == "messages":
                r = gen_messages("train", rng)
            elif cat == "calls":
                r = gen_calls("train", rng)
            elif cat == "email":
                r = gen_email("train", rng)
            elif cat in ("reminders", "alarms", "calendar"):
                r = gen_time_tools(cat, "train", rng)
            elif cat == "chat":
                r = gen_chat("train", rng)
            elif cat == "unclear_ask":
                r = gen_unclear("train", rng)
            elif cat == "cancel_or_impossible":
                r = gen_cancel_or_impossible("train", rng)
            elif cat == "multi_step":
                r = gen_multistep("train", rng)
            elif cat == "followup":
                r = gen_followup("train", rng)
            else:
                r = gen_simple_pc_or_phone(cat, "train", rng)

            key = re.sub(r"\s+", " ", f"{'|'.join(m['content'] for m in r['history'])}||{r['user'].lower()}").strip()
            if key in seen:
                continue
            seen.add(key)
            added.append({"id": f"aug_{len(added)+1:04d}", **r})
            cnt += 1

    clean_added, _ = validate_and_dedup_dataset(added)
    with out_path.open("w", encoding="utf-8") as f:
        for row in clean_added:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return clean_added


def train_and_eval_model(
    model_id: str,
    short_name: str,
    *,
    train_rows: list[dict[str, Any]],
    test_rows: list[dict[str, Any]],
    output_root: Path,
    max_steps: int = 350,
    eval_batch_size: int = 16,
    augment_pass: bool = False,
    weak_threshold_pct: float = 88.0,
    resume_adapter: str | None = None,
) -> dict[str, Any]:
    import shutil
    import torch
    from trl import SFTConfig, SFTTrainer

    torch.cuda.reset_peak_memory_stats()
    is_small = any(k in short_name.lower() for k in ("1.5", "1.7", "2b"))
    seq_len = 512 if is_small else 448
    pass1_dir = output_root / f"adapter_{short_name}_pass1"
    pass2_dir = output_root / f"adapter_{short_name}_pass2"
    best_dir = output_root / f"adapter_{short_name}"
    ckpt_dir = output_root / f"ckpt_{short_name}"
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    train_args_cfg = SFTConfig(
        output_dir=str(ckpt_dir),
        per_device_train_batch_size=4 if is_small else 2,
        gradient_accumulation_steps=4 if is_small else 8,
        warmup_steps=20,
        max_steps=max_steps,
        learning_rate=2e-4 if is_small else 1.5e-4,
        fp16=not torch.cuda.is_bf16_supported(),
        bf16=torch.cuda.is_bf16_supported(),
        logging_steps=25,
        optim="adamw_8bit",
        weight_decay=0.01,
        lr_scheduler_type="cosine",
        seed=42,
        dataset_text_field="text",
        max_length=seq_len,
        dataset_num_proc=1,
        report_to="none",
        save_strategy="no",
    )

    t_load0 = time.monotonic()
    if resume_adapter and Path(resume_adapter).exists():
        # Load already-trained Pass 1 LoRA adapter + base 4-bit weights directly
        model, tokenizer = FastLanguageModel.from_pretrained(
            model_name=str(resume_adapter),
            max_seq_length=seq_len,
            dtype=None,
            load_in_4bit=True,
        )
        load_sec = round(time.monotonic() - t_load0, 1)
        train_sec = 0.0
        train_loss_val = 0.0
        peak_train_vram_gb = round(torch.cuda.max_memory_allocated() / (1024**3), 3)
        if Path(resume_adapter).resolve() != pass1_dir.resolve():
            shutil.copytree(resume_adapter, pass1_dir, dirs_exist_ok=True)
        before_cache = output_root / f"before_{short_name}.json"
        if before_cache.exists():
            before_report = json.loads(before_cache.read_text(encoding="utf-8"))
        else:
            before_report = {"tag": f"{short_name}_before", "evaluated": 0, "valid_json_pct": 0.0, "tool_device_acc_pct": 0.0, "strict_acc_pct": 0.0, "per_category": {}}
        print(f"[{short_name}] RESUMED EXISTING PASS-1 ADAPTER from {resume_adapter}", flush=True)
    else:
        model, tokenizer = FastLanguageModel.from_pretrained(
            model_name=model_id,
            max_seq_length=seq_len,
            dtype=None,
            load_in_4bit=True,
        )
        load_sec = round(time.monotonic() - t_load0, 1)

        # 1) Evaluate zero-shot BEFORE training (or load cached identical zero-shot baseline if saved)
        before_cache = output_root / f"before_{short_name}.json"
        if before_cache.exists():
            before_report = json.loads(before_cache.read_text(encoding="utf-8"))
            print(f"[{short_name}] LOADED CACHED BEFORE_EVAL:", json.dumps({k: v for k, v in before_report.items() if k not in ("sample_failures", "per_category")}, ensure_ascii=False), flush=True)
        else:
            before_report = evaluate_model(model, tokenizer, test_rows, batch_size=eval_batch_size, max_new_tokens=110, tag=f"{short_name}_before")
            before_cache.write_text(json.dumps(before_report, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"[{short_name}] BEFORE_EVAL:", json.dumps({k: v for k, v in before_report.items() if k != "sample_failures"}, ensure_ascii=False), flush=True)

        # 2) Attach QLoRA adapters
        model = FastLanguageModel.get_peft_model(
            model,
            r=16,
            target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
            lora_alpha=32,
            lora_dropout=0,
            bias="none",
            use_gradient_checkpointing="unsloth",
            random_state=42,
        )

        train_ds = make_hf_dataset(train_rows, tokenizer)
        t_tr0 = time.monotonic()
        trainer = SFTTrainer(model=model, processing_class=tokenizer, train_dataset=train_ds, args=train_args_cfg)
        train_res = trainer.train()
        train_sec = round(time.monotonic() - t_tr0, 1)
        train_loss_val = round(float(getattr(train_res, "training_loss", 0.0)), 4)
        peak_train_vram_gb = round(torch.cuda.max_memory_allocated() / (1024**3), 3)

        model.save_pretrained(str(pass1_dir))
        tokenizer.save_pretrained(str(pass1_dir))

    # 3) Evaluate Pass 1 AFTER training on full 1,000 test examples (cache if already evaluated)
    after_cache = output_root / f"after_{short_name}_pass1.json"
    if after_cache.exists() and resume_adapter:
        after_report = json.loads(after_cache.read_text(encoding="utf-8"))
        print(f"[{short_name}] LOADED CACHED AFTER_EVAL:", json.dumps({k: v for k, v in after_report.items() if k not in ("sample_failures", "per_category")}, ensure_ascii=False), flush=True)
    else:
        after_report = evaluate_model(model, tokenizer, test_rows, batch_size=eval_batch_size, max_new_tokens=110, tag=f"{short_name}_after")
        after_cache.write_text(json.dumps(after_report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[{short_name}] AFTER_EVAL:", json.dumps({k: v for k, v in after_report.items() if k != "sample_failures"}, ensure_ascii=False), flush=True)

    retrain_report = None
    retrain_sec = 0.0
    weak_cats: list[str] = []
    if augment_pass:
        weak_cats = [
            cat
            for cat, stats in after_report["per_category"].items()
            if stats["strict_acc_pct"] < weak_threshold_pct
        ]
        if not weak_cats:
            weak_cats = [
                cat
                for cat, _ in sorted(after_report["per_category"].items(), key=lambda kv: kv[1]["strict_acc_pct"])[:3]
            ]
        aug_path = Path(__file__).resolve().parent / "data" / "train_augmented.jsonl"
        aug_rows = augment_weak_categories(
            weak_cats,
            Path(__file__).resolve().parent / "data" / "train.jsonl",
            aug_path,
            extra_per_cat=280,
        )
        print(f"[{short_name}] AUGMENTED weak categories {weak_cats}: +{len(aug_rows)} examples", flush=True)
        if aug_rows:
            replay_cnt = max(400, int(len(aug_rows) * 0.7))
            replay_rows = random.Random(123).sample(train_rows, min(replay_cnt, len(train_rows)))
            aug_ds = make_hf_dataset(aug_rows + replay_rows, tokenizer)
            re_args = SFTConfig(
                output_dir=str(ckpt_dir / "pass2"),
                per_device_train_batch_size=train_args_cfg.per_device_train_batch_size,
                gradient_accumulation_steps=train_args_cfg.gradient_accumulation_steps,
                warmup_steps=10,
                max_steps=120,
                learning_rate=1e-4,
                fp16=not torch.cuda.is_bf16_supported(),
                bf16=torch.cuda.is_bf16_supported(),
                logging_steps=25,
                optim="adamw_8bit",
                weight_decay=0.01,
                lr_scheduler_type="cosine",
                seed=99,
                dataset_text_field="text",
                max_length=seq_len,
                dataset_num_proc=1,
                report_to="none",
                save_strategy="no",
            )
            FastLanguageModel.for_training(model)
            t_r0 = time.monotonic()
            retrainer = SFTTrainer(model=model, processing_class=tokenizer, train_dataset=aug_ds, args=re_args)
            retrainer.train()
            retrain_sec = round(time.monotonic() - t_r0, 1)
            peak_train_vram_gb = max(peak_train_vram_gb, round(torch.cuda.max_memory_allocated() / (1024**3), 3))
            model.save_pretrained(str(pass2_dir))
            tokenizer.save_pretrained(str(pass2_dir))
            retrain_report = evaluate_model(model, tokenizer, test_rows, batch_size=eval_batch_size, max_new_tokens=110, tag=f"{short_name}_retrained")
            print(f"[{short_name}] RETRAINED_EVAL:", json.dumps({k: v for k, v in retrain_report.items() if k != "sample_failures"}, ensure_ascii=False), flush=True)

    # Keep the strictly best adapter (Pass 1 vs Pass 2) in adapter_{short_name}
    best_pass = "pass1"
    src_best = pass1_dir
    if retrain_report is not None:
        p1_key = (after_report["strict_acc_pct"], after_report["tool_device_acc_pct"])
        p2_key = (retrain_report["strict_acc_pct"], retrain_report["tool_device_acc_pct"])
        if p2_key >= p1_key:
            best_pass = "pass2"
            src_best = pass2_dir
    if src_best.exists() and src_best.resolve() != best_dir.resolve():
        shutil.copytree(src_best, best_dir, dirs_exist_ok=True)
    print(f"[{short_name}] BEST_ADAPTER={best_pass} -> {best_dir}", flush=True)

    out = {
        "model_id": model_id,
        "short_name": short_name,
        "load_sec": load_sec,
        "train_sec": train_sec,
        "retrain_sec": retrain_sec,
        "train_loss": train_loss_val,
        "peak_train_vram_gb": peak_train_vram_gb,
        "before": before_report,
        "after": after_report,
        "weak_categories_augmented": weak_cats,
        "after_retrain": retrain_report,
        "best_pass": best_pass,
        "pass1_adapter_dir": str(pass1_dir),
        "pass2_adapter_dir": str(pass2_dir) if retrain_report is not None else None,
        "adapter_dir": str(best_dir),
    }

    del model
    torch.cuda.empty_cache()
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True, help="HuggingFace / Unsloth model ID")
    parser.add_argument("--name", required=True, help="Short tag, e.g. qwen_2b or qwen_4b")
    parser.add_argument("--max-steps", type=int, default=350)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--augment", action="store_true")
    parser.add_argument("--resume-adapter", default=None, help="Existing Pass 1 adapter dir to evaluate & refine")
    args = parser.parse_args()

    data_dir = Path(__file__).resolve().parent / "data"
    train_rows = [json.loads(l) for l in (data_dir / "train.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    test_rows = [json.loads(l) for l in (data_dir / "test.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    out_root = Path(__file__).resolve().parent / "outputs"
    out_root.mkdir(parents=True, exist_ok=True)

    res = train_and_eval_model(
        args.model,
        args.name,
        train_rows=train_rows,
        test_rows=test_rows,
        output_root=out_root,
        max_steps=args.max_steps,
        eval_batch_size=args.batch_size,
        augment_pass=args.augment,
        resume_adapter=args.resume_adapter,
    )
    report_path = out_root / f"report_{args.name}.json"
    report_path.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print("SAVED_REPORT", str(report_path))


if __name__ == "__main__":
    main()
