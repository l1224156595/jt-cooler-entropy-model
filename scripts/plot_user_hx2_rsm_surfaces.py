from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

import matplotlib.pyplot as plt
import numpy as np
from matplotlib import cm
from openpyxl import load_workbook

from liu_heat_exchanger_model import ROOT
from redo_liu_workflow import predict_rsm


XLSX = ROOT / "data" / "user_hx2_a20_rsm_baki_corrected.xlsx"
OUT_DIR = ROOT / "figures" / "reproduced" / "user_hx2_rsm" / "surfaces"


@dataclass(frozen=True)
class Factor:
    code: str
    label: str
    unit: str
    low: float
    center: float
    high: float

    def to_coded(self, value: np.ndarray) -> np.ndarray:
        return (value - self.center) / ((self.high - self.low) / 2.0)


FACTORS = {
    "A": Factor("A", "fin density", "1/m", 180.0, 215.0, 250.0),
    "B": Factor("B", "fin envelope diameter", "mm", 12.0, 13.0, 14.0),
    "C": Factor("C", "helix center radius", "mm", 39.5, 39.75, 40.0),
    "D": Factor("D", "axial length", "mm", 430.0, 510.0, 590.0),
}


def load_coefficients() -> np.ndarray:
    wb = load_workbook(XLSX, data_only=True)
    return np.array(
        [float(row[1]) for row in wb["RSM_Coefficients"].iter_rows(min_row=2, values_only=True)],
        dtype=float,
    )


def axis_label(factor: Factor) -> str:
    return f"{factor.code}: {factor.label} / {factor.unit}"


def coded_grid(x_factor: Factor, y_factor: Factor, x_grid: np.ndarray, y_grid: np.ndarray) -> np.ndarray:
    coded_values = {code: np.zeros_like(x_grid, dtype=float) for code in FACTORS}
    coded_values[x_factor.code] = x_factor.to_coded(x_grid)
    coded_values[y_factor.code] = y_factor.to_coded(y_grid)
    return np.column_stack([coded_values[code].ravel() for code in ["A", "B", "C", "D"]])


def plot_pair(coeffs: np.ndarray, x_code: str, y_code: str, fig_index: int) -> tuple[str, float, float, float]:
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
        f"HX2 A20 RSM Fig. S{fig_index}: combined effect of {x_factor.label} and {y_factor.label} on $N_d$\n"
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

    out_path = OUT_DIR / f"hx2_a20_surface_{fig_index}_{x_code}{y_code}.png"
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return str(out_path), min_x, min_y, min_nd


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    coeffs = load_coefficients()
    for fig_index, (x_code, y_code) in enumerate(combinations(["A", "B", "C", "D"], 2), start=1):
        path, min_x, min_y, min_nd = plot_pair(coeffs, x_code, y_code, fig_index)
        print(f"Wrote {path}")
        print(f"  minimum on slice: {x_code}={min_x:.4g}, {y_code}={min_y:.4g}, Nd={min_nd:.3f} W")


if __name__ == "__main__":
    main()
