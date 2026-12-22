#!/usr/bin/env python3
"""Automated WCAG 2.1 contrast audit on Coral Black & Coral Red tokens (Dark + Light)."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOKENS_CSS = ROOT / "apps" / "desktop" / "src" / "design" / "tokens.css"


def _parse_blocks(css_text: str) -> dict[str, dict[str, str]]:
    dark_block = css_text.split("[data-theme=\"light\"]")[0]
    light_block = css_text.split("[data-theme=\"light\"]")[1] if "[data-theme=\"light\"]" in css_text else ""
    var_re = re.compile(r"(--[a-z0-9-]+)\s*:\s*([^;]+);")
    dark_vars = {m.group(1): m.group(2).strip() for m in var_re.finditer(dark_block)}
    light_vars = {**dark_vars, **{m.group(1): m.group(2).strip() for m in var_re.finditer(light_block)}}
    return {"dark": dark_vars, "light": light_vars}


def _resolve(name: str, mapping: dict[str, str], depth: int = 0) -> str:
    val = mapping.get(name, name).strip()
    if depth < 5 and val.startswith("var("):
        inner = val[4:-1].split(",")[0].strip()
        return _resolve(inner, mapping, depth + 1)
    return val


def _to_rgb(val: str, bg_rgb: tuple[float, float, float] | None = None) -> tuple[float, float, float]:
    if val.startswith("#"):
        h = val.lstrip("#")
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)
    m = re.match(r"rgba?\(([^)]+)\)", val)
    if m:
        parts = [float(x.strip()) for x in m.group(1).split(",")]
        r, g, b = parts[0] / 255.0, parts[1] / 255.0, parts[2] / 255.0
        a = parts[3] if len(parts) > 3 else 1.0
        if bg_rgb is not None and a < 1.0:
            return (
                r * a + bg_rgb[0] * (1.0 - a),
                g * a + bg_rgb[1] * (1.0 - a),
                b * a + bg_rgb[2] * (1.0 - a),
            )
        return (r, g, b)
    raise ValueError(f"Unsupported color format: {val}")


def _luminance(rgb: tuple[float, float, float]) -> float:
    def lin(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast_ratio(fg: tuple[float, float, float], bg: tuple[float, float, float]) -> float:
    l1 = _luminance(fg)
    l2 = _luminance(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


PAIRS = [
    ("--text", "--bg-window", 4.5, "primary text on window"),
    ("--text", "--bg-sidebar", 4.5, "primary text on sidebar"),
    ("--text", "--bg-surface", 4.5, "primary text on surface card"),
    ("--text", "--bg-raised", 4.5, "primary text on raised surface"),
    ("--text-muted", "--bg-window", 4.5, "muted text on window"),
    ("--text-muted", "--bg-surface", 4.5, "muted text on surface card"),
    ("--text-faint", "--bg-window", 4.5, "faint label text on window"),
    ("--text-faint", "--bg-surface", 4.5, "faint label text on surface card"),
    ("--on-accent", "--accent", 4.5, "text on primary accent button"),
    ("--accent-text", "--bg-surface", 4.5, "accent text on surface"),
    ("--accent-text", "--accent-soft", 4.5, "accent text on tonal fill (composited on surface)"),
    ("--danger-text", "--bg-surface", 4.5, "danger text on surface"),
    ("--on-danger", "--danger", 4.5, "text on filled danger button"),
    ("--success", "--bg-surface", 3.0, "success indicator on surface"),
    ("--focus", "--bg-window", 3.0, "focus outline on window"),
    ("--notch-text", "--notch", 4.5, "notch text on pure black notch"),
    ("--notch-text-muted", "--notch", 4.5, "notch muted text on pure black notch"),
    ("--notch-text-faint", "--notch", 4.5, "notch faint placeholder on pure black notch"),
]


def main() -> int:
    css = TOKENS_CSS.read_text(encoding="utf-8")
    themes = _parse_blocks(css)
    report: dict[str, list[dict[str, object]]] = {}
    failures: list[str] = []

    for mode in ("dark", "light"):
        mapping = themes[mode]
        rows: list[dict[str, object]] = []
        base_surface = _to_rgb(_resolve("--bg-surface", mapping))
        for fg_tok, bg_tok, min_ratio, desc in PAIRS:
            bg_val = _resolve(bg_tok, mapping)
            bg_rgb = _to_rgb(bg_val, base_surface)
            fg_val = _resolve(fg_tok, mapping)
            fg_rgb = _to_rgb(fg_val, bg_rgb)
            ratio = round(contrast_ratio(fg_rgb, bg_rgb), 2)
            ok = ratio >= min_ratio
            rows.append({
                "pair": f"{fg_tok} on {bg_tok}",
                "description": desc,
                "fg": fg_val,
                "bg": bg_val,
                "ratio": ratio,
                "min_required": min_ratio,
                "pass": ok,
            })
            if not ok:
                failures.append(f"[{mode}] {fg_tok} ({fg_val}) on {bg_tok} ({bg_val}): {ratio}:1 < {min_ratio}:1 ({desc})")
        report[mode] = rows

    out_dir = ROOT / "docs" / "proof" / "theme"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "contrast_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Checked {len(PAIRS) * 2} token pairs -> docs/proof/theme/contrast_report.json")
    for mode in ("dark", "light"):
        min_pair = min(report[mode], key=lambda r: float(r["ratio"]))
        print(f"  {mode}: lowest ratio = {min_pair['ratio']}:1 ({min_pair['pair']})")
    if failures:
        print("CONTRAST FAILURES:")
        for f in failures:
            print(" ", f)
        return 1
    print("OK: All Dark and Light Coral Black/Red contrast checks PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
