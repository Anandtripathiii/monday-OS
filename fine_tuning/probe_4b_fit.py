from __future__ import annotations

import os
os.environ["UNSLOTH_LORA_BASE_INT8_FROM_4BIT"] = "0"

import unsloth  # noqa: F401
from unsloth import FastLanguageModel

import json
import time
import torch
from pathlib import Path
from trl import SFTConfig, SFTTrainer
from train_eval_unsloth import build_messages, make_hf_dataset

def main() -> None:
    torch.cuda.reset_peak_memory_stats()
    data_dir = Path(__file__).resolve().parent / "data"
    train_rows = [json.loads(l) for l in (data_dir / "train.jsonl").read_text(encoding="utf-8").splitlines()[:32]]
    test_rows = [json.loads(l) for l in (data_dir / "test.jsonl").read_text(encoding="utf-8").splitlines()[:16]]

    t0 = time.monotonic()
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name="unsloth/Qwen3-4B-Instruct-2507-unsloth-bnb-4bit",
        max_seq_length=384,
        dtype=None,
        load_in_4bit=True,
    )
    load_sec = round(time.monotonic() - t0, 2)
    base_vram_gb = round(torch.cuda.max_memory_allocated() / (1024**3), 3)

    FastLanguageModel.for_inference(model)
    if getattr(model, "generation_config", None) is not None:
        model.generation_config.max_length = None
    tokenizer.padding_side = "left"
    prompts = [
        tokenizer.apply_chat_template(build_messages(r, include_answer=False), tokenize=False, add_generation_prompt=True)
        for r in test_rows
    ]
    t_e0 = time.monotonic()
    for s in range(0, len(prompts), 4):
        inp = tokenizer(prompts[s : s + 4], return_tensors="pt", padding=True, truncation=True, max_length=384).to("cuda")
        with torch.inference_mode():
            _ = model.generate(**inp, max_new_tokens=96, do_sample=False, use_cache=True, pad_token_id=tokenizer.pad_token_id, eos_token_id=tokenizer.eos_token_id)
    eval_16_sec = round(time.monotonic() - t_e0, 2)
    eval_vram_gb = round(torch.cuda.max_memory_allocated() / (1024**3), 3)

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
    ds = make_hf_dataset(train_rows, tokenizer)
    args = SFTConfig(
        output_dir="./outputs/probe_4b",
        per_device_train_batch_size=1,
        gradient_accumulation_steps=8,
        max_steps=4,
        learning_rate=1.5e-4,
        fp16=not torch.cuda.is_bf16_supported(),
        bf16=torch.cuda.is_bf16_supported(),
        logging_steps=1,
        optim="adamw_8bit",
        seed=42,
        dataset_text_field="text",
        max_length=384,
        dataset_num_proc=1,
        report_to="none",
        save_strategy="no",
    )
    t_tr0 = time.monotonic()
    trainer = SFTTrainer(model=model, processing_class=tokenizer, train_dataset=ds, args=args)
    trainer.train()
    train_4steps_sec = round(time.monotonic() - t_tr0, 2)
    train_vram_gb = round(torch.cuda.max_memory_allocated() / (1024**3), 3)

    print("PROBE_4B_RESULT", json.dumps({
        "load_sec": load_sec,
        "base_vram_gb": base_vram_gb,
        "eval_16_sec_bs4": eval_16_sec,
        "est_1000_eval_min": round(eval_16_sec * (1000 / 16) / 60.0, 1),
        "eval_vram_gb_bs4": eval_vram_gb,
        "train_4steps_sec_bs1x8": train_4steps_sec,
        "est_300steps_train_min": round(train_4steps_sec * (300 / 4) / 60.0, 1),
        "train_vram_gb_bs1x8": train_vram_gb,
    }, indent=2))


if __name__ == "__main__":
    main()
