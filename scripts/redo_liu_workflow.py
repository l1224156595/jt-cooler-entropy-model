from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from openpyxl import Workbook
from scipy.optimize import differential_evolution

from liu_heat_exchanger_model import CaseInput, CoolPropArgon, Geometry, ROOT, simulate_case
from plot_liu_rsm_validation import TABLE3_ROWS, code_variables
from validate_python_model_rsm import fit_quadratic_rsm, metrics, quadratic_features


OUT_DIR = ROOT / "figures" / "reproduced"
OUT_XLSX_TEMPLATE = "liu_style_redo_with_python_model_{suffix}.xlsx"
OUT_RSM_FIG_TEMPLATE = "liu_style_redo_nd_numerical_vs_rsm_{suffix}.png"
OUT_LIU_COMPARE_FIG_TEMPLATE = "liu_style_redo_nd_vs_liu_table3_{suffix}.png"


TERMS = ["1", "A", "B", "C", "D", "AB", "AC", "AD", "BC", "BD", "CD", "A2", "B2", "C2", "D2"]


def friction_coefficients(convention: str) -> tuple[float, float]:
    if convention == "liu_ng_legacy":
        return 0.184, 0.184
    if convention == "baki_corrected":
        return 0.046, 0.476
    raise ValueError(f"Unknown friction convention: {convention}")


def geometry_from_design(
    dt_mm: float,
    length_mm: float,
    rib_s: float,
    shell_mm: float,
    convention: str,
) -> Geometry:
    hot_f, cold_f = friction_coefficients(convention)
    tube_id = dt_mm * 1e-3
    tube_od = (dt_mm + 0.2) * 1e-3
    mandrel_od = 2.5e-3
    helix_diameter = max((mandrel_od + tube_od) * 0.8, tube_od)
    return Geometry(
        tube_id=tube_id,
        tube_od=tube_od,
        mandrel_od=mandrel_od,
        shell_id=shell_mm * 1e-3,
        tube_length=length_mm * 1e-3,
        axial_length=length_mm * 1e-3,
        rib_effect=rib_s,
        helix_diameter=helix_diameter,
        cold_area_factor=3.0,
        cold_dh_factor=4.0,
        cold_re_exponent=-0.2,
        hot_friction_coefficient=hot_f,
        cold_friction_coefficient=cold_f,
    )


def liu_case(run: int) -> CaseInput:
    return CaseInput(
        case=run,
        ph_in_mpa=15.0,
        pc_in_mpa=0.2,
        m_dot_g_s=0.32,
        th_in_k=293.15,
        tc_in_k=100.0,
        tc_out_exp_k=float("nan"),
    )


def predict_rsm(coeffs: np.ndarray, coded: np.ndarray) -> np.ndarray:
    return quadratic_features(np.asarray(coded, dtype=float).reshape(-1, 4)) @ coeffs


def coded_to_real(a: float, b: float, c: float, d: float) -> tuple[float, float, float, float]:
    return 0.4 + 0.1 * a, 300.0 + 200.0 * b, 7.5 + 4.5 * c, 7.5 + 2.5 * d


def save_scatter(path: Path, x: np.ndarray, y: np.ndarray, title: str, xlabel: str, ylabel: str) -> None:
    min_axis = min(float(np.min(x)), float(np.min(y))) - 0.5
    max_axis = max(float(np.max(x)), float(np.max(y))) + 0.5
    line = np.linspace(min_axis, max_axis, 100)
    plt.figure(figsize=(7.2, 6.0), dpi=180)
    plt.scatter(x, y, s=44, color="#2563eb", edgecolor="white", linewidth=0.7)
    plt.plot(line, line, color="#202020", linewidth=1.2, label="y = x")
    plt.plot(line, line * 1.02, color="#777777", linestyle="--", linewidth=1.0, label="+/-2%")
    plt.plot(line, line * 0.98, color="#777777", linestyle="--", linewidth=1.0)
    for idx, (xx, yy) in enumerate(zip(x, y), start=1):
        plt.annotate(str(idx), (xx, yy), xytext=(4, 3), textcoords="offset points", fontsize=7)
    plt.title(title)
    plt.xlabel(xlabel)
    plt.ylabel(ylabel)
    plt.xlim(min_axis, max_axis)
    plt.ylim(min_axis, max_axis)
    plt.grid(True, alpha=0.25)
    plt.legend(frameon=False, loc="upper left")
    plt.tight_layout()
    plt.savefig(path)
    plt.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Redo Liu-style RSM workflow with the Python JT model.")
    parser.add_argument(
        "--friction",
        default="baki_corrected",
        choices=["liu_ng_legacy", "baki_corrected"],
        help="Friction convention used in the numerical model.",
    )
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_xlsx = ROOT / "data" / OUT_XLSX_TEMPLATE.format(suffix=args.friction)
    out_rsm_fig = OUT_DIR / OUT_RSM_FIG_TEMPLATE.format(suffix=args.friction)
    out_liu_compare_fig = OUT_DIR / OUT_LIU_COMPARE_FIG_TEMPLATE.format(suffix=args.friction)
    props = CoolPropArgon()
    rows = []
    for run, dt, length, rib, shell, nd_liu in TABLE3_ROWS:
        geom = geometry_from_design(dt, length, rib, shell, args.friction)
        result = simulate_case(liu_case(run), geom, n_segments=60, property_model=props, shooting_iterations=30)
        a, b, c, d = code_variables(dt, length, rib, shell)
        rows.append(
            [
                run,
                dt,
                length,
                rib,
                shell,
                a,
                b,
                c,
                d,
                nd_liu,
                result.nd_w,
                result.nt_w,
                result.nf_w,
                result.tc_out_k,
                result.th_out_k,
                result.ph_out_mpa,
                result.pc_out_mpa,
            ]
        )

    coded = np.array([[row[5], row[6], row[7], row[8]] for row in rows], dtype=float)
    nd_liu = np.array([row[9] for row in rows], dtype=float)
    nd_num = np.array([row[10] for row in rows], dtype=float)
    coeffs, nd_rsm = fit_quadratic_rsm(coded, nd_num)
    rsm_metrics = metrics(nd_num, nd_rsm)
    liu_compare = metrics(nd_liu, nd_num)

    def objective(coded_vars: np.ndarray) -> float:
        return float(predict_rsm(coeffs, coded_vars)[0])

    opt = differential_evolution(objective, bounds=[(-1, 1), (-1, 1), (-1, 1), (-1, 1)], seed=20260626, polish=True)
    opt_a, opt_b, opt_c, opt_d = opt.x
    opt_dt, opt_l, opt_s, opt_ds = coded_to_real(opt_a, opt_b, opt_c, opt_d)
    opt_nd = float(opt.fun)

    wb = Workbook()
    ws = wb.active
    ws.title = "26_Runs"
    ws.append(
        [
            "Run",
            "Dt_mm",
            "L_mm",
            "S",
            "Ds_mm",
            "A_coded",
            "B_coded",
            "C_coded",
            "D_coded",
            "Nd_Liu_Table3_W",
            "Nd_Python_numerical_W",
            "Nt_W",
            "Nf_W",
            "Tc_out_K",
            "Th_out_K",
            "Ph_out_MPa",
            "Pc_out_MPa",
            "Nd_RSM_W",
            "RSM_minus_numerical_W",
            "RSM_abs_rel_error_percent",
            "Python_minus_Liu_W",
            "Python_vs_Liu_abs_rel_error_percent",
        ]
    )
    for row, pred in zip(rows, nd_rsm):
        ws.append(
            [
                *row,
                float(pred),
                float(pred - row[10]),
                float(abs(pred - row[10]) / abs(row[10]) * 100.0),
                float(row[10] - row[9]),
                float(abs(row[10] - row[9]) / abs(row[9]) * 100.0),
            ]
        )

    coeff_ws = wb.create_sheet("RSM_Coefficients")
    coeff_ws.append(["Term", "Coefficient"])
    for term, coeff in zip(TERMS, coeffs):
        coeff_ws.append([term, float(coeff)])

    opt_ws = wb.create_sheet("RSM_Optimum")
    opt_ws.append(["Metric", "Value"])
    opt_ws.append(["friction_convention", args.friction])
    opt_ws.append(["A_coded", float(opt_a)])
    opt_ws.append(["B_coded", float(opt_b)])
    opt_ws.append(["C_coded", float(opt_c)])
    opt_ws.append(["D_coded", float(opt_d)])
    opt_ws.append(["Dt_mm", float(opt_dt)])
    opt_ws.append(["L_mm", float(opt_l)])
    opt_ws.append(["S", float(opt_s)])
    opt_ws.append(["Ds_mm", float(opt_ds)])
    opt_ws.append(["Nd_RSM_min_W", opt_nd])

    summary = wb.create_sheet("Summary")
    summary.append(["Metric", "Value"])
    summary.append(["friction_convention", args.friction])
    for key, value in rsm_metrics.items():
        summary.append([f"RSM_internal_{key}", value])
    for key, value in liu_compare.items():
        summary.append([f"Python_vs_Liu_Table3_{key}", value])
    summary.append(["Model_note", "This reruns Liu's RSM workflow with the current Python model; it is not forced to match Liu Table 3."])
    wb.save(out_xlsx)

    save_scatter(
        out_rsm_fig,
        nd_num,
        nd_rsm,
        f"Liu-Style Redo: Numerical vs RSM ({args.friction})",
        "Nd Python numerical / W",
        "Nd Python RSM / W",
    )
    save_scatter(
        out_liu_compare_fig,
        nd_liu,
        nd_num,
        f"Liu-Style Redo: Python Nd vs Liu Table 3 ({args.friction})",
        "Nd Liu Table 3 / W",
        "Nd Python numerical / W",
    )

    print(f"Wrote {out_xlsx}")
    print(f"Wrote {out_rsm_fig}")
    print(f"Wrote {out_liu_compare_fig}")
    print(f"friction={args.friction}")
    print(f"internal RSM mean err={rsm_metrics['mean_abs_relative_error_percent']:.3f}%")
    print(f"internal RSM max err={rsm_metrics['max_abs_relative_error_percent']:.3f}%")
    print(f"Python vs Liu mean err={liu_compare['mean_abs_relative_error_percent']:.3f}%")
    print(
        "RSM optimum: "
        f"Dt={opt_dt:.4f} mm, L={opt_l:.2f} mm, S={opt_s:.3f}, Ds={opt_ds:.3f} mm, Nd={opt_nd:.3f} W"
    )


if __name__ == "__main__":
    main()
