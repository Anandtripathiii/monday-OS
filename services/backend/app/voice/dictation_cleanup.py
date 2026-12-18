from __future__ import annotations

import re
from typing import Any

# Common dictation filler words (EN + Hinglish spoken fillers)
_FILLER_RE = re.compile(
    r"(?:^|\s)(?:umm+|uhh+|err+|ahh+|hmm+|like,|you know,|basically,|matlab,|actually,)\b[, ]*",
    re.IGNORECASE,
)

# Self-correction triggers ("Tuesday, sorry, Friday" -> "Friday", "kal, no wait, parso" -> "parso")
_CORRECTION_TRIGGER_RE = re.compile(
    r"\b([A-Za-z0-9\u0900-\u097f'\-]+)\s*[, ]+\b"
    r"(?:sorry|wait|actually|no wait|nahi|i mean|nope)\b[, ]+([A-Za-z0-9\u0900-\u097f'\-]+)\b",
    re.IGNORECASE,
)

# Immediate stutter repeats ("the the", "I I", "open open")
_REPEAT_WORD_RE = re.compile(r"\b([A-Za-z\u0900-\u097f']{1,16})\s+\1\b", re.IGNORECASE)


def infer_app_category(app_name: str) -> str:
    low = (app_name or "").lower()
    if any(k in low for k in ("whatsapp", "telegram", "messages", "signal", "sms", "instagram")):
        return "personal_chat"
    if any(k in low for k in ("slack", "teams", "discord", "linear", "jira", "notion")):
        return "work_chat"
    if any(k in low for k in ("gmail", "outlook", "thunderbird", "mail")):
        return "email"
    return "other"


def _apply_style_tone(text: str, style: str) -> str:
    if not text:
        return ""
    s = style.lower().strip()
    if s == "formal":
        out = text[0].upper() + text[1:] if len(text) > 1 else text.upper()
        out = re.sub(r"\bwanna\b", "want to", out, flags=re.I)
        out = re.sub(r"\bgonna\b", "going to", out, flags=re.I)
        out = re.sub(r"\bgotta\b", "need to", out, flags=re.I)
        out = re.sub(r"\bpls\b", "please", out, flags=re.I)
        if out and out[-1] not in ".!?।":
            out += "."
        return out
    if s == "very_casual":
        out = text.lower().rstrip(".")
        return out
    if s == "excited":
        out = text[0].upper() + text[1:] if len(text) > 1 else text.upper()
        out = out.rstrip(".!?") + "!"
        return out
    # "casual" default
    out = text[0].upper() + text[1:] if len(text) > 1 else text.upper()
    if out and len(out.split()) >= 4 and out[-1] not in ".!?।":
        out += "."
    return out


def clean_dictation_text(
    raw_text: str,
    *,
    level: str = "light",
    style: str = "casual",
    custom_spellings: list[tuple[str, str]] | None = None,
    phrase_replacements: list[tuple[str, str]] | None = None,
) -> dict[str, Any]:
    """
    Clean dictated speech with 3 user-selectable levels:
    - none: instant raw transcript
    - light: remove fillers/repeats, fix whitespace & basic punctuation
    - polished: apply self-corrections ('Tuesday, sorry, Friday' -> 'Friday'), custom spellings, phrase replacements & writing style
    """
    raw = re.sub(r"\s+", " ", raw_text or "").strip()
    if not raw:
        return {"raw": "", "cleaned": "", "level": level, "style": style, "changes": []}

    lvl = (level or "light").lower().strip()
    if lvl == "none":
        return {"raw": raw, "cleaned": raw, "level": "none", "style": style, "changes": []}

    changes: list[str] = []
    cur = raw

    # Remove fillers ("umm", "uh", etc.)
    no_fillers = _FILLER_RE.sub(" ", cur)
    no_fillers = re.sub(r"\s+", " ", no_fillers).strip(" ,")
    if no_fillers != cur and no_fillers:
        cur = no_fillers
        changes.append("removed_fillers")

    # Collapse stuttered repeated words
    deduped = _REPEAT_WORD_RE.sub(r"\1", cur)
    deduped = _REPEAT_WORD_RE.sub(r"\1", deduped)
    if deduped != cur:
        cur = deduped
        changes.append("removed_repeats")

    if lvl == "polished":
        # Self-correction ("Tuesday, sorry, Friday" -> "Friday", "kal, no wait, parso" -> "parso")
        corrected = _CORRECTION_TRIGGER_RE.sub(lambda m: m.group(2), cur)
        if corrected != cur:
            cur = re.sub(r"\s+", " ", corrected).strip()
            changes.append("self_correction")

        # Apply custom spellings first ("anand" -> "Anand", "jim" -> "gym") without touching URLs/emails
        for wrong, right in custom_spellings or []:
            if wrong and right:
                pat = re.compile(rf"(?<![\w/@.]){re.escape(wrong)}(?![\w])", re.IGNORECASE)
                if pat.search(cur):
                    cur = pat.sub(right, cur)
                    changes.append(f"spelling:{wrong}->{right}")

        # Apply phrase replacements ("my link" -> full URL preserved untouched)
        for src, dst in phrase_replacements or []:
            if src and dst:
                pat = re.compile(rf"(?<!\w){re.escape(src)}(?!\w)", re.IGNORECASE)
                if pat.search(cur):
                    cur = pat.sub(dst, cur)
                    changes.append(f"phrase:{src}")

    # Punctuation normalization + style pass
    cur = re.sub(r"\s+([,.!?।])", r"\1", cur)
    cur = re.sub(r"\s+", " ", cur).strip()
    if lvl == "polished":
        cur = _apply_style_tone(cur, style)
    else:
        if cur:
            cur = cur[0].upper() + cur[1:]
            if len(cur.split()) >= 4 and cur[-1] not in ".!?।":
                cur += "."

    return {"raw": raw, "cleaned": cur, "level": lvl, "style": style, "changes": changes}
