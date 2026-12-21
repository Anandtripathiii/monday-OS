from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path
from typing import Any


def parse_pyspy(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    frames = data.get("shared", {}).get("frames", [])
    inclusive: collections.Counter[int] = collections.Counter()
    self_hits: collections.Counter[int] = collections.Counter()
    total_samples = 0
    for profile in data.get("profiles", []):
        for sample in profile.get("samples", []):
            if not sample:
                continue
            total_samples += 1
            for fid in set(sample):
                inclusive[fid] += 1
            self_hits[sample[-1]] += 1

    def fmt(fid: int) -> dict[str, Any]:
        f = frames[fid]
        return {
            "name": f.get("name", "?"),
            "file": f.get("file", ""),
            "line": f.get("line", 0),
        }

    return {
        "total_samples": total_samples,
        "top_self": [{"hits": c, "pct": round(100.0 * c / max(1, total_samples), 1), **fmt(fid)} for fid, c in self_hits.most_common(15)],
        "top_inclusive": [{"hits": c, "pct": round(100.0 * c / max(1, total_samples), 1), **fmt(fid)} for fid, c in inclusive.most_common(20)],
    }


def parse_chromium_trace(path: Path) -> dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    events = raw.get("traceEvents", []) if isinstance(raw, dict) else raw
    dur_by_name: collections.Counter[str] = collections.Counter()
    cnt_by_name: collections.Counter[str] = collections.Counter()
    for ev in events:
        if not isinstance(ev, dict):
            continue
        if ev.get("ph") == "X":
            name = f"{ev.get('cat', '')}:{ev.get('name', '')}"
            dur_ms = float(ev.get("dur", 0)) / 1000.0
            dur_by_name[name] += dur_ms
            cnt_by_name[name] += 1
    return {
        "event_count": len(events),
        "top_duration_ms": [
            {"event": k, "total_ms": round(v, 2), "count": cnt_by_name[k]}
            for k, v in dur_by_name.most_common(15)
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pyspy", type=Path)
    parser.add_argument("--trace", type=Path)
    args = parser.parse_args()
    out: dict[str, Any] = {}
    if args.pyspy and args.pyspy.exists():
        out["pyspy"] = parse_pyspy(args.pyspy)
    if args.trace and args.trace.exists():
        out["chromium_trace"] = parse_chromium_trace(args.trace)
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
