from __future__ import annotations

import argparse
import csv
import json
import os
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import psutil


def classify_process(proc: psutil.Process, cmdline_str: str, root_pid: int | None) -> str:
    name = (proc.name() or "").lower()
    low = cmdline_str.lower()
    if "python" in name:
        if "worker_rpc.py" in low or "fine_tuning" in low:
            return "python_worker"
        return "python_backend"
    if root_pid is not None and proc.pid == root_pid:
        return "electron_main"
    if "--type=gpu-process" in low:
        return "electron_gpu"
    if "--type=utility" in low or "--type=network" in low:
        return "electron_utility"
    if "--type=renderer" in low:
        return "electron_renderer"
    if "electron" in name or "monday" in name:
        return "electron_main"
    return "other"


def collect_target_processes(root_pid: int | None) -> list[psutil.Process]:
    if root_pid is not None:
        try:
            root = psutil.Process(root_pid)
            procs = [root] + root.children(recursive=True)
            # Exclude measure_idle / py-spy if accidentally children (they shouldn't be, or check cmdline)
            out: list[psutil.Process] = []
            for p in procs:
                try:
                    cmd = " ".join(p.cmdline())
                except Exception:
                    cmd = ""
                if "measure_idle.py" in cmd or "py-spy" in cmd:
                    continue
                out.append(p)
            return out
        except psutil.NoSuchProcess:
            return []

    found: dict[int, psutil.Process] = {}
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            name = (p.info.get("name") or "").lower()
            cmd = " ".join(p.info.get("cmdline") or [])
            low = cmd.lower()
            if "measure_idle.py" in low or "py-spy" in low:
                continue
            is_monday = (
                "monday.exe" in name
                or ("electron" in name and ("monday" in low or "perf_probe" in low))
                or ("python" in name and ("app.main:app" in low or "worker_rpc.py" in low))
            )
            if is_monday:
                found[p.pid] = p
                for child in p.children(recursive=True):
                    try:
                        c_cmd = " ".join(child.cmdline()).lower()
                        if "measure_idle.py" not in c_cmd and "py-spy" not in c_cmd:
                            found[child.pid] = child
                    except Exception:
                        pass
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return list(found.values())


def sample_processes(
    *,
    state: str,
    prefix: str,
    duration: int,
    root_pid: int | None,
    out_dir: Path,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    cpu_count = max(1, psutil.cpu_count(logical=True) or 1)
    tracked: dict[int, tuple[psutil.Process, str]] = {}

    # Prime cpu_percent counters (psutil requires an initial call before returning non-zero deltas)
    for p in collect_target_processes(root_pid):
        try:
            cmd = " ".join(p.cmdline())
            p.cpu_percent(interval=None)
            tracked[p.pid] = (p, classify_process(p, cmd, root_pid))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    time.sleep(1.0)

    csv_path = out_dir / f"{prefix}_{state}.csv"
    rows: list[dict[str, Any]] = []
    totals_sys_cpu: list[float] = []
    totals_core_cpu: list[float] = []
    totals_ws_mb: list[float] = []
    totals_priv_mb: list[float] = []
    proc_counts: list[int] = []
    role_cpu_series: dict[str, list[float]] = defaultdict(list)
    role_ws_series: dict[str, list[float]] = defaultdict(list)
    pid_roles: dict[int, str] = {}

    for sec in range(1, duration + 1):
        current = collect_target_processes(root_pid)
        current_pids = set()
        step_sys_cpu = 0.0
        step_core_cpu = 0.0
        step_ws_mb = 0.0
        step_priv_mb = 0.0
        role_cpu_acc: dict[str, float] = defaultdict(float)
        role_ws_acc: dict[str, float] = defaultdict(float)

        for p in current:
            current_pids.add(p.pid)
            if p.pid not in tracked:
                try:
                    cmd = " ".join(p.cmdline())
                    p.cpu_percent(interval=None)
                    tracked[p.pid] = (p, classify_process(p, cmd, root_pid))
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
                continue
            proc_obj, role = tracked[p.pid]
            pid_roles[p.pid] = role
            try:
                core_cpu = float(proc_obj.cpu_percent(interval=None))
                sys_cpu = core_cpu / cpu_count
                mi = proc_obj.memory_info()
                ws_bytes = float(getattr(mi, "wset", mi.rss))
                priv_bytes = float(getattr(mi, "private", ws_bytes))
                ws_mb = ws_bytes / (1024 * 1024)
                priv_mb = priv_bytes / (1024 * 1024)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

            step_sys_cpu += sys_cpu
            step_core_cpu += core_cpu
            step_ws_mb += ws_mb
            step_priv_mb += priv_mb
            role_cpu_acc[role] += sys_cpu
            role_ws_acc[role] += ws_mb
            rows.append(
                {
                    "sec": sec,
                    "state": state,
                    "pid": p.pid,
                    "role": role,
                    "name": proc_obj.name(),
                    "cpu_system_pct": round(sys_cpu, 3),
                    "cpu_core_pct": round(core_cpu, 3),
                    "working_set_mb": round(ws_mb, 2),
                    "private_mb": round(priv_mb, 2),
                }
            )

        # Prune dead PIDs
        for dead in [pid for pid in tracked if pid not in current_pids]:
            tracked.pop(dead, None)

        totals_sys_cpu.append(step_sys_cpu)
        totals_core_cpu.append(step_core_cpu)
        totals_ws_mb.append(step_ws_mb)
        totals_priv_mb.append(step_priv_mb)
        proc_counts.append(len(current_pids))
        for role in ("electron_main", "electron_gpu", "electron_utility", "electron_renderer", "python_backend", "python_worker", "other"):
            if role in role_cpu_acc or role in role_ws_acc:
                role_cpu_series[role].append(role_cpu_acc.get(role, 0.0))
                role_ws_series[role].append(role_ws_acc.get(role, 0.0))

        if sec < duration:
            time.sleep(1.0)

    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=["sec", "state", "pid", "role", "name", "cpu_system_pct", "cpu_core_pct", "working_set_mb", "private_mb"],
        )
        writer.writeheader()
        writer.writerows(rows)

    by_role: dict[str, Any] = {}
    for role, cvals in sorted(role_cpu_series.items()):
        wvals = role_ws_series.get(role, [0.0])
        by_role[role] = {
            "avg_cpu_system_pct": round(statistics.mean(cvals), 3),
            "peak_cpu_system_pct": round(max(cvals), 3),
            "avg_working_set_mb": round(statistics.mean(wvals), 2),
            "peak_working_set_mb": round(max(wvals), 2),
        }

    summary = {
        "prefix": prefix,
        "state": state,
        "duration_sec": duration,
        "logical_cpus": cpu_count,
        "avg_process_count": round(statistics.mean(proc_counts), 1) if proc_counts else 0,
        "peak_process_count": max(proc_counts) if proc_counts else 0,
        "total": {
            "avg_cpu_system_pct": round(statistics.mean(totals_sys_cpu), 3) if totals_sys_cpu else 0.0,
            "peak_cpu_system_pct": round(max(totals_sys_cpu), 3) if totals_sys_cpu else 0.0,
            "avg_cpu_core_pct": round(statistics.mean(totals_core_cpu), 3) if totals_core_cpu else 0.0,
            "peak_cpu_core_pct": round(max(totals_core_cpu), 3) if totals_core_cpu else 0.0,
            "avg_working_set_mb": round(statistics.mean(totals_ws_mb), 2) if totals_ws_mb else 0.0,
            "peak_working_set_mb": round(max(totals_ws_mb), 2) if totals_ws_mb else 0.0,
            "avg_private_mb": round(statistics.mean(totals_priv_mb), 2) if totals_priv_mb else 0.0,
            "peak_private_mb": round(max(totals_priv_mb), 2) if totals_priv_mb else 0.0,
        },
        "by_role": by_role,
        "csv_path": str(csv_path),
    }
    summary_path = out_dir / f"{prefix}_{state}_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Sample MONDAY CPU % and Working Set RAM per process over idle duration.")
    parser.add_argument("--state", required=True, choices=["tray", "dashboard", "notifications", "calendar", "bump"])
    parser.add_argument("--duration", type=int, default=120)
    parser.add_argument("--prefix", default="before")
    parser.add_argument("--root-pid", type=int, default=None)
    parser.add_argument("--out-dir", default="docs/perf")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = Path(__file__).resolve().parent.parent / out_dir

    summary = sample_processes(
        state=args.state,
        prefix=args.prefix,
        duration=max(1, args.duration),
        root_pid=args.root_pid,
        out_dir=out_dir,
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
