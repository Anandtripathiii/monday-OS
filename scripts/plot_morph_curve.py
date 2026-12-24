#!/usr/bin/env python3
"""Plot smooth morph width & height curves from recorded CSV samples -> PNG."""
from __future__ import annotations

import csv
import sys
from pathlib import Path
from PIL import Image, ImageDraw


def render_curve(csv_path: Path, out_png: Path, title: str) -> None:
    rows: list[tuple[float, float, float]] = []
    with csv_path.open("r", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            rows.append((float(row["t_ms"]), float(row["width"]), float(row["height"])))
    if not rows:
        raise ValueError(f"Empty CSV: {csv_path}")

    W, H = 960, 460
    img = Image.new("RGB", (W, H), (11, 9, 9))
    d = ImageDraw.Draw(img)

    pad_l, pad_r, pad_t, pad_b = 72, 48, 56, 56
    pw = W - pad_l - pad_r
    ph = H - pad_t - pad_b

    # Axes & subtle grid
    for i in range(5):
        y = pad_t + (ph * i) / 4
        d.line([(pad_l, y), (W - pad_r, y)], fill=(42, 34, 34), width=1)
    d.rectangle([pad_l, pad_t, W - pad_r, H - pad_b], outline=(80, 66, 64), width=1)

    max_t = max(1.0, rows[-1][0])
    min_w, max_w = min(r[1] for r in rows), max(r[1] for r in rows)
    min_h, max_h = min(r[2] for r in rows), max(r[2] for r in rows)
    span_w = max(10.0, max_w - min_w)
    span_h = max(10.0, max_h - min_h)

    w_pts = []
    h_pts = []
    for t, w, h in rows:
        px = pad_l + (t / max_t) * pw
        py_w = H - pad_b - ((w - min_w) / span_w) * ph
        py_h = H - pad_b - ((h - min_h) / span_h) * ph
        w_pts.append((px, py_w))
        h_pts.append((px, py_h))

    if len(w_pts) >= 2:
        d.line(w_pts, fill=(255, 90, 79), width=3)   # Coral Red: width
        d.line(h_pts, fill=(246, 241, 239), width=3) # Soft White: height

    d.text((pad_l, 18), f"{title}  |  Red: Width ({min_w:.0f}->{max_w:.0f}px)  |  White: Height ({min_h:.0f}->{max_h:.0f}px)", fill=(246, 241, 239))
    d.text((pad_l, H - 32), f"0 ms -> {max_t:.0f} ms ({len(rows)} samples)", fill=(163, 154, 151))
    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_png, format="PNG")


if __name__ == "__main__":
    csv_p = Path(sys.argv[1])
    out_p = Path(sys.argv[2])
    title = sys.argv[3] if len(sys.argv) > 3 else "Morph Width & Height Over Time"
    render_curve(csv_p, out_p, title)
    print(f"Saved plot: {out_p}")
