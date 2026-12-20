#!/usr/bin/env python3
"""Pre-commit secret & credential guard for monday OS."""

from __future__ import annotations

import re
import subprocess
import sys

BLOCKED_FILENAMES = (
    re.compile(r"(^|/)connectors\.config\.json$", re.IGNORECASE),
    re.compile(r"(^|/)\.env(\..+)?$", re.IGNORECASE),
    re.compile(r"(^|/)client_secret.*\.json$", re.IGNORECASE),
)

ALLOW_EXACT = {".env.example"}

SECRET_PATTERNS = (
    ("Google OAuth client secret", re.compile(r"GOCSPX-[A-Za-z0-9_-]{12,}")),
    ("Google API key", re.compile(r"AIza[0-9A-Za-z_-]{20,}")),
    ("Private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("OpenAI / Anthropic key", re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{24,}")),
    ("Hardcoded OAuth refresh/access token", re.compile(r"\bya29\.[0-9A-Za-z_-]{20,}|\b1//[0-9A-Za-z_-]{20,}")),
)


def main() -> int:
    res = subprocess.run(
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        return 0
    files = [line.strip() for line in res.stdout.splitlines() if line.strip()]
    violations: list[str] = []

    for f in files:
        if f in ALLOW_EXACT or f == "scripts/pre_commit_secret_check.py":
            continue
        for pat in BLOCKED_FILENAMES:
            if pat.search(f):
                violations.append(f"Blocked secret/config file staged: {f}")

        blob = subprocess.run(["git", "show", f":{f}"], capture_output=True)
        if blob.returncode != 0:
            continue
        text = blob.stdout.decode("utf-8", errors="ignore")
        for label, rx in SECRET_PATTERNS:
            if rx.search(text):
                violations.append(f"{label} detected in staged file: {f}")

    if violations:
        print("PRE-COMMIT BLOCKED: potential secret or credential detected:", file=sys.stderr)
        for v in violations:
            print(f"  - {v}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
