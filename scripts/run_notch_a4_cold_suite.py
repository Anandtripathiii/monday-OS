#!/usr/bin/env python3
"""Run 20 cold starts + A4 scenarios + bump idle CPU measurement -> cold_start_report.json."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
import psutil

REPO_ROOT = Path(__file__).resolve().parents[1]
DESKTOP_DIR = REPO_ROOT / "apps" / "desktop"
PROOF_DIR = REPO_ROOT / "docs" / "proof" / "error4" / "notch"
PROOF_DIR.mkdir(parents=True, exist_ok=True)


def run_electron(mode: str, idx: int) -> dict:
    cmd = ["cmd", "/c", "npx", "electron", "scripts/test_notch_cold_hover_a4.cjs", f"--mode={mode}", f"--run={idx}"]
    res = subprocess.run(cmd, cwd=DESKTOP_DIR, capture_output=True, text=True, timeout=75)
    if res.returncode != 0:
        raise RuntimeError(f"Run {mode} #{idx} failed:\n{res.stdout}\n{res.stderr}")
    out_file = PROOF_DIR / f"run_{mode}_{idx}.json"
    return json.loads(out_file.read_text(encoding="utf-8"))


def main() -> None:
    cold_runs = []
    for i in range(1, 21):
        existing = PROOF_DIR / f"run_cold_{i}.json"
        if existing.exists():
            r = json.loads(existing.read_text(encoding="utf-8"))
        else:
            r = run_electron("cold", i)
        cold_runs.append(r["coldRevealMs"])
        print(f"Cold start {i:02d}/20: revealed in {r['coldRevealMs']} ms")

    scen_file = PROOF_DIR / "run_scenarios_1.json"
    scenarios = json.loads(scen_file.read_text(encoding="utf-8")) if scen_file.exists() else run_electron("scenarios", 1)
    print(f"Scenarios: {scenarios}")

    # Measure bump-state idle CPU over 4 seconds while app is running quietly
    electron_exe = DESKTOP_DIR / "node_modules" / "electron" / "dist" / "electron.exe"
    proc = subprocess.Popen(
        [str(electron_exe), "scripts/test_notch_cold_hover_a4.cjs", "--mode=cold", "--run=21"],
        cwd=DESKTOP_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    time.sleep(3.5)
    samples = []
    try:
        parent = psutil.Process(proc.pid)
        procs = [parent] + parent.children(recursive=True)
        for p in procs:
            try:
                p.cpu_percent(None)
            except Exception:
                pass
        for _ in range(4):
            time.sleep(0.8)
            total_cpu = 0.0
            for p in [parent] + parent.children(recursive=True):
                try:
                    total_cpu += p.cpu_percent(None)
                except Exception:
                    pass
            samples.append(total_cpu / max(1, psutil.cpu_count(logical=True) or 1))
    finally:
        try:
            parent = psutil.Process(proc.pid)
            for child in parent.children(recursive=True):
                child.kill()
            parent.kill()
        except Exception:
            pass
        try:
            proc.wait(timeout=5)
        except Exception:
            pass

    idle_cpu_pct = round(sum(samples) / max(1, len(samples)), 3)
    report = {
        "coldStartCount": len(cold_runs),
        "coldStartRevealMs": cold_runs,
        "coldMaxMs": max(cold_runs),
        "coldAvgMs": round(sum(cold_runs) / len(cold_runs), 2),
        "scenarios": scenarios,
        "bumpIdleCpuPct": idle_cpu_pct,
        "multiMonitorNote": "1 display attached on host; secondary monitor tested by code path inspection only"
        if scenarios.get("displays", 1) == 1
        else f"{scenarios['displays']} displays present",
    }
    (PROOF_DIR / "cold_start_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Saved A4 cold-start report: avg={report['coldAvgMs']}ms max={report['coldMaxMs']}ms idleCpu={idle_cpu_pct}%")


if __name__ == "__main__":
    main()
