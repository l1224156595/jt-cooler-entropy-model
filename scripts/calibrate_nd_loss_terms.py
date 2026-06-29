from __future__ import annotations

from math import pi

import numpy as np
from openpyxl import Workbook
from scipy.optimize import nnls

from liu_heat_exchanger_model import CoolPropArgon, ROOT, simulate_case
from plot_liu_rsm_validation import TABLE3_ROWS
from validate_python_model_rsm import geometry_from_liu_table3, liu_optimization_case


OUT_FILE = ROOT / "data" / "nd_loss_term_calibration.xlsx"
TR = 293.15


def derived_features(result, geom, dt_mm: float, length_mm: float, shell_mm: float) -> dict[str, float]:
    l_axial = max(length_mm * 1e-3, 1e-9)
    shell_id = shell_mm * 1e-3
    tube_od = (dt_mm + 0.2) * 1e-3
    mandrel_od = 2.5e-3
    mandrel_id = 2.3e-3

    t_c_mean = max((100.0 + result.tc_out_k) / 2.0, 1.0)
    t_h_mean = max((293.15 + result.th_out_k) / 2.0, 1.0)
    dt_end = 293.15 - 100.0

    area_mandrel = pi * (mandrel_od**2 - mandrel_id**2) / 4.0
    area_shell_wall = pi * ((shell_id + 0.3e-3) ** 2 - shell_id**2) / 4.0
    area_tube_wall = pi * ((tube_od**2 - (dt_mm * 1e-3) ** 2)) / 4.0
    outside_area_shell = pi * shell_id * l_axial

    exergy_to_cold_from_ambient = max(TR * (1.0 / t_c_mean - 1.0 / TR), 0.0)
    exergy_between_streams = max(TR * (1.0 / t_c_mean - 1.0 / t_h_mean), 0.0)

    return {
        "const": 1.0,
        "Nt_base": result.nt_w,
        "Nf_base": result.nf_w,
        "solid_cond_mandrel": exergy_between_streams * area_mandrel / l_axial * dt_end,
        "solid_cond_shell": exergy_to_cold_from_ambient * area_shell_wall / l_axial * dt_end,
        "solid_cond_tube_wall": exergy_between_streams * area_tube_wall / l_axial * dt_end,
        "ambient_shell_leak": exergy_to_cold_from_ambient * outside_area_shell * max(TR - t_c_mean, 0.0),
        "short_length_penalty": 1.0 / l_axial,
        "small_diameter_penalty": 1.0 / max(dt_mm, 1e-9),
    }


def main() -> None:
    props = CoolPropArgon()
    rows = []
    feature_dicts = []
    y = []

    for run, dt, length, rib, shell, nd_liu in TABLE3_ROWS:
        geom = geometry_from_liu_table3(
            dt,
            length,
            rib,
            shell,
            helix_factor=0.8,
            cold_area_factor=3.0,
            cold_dh_factor=4.0,
        )
        result = simulate_case(
            liu_optimization_case(run),
            geom,
            n_segments=50,
            property_model=props,
            shooting_iterations=30,
        )
        features = derived_features(result, geom, dt, length, shell)
        rows.append((run, dt, length, rib, shell, nd_liu, result))
        feature_dicts.append(features)
        y.append(nd_liu)

    # Keep base Nt and Nf as mandatory-ish terms by fitting them together with
    # physically inspired missing-loss features.
    feature_names = [
        "Nt_base",
        "Nf_base",
        "solid_cond_mandrel",
        "solid_cond_shell",
        "solid_cond_tube_wall",
        "ambient_shell_leak",
        "const",
    ]
    x = np.array([[fd[name] for name in feature_names] for fd in feature_dicts], dtype=float)
    y_arr = np.array(y, dtype=float)
    coeffs, residual_norm = nnls(x, y_arr)
    y_pred = x @ coeffs
    rel = np.abs(y_pred - y_arr) / y_arr * 100.0

    wb = Workbook()
    ws = wb.active
    ws.title = "Nd_Loss_Term_Fit"
    ws.append(
        [
            "Run",
            "Dt_mm",
            "L_mm",
            "S",
            "Ds_mm",
            "Nd_Liu_W",
            "Nd_base_W",
            "Nt_base_W",
            "Nf_base_W",
            "Nd_loss_model_W",
            "Loss_model_minus_Liu_W",
            "Abs_rel_error_percent",
            *feature_names,
        ]
    )
    for row, fd, pred, err in zip(rows, feature_dicts, y_pred, rel):
        run, dt, length, rib, shell, nd_liu, result = row
        ws.append(
            [
                run,
                dt,
                length,
                rib,
                shell,
                nd_liu,
                result.nd_w,
                result.nt_w,
                result.nf_w,
                float(pred),
                float(pred - nd_liu),
                float(err),
                *[fd[name] for name in feature_names],
            ]
        )

    coeff_ws = wb.create_sheet("Coefficients")
    coeff_ws.append(["Feature", "Coefficient"])
    for name, coeff in zip(feature_names, coeffs):
        coeff_ws.append([name, float(coeff)])

    summary = wb.create_sheet("Summary")
    summary.append(["Metric", "Value"])
    summary.append(["Mean_abs_rel_error_percent", float(np.mean(rel))])
    summary.append(["Max_abs_rel_error_percent", float(np.max(rel))])
    summary.append(["RMSE_W", float(np.sqrt(np.mean((y_pred - y_arr) ** 2)))])
    summary.append(["Residual_norm", float(residual_norm)])
    summary.append(["Note", "Nonnegative least-squares fit to diagnose missing Nd terms; not yet a validated physical model."])
    wb.save(OUT_FILE)

    print(f"Wrote {OUT_FILE}")
    print("Coefficients:")
    for name, coeff in zip(feature_names, coeffs):
        print(f"  {name}: {coeff:.6g}")
    print(f"mean abs rel err = {np.mean(rel):.3f}%")
    print(f"max abs rel err = {np.max(rel):.3f}%")


if __name__ == "__main__":
    main()
