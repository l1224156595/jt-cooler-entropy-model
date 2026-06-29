from __future__ import annotations

import itertools

import numpy as np
from openpyxl import Workbook

from liu_heat_exchanger_model import CoolPropArgon, ROOT, simulate_case
from plot_liu_rsm_validation import TABLE3_ROWS
from validate_python_model_rsm import geometry_from_liu_table3, liu_optimization_case


OUT_FILE = ROOT / "data" / "geometry_surrogate_nd_calibration.xlsx"


def run_candidate(props, helix_factor: float, cold_area_factor: float, cold_dh_factor: float):
    rows = []
    for run, dt, length, rib, shell, nd_liu in TABLE3_ROWS:
        geom = geometry_from_liu_table3(
            dt,
            length,
            rib,
            shell,
            helix_factor=helix_factor,
            cold_area_factor=cold_area_factor,
            cold_dh_factor=cold_dh_factor,
        )
        result = simulate_case(
            liu_optimization_case(run),
            geom,
            n_segments=35,
            property_model=props,
            shooting_iterations=26,
        )
        rows.append((run, nd_liu, result.nd_w, result.ph_out_mpa, result.pc_out_mpa))
    nd_liu = np.array([row[1] for row in rows], dtype=float)
    nd_py = np.array([row[2] for row in rows], dtype=float)
    rel = np.abs(nd_py - nd_liu) / nd_liu * 100.0
    bad = np.array([(row[2] > 1000.0 or row[3] <= 0.002 or row[4] <= 0.002) for row in rows])
    return {
        "rows": rows,
        "mean_rel": float(np.mean(rel)),
        "median_rel": float(np.median(rel)),
        "max_rel": float(np.max(rel)),
        "rmse": float(np.sqrt(np.mean((nd_py - nd_liu) ** 2))),
        "bad_count": int(np.sum(bad)),
    }


def main() -> None:
    props = CoolPropArgon()
    helix_factors = [0.5, 0.8, 1.0, 1.5, 2.0, 3.0]
    cold_area_factors = [1.0, 2.0, 3.0, 4.0, 6.0, 8.0]
    cold_dh_factors = [2.0, 4.0, 6.0, 8.0, 10.0]

    wb = Workbook()
    ws = wb.active
    ws.title = "Calibration"
    ws.append(
        [
            "helix_factor",
            "cold_area_factor",
            "cold_dh_factor",
            "bad_count",
            "mean_abs_rel_error_percent",
            "median_abs_rel_error_percent",
            "max_abs_rel_error_percent",
            "rmse_W",
        ]
    )

    best = None
    for hf, caf, cdf in itertools.product(helix_factors, cold_area_factors, cold_dh_factors):
        result = run_candidate(props, hf, caf, cdf)
        ws.append([hf, caf, cdf, result["bad_count"], result["mean_rel"], result["median_rel"], result["max_rel"], result["rmse"]])
        key = (result["bad_count"], result["mean_rel"])
        if best is None or key < best[0]:
            best = (key, hf, caf, cdf, result)

    detail = wb.create_sheet("Best_Detail")
    detail.append(["helix_factor", best[1]])
    detail.append(["cold_area_factor", best[2]])
    detail.append(["cold_dh_factor", best[3]])
    detail.append(["bad_count", best[4]["bad_count"]])
    detail.append(["mean_abs_rel_error_percent", best[4]["mean_rel"]])
    detail.append([])
    detail.append(["Run", "Nd_Liu_W", "Nd_Python_W", "Ph_out_MPa", "Pc_out_MPa", "Abs_rel_error_percent"])
    for run, nd_liu, nd_py, ph_out, pc_out in best[4]["rows"]:
        detail.append([run, nd_liu, nd_py, ph_out, pc_out, abs(nd_py - nd_liu) / nd_liu * 100.0])

    wb.save(OUT_FILE)
    print(f"Wrote {OUT_FILE}")
    print(
        "Best:",
        f"helix_factor={best[1]}",
        f"cold_area_factor={best[2]}",
        f"cold_dh_factor={best[3]}",
        f"bad_count={best[4]['bad_count']}",
        f"mean_rel={best[4]['mean_rel']:.2f}%",
        f"max_rel={best[4]['max_rel']:.2f}%",
    )


if __name__ == "__main__":
    main()
