from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from math import floor, pi

import matplotlib.pyplot as plt
import numpy as np
from matplotlib import cm
from openpyxl import Workbook
from scipy.optimize import minimize

from liu_heat_exchanger_model import Geometry, ROOT, simulate_case
from redo_liu_workflow import predict_rsm
from user_hx2_model_validation import CoolPropFluid, load_cases
from validate_python_model_rsm import metrics


OUT_XLSX = ROOT / "data" / "user_hx2_a20_fixed_length_compact_high_radius_f_enh_1p2_rsm.xlsx"
OUT_DIR = ROOT / "figures" / "reproduced" / "user_hx2_rsm" / "fixed_length_compact_high_radius_f_enh_1p2"
SHELL_SIDE_HEAT_ENHANCEMENT_FACTOR = 1.2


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
    "A": Factor("A", "fin density", "1/m", 420.0, 500.0, 580.0),
    "B": Factor("B", "fin envelope diameter", "mm", 8.0, 10.0, 12.0),
    "C": Factor("C", "helix center radius", "mm", 58.0, 62.75, 67.5),
}
TERMS = ["1", "A", "B", "C", "AB", "AC", "BC", "A2", "B2", "C2"]


def bbd_3f_with_centers() -> list[tuple[float, float, float]]:
    rows: list[tuple[float, float, float]] = []
    for i in range(3):
        for j in range(i + 1, 3):
            for vi in [-1.0, 1.0]:
                for vj in [-1.0, 1.0]:
                    row = [0.0, 0.0, 0.0]
                    row[i] = vi
                    row[j] = vj
                    rows.append(tuple(row))
    rows.extend([(0.0, 0.0, 0.0)] * 3)
    return rows


def features_3f(x: np.ndarray) -> np.ndarray:
    a = x[:, 0]
    b = x[:, 1]
    c = x[:, 2]
    return np.column_stack([np.ones(len(x)), a, b, c, a * b, a * c, b * c, a**2, b**2, c**2])


def fit_rsm_3f(coded: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    coeffs, *_ = np.linalg.lstsq(features_3f(coded), y, rcond=None)
    return coeffs, features_3f(coded) @ coeffs


def predict_3f(coeffs: np.ndarray, coded: np.ndarray) -> np.ndarray:
    return features_3f(coded) @ coeffs


def real_values(coded: tuple[float, float, float]) -> dict[str, float]:
    return {factor.code: factor.real_from_coded(value) for factor, value in zip(FACTORS.values(), coded)}


def a20_case():
    for case in load_cases():
        if case.case == 20:
            return case
    raise RuntimeError("A20 case not found")


def geometry_from_design(
    values: dict[str, float],
    shell_side_heat_enhancement_factor: float = SHELL_SIDE_HEAT_ENHANCEMENT_FACTOR,
    bypass_fraction: float = 0.0,
    heat_area_factor: float | None = None,
) -> tuple[Geometry | None, str, dict[str, float]]:
    if heat_area_factor is not None:
        shell_side_heat_enhancement_factor = heat_area_factor
    fin_density = values["A"]
    fin_envelope_diameter = values["B"] * 1.0e-3
    helix_radius = values["C"] * 1.0e-3
    axial_length = 510.0e-3

    tube_od = 6.35e-3
    tube_id = 5.35e-3
    fin_thickness = 0.5e-3
    mandrel_wall = 3.0e-3
    shell_wall = 2.5e-3
    clearance = 0.5e-3
    shell_id_cap = 148.0e-3
    shell_inner_radius_cap = shell_id_cap / 2.0
    pitch = fin_envelope_diameter + 1.0e-3

    fin_inner_radius = helix_radius - fin_envelope_diameter / 2.0
    fin_outer_radius = helix_radius + fin_envelope_diameter / 2.0
    shell_inner_radius_needed = fin_outer_radius + clearance
    shell_inner_radius = min(shell_inner_radius_needed, shell_inner_radius_cap)
    shell_capped = shell_inner_radius_needed > shell_inner_radius_cap + 1.0e-12
    if fin_outer_radius > shell_inner_radius + 1.0e-12:
        return None, "invalid: fin envelope exceeds 148 mm shell ID cap", {}

    mandrel_radius = shell_inner_radius - fin_envelope_diameter - clearance
    if mandrel_radius > fin_inner_radius + 1.0e-12:
        return None, "invalid: mandrel intersects fin envelope", {}
    if mandrel_radius <= mandrel_wall:
        return None, "invalid: mandrel wall makes inner diameter nonpositive", {}
    fin_pitch_along_tube = 1.0 / fin_density
    fin_channel_gap = fin_pitch_along_tube - fin_thickness
    fin_height = (fin_envelope_diameter - tube_od) / 2.0
    if fin_channel_gap <= 0.0:
        return None, "invalid: fin density/thickness blocks fin channel", {}
    if fin_height <= 0.0:
        return None, "invalid: fin envelope smaller than tube OD", {}

    mandrel_od = 2.0 * mandrel_radius
    mandrel_id = mandrel_od - 2.0 * mandrel_wall
    shell_id = 2.0 * shell_inner_radius
    shell_od = shell_id + 2.0 * shell_wall

    turns = max(floor(axial_length / pitch), 1)
    tube_length = turns * ((2.0 * pi * helix_radius) ** 2 + pitch**2) ** 0.5
    annulus_radial_gap = shell_inner_radius - mandrel_radius
    free_fraction = max(1.0 - fin_density * fin_thickness, 1.0e-6)
    cold_area = max(2.0 * pi * helix_radius * fin_height * free_fraction, 1.0e-10)
    fin_perimeter = pi * (
        0.5 * fin_density * (fin_envelope_diameter**2 - tube_od**2)
        + tube_od * (1.0 - fin_density * fin_thickness)
    )
    wetted_perimeter = fin_perimeter + pi * shell_id + pi * mandrel_od
    cold_dh = 4.0 * cold_area / wetted_perimeter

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
        cold_heat_perimeter_override=fin_perimeter * shell_side_heat_enhancement_factor,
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
        "shell_capped": int(shell_capped),
        "annulus_radial_gap_mm": annulus_radial_gap * 1.0e3,
        "inner_clearance_mm": (fin_inner_radius - mandrel_radius) * 1.0e3,
        "outer_clearance_mm": (shell_inner_radius - fin_outer_radius) * 1.0e3,
        "cold_area_mm2": cold_area * 1.0e6,
        "cold_dh_mm": cold_dh * 1.0e3,
        "shell_free_fraction": free_fraction,
        "fin_channel_gap_mm": fin_channel_gap * 1.0e3,
        "fin_height_mm": fin_height * 1.0e3,
        "cold_flow_length_m": axial_length,
        "turns": turns,
        "tube_length_m": tube_length,
        "shell_side_heat_enhancement_factor": shell_side_heat_enhancement_factor,
    }
    return geom, "valid", dims


DIM_KEYS = [
    "mandrel_od_mm",
    "mandrel_id_mm",
    "shell_id_mm",
    "shell_od_mm",
    "shell_capped",
    "annulus_radial_gap_mm",
    "inner_clearance_mm",
    "outer_clearance_mm",
    "cold_area_mm2",
    "cold_dh_mm",
    "shell_free_fraction",
    "fin_channel_gap_mm",
    "fin_height_mm",
    "cold_flow_length_m",
    "turns",
    "tube_length_m",
    "shell_side_heat_enhancement_factor",
]


def optimize_rsm(coeffs: np.ndarray) -> tuple[np.ndarray, float]:
    starts = [
        np.zeros(3),
        np.ones(3),
        -np.ones(3),
        np.array([1.0, 1.0, -1.0]),
        np.array([1.0, -1.0, 1.0]),
        np.array([-1.0, 1.0, 1.0]),
    ]
    best = None
    for start in starts:
        res = minimize(lambda x: float(predict_3f(coeffs, np.array([x]))[0]), start, bounds=[(-1, 1)] * 3, method="L-BFGS-B")
        if best is None or res.fun < best.fun:
            best = res
    return best.x, float(best.fun)


def plot_predicted_vs_numerical(nd_num: np.ndarray, nd_rsm: np.ndarray) -> None:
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
    plt.title("HX2 A20 fixed length, shell ID cap RSM")
    plt.grid(True, alpha=0.22)
    plt.legend(frameon=False, loc="upper left")
    plt.tight_layout()
    plt.savefig(OUT_DIR / "predicted_vs_numerical.png", bbox_inches="tight")
    plt.close()


def plot_surfaces(coeffs: np.ndarray) -> None:
    surface_dir = OUT_DIR / "surfaces"
    surface_dir.mkdir(parents=True, exist_ok=True)
    for fig_index, (x_code, y_code) in enumerate(combinations(["A", "B", "C"], 2), start=1):
        x_factor = FACTORS[x_code]
        y_factor = FACTORS[y_code]
        x_values = np.linspace(x_factor.low, x_factor.high, 141)
        y_values = np.linspace(y_factor.low, y_factor.high, 141)
        x_grid, y_grid = np.meshgrid(x_values, y_values)
        coded = {code: np.zeros_like(x_grid, dtype=float) for code in FACTORS}
        coded[x_code] = x_factor.to_coded(x_grid)
        coded[y_code] = y_factor.to_coded(y_grid)
        coded_matrix = np.column_stack([coded[code].ravel() for code in ["A", "B", "C"]])
        nd = predict_3f(coeffs, coded_matrix).reshape(x_grid.shape)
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
        ax1.set_xlabel(f"{x_factor.code}: {x_factor.name} / {x_factor.unit}")
        ax1.set_ylabel(f"{y_factor.code}: {y_factor.name} / {y_factor.unit}")
        ax1.set_title("(a) Contour plot")
        fig.colorbar(filled, ax=ax1, fraction=0.046, pad=0.035, label=r"$N_d$ / W")

        ax2 = fig.add_subplot(gs[0, 1], projection="3d")
        surf = ax2.plot_surface(x_grid, y_grid, nd, cmap=cm.turbo, linewidth=0.24, edgecolor=(0, 0, 0, 0.24), antialiased=True, alpha=0.96)
        ax2.contour(x_grid, y_grid, nd, zdir="z", offset=float(nd.min()) - 1.0, levels=levels, cmap=cm.turbo)
        ax2.scatter([min_x], [min_y], [min_nd], color="white", edgecolor="#111111", s=30)
        ax2.set_xlabel(f"{x_factor.code}: {x_factor.name} / {x_factor.unit}", labelpad=8)
        ax2.set_ylabel(f"{y_factor.code}: {y_factor.name} / {y_factor.unit}", labelpad=8)
        ax2.set_zlabel(r"$N_d$ / W", labelpad=6)
        ax2.set_zlim(float(nd.min()) - 1.0, float(nd.max()) + 1.0)
        ax2.set_title("(b) 3-D surface plot")
        ax2.view_init(elev=28, azim=-132)
        fig.colorbar(surf, ax=ax2, fraction=0.045, pad=0.08, label=r"$N_d$ / W")
        fixed = [f"{factor.code}={factor.center:g}" for code, factor in FACTORS.items() if code not in {x_code, y_code}]
        fig.suptitle(f"HX2 A20 fixed length, shell ID <= 148 mm: {x_factor.name} and {y_factor.name}\nfixed {', '.join(fixed)}", y=1.02, fontsize=13)
        fig.text(0.5, 0.015, f"Minimum on this slice: {x_code}={min_x:.4g}, {y_code}={min_y:.4g}, Nd={min_nd:.3f} W", ha="center", fontsize=9)
        fig.tight_layout(rect=[0, 0.04, 1, 0.97])
        fig.savefig(surface_dir / f"surface_{fig_index}_{x_code}{y_code}.png", bbox_inches="tight")
        plt.close(fig)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    props = CoolPropFluid("Helium")
    case = a20_case()
    rows = []
    for run, coded in enumerate(bbd_3f_with_centers(), start=1):
        values = real_values(coded)
        geom, status, dims = geometry_from_design(values)
        base = [run, *coded, values["A"], values["B"], values["C"], 510.0, status]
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

    status_index = 8
    valid_rows = [row for row in rows if row[status_index] == "valid"]
    coded_matrix = np.array([[row[1], row[2], row[3]] for row in valid_rows], dtype=float)
    nd_index = 9 + len(DIM_KEYS)
    nd_num = np.array([row[nd_index] for row in valid_rows], dtype=float)
    coeffs, nd_rsm = fit_rsm_3f(coded_matrix, nd_num)
    rsm_metrics = metrics(nd_num, nd_rsm)
    opt_coded, opt_nd = optimize_rsm(coeffs)
    opt_real = {factor.code: factor.real_from_coded(value) for factor, value in zip(FACTORS.values(), opt_coded)}
    opt_geom, opt_status, opt_dims = geometry_from_design(opt_real)

    wb = Workbook()
    ws = wb.active
    ws.title = "A20_BBD_Runs"
    ws.append(
        [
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
            "Nd_RSM_W",
            "Residual_Nd_minus_RSM_W",
            "Abs_relative_error_percent",
        ]
    )
    pred_by_run = {valid_rows[i][0]: nd_rsm[i] for i in range(len(valid_rows))}
    for row in rows:
        if row[status_index] != "valid":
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
    summary.append(["axial_length_mm", 510.0])
    summary.append(["shell_id_cap_mm", 148.0])
    summary.append(["valid_runs", len(valid_rows)])
    summary.append(["invalid_runs", len(rows) - len(valid_rows)])
    summary.append(["shell_side_heat_enhancement_factor", SHELL_SIDE_HEAT_ENHANCEMENT_FACTOR])
    for key, value in rsm_metrics.items():
        summary.append([key, value])
    summary.append(["opt_Nd_RSM_W", opt_nd])
    for code, value in opt_real.items():
        summary.append([f"opt_{code}_{FACTORS[code].name}_{FACTORS[code].unit}", value])
    summary.append(["opt_status", opt_status])
    for key, value in opt_dims.items():
        summary.append([f"opt_{key}", value])

    OUT_XLSX.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT_XLSX)
    plot_predicted_vs_numerical(nd_num, nd_rsm)
    plot_surfaces(coeffs)

    print(f"Wrote {OUT_XLSX}")
    print(f"valid runs={len(valid_rows)}, invalid runs={len(rows) - len(valid_rows)}")
    print(f"RSM mean abs rel err={rsm_metrics['mean_abs_relative_error_percent']:.3f}%")
    print(f"RSM max abs rel err={rsm_metrics['max_abs_relative_error_percent']:.3f}%")
    print(f"optimum Nd={opt_nd:.3f} W, A={opt_real['A']:.3f}, B={opt_real['B']:.3f}, C={opt_real['C']:.3f}")
    print(f"optimum dims={opt_dims}")


if __name__ == "__main__":
    main()
