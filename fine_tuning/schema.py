from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

ALLOWED_TOOLS = {
    "apps",
    "web_search",
    "files",
    "messages",
    "calls",
    "email",
    "reminders",
    "alarms",
    "calendar",
    "notes",
    "music",
    "volume",
    "brightness",
    "wifi",
    "bluetooth",
    "screenshot",
    "camera",
    "maps",
    "system_info",
    "shutdown_restart",
    "transfer_file",
    "chat",
    "unknown",
}

ALLOWED_DEVICES = {"pc", "phone"}
RISKY_ACTIONS = {"send", "delete", "shutdown", "restart", "lock"}


def normalize_key(text: str, history: list[dict[str, str]]) -> str:
    hist_str = "|".join(f"{m.get('role','')}:{m.get('content','')}" for m in history)
    base = f"{hist_str}||{text}".lower()
    return re.sub(r"\s+", " ", re.sub(r"[^\w\u0900-\u097f|:]", " ", base)).strip()


def validate_example(row: dict[str, Any]) -> list[str]:
    errs: list[str] = []
    if not isinstance(row.get("user"), str) or not row["user"].strip():
        errs.append("Missing non-empty 'user' string")
    hist = row.get("history", [])
    if not isinstance(hist, list):
        errs.append("'history' must be a list")

    out = row.get("assistant_json")
    if not isinstance(out, dict):
        return errs + ["'assistant_json' must be a JSON object"]

    if set(out.keys()) != {"steps", "ask", "confirm"}:
        errs.append(f"Exact keys mismatch: {sorted(out.keys())}")
    steps = out.get("steps")
    ask = out.get("ask")
    confirm = out.get("confirm")

    if not isinstance(steps, list):
        errs.append("'steps' must be a list")
        steps = []
    if ask is not None and (not isinstance(ask, str) or not ask.strip()):
        errs.append("'ask' must be null or a non-empty string")
    if not isinstance(confirm, bool):
        errs.append("'confirm' must be a boolean")

    if ask is not None and len(steps) > 0:
        errs.append("Unclear command with non-null 'ask' must have empty 'steps'")

    expects_confirm = False
    for idx, step in enumerate(steps):
        if not isinstance(step, dict):
            errs.append(f"step[{idx}] must be an object")
            continue
        if set(step.keys()) != {"tool", "args", "device"}:
            errs.append(f"step[{idx}] keys mismatch: {sorted(step.keys())}")
        tool = step.get("tool")
        args = step.get("args")
        device = step.get("device")
        if tool not in ALLOWED_TOOLS:
            errs.append(f"step[{idx}] invalid tool '{tool}'")
        if not isinstance(args, dict):
            errs.append(f"step[{idx}] args must be object")
            args = {}
        if device not in ALLOWED_DEVICES:
            errs.append(f"step[{idx}] invalid device '{device}'")
        action = str(args.get("action") or "").lower()
        if action in RISKY_ACTIONS:
            expects_confirm = True
        if tool == "shutdown_restart" and action in ("shutdown", "restart"):
            expects_confirm = True

    if expects_confirm and confirm is not True:
        errs.append("Risky step (send/delete/shutdown/restart) must set 'confirm': true")

    return errs


def validate_and_dedup_dataset(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    seen: set[str] = set()
    clean: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    duplicates_removed = 0

    for i, r in enumerate(rows):
        row_errs = validate_example(r)
        if row_errs:
            errors.append({"index": i, "user": r.get("user"), "errors": row_errs})
            continue
        key = normalize_key(r["user"], r.get("history", []))
        if key in seen:
            duplicates_removed += 1
            continue
        seen.add(key)
        clean.append(r)

    tool_counts: Counter[str] = Counter()
    lang_counts: Counter[str] = Counter()
    category_counts: Counter[str] = Counter()
    device_counts: Counter[str] = Counter()
    confirm_count = 0
    ask_count = 0
    multistep_count = 0
    followup_count = 0

    for r in clean:
        lang_counts[str(r.get("language", "en"))] += 1
        category_counts[str(r.get("category", "general"))] += 1
        if r.get("history"):
            followup_count += 1
        out = r["assistant_json"]
        if out.get("confirm"):
            confirm_count += 1
        if out.get("ask") is not None:
            ask_count += 1
        steps = out["steps"]
        if len(steps) > 1:
            multistep_count += 1
        for s in steps:
            tool_counts[s["tool"]] += 1
            device_counts[s["device"]] += 1

    # Ensure strictly valid minified/clean JSON serialization works
    for r in clean:
        json.dumps(r["assistant_json"], ensure_ascii=False)

    summary = {
        "total_clean": len(clean),
        "duplicates_removed": duplicates_removed,
        "invalid_removed": len(errors),
        "errors_sample": errors[:5],
        "missing_tools": sorted(ALLOWED_TOOLS - set(tool_counts.keys())),
        "tool_counts": dict(sorted(tool_counts.items())),
        "language_counts": dict(sorted(lang_counts.items())),
        "device_counts": dict(sorted(device_counts.items())),
        "category_counts": dict(sorted(category_counts.items())),
        "confirm_true_count": confirm_count,
        "ask_clarify_count": ask_count,
        "multistep_count": multistep_count,
        "followup_count": followup_count,
    }
    return clean, summary
