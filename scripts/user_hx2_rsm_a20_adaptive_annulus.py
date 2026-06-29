from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from math import floor, pi

import matplotlib.pyplot as plt
import numpy as np
from matplotlib import cm
from openpyxl import Workbook, load_workbook
from scipy.stats import norm

from liu_heat_exchanger_model import Geometry, ROOT, simulate_case
from redo_liu_workflow import predict_rsm
from user_hx2_model_validation import CoolPropFluid, load_cases
from validate_python_model_rsm import fit_quadratic_rsm, metrics


OUT_DIR = ROOT / "figures" / "reproduced" / "user_hx2_rsm" / "adaptive_annulus"
DATA_DIR = ROOT / "data"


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

    def to_coded(self, value: np.ndarray) -> np.ndarray:
        return (value - self.center) / ((self.high - self.low) / 2.0)


FACTORS = {
    "A": Factor("A", "fin_density", "1/m", 180.0, 215.0, 250.0),
    "B": Factor("B", "fin_envelope_diameter", "mm", 12.0, 13.0, 14.0),
    "C": Factor("C", "helix_center_radius", "mm", 39.5, 39.75, 40.0),
    "D": Factor("D", "axial_length", "mm", 430.0, 510.0, 590.0),
}

TERMS = ["1", "A", "B", "C", "D", "AB", "AC", "AD", "BC", "BD", "CD", "A2", "B2", "C2", "D2"]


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
    return {factor.code: factor.real_from_coded(value) for factor, value in zip(FACTORS.values(), coded)}


def a20_case():
    for case in load_cases():
        if case.case == 20:
            return case
    raise RuntimeError("A20 case not found")


def annulus_bounds(
    fin_envelope_diameter: float,
    helix_radius: float,
    scenario: str,
    clearance: float = 0.5e-3,
) -> tuple[float, float]:
    """Return mandrel outer radius and shell inner radius.

    The radial annulus thickness is always fin_envelope_diameter + clearance.
    clearance_outer: fin envelope touches the mandrel side, clearance is outside.
    clearance_inner: fin envelope touches the shell side, clearance is inside.
    """
    if scenario == "clearance_outer":
        mandrel_radius = helix_radius - fin_envelope_diameter / 2.0
        shell_inner_radius = mandrel_radius + fin_envelope_diameter + clearance
    elif scenario == "clearance_inner":
        shell_inner_radius = helix_radius + fin_envelope_diameter / 2.0
        mandrel_radius = shell_inner_radius - fin_envelope_diameter - clearance
    else:
        raise ValueError(f"unknown scenario: {scenario}")
    return mandrel_radius, shell_inner_radius


def hx2_geometry_from_design(values: dict[str, float], scenario: str, heat_area_factor: float = 0.165) -> tuple[Geometry | None, str, dict[str, float]]:
    fin_density = values["A"]
    fin_envelope_diameter = values["B"] * 1.0e-3
    helix_radius = values["C"] * 1.0e-3
    axial_length = values["D"] * 1.0e-3

    tube_od = 6.35e-3
    tube_id = 5.35e-3
    fin_thickness = 0.5e-3
    mandrel_wall = 3.0e-3
    shell_wall = 2.5e-3
    pitch = fin_envelope_diameter + 1.0e-3

    mandrel_radius, shell_inner_radius = annulus_bounds(fin_envelope_diameter, helix_radius, scenario)
    mandrel_od = 2.0 * mandrel_radius
    mandrel_id = mandrel_od - 2.0 * mandrel_wall
    shell_id = 2.0 * shell_inner_radius
    shell_od = shell_id + 2.0 * shell_wall

    if mandrel_radius <= 0 or mandrel_id <= 0:
        return None, "invalid: mandrel wall makes inner diameter nonpositive", {}
    if fin_density * fin_thickness >= 0.98:
        return None, "invalid: fin density/thickness blocks fin pitch", {}

    inner_radius = helix_radius - fin_envelope_diameter / 2.0
    outer_radius = helix_radius + fin_envelope_diameter / 2.0
    if inner_radius < mandrel_radius - 1.0e-12:
        return None, "invalid: fin envelope intersects mandrel", {}
    if outer_radius > shell_inner_radius + 1.0e-12:
        return None, "invalid: fin envelope intersects shell", {}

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
    dims = {
        "mandrel_od_mm": mandrel_od * 1.0e3,
        "mandrel_id_mm": mandrel_id * 1.0e3,
        "shell_id_mm": shell_id * 1.0e3,
        "shell_od_mm": shell_od * 1.0e3,
        "annulus_radial_gap_mm": (shell_inner_radius - mandrel_radius) * 1.0e3,
        "cold_area_mm2": cold_area * 1.0e6,
        "cold_dh_mm": cold_dh * 1.0e3,
        "turns": turns,
        "tube_length_m": tube_length,
    }
    return geom, "valid", dims


def run_rsm(scenario: str) -> tuple[np.ndarray, dict[str, float], str]:
    props = CoolPropFluid("Helium")
    case = a20_case()
    rows = []
    for run, coded in enumerate(box_behnken_4f_with_two_centers(), start=1):
        values = real_values(coded)
        geom, status, dims = hx2_geometry_from_design(values, scenario)
        base = [run, *coded, values["A"], values["B"], values["C"], values["D"], status]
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

    valid_rows = [row for row in rows if row[9] == "valid"]
    coded_matrix = np.array([[row[1], row[2], row[3], row[4]] for row in valid_rows], dtype=float)
    nd_num = np.array([row[10 + len(DIM_KEYS)] for row in valid_rows], dtype=float)
    coeffs, nd_rsm = fit_quadratic_rsm(coded_matrix, nd_num)
    rsm_metrics = metrics(nd_num, nd_rsm)

    out_xlsx = DATA_DIR / f"user_hx2_a20_rsm_adaptive_annulus_{scenario}.xlsx"
    write_workbook(out_xlsx, scenario, rows, valid_rows, coeffs, nd_rsm, rsm_metrics)
    plot_validation(scenario, nd_num, nd_rsm)
    plot_surfaces(scenario, coeffs)
    return coeffs, rsm_metrics, str(out_xlsx)


DIM_KEYS = [
    "mandrel_od_mm",
    "mandrel_id_mm",
    "shell_id_mm",
    "shell_od_mm",
    "annulus_radial_gap_mm",
    "cold_area_mm2",
    "cold_dh_mm",
    "turns",
    "tube_length_m",
]


def write_workbook(
    out_xlsx,
    scenario: str,
    rows: list[list[float | str | None]],
    valid_rows: list[list[float | str | None]],
    coeffs: np.ndarray,
    nd_rsm: np.ndarray,
    rsm_metrics: dict[str, float],
) -> None:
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
            *DIM_KEYS,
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
    nd_index = 10 + len(DIM_KEYS)
    for row in rows:
        if row[9] != "valid":
            ws.append([*row, *([None] * 11)])
            continue
        pred = float(pred_by_run[row[0]])
        nd = float(row[nd_index])
        ws.append([*row, pred, nd - pred, abs(nd - pred) / abs(nd) * 100.0])

    coeff_ws = wb.create_sheet("RSM_Coefficients")
    coeff_ws.append(["Term", "Coefficient"])
    for term, coeff in zip(TERMS, coeffs):
        coeff_ws.append([term, float(coeff)])

    summary = wb.create_sheet("Summary")
    summary.append(["Metric", "Value"])
    summary.append(["representative_case", "A20"])
    summary.append(["scenario", scenario])
    summary.append(["valid_runs", len(valid_rows)])
    summary.append(["invalid_runs", len(rows) - len(valid_rows)])
    summary.append(["heat_area_factor", 0.165])
    summary.append(["annulus_constraint", "shell_id/2 - mandrel_od/2 = fin_envelope_diameter + 0.5 mm"])
    summary.append(["clearance_outer", "fin envelope tangent to mandrel side; 0.5 mm clearance outside"])
    summary.append(["clearance_inner", "fin envelope tangent to shell side; 0.5 mm clearance inside"])
    for key, value in rsm_metrics.items():
        summary.append([key, value])

    out_xlsx.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_xlsx)


def plot_validation(scenario: str, nd_num: np.ndarray, nd_rsm: np.ndarray) -> None:
    scenario_dir = OUT_DIR / scenario
    scenario_dir.mkdir(parents=True, exist_ok=True)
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
    plt.title(f"HX2 A20 adaptive annulus: {scenario}")
    plt.xlim(min_axis, max_axis)
    plt.ylim(min_axis, max_axis)
    plt.grid(True, alpha=0.22)
    plt.legend(frameon=False, loc="upper left")
    plt.tight_layout()
    plt.savefig(scenario_dir / f"predicted_vs_numerical_{scenario}.png", bbox_inches="tight")
    plt.close()

    residuals = nd_num - nd_rsm
    standardized = (residuals - np.mean(residuals)) / np.std(residuals, ddof=1)
    sorted_res = np.sort(standardized)
    probabilities = (np.arange(1, len(sorted_res) + 1) - 0.5) / len(sorted_res)
    scores = norm.ppf(probabilities)
    fit = np.polyfit(sorted_res, scores, 1)
    ref_x = np.linspace(sorted_res.min(), sorted_res.max(), 100)
    plt.figure(figsize=(6.7, 5.7), dpi=180)
    plt.scatter(sorted_res, scores, s=38, color="#22c55e", edgecolor="black", linewidth=0.65)
    plt.plot(ref_x, fit[0] * ref_x + fit[1], color="#ef4444", linewidth=1.1)
    ticks = np.array([1, 2, 5, 10, 20, 30, 50, 70, 80, 90, 95, 98, 99], dtype=float)
    plt.yticks(norm.ppf(ticks / 100.0), [f"{item:g}" for item in ticks])
    plt.ylim(norm.ppf(0.005), norm.ppf(0.995))
    plt.xlabel("Internally studentized residuals")
    plt.ylabel("Normal % probability")
    plt.title(f"HX2 A20 residuals: {scenario}")
    plt.grid(True, alpha=0.22)
    plt.tight_layout()
    plt.savefig(scenario_dir / f"residual_normal_plot_{scenario}.png", bbox_inches="tight")
    plt.close()


def axis_label(factor: Factor) -> str:
    return f"{factor.code}: {factor.name} / {factor.unit}"


def coded_grid(x_factor: Factor, y_factor: Factor, x_grid: np.ndarray, y_grid: np.ndarray) -> np.ndarray:
    coded_values = {code: np.zeros_like(x_grid, dtype=float) for code in FACTORS}
    coded_values[x_factor.code] = x_factor.to_coded(x_grid)
    coded_values[y_factor.code] = y_factor.to_coded(y_grid)
    return np.column_stack([coded_values[code].ravel() for code in ["A", "B", "C", "D"]])


def plot_surfaces(scenario: str, coeffs: np.ndarray) -> None:
    scenario_dir = OUT_DIR / scenario / "surfaces"
    scenario_dir.mkdir(parents=True, exist_ok=True)
    for fig_index, (x_code, y_code) in enumerate(combinations(["A", "B", "C", "D"], 2), start=1):
        x_factor = FACTORS[x_code]
        y_factor = FACTORS[y_code]
        x_values = np.linspace(x_factor.low, x_factor.high, 141)
        y_values = np.linspace(y_factor.low, y_factor.high, 141)
        x_grid, y_grid = np.meshgrid(x_values, y_values)
        nd = predict_rsm(coeffs, coded_grid(x_factor, y_factor, x_grid, y_grid)).reshape(x_grid.shape)
        min_idx = np.unravel_index(np.argmin(nd), nd.shape)
        min_x = float(x_grid[min_idx])
        min_y = float(y_grid[min_idx])
        min_nd = float(nd[min_idx])
        levels = np.linspace(float(np.floor(nd.min())), float(np.ceil(nd.max())), 11)

        fig = plt.figure(figsize=(12.8, 5.7), dpi=180)
        gs = fig.add_gridspec(1, 2, width_ratios=[1.02, 1.05], wspace=0.25)
        ax1 = fig.add_subplot(gs[0, 0])
        filled = ax1.contourf(x_grid, y_grid, nd, levels=90, cmap="turbo")
        lines = ax1.contour(x_grid, y_grid, nd, levels=levels, colors="#202020", linewidths=0.72)
        ax1.clabel(lines, inline=True, fontsize=8, fmt="%.1f")
        ax1.scatter([min_x], [min_y], s=34, color="white", edgecolor="#111111", linewidth=1.0, zorder=4)
        ax1.set_xlabel(axis_label(x_factor))
        ax1.set_ylabel(axis_label(y_factor))
        ax1.set_xlim(x_factor.low, x_factor.high)
        ax1.set_ylim(y_factor.low, y_factor.high)
        ax1.set_title("(a) Contour plot")
        fig.colorbar(filled, ax=ax1, fraction=0.046, pad=0.035, label=r"$N_d$ / W")

        ax2 = fig.add_subplot(gs[0, 1], projection="3d")
        surf = ax2.plot_surface(
            x_grid,
            y_grid,
            nd,
            cmap=cm.turbo,
            linewidth=0.24,
            edgecolor=(0, 0, 0, 0.24),
            antialiased=True,
            alpha=0.96,
        )
        ax2.contour(x_grid, y_grid, nd, zdir="z", offset=float(nd.min()) - 1.0, levels=levels, cmap=cm.turbo)
        ax2.scatter([min_x], [min_y], [min_nd], color="white", edgecolor="#111111", s=30)
        ax2.set_xlabel(axis_label(x_factor), labelpad=8)
        ax2.set_ylabel(axis_label(y_factor), labelpad=8)
        ax2.set_zlabel(r"$N_d$ / W", labelpad=6)
        ax2.set_xlim(x_factor.low, x_factor.high)
        ax2.set_ylim(y_factor.low, y_factor.high)
        ax2.set_zlim(float(nd.min()) - 1.0, float(nd.max()) + 1.0)
        ax2.set_title("(b) 3-D surface plot")
        ax2.view_init(elev=28, azim=-132)
        fig.colorbar(surf, ax=ax2, fraction=0.045, pad=0.08, label=r"$N_d$ / W")
        fixed = [f"{factor.code}={factor.center:g}" for code, factor in FACTORS.items() if code not in {x_code, y_code}]
        fig.suptitle(
            f"HX2 A20 adaptive annulus {scenario}: {x_factor.name} and {y_factor.name} on $N_d$\n"
            f"fixed {', '.join(fixed)}",
            y=1.02,
            fontsize=13,
        )
        fig.text(
            0.5,
            0.015,
            f"Minimum on this slice: {x_code}={min_x:.4g}, {y_code}={min_y:.4g}, Nd={min_nd:.3f} W",
            ha="center",
            fontsize=9,
        )
        fig.tight_layout(rect=[0, 0.04, 1, 0.97])
        fig.savefig(scenario_dir / f"surface_{fig_index}_{x_code}{y_code}_{scenario}.png", bbox_inches="tight")
        plt.close(fig)


def main() -> None:
    for scenario in ["clearance_outer", "clearance_inner"]:
        coeffs, rsm_metrics, out_xlsx = run_rsm(scenario)
        print(f"Wrote {out_xlsx}")
        print(f"{scenario}: mean err={rsm_metrics['mean_abs_relative_error_percent']:.3f}%")
        print(f"{scenario}: max err={rsm_metrics['max_abs_relative_error_percent']:.3f}%")
        print("Equation:")
        for term, coeff in zip(TERMS, coeffs):
            print(f"  {term}: {coeff:.9g}")


if __name__ == "__main__":
    main()
