from __future__ import annotations

import numpy as np
from openpyxl import Workbook

from liu_heat_exchanger_model import ROOT, simulate_case
from user_hx2_fixed_length_shell_cap_rsm import (
    DIM_KEYS,
    FACTORS,
    bbd_3f_with_centers,
    fit_rsm_3f,
    geometry_from_design,
    optimize_rsm,
    real_values,
)
from user_hx2_model_validation import CoolPropFluid, load_cases
from validate_python_model_rsm import metrics


OUT_XLSX = ROOT / "data" / "user_hx2_fixed_length_bypass_scan.xlsx"
BYPASS_FRACTIONS = [
    0.0,
    0.005,
    0.01,
    0.02,
    0.05,
    0.10,
    0.20,
    0.40,
    0.60,
    0.70,
    0.80,
    0.85,
    0.90,
    0.95,
    0.98,
    0.99,
    1.00,
]


def a20_case():
    for case in load_cases():
        if case.case == 20:
            return case
    raise RuntimeError("A20 case not found")


def run_one(beta: float, props, case):
    rows = []
    for run, coded in enumerate(bbd_3f_with_centers(), start=1):
        values = real_values(coded)
        geom, status, dims = geometry_from_design(values, bypass_fraction=beta)
        base = [beta, run, *coded, values["A"], values["B"], values["C"], 510.0, status]
        dim_values = [dims.get(key) for key in DIM_KEYS]
        if geom is None:
            rows.append([*base, *dim_values])
            continue
        result = simulate_case(case, geom, n_segments=60, ambient_k=50.0, property_model=props, shooting_iterations=30)
        rows.append(
            [
                *base,
                *dim_values,
                result.nd_w,
                result.nt_w,
                result.nf_w,
                result.tc_out_k,
                result.th_out_k,
                result.heat_w,
                result.ph_out_mpa,
                result.pc_out_mpa,
            ]
        )

    status_index = 9
    nd_index = 10 + len(DIM_KEYS)
    pc_index = nd_index + 7
    valid_rows = [row for row in rows if row[status_index] == "valid"]
    coded_matrix = np.array([[row[2], row[3], row[4]] for row in valid_rows], dtype=float)
    nd_num = np.array([row[nd_index] for row in valid_rows], dtype=float)
    coeffs, nd_rsm = fit_rsm_3f(coded_matrix, nd_num)
    rsm_metrics = metrics(nd_num, nd_rsm)
    opt_coded, opt_nd = optimize_rsm(coeffs)
    opt_real = {factor.code: factor.real_from_coded(value) for factor, value in zip(FACTORS.values(), opt_coded)}
    _, opt_status, opt_dims = geometry_from_design(opt_real, bypass_fraction=beta)
    pressure_floor_count = sum(1 for row in valid_rows if float(row[pc_index]) <= 0.001001)
    return rows, coeffs, rsm_metrics, opt_real, opt_nd, opt_status, opt_dims, pressure_floor_count


def main() -> None:
    props = CoolPropFluid("Helium")
    case = a20_case()
    wb = Workbook()
    summary = wb.active
    summary.title = "Summary"
    summary.append(
        [
            "bypass_fraction",
            "valid_runs",
            "invalid_runs",
            "pressure_floor_runs",
            "mean_abs_relative_error_percent",
            "max_abs_relative_error_percent",
            "opt_Nd_RSM_W",
            "opt_fin_density_1_m",
            "opt_fin_envelope_diameter_mm",
            "opt_helix_center_radius_mm",
            "opt_shell_id_mm",
            "opt_cold_area_mm2",
            "opt_cold_dh_mm",
            "opt_main_cold_area_mm2",
            "opt_bypass_area_mm2",
            "opt_cold_flow_length_m",
        ]
    )
    detail = wb.create_sheet("DOE_Detail")
    detail.append(
        [
            "bypass_fraction",
            "Run",
            "A_coded",
            "B_coded",
            "C_coded",
            "fin_density_1_m",
            "fin_envelope_diameter_mm",
            "helix_center_radius_mm",
            "axial_length_mm",
            "status",
            *DIM_KEYS,
            "Nd_numerical_W",
            "Nt_W",
            "Nf_W",
            "Tc_out_model_K",
            "Th_out_model_K",
            "Q_model_W",
            "Ph_out_MPa",
            "Pc_model_MPa",
        ]
    )

    for beta in BYPASS_FRACTIONS:
        rows, coeffs, rsm_metrics, opt_real, opt_nd, opt_status, opt_dims, pressure_floor_count = run_one(beta, props, case)
        valid_runs = sum(1 for row in rows if row[9] == "valid")
        invalid_runs = len(rows) - valid_runs
        summary.append(
            [
                beta,
                valid_runs,
                invalid_runs,
                pressure_floor_count,
                rsm_metrics["mean_abs_relative_error_percent"],
                rsm_metrics["max_abs_relative_error_percent"],
                opt_nd,
                opt_real["A"],
                opt_real["B"],
                opt_real["C"],
                opt_dims.get("shell_id_mm"),
                opt_dims.get("cold_area_mm2"),
                opt_dims.get("cold_dh_mm"),
                opt_dims.get("main_cold_area_mm2"),
                opt_dims.get("bypass_area_mm2"),
                opt_dims.get("cold_flow_length_m"),
            ]
        )
        for row in rows:
            detail.append(row)
        print(
            f"beta={beta:g}: floor={pressure_floor_count}, "
            f"mean={rsm_metrics['mean_abs_relative_error_percent']:.3f}%, "
            f"max={rsm_metrics['max_abs_relative_error_percent']:.3f}%, "
            f"opt Nd={opt_nd:.3f}, A={opt_real['A']:.1f}, B={opt_real['B']:.1f}, C={opt_real['C']:.1f}"
        )

    OUT_XLSX.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT_XLSX)
    print(f"Wrote {OUT_XLSX}")


if __name__ == "__main__":
    main()
