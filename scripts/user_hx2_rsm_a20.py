from __future__ import annotations

from dataclasses import dataclass
from math import floor, pi
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from openpyxl import Workbook
from scipy.stats import norm

from liu_heat_exchanger_model import Geometry, ROOT, simulate_case
from user_hx2_model_validation import CoolPropFluid, load_cases
from validate_python_model_rsm import fit_quadratic_rsm, metrics, quadratic_features


OUT_XLSX = ROOT / "data" / "user_hx2_a20_rsm_baki_corrected.xlsx"
OUT_DIR = ROOT / "figures" / "reproduced" / "user_hx2_rsm"
OUT_RESIDUAL_FIG = OUT_DIR / "user_hx2_a20_rsm_residual_normal_plot.png"
OUT_PREDICT_FIG = OUT_DIR / "user_hx2_a20_rsm_predicted_vs_numerical.png"


@dataclass(frozen=True)
class Factor:
    code: str
    name: str
    unit: str
    low: float
    center: float
    high: float

    def real_from_coded(self, coded: float) -> float:
        return self.center + coded * (self.high - self.low) / 2.0


FACTORS = [
    Factor("A", "fin_density", "1/m", 180.0, 215.0, 250.0),
    Factor("B", "fin_envelope_diameter", "mm", 12.0, 13.0, 14.0),
    Factor("C", "helix_center_radius", "mm", 39.5, 39.75, 40.0),
    Factor("D", "axial_length", "mm", 430.0, 510.0, 590.0),
]


def box_behnken_4f_with_two_centers() -> list[tuple[float, float, float, float]]:
    rows: list[tuple[float, float, float, float]] = []
    for i in range(4):
        for j in range(i + 1, 4):
            for vi in [-1.0, 1.0]:
                for vj in [-1.0, 1.0]:
                    row = [0.0, 0.0, 0.0, 0.0]
                    row[i] = vi
                    row[j] = vj
                    rows.append(tuple(row))
    rows.extend([(0.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 0.0)])
    return rows


def real_values(coded: tuple[float, float, float, float]) -> dict[str, float]:
    return {factor.code: factor.real_from_coded(value) for factor, value in zip(FACTORS, coded)}


def hx2_geometry_from_design(values: dict[str, float], heat_area_factor: float = 0.165) -> tuple[Geometry, str]:
    fin_density = values["A"]
    fin_envelope_diameter = values["B"] * 1.0e-3
    helix_radius = values["C"] * 1.0e-3
    axial_length = values["D"] * 1.0e-3

    tube_od = 6.35e-3
    tube_id = 5.35e-3
    fin_thickness = 0.5e-3
    mandrel_od = 65.0e-3
    shell_id = 94.0e-3
    pitch = fin_envelope_diameter + 1.0e-3
    shell_radius = shell_id / 2.0
    mandrel_radius = mandrel_od / 2.0

    inner_radius = helix_radius - fin_envelope_diameter / 2.0
    outer_radius = helix_radius + fin_envelope_diameter / 2.0
    if inner_radius < mandrel_radius - 1.0e-12:
        return None, "invalid: fin envelope intersects mandrel"
    if outer_radius > shell_radius + 1.0e-12:
        return None, "invalid: fin envelope intersects shell"
    if fin_density * fin_thickness >= 0.98:
        return None, "invalid: fin density/thickness blocks fin pitch"

    turns = max(floor(axial_length / pitch), 1)
    tube_length = turns * ((2.0 * pi * helix_radius) ** 2 + pitch**2) ** 0.5
    annulus_area = pi * (shell_id**2 - mandrel_od**2) / 4.0
    swept_area = pi * (outer_radius**2 - inner_radius**2)
    cold_area = max(annulus_area - swept_area, 1.0e-8)
    wetted_perimeter = pi * shell_id + pi * mandrel_od + 2.0 * pi * (2.0 * helix_radius)
    cold_dh = 4.0 * cold_area / wetted_perimeter
    fin_perimeter = pi * (
        0.5 * fin_density * (fin_envelope_diameter**2 - tube_od**2)
        + tube_od * (1.0 - fin_density * fin_thickness)
    )

    geom = Geometry(
        tube_id=tube_id,
        tube_od=tube_od,
        mandrel_od=mandrel_od,
        shell_id=shell_id,
        tube_length=tube_length,
        axial_length=axial_length,
        wall_k=450.0,
        helix_diameter=2.0 * helix_radius,
        cold_area_override=cold_area,
        cold_dh_override=cold_dh,
        cold_heat_perimeter_override=fin_perimeter * heat_area_factor,
        cold_heat_uses_axial_length=False,
        hot_friction_coefficient=0.046,
        cold_friction_coefficient=0.476,
        cold_re_exponent=-0.4,
    )
    return geom, "valid"


def a20_case():
    for case in load_cases():
        if case.case == 20:
            return case
    raise RuntimeError("A20 case not found")


def save_residual_plot(residuals: np.ndarray) -> None:
    standardized = (residuals - np.mean(residuals)) / np.std(residuals, ddof=1)
    order = np.argsort(standardized)
    sorted_res = standardized[order]
    n = len(sorted_res)
    probabilities = (np.arange(1, n + 1) - 0.5) / n
    normal_scores = norm.ppf(probabilities)
    fit = np.polyfit(sorted_res, normal_scores, 1)
    ref_res = np.linspace(sorted_res.min(), sorted_res.max(), 100)
    ref_scores = fit[0] * ref_res + fit[1]

    plt.figure(figsize=(6.7, 5.7), dpi=180)
    plt.scatter(sorted_res, normal_scores, s=38, color="#22c55e", edgecolor="black", linewidth=0.65)
    plt.plot(ref_res, ref_scores, color="#ef4444", linewidth=1.1)
    plt.xlabel("Internally studentized residuals")
    plt.ylabel("Normal % probability")
    plt.title("HX2 A20 RSM: normal plot of residuals")
    plt.grid(True, alpha=0.22)
    probability_ticks = np.array([1, 2, 5, 10, 20, 30, 50, 70, 80, 90, 95, 98, 99], dtype=float)
    plt.yticks(norm.ppf(probability_ticks / 100.0), [f"{item:g}" for item in probability_ticks])
    plt.ylim(norm.ppf(0.005), norm.ppf(0.995))
    plt.tight_layout()
    plt.savefig(OUT_RESIDUAL_FIG, bbox_inches="tight")
    plt.close()


def save_predicted_vs_actual(nd_num: np.ndarray, nd_rsm: np.ndarray) -> None:
    min_axis = min(float(nd_num.min()), float(nd_rsm.min())) - 1.0
    max_axis = max(float(nd_num.max()), float(nd_rsm.max())) + 1.0
    line = np.linspace(min_axis, max_axis, 100)

    plt.figure(figsize=(6.7, 5.7), dpi=180)
    plt.scatter(nd_num, nd_rsm, s=42, color="#facc15", edgecolor="black", linewidth=0.65)
    plt.plot(line, line, color="black", linewidth=1.2, label="y = x")
    plt.plot(line, line * 1.02, color="black", linewidth=1.0, label="+/-2%")
    plt.plot(line, line * 0.98, color="black", linewidth=1.0)
    plt.xlabel(r"$N_d$ numerical / W")
    plt.ylabel(r"$N_d$ RSM predicted / W")
    plt.title("HX2 A20 RSM predictions versus numerical results")
    plt.xlim(min_axis, max_axis)
    plt.ylim(min_axis, max_axis)
    plt.grid(True, alpha=0.22)
    plt.legend(frameon=False, loc="upper left")
    plt.tight_layout()
    plt.savefig(OUT_PREDICT_FIG, bbox_inches="tight")
    plt.close()


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    props = CoolPropFluid("Helium")
    case = a20_case()
    rows = []
    for run, coded in enumerate(box_behnken_4f_with_two_centers(), start=1):
        values = real_values(coded)
        geom, status = hx2_geometry_from_design(values)
        if geom is None:
            rows.append([run, *coded, values["A"], values["B"], values["C"], values["D"], status])
            continue
        result = simulate_case(case, geom, n_segments=60, ambient_k=50.0, property_model=props, shooting_iterations=30)
        rows.append(
            [
                run,
                *coded,
                values["A"],
                values["B"],
                values["C"],
                values["D"],
                status,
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

    valid_rows = [row for row in rows if row[9] == "valid"]
    coded_matrix = np.array([[row[1], row[2], row[3], row[4]] for row in valid_rows], dtype=float)
    nd_num = np.array([row[10] for row in valid_rows], dtype=float)
    coeffs, nd_rsm = fit_quadratic_rsm(coded_matrix, nd_num)
    rsm_metrics = metrics(nd_num, nd_rsm)
    residuals = nd_num - nd_rsm

    wb = Workbook()
    ws = wb.active
    ws.title = "A20_BBD_Runs"
    ws.append(
        [
            "Run",
            "A_coded",
            "B_coded",
            "C_coded",
            "D_coded",
            "fin_density_1_m",
            "fin_envelope_diameter_mm",
            "helix_center_radius_mm",
            "axial_length_mm",
            "status",
            "Nd_numerical_W",
            "Nt_W",
            "Nf_W",
            "Tc_out_model_K",
            "Th_out_model_K",
            "Q_model_W",
            "Ph_out_MPa",
            "Pc_model_MPa",
            "Nd_RSM_W",
            "Residual_Nd_minus_RSM_W",
            "Abs_relative_error_percent",
        ]
    )
    pred_by_run = {valid_rows[i][0]: nd_rsm[i] for i in range(len(valid_rows))}
    for row in rows:
        if row[9] != "valid":
            ws.append([*row, None, None, None, None, None, None, None, None, None, None, None, None])
            continue
        pred = float(pred_by_run[row[0]])
        nd = float(row[10])
        ws.append([*row, pred, nd - pred, abs(nd - pred) / abs(nd) * 100.0])

    coeff_ws = wb.create_sheet("RSM_Coefficients")
    terms = ["1", "A", "B", "C", "D", "AB", "AC", "AD", "BC", "BD", "CD", "A2", "B2", "C2", "D2"]
    coeff_ws.append(["Term", "Coefficient"])
    for term, coeff in zip(terms, coeffs):
        coeff_ws.append([term, float(coeff)])

    summary = wb.create_sheet("Summary")
    summary.append(["Metric", "Value"])
    summary.append(["representative_case", "A20"])
    summary.append(["valid_runs", len(valid_rows)])
    summary.append(["invalid_runs", len(rows) - len(valid_rows)])
    summary.append(["heat_area_factor", 0.165])
    for key, value in rsm_metrics.items():
        summary.append([key, value])
    summary.append(["note", "Constrained first DOE. Current HX2 geometry lies on a geometric boundary, so Df/Rhel levels are shifted to keep all BBD points feasible."])

    OUT_XLSX.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT_XLSX)
    save_residual_plot(residuals)
    save_predicted_vs_actual(nd_num, nd_rsm)

    print(f"Wrote {OUT_XLSX}")
    print(f"Wrote {OUT_RESIDUAL_FIG}")
    print(f"Wrote {OUT_PREDICT_FIG}")
    print(f"valid runs={len(valid_rows)}, invalid runs={len(rows) - len(valid_rows)}")
    print(f"RSM mean abs rel err={rsm_metrics['mean_abs_relative_error_percent']:.3f}%")
    print(f"RSM max abs rel err={rsm_metrics['max_abs_relative_error_percent']:.3f}%")


if __name__ == "__main__":
    main()
