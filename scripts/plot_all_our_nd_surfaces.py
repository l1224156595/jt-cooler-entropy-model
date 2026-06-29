from __future__ import annotations

from dataclasses import dataclass

import matplotlib.pyplot as plt
import numpy as np
from matplotlib import cm
from openpyxl import load_workbook

from liu_heat_exchanger_model import ROOT
from redo_liu_workflow import predict_rsm


FRICTION = "baki_corrected"
XLSX = ROOT / "data" / f"liu_style_redo_with_python_model_{FRICTION}.xlsx"
OUT_DIR = ROOT / "figures" / "reproduced" / "our_liu_style_surfaces"


@dataclass(frozen=True)
class Factor:
    code: str
    label: str
    unit: str
    low: float
    center: float
    high: float

    def to_coded(self, value: np.ndarray) -> np.ndarray:
        half_range = (self.high - self.low) / 2.0
        return (value - self.center) / half_range


FACTORS = {
    "A": Factor("A", "tube diameter", "mm", 0.3, 0.4, 0.5),
    "B": Factor("B", "tube length", "mm", 100.0, 300.0, 500.0),
    "C": Factor("C", "rib effect coefficient", "-", 3.0, 7.5, 12.0),
    "D": Factor("D", "shell diameter", "mm", 5.0, 7.5, 10.0),
}

LIU_SURFACES = [
    ("A", "B", "Fig. 7", "tube diameter and tube length"),
    ("A", "C", "Fig. 8", "tube diameter and rib effect coefficient"),
    ("A", "D", "Fig. 9", "tube diameter and shell diameter"),
    ("B", "C", "Fig. 10", "tube length and rib effect coefficient"),
    ("C", "D", "Fig. 11", "rib effect coefficient and shell diameter"),
]


def load_coefficients() -> np.ndarray:
    wb = load_workbook(XLSX, data_only=True)
    return np.array(
        [float(row[1]) for row in wb["RSM_Coefficients"].iter_rows(min_row=2, values_only=True)],
        dtype=float,
    )


def coded_grid(x_factor: Factor, y_factor: Factor, x_grid: np.ndarray, y_grid: np.ndarray) -> np.ndarray:
    coded_values = {
        "A": np.zeros_like(x_grid, dtype=float),
        "B": np.zeros_like(x_grid, dtype=float),
        "C": np.zeros_like(x_grid, dtype=float),
        "D": np.zeros_like(x_grid, dtype=float),
    }
    coded_values[x_factor.code] = x_factor.to_coded(x_grid)
    coded_values[y_factor.code] = y_factor.to_coded(y_grid)
    return np.column_stack(
        [
            coded_values["A"].ravel(),
            coded_values["B"].ravel(),
            coded_values["C"].ravel(),
            coded_values["D"].ravel(),
        ]
    )


def axis_label(factor: Factor) -> str:
    if factor.unit == "-":
        return f"{factor.code}: {factor.label}"
    return f"{factor.code}: {factor.label} / {factor.unit}"


def plot_surface(coeffs: np.ndarray, x_code: str, y_code: str, fig_no: str, caption: str) -> tuple[str, float, float, float]:
    x_factor = FACTORS[x_code]
    y_factor = FACTORS[y_code]
    x_values = np.linspace(x_factor.low, x_factor.high, 121)
    y_values = np.linspace(y_factor.low, y_factor.high, 121)
    x_grid, y_grid = np.meshgrid(x_values, y_values)
    coded = coded_grid(x_factor, y_factor, x_grid, y_grid)
    nd = predict_rsm(coeffs, coded).reshape(x_grid.shape)

    min_idx = np.unravel_index(np.argmin(nd), nd.shape)
    min_x = float(x_grid[min_idx])
    min_y = float(y_grid[min_idx])
    min_nd = float(nd[min_idx])

    levels = np.linspace(float(np.floor(nd.min())), float(np.ceil(nd.max())), 12)
    fig = plt.figure(figsize=(12.8, 5.7), dpi=180)
    gs = fig.add_gridspec(1, 2, width_ratios=[1.02, 1.05], wspace=0.25)

    ax1 = fig.add_subplot(gs[0, 0])
    filled = ax1.contourf(x_grid, y_grid, nd, levels=80, cmap="turbo")
    lines = ax1.contour(x_grid, y_grid, nd, levels=levels, colors="#202020", linewidths=0.72)
    ax1.clabel(lines, inline=True, fontsize=8, fmt="%.1f")
    ax1.scatter([min_x], [min_y], s=34, color="white", edgecolor="#111111", linewidth=1.0, zorder=4)
    ax1.set_xlabel(axis_label(x_factor))
    ax1.set_ylabel(axis_label(y_factor))
    ax1.set_title("(a) Contour plot")
    ax1.set_xlim(x_factor.low, x_factor.high)
    ax1.set_ylim(y_factor.low, y_factor.high)
    fig.colorbar(filled, ax=ax1, fraction=0.046, pad=0.035, label=r"$N_d$ / W")

    ax2 = fig.add_subplot(gs[0, 1], projection="3d")
    surf = ax2.plot_surface(
        x_grid,
        y_grid,
        nd,
        cmap=cm.turbo,
        linewidth=0.25,
        edgecolor=(0, 0, 0, 0.22),
        antialiased=True,
        alpha=0.96,
    )
    ax2.contour(x_grid, y_grid, nd, zdir="z", offset=float(nd.min()) - 0.8, levels=levels, cmap=cm.turbo)
    ax2.scatter([min_x], [min_y], [min_nd], color="white", edgecolor="#111111", s=28)
    ax2.set_xlabel(axis_label(x_factor), labelpad=8)
    ax2.set_ylabel(axis_label(y_factor), labelpad=8)
    ax2.set_zlabel(r"$N_d$ / W", labelpad=6)
    ax2.set_title("(b) 3-D surface plot")
    ax2.set_xlim(x_factor.low, x_factor.high)
    ax2.set_ylim(y_factor.low, y_factor.high)
    ax2.set_zlim(float(nd.min()) - 0.8, float(nd.max()) + 0.8)
    ax2.view_init(elev=28, azim=-132)
    fig.colorbar(surf, ax=ax2, fraction=0.045, pad=0.08, label=r"$N_d$ / W")

    fixed = [f"{factor.code}={factor.center:g}" for code, factor in FACTORS.items() if code not in {x_code, y_code}]
    fig.suptitle(
        f"{fig_no} analogue: combined effect of {caption} on $N_d$\n"
        f"Our Baki-corrected RSM; fixed {', '.join(fixed)}",
        y=1.02,
        fontsize=13,
    )
    fig.text(
        0.5,
        0.015,
        f"Minimum on this slice: {x_factor.code}={min_x:.4g}, {y_factor.code}={min_y:.4g}, Nd={min_nd:.3f} W",
        ha="center",
        fontsize=9,
    )
    fig.tight_layout(rect=[0, 0.04, 1, 0.97])
    out_path = OUT_DIR / f"our_{fig_no.lower().replace(' ', '_')}_{x_code}{y_code}_surface_baki_corrected.png"
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return str(out_path), min_x, min_y, min_nd


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    coeffs = load_coefficients()
    for x_code, y_code, fig_no, caption in LIU_SURFACES:
        path, min_x, min_y, min_nd = plot_surface(coeffs, x_code, y_code, fig_no, caption)
        print(f"Wrote {path}")
        print(f"  minimum on slice: {x_code}={min_x:.4g}, {y_code}={min_y:.4g}, Nd={min_nd:.3f} W")


if __name__ == "__main__":
    main()
