from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from schema import ALLOWED_TOOLS, validate_and_dedup_dataset

PHONE_DEFAULT_TOOLS = {"calls", "messages", "alarms", "reminders", "maps", "camera"}
PC_DEFAULT_TOOLS = {
    "files",
    "apps",
    "web_search",
    "email",
    "notes",
    "calendar",
    "music",
    "volume",
    "brightness",
    "wifi",
    "bluetooth",
    "screenshot",
    "system_info",
    "shutdown_restart",
    "transfer_file",
    "chat",
    "unknown",
}

PC_EXPLICIT_RE = re.compile(r"\b(pc|laptop|lptop|lap|computer|desktop|windows|webcam|pc pe|pc mein|laptop pe|laptop ki|कंप्यूटर|लैपटॉप)\b", re.I)
PHONE_EXPLICIT_RE = re.compile(r"\b(phone|mobile|android|phn|fone|cell|phone pe|phone mein|mobile pe|phone ka|phone ki|फोन|फ़ोन|मोबाइल)\b", re.I)
DEVANAGARI_RE = re.compile(r"[\u0900-\u097f]")

TIME_RE = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")
DATE_RE = re.compile(
    r"^(?:\d{4}-\d{2}-\d{2}|today|tomorrow|day_after_tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday|this_week|next_week)$"
)
EMAIL_ADDR_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MESSY_STYLES = {"typo", "short_form", "stt_error", "filler"}


def infer_text_explicit_device(text: str) -> str | None:
    has_pc = bool(PC_EXPLICIT_RE.search(text or ""))
    has_phone = bool(PHONE_EXPLICIT_RE.search(text or ""))
    if has_pc and not has_phone:
        return "pc"
    if has_phone and not has_pc:
        return "phone"
    if has_pc and has_phone:
        return "both"
    return None


def infer_history_device(history: list[dict[str, str]]) -> str | None:
    # Determine effective device from prior user messages in history
    for msg in reversed(history):
        if msg.get("role") != "user":
            continue
        txt = msg.get("content", "")
        exp = infer_text_explicit_device(txt)
        if exp in ("pc", "phone"):
            return exp
        low = txt.lower()
        if any(k in low for k in ("alarm", "call", "whatsapp", "sms", "message", "messages", "remind", "याद", "maps", "कैमरा", "photo")):
            return "phone"
        return "pc"
    return None


def check_rules(path: Path) -> tuple[bool, dict[str, Any]]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    clean, base_summary = validate_and_dedup_dataset(rows)
    violations: list[str] = []

    if base_summary["invalid_removed"] > 0:
        violations.append(f"Schema validation failed on {base_summary['invalid_removed']} row(s): {base_summary['errors_sample']}")
    if base_summary["duplicates_removed"] > 0:
        violations.append(f"Duplicates found: {base_summary['duplicates_removed']}")
    if base_summary["missing_tools"]:
        violations.append(f"Missing tools: {base_summary['missing_tools']}")

    by_id = {r.get("id"): r for r in rows}
    if "ex_0003" in by_id or "preview" in path.name:
        # Rule 2 explicit check: ex_0017 and ex_0125 must ask a question with empty steps
        for req_id in ("ex_0017", "ex_0125"):
            r = by_id.get(req_id)
            if not r:
                violations.append(f"Rule 2: missing {req_id}")
            else:
                out = r["assistant_json"]
                if out["steps"] or not out["ask"]:
                    violations.append(f"Rule 2 failed on {req_id}: steps={out['steps']}, ask={out['ask']}")

        # Rule 3 explicit check: ex_0003 has transfer_file before sending
        r3 = by_id.get("ex_0003")
        if not r3:
            violations.append("Rule 3: missing ex_0003")
        else:
            tools3 = [s["tool"] for s in r3["assistant_json"]["steps"]]
            if "transfer_file" not in tools3:
                violations.append(f"Rule 3 failed on ex_0003: steps={r3['assistant_json']['steps']}")
            else:
                tf_idx = tools3.index("transfer_file")
                tf_args = r3["assistant_json"]["steps"][tf_idx]["args"]
                if tf_args.get("from") != "pc" or tf_args.get("to") != "phone":
                    violations.append(f"Rule 3 failed on ex_0003 transfer_file args: {tf_args}")
                if not any(t in ("messages", "email") for t in tools3[tf_idx + 1 :]):
                    violations.append("Rule 3 failed on ex_0003: send step must follow transfer_file")

        # Rule 4 explicit check: ex_0044 language == 'hi' and ask in Hindi Devanagari
        r44 = by_id.get("ex_0044")
        if not r44:
            violations.append("Rule 4: missing ex_0044")
        else:
            if r44.get("language") != "hi" or not DEVANAGARI_RE.search(r44["assistant_json"].get("ask") or ""):
                violations.append(f"Rule 4 failed on ex_0044: lang={r44.get('language')}, ask={r44['assistant_json'].get('ask')}")

    style_counts: Counter[str] = Counter()

    for r in rows:
        rid = r.get("id", "?")
        style_counts[str(r.get("style", "clean"))] += 1
        out = r["assistant_json"]
        steps = out["steps"]
        hist = r.get("history", [])
        explicit_cur = infer_text_explicit_device(r["user"])

        # Rule 4 general check: Hindi examples with non-null ask should use Devanagari script
        if r.get("language") == "hi" and out.get("ask") and not DEVANAGARI_RE.search(out["ask"]):
            violations.append(f"Rule 4 ({rid}): hi ask is not Devanagari: {out['ask']}")

        # Rule 1 check
        if hist:
            expected_hist_dev = infer_history_device(hist)
            has_cross_transfer = any(s["tool"] == "transfer_file" for s in steps)
            if expected_hist_dev and explicit_cur is None and not has_cross_transfer:
                for idx, s in enumerate(steps):
                    if s["device"] != expected_hist_dev:
                        violations.append(
                            f"Rule 1 follow-up ({rid} step {idx}): expected prior device '{expected_hist_dev}', got '{s['device']}' for {r['user']}"
                        )
        elif explicit_cur is None:
            for idx, s in enumerate(steps):
                tool = s["tool"]
                if tool in PHONE_DEFAULT_TOOLS and s["device"] != "phone":
                    violations.append(f"Rule 1 ({rid} step {idx}): {tool} without device must default to phone, got {s['device']}")
                elif tool in PC_DEFAULT_TOOLS and s["device"] != "pc":
                    violations.append(f"Rule 1 ({rid} step {idx}): {tool} without device must default to pc, got {s['device']}")

        # Rule 3 general check: any step sending an attachment originating from the OTHER device requires transfer_file first
        for idx, s in enumerate(steps):
            att = s.get("args", {}).get("attachment")
            if s["tool"] in ("messages", "email") and att:
                prev_src_dev = None
                for prev in steps[:idx]:
                    if prev["tool"] in ("screenshot", "files", "camera"):
                        prev_src_dev = prev["device"]
                if prev_src_dev and prev_src_dev != s["device"]:
                    has_transfer = any(
                        p["tool"] == "transfer_file"
                        and p["args"].get("from") == prev_src_dev
                        and p["args"].get("to") == s["device"]
                        for p in steps[0:idx]
                    )
                    if not has_transfer:
                        violations.append(f"Rule 3 ({rid}): file crosses {prev_src_dev}->{s['device']} without transfer_file")

        # Rule 5 check: uniform separate date and time formats
        for idx, s in enumerate(steps):
            args = s.get("args", {})
            if "time" in args and args["time"] is not None:
                tval = str(args["time"])
                if not TIME_RE.match(tval):
                    violations.append(f"Rule 5 ({rid} step {idx}): time '{tval}' must be 24h HH:MM")
            if "date" in args and args["date"] is not None:
                dval = str(args["date"])
                if not DATE_RE.match(dval):
                    violations.append(f"Rule 5 ({rid} step {idx}): date '{dval}' must match standard token or YYYY-MM-DD")

        # Rule 6 check: email 'to' must be a real email address with '@', never a plain name; and never invent body
        for idx, s in enumerate(steps):
            if s["tool"] == "email":
                args = s.get("args", {})
                if "to" in args and args["to"]:
                    to_val = str(args["to"]).strip()
                    if not EMAIL_ADDR_RE.match(to_val):
                        violations.append(f"Rule 6 ({rid} step {idx}): email 'to' must be a real email address, got '{to_val}'")
                if "body" in args and args["body"]:
                    body_val = str(args["body"]).strip().lower()
                    u_low = str(r.get("user") or "").lower()
                    if body_val not in u_low and (body_val.startswith("sharing ") or (body_val.startswith("hi ") and "please see" in body_val)):
                        violations.append(f"Rule 6 ({rid} step {idx}): invented template body '{args['body']}'")

    messy_total = sum(v for k, v in style_counts.items() if k in MESSY_STYLES)
    messy_pct = round(100.0 * messy_total / max(1, len(rows)), 1)

    report = {
        "passed": len(violations) == 0,
        "total_rows": len(rows),
        "violations_count": len(violations),
        "violations": violations[:25],
        "messy_count": messy_total,
        "messy_pct": messy_pct,
        "style_counts": dict(sorted(style_counts.items())),
        "category_counts": base_summary["category_counts"],
        "tool_counts": base_summary["tool_counts"],
        "language_counts": base_summary["language_counts"],
        "device_counts": base_summary["device_counts"],
        "confirm_true_count": base_summary["confirm_true_count"],
        "ask_clarify_count": base_summary["ask_clarify_count"],
        "multistep_count": base_summary["multistep_count"],
        "followup_count": base_summary["followup_count"],
    }
    return len(violations) == 0, report


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "data" / "preview_200.jsonl"
    ok, rep = check_rules(target)
    print("CHECK_RULES_REPORT", json.dumps(rep, ensure_ascii=False, indent=2))
    if not ok:
        sys.exit(1)
