from __future__ import annotations

import re
import time
from typing import Any

from app.voice.dictation_cleanup import infer_app_category


# Spoken punctuation & structural commands (English + Hindi/Hinglish)
_SPOKEN_COMMANDS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\s*\b(?:new paragraph|next paragraph|naya paragraph)\b\s*", re.I), "\n\n"),
    (re.compile(r"\s*\b(?:new line|next line|nai line|nayi line)\b\s*", re.I), "\n"),
    (re.compile(r"\s*\b(?:bullet point|bullet)\b\s*", re.I), "\n- "),
    (re.compile(r"\s*\b(?:full stop|period|purn viram)\b\s*", re.I), ". "),
    (re.compile(r"\s*\b(?:question mark|sawal nishan)\b\s*", re.I), "? "),
    (re.compile(r"\s*\b(?:exclamation mark|exclamation point)\b\s*", re.I), "! "),
    (re.compile(r"\s*\bcomma\b\s*", re.I), ", "),
    (re.compile(r"\s*\bopen bracket\b\s*", re.I), " ("),
    (re.compile(r"\s*\bclose bracket\b\s*", re.I), ") "),
    (re.compile(r"\s*\bcolon\b\s*", re.I), ": "),
    (re.compile(r"\s*\bsemicolon\b\s*", re.I), "; "),
]

_QUOTE_SPAN_RE = re.compile(r"\bquote\s+(.+?)\s+unquote\b", re.I)

# Emails & URLs
_EMAIL_SPOKEN_RE = re.compile(r"\b([A-Za-z0-9._-]+)\s+at\s+([A-Za-z0-9-]+)\s+dot\s+([A-Za-z]{2,10})\b", re.I)
_URL_DOT_RE = re.compile(r"\b([A-Za-z0-9-]+)\s+dot\s+(com|org|net|io|dev|ai|in|co)\b", re.I)

# Time like "five thirty pm" -> "5:30 PM"
_ONES = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
    "eighteen": 18, "nineteen": 19,
}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50}

_TIME_SPOKEN_RE = re.compile(
    r"\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
    r"(?:\s+(thirty|forty|fifty|fifteen|twenty|forty five|thirty five))?"
    r"\s+(a\.?\s?m\.?|p\.?\s?m\.?)\b",
    re.I,
)
_MONEY_RUPEE_RE = re.compile(
    r"\b(one|two|three|four|five|ten|fifteen|twenty|thirty|forty|fifty|hundred|\d+)"
    r"(?:\s+(thousand|hundred|lakh|crore))?\s+(?:rupees|rs)\b",
    re.I,
)
_SNAKE_CASE_RE = re.compile(
    r"\bsnake\s+case\s+([A-Za-z0-9]+(?:\s+(?!and\b|or\b|to\b|with\b|in\b|for\b|camel\b|snake\b)[A-Za-z0-9]+){1,3})\b",
    re.I,
)
_CAMEL_CASE_RE = re.compile(
    r"\bcamel\s+case\s+([A-Za-z0-9]+(?:\s+(?!and\b|or\b|to\b|with\b|in\b|for\b|camel\b|snake\b)[A-Za-z0-9]+){1,3})\b",
    re.I,
)
_LIST_HEADER_RE = re.compile(
    r"\blist\b[,: ]*\bone\b\s+(.+?)\s+\btwo\b\s+(.+?)(?:\s+\bthree\b\s+(.+?))?(?:\s+\bfour\b\s+(.+?))?$",
    re.I,
)


def _format_numbers_and_entities(text: str) -> str:
    out = _EMAIL_SPOKEN_RE.sub(lambda m: f"{m.group(1).lower()}@{m.group(2).lower()}.{m.group(3).lower()}", text)
    out = _URL_DOT_RE.sub(lambda m: f"{m.group(1).lower()}.{m.group(2).lower()}", out)

    def _repl_time(m: re.Match[str]) -> str:
        hr = _ONES.get(m.group(1).lower(), 12)
        min_raw = (m.group(2) or "").lower().strip()
        if not min_raw:
            mins = "00"
        elif min_raw in _ONES:
            mins = f"{_ONES[min_raw]:02d}"
        elif min_raw in _TENS:
            mins = f"{_TENS[min_raw]:02d}"
        else:
            parts = min_raw.split()
            val = sum(_TENS.get(p, _ONES.get(p, 0)) for p in parts)
            mins = f"{val:02d}"
        ampm = "AM" if "a" in m.group(3).lower() else "PM"
        return f"{hr}:{mins} {ampm}"

    out = _TIME_SPOKEN_RE.sub(_repl_time, out)

    def _repl_money(m: re.Match[str]) -> str:
        num_tok = m.group(1).lower()
        base = int(num_tok) if num_tok.isdigit() else _ONES.get(num_tok, _TENS.get(num_tok, 1))
        mult_tok = (m.group(2) or "").lower()
        if mult_tok == "hundred":
            base *= 100
        elif mult_tok == "thousand":
            base *= 1000
        elif mult_tok == "lakh":
            base *= 100000
        elif mult_tok == "crore":
            base *= 10000000
        return f"Rs {base:,}"

    out = _MONEY_RUPEE_RE.sub(_repl_money, out)
    return out


def _apply_style_tone(text: str, style: str, is_code_or_term: bool) -> str:
    if not text:
        return ""
    if is_code_or_term:
        # Code editors and terminals: no auto-capitalisation, no added full stop
        return text.rstrip(".")

    s = (style or "casual").lower().strip()
    if s == "formal":
        out = text[0].upper() + text[1:] if len(text) > 1 else text.upper()
        out = re.sub(r"\bwanna\b", "want to", out, flags=re.I)
        out = re.sub(r"\bgonna\b", "going to", out, flags=re.I)
        out = re.sub(r"\bgotta\b", "need to", out, flags=re.I)
        out = re.sub(r"\bpls\b", "please", out, flags=re.I)
        if out and out[-1] not in ".!?।" and "\n- " not in out:
            out += "."
        return out
    if s == "very_casual":
        return text.lower().rstrip(".")
    if s == "excited":
        out = text[0].upper() + text[1:] if len(text) > 1 else text.upper()
        return out.rstrip(".!?") + "!"
    # casual default
    out = text[0].upper() + text[1:] if len(text) > 1 else text.upper()
    if out and len(out.split()) >= 4 and out[-1] not in ".!?।" and "\n1. " not in out and "\n- " not in out:
        out += "."
    return out


def format_dictation_text(
    cleaned_text: str,
    *,
    app_name: str = "",
    app_title: str = "",
    style: str = "casual",
    phrase_replacements: list[tuple[str, str]] | None = None,
) -> dict[str, Any]:
    """
    Step 3 Formatting:
    - Destination detection (chat, email, document, code_editor, terminal, browser_field)
    - Spoken commands & symbols (EN + Hindi/Hinglish)
    - Numbered & bulleted lists
    - Numbers, times, money, emails, URLs
    - Code/terminal identifier formatting (snake_case, camelCase; zero auto-cap/period)
    - Phrase snippets applied LAST
    """
    t0 = time.monotonic()
    cur = (cleaned_text or "").strip()
    if not cur:
        return {"formatted": "", "category": infer_app_category(app_name, app_title), "format_ms": 0.0}

    category = infer_app_category(app_name, app_title)
    is_code_or_term = category in ("code_editor", "terminal")

    # Technical identifier commands first
    cur = _SNAKE_CASE_RE.sub(lambda m: "_".join(m.group(1).lower().split()), cur)
    cur = _CAMEL_CASE_RE.sub(
        lambda m: (lambda ps: ps[0].lower() + "".join(p.capitalize() for p in ps[1:]))(m.group(1).split()),
        cur,
    )

    # Quotes
    cur = _QUOTE_SPAN_RE.sub(lambda m: f'"{m.group(1).strip()}"', cur)

    # Spoken punctuation / line breaks
    for pat, repl in _SPOKEN_COMMANDS:
        cur = pat.sub(repl, cur)

    # Numbered lists ("list one ... two ... three ...")
    m_list = _LIST_HEADER_RE.search(cur)
    if m_list:
        items = [g.strip(" ,.") for g in m_list.groups() if g and g.strip()]
        prefix = cur[: m_list.start()].strip()
        numbered = "\n".join(f"{idx}. {item}" for idx, item in enumerate(items, 1))
        cur = f"{prefix}\n{numbered}" if prefix else numbered

    # Emails, URLs, times, money
    cur = _format_numbers_and_entities(cur)

    # Style / capitalization / punctuation rules
    cur = re.sub(r"[ \t]+\n", "\n", cur)
    cur = re.sub(r"\n[ \t]+", "\n", cur)
    cur = re.sub(r"\s+([,.!?;:])", r"\1", cur).strip()
    cur = _apply_style_tone(cur, style=style, is_code_or_term=is_code_or_term)

    # Apply phrase replacements / snippets LAST (exact spoken macros)
    if phrase_replacements:
        for src, dst in phrase_replacements:
            s = (src or "").strip()
            d = (dst or "").strip()
            if s and d:
                cur = re.sub(rf"\b{re.escape(s)}\b", d, cur, flags=re.IGNORECASE)

    return {
        "formatted": cur,
        "category": category,
        "format_ms": round((time.monotonic() - t0) * 1000.0, 2),
    }
