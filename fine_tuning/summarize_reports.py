from __future__ import annotations

import json
from pathlib import Path

root = Path(__file__).resolve().parent / "outputs"
r2 = json.loads((root / "report_qwen3_2b.json").read_text(encoding="utf-8"))
r4 = json.loads((root / "report_qwen3_4b.json").read_text(encoding="utf-8"))

for name, r in [("2B", r2), ("4B", r4)]:
    print(f"=== {name}: {r['model_id']} | best_pass={r['best_pass']} | peak_train_vram={r['peak_train_vram_gb']} GB ===")
    for stage in ("before", "after", "after_retrain"):
        st = r.get(stage)
        if st:
            print(
                f"  {stage:13s}: valid_json={st['valid_json_pct']:5.1f}% | "
                f"tool+dev={st['tool_device_acc_pct']:5.1f}% | "
                f"strict={st['strict_acc_pct']:5.1f}% | "
                f"eval_vram={st['peak_vram_gb']:.3f} GB | time={st['elapsed_sec']}s"
            )
    print("  weak_cats_pass2:", r["weak_categories_augmented"])
    print("  saved_pass1:", r.get("pass1_adapter_dir"))
    print("  saved_pass2:", r.get("pass2_adapter_dir"))
    print("  saved_best :", r.get("adapter_dir"))

best2 = r2["after"] if r2["best_pass"] == "pass1" else r2["after_retrain"]
best4 = r4["after"] if r4["best_pass"] == "pass1" else r4["after_retrain"]
c2 = best2["per_category"]
c4 = best4["per_category"]
print("\n--- PER-CATEGORY COMPARISON (2B BEST PASS1 vs 4B BEST PASS2) ---")
for k in sorted(c4.keys()):
    n = c4[k]["count"]
    print(
        f"{k:21s} (n={n:3d}) | "
        f"2B tool+dev={c2[k]['tool_device_acc_pct']:5.1f}% strict={c2[k]['strict_acc_pct']:5.1f}% | "
        f"4B tool+dev={c4[k]['tool_device_acc_pct']:5.1f}% strict={c4[k]['strict_acc_pct']:5.1f}%"
    )
