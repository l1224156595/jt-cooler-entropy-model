from __future__ import annotations

from pathlib import Path

import numpy as np
from openpyxl import Workbook

from liu_heat_exchanger_model import simulate_case
from user_hx2_model_validation import CoolPropFluid, hx2_geometry, load_cases, load_experiment_lookup


ROOT = Path(__file__).resolve().parents[1]
OUT_FILE = ROOT / "data" / "user_hx2_calibration_scan.xlsx"


def evaluate(heat_area_factor: float, bypass_fraction: float, cases, exp, props) -> dict[str, float]:
    geom, _ = hx2_geometry(heat_area_factor=heat_area_factor, bypass_fraction=bypass_fraction)
    th_errors = []
    tc_errors = []
    for case in cases:
        result = simulate_case(
            case,
            geom,
            n_segments=24,
            ambient_k=50.0,
            property_model=props,
            shooting_iterations=20,
        )
        th_errors.append(result.th_out_k - exp[result.case]["th_out_k"])
        tc_errors.append(result.tc_out_k - exp[result.case]["tc_out_k"])
    th_errors = np.asarray(th_errors, dtype=float)
    tc_errors = np.asarray(tc_errors, dtype=float)
    combined_abs = np.concatenate([np.abs(th_errors), np.abs(tc_errors)])
    combined_rmse = np.sqrt(np.mean(np.concatenate([th_errors, tc_errors]) ** 2))
    return {
        "heat_area_factor": heat_area_factor,
        "bypass_fraction": bypass_fraction,
        "mean_abs_th_error_k": float(np.mean(np.abs(th_errors))),
        "mean_abs_tc_error_k": float(np.mean(np.abs(tc_errors))),
        "max_abs_th_error_k": float(np.max(np.abs(th_errors))),
        "max_abs_tc_error_k": float(np.max(np.abs(tc_errors))),
        "combined_mean_abs_error_k": float(np.mean(combined_abs)),
        "combined_rmse_k": float(combined_rmse),
        "mean_th_error_k": float(np.mean(th_errors)),
        "mean_tc_error_k": float(np.mean(tc_errors)),
    }


def main() -> None:
    all_cases = load_cases()
    cases = all_cases[::4]
    exp = load_experiment_lookup()
    props = CoolPropFluid("Helium")

    results = []
    heat_factors = np.array([0.03, 0.05, 0.08, 0.10, 0.12, 0.15, 0.20, 0.25, 0.35, 0.55, 0.85, 1.00])
    for heat_factor in heat_factors:
        results.append(evaluate(float(heat_factor), 0.0, cases, exp, props))

    # A simple bypass implementation in the current fast model changes active
    # shell-side area, not outlet mixing. Scan it separately to see whether it
    # helps empirically.
    for bypass in np.array([0.0, 0.1, 0.2, 0.3, 0.45, 0.6]):
        results.append(evaluate(1.0, float(bypass), cases, exp, props))

    # Small 2D refinement near the expected heat-area-factor optimum.
    for heat_factor in np.array([0.05, 0.08, 0.10, 0.12, 0.15, 0.20]):
        for bypass in [0.0, 0.15, 0.3]:
            results.append(evaluate(float(heat_factor), float(bypass), cases, exp, props))

    coarse_results = sorted(results, key=lambda item: item["combined_mean_abs_error_k"])
    candidates = []
    for result in coarse_results[:6]:
        key = (round(result["heat_area_factor"], 6), round(result["bypass_fraction"], 6))
        if key not in candidates:
            candidates.append(key)

    results = []
    for heat_factor, bypass in candidates:
        results.append(evaluate(float(heat_factor), float(bypass), all_cases, exp, props))
    results = sorted(results, key=lambda item: item["combined_mean_abs_error_k"])

    wb = Workbook()
    ws = wb.active
    ws.title = "Calibration_Scan"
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
    print("Top 8 candidates:")
    for result in results[:8]:
        print(
            f"heat_area_factor={result['heat_area_factor']:.3f}, "
            f"bypass={result['bypass_fraction']:.3f}, "
            f"combined_MAE={result['combined_mean_abs_error_k']:.3f} K, "
            f"Th_MAE={result['mean_abs_th_error_k']:.3f} K, "
            f"Tc_MAE={result['mean_abs_tc_error_k']:.3f} K, "
            f"mean_errors=({result['mean_th_error_k']:+.3f}, {result['mean_tc_error_k']:+.3f}) K"
        )


if __name__ == "__main__":
    main()
