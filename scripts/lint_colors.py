#!/usr/bin/env python3
"""Fail if hard-coded colour literals or old amber/orange references exist outside tokens."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "apps" / "desktop" / "src"

ALLOW_FILES = {
    (SRC / "design" / "tokens.css").resolve(),
    (SRC / "design" / "theme.ts").resolve(),
}

COLOR_PATTERNS = (
    (re.compile(r"#[0-9a-fA-F]{3,8}\b"), "hex color literal"),
    (re.compile(r"\brgba?\s*\(", re.IGNORECASE), "rgb/rgba literal"),
    (re.compile(r"\bhsla?\s*\(", re.IGNORECASE), "hsl/hsla literal"),
    (re.compile(r"\b(amber|orange)\b", re.IGNORECASE), "legacy amber/orange name"),
    (re.compile(r"(?:color|background|backgroundColor|borderColor|fill|stroke|caretColor|outline)\s*:\s*['\"]?(white|black|red|blue|green|yellow|purple|pink|gray|grey|crimson)\b", re.IGNORECASE), "named CSS color"),
)


def main() -> int:
    violations: list[str] = []
    for path in sorted(SRC.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".ts", ".tsx", ".css"}:
            continue
        resolved = path.resolve()
        if resolved in ALLOW_FILES or "marks" in resolved.parts:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("//") or stripped.startswith("/*") or stripped.startswith("*"):
                continue
            for pat, kind in COLOR_PATTERNS:
                if pat.search(line):
                    rel = path.relative_to(ROOT)
                    violations.append(f"{rel}:{lineno}: [{kind}] {stripped[:120]}")
    if violations:
        print("Hard-coded color violations found:")
        for v in violations:
            print(" ", v)
        return 1
    print("OK: 0 hard-coded color literals outside design/tokens.css & design/theme.ts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
