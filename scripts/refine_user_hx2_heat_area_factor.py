from __future__ import annotations

from pathlib import Path

import numpy as np
from openpyxl import Workbook

from calibrate_user_hx2_model import evaluate
from user_hx2_model_validation import CoolPropFluid, load_cases, load_experiment_lookup


ROOT = Path(__file__).resolve().parents[1]
OUT_FILE = ROOT / "data" / "user_hx2_heat_area_factor_refined.xlsx"


def main() -> None:
    cases = load_cases()
    exp = load_experiment_lookup()
    props = CoolPropFluid("Helium")

    heat_factors = np.array([0.08, 0.10, 0.12, 0.135, 0.15, 0.165, 0.18, 0.20, 0.23])

    results = []
    for heat_factor in heat_factors:
        results.append(evaluate(float(heat_factor), 0.0, cases, exp, props))

    results = sorted(results, key=lambda item: item["combined_mean_abs_error_k"])

    wb = Workbook()
    ws = wb.active
    ws.title = "Heat_Area_Factor_Scan"
    headers = list(results[0].keys())
    ws.append(headers)
    for result in results:
        ws.append([result[h] for h in headers])

    best = wb.create_sheet("Best")
    best.append(["Metric", "Value"])
    for key, value in results[0].items():
        best.append([key, value])

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT_FILE)

    print(f"Wrote {OUT_FILE}")
    print("Best heat-area-factor-only calibration:")
    r = results[0]
    print(
        f"heat_area_factor={r['heat_area_factor']:.5f}, "
        f"combined_MAE={r['combined_mean_abs_error_k']:.3f} K, "
        f"Th_MAE={r['mean_abs_th_error_k']:.3f} K, "
        f"Tc_MAE={r['mean_abs_tc_error_k']:.3f} K, "
        f"max_Th={r['max_abs_th_error_k']:.3f} K, "
        f"max_Tc={r['max_abs_tc_error_k']:.3f} K, "
        f"mean_errors=({r['mean_th_error_k']:+.3f}, {r['mean_tc_error_k']:+.3f}) K"
    )
    print("Top 10:")
    for r in results[:10]:
        print(
            f"{r['heat_area_factor']:.5f}: combined={r['combined_mean_abs_error_k']:.3f}, "
            f"Th={r['mean_abs_th_error_k']:.3f}, Tc={r['mean_abs_tc_error_k']:.3f}, "
            f"mean=({r['mean_th_error_k']:+.3f},{r['mean_tc_error_k']:+.3f})"
        )


if __name__ == "__main__":
    main()
