from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib import cm
from openpyxl import load_workbook

from liu_heat_exchanger_model import ROOT
from redo_liu_workflow import predict_rsm


FRICTION = "baki_corrected"
XLSX = ROOT / "data" / f"liu_style_redo_with_python_model_{FRICTION}.xlsx"
OUT_DIR = ROOT / "figures" / "reproduced"
OUT_FIG = OUT_DIR / "our_nd_response_surface_L_S_baki_corrected.png"


def load_coefficients() -> np.ndarray:
    wb = load_workbook(XLSX, data_only=True)
    rows = list(wb["RSM_Coefficients"].iter_rows(min_row=2, values_only=True))
    return np.array([float(row[1]) for row in rows], dtype=float)


def coded_variables(dt_mm: float, length_mm: np.ndarray, rib_s: np.ndarray, shell_mm: float) -> np.ndarray:
    a = np.full_like(length_mm, (dt_mm - 0.4) / 0.1, dtype=float)
    b = (length_mm - 300.0) / 200.0
    c = (rib_s - 7.5) / 4.5
    d = np.full_like(length_mm, (shell_mm - 7.5) / 2.5, dtype=float)
    return np.column_stack([a.ravel(), b.ravel(), c.ravel(), d.ravel()])


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    coeffs = load_coefficients()

    fixed_dt = 0.4
    fixed_shell = 7.5
    lengths = np.linspace(100.0, 500.0, 121)
    ribs = np.linspace(3.0, 12.0, 121)
    length_grid, rib_grid = np.meshgrid(lengths, ribs)
    coded = coded_variables(fixed_dt, length_grid, rib_grid, fixed_shell)
    nd = predict_rsm(coeffs, coded).reshape(length_grid.shape)

    min_idx = np.unravel_index(np.argmin(nd), nd.shape)
    min_length = float(length_grid[min_idx])
    min_rib = float(rib_grid[min_idx])
    min_nd = float(nd[min_idx])

    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "axes.labelsize": 11,
            "axes.titlesize": 12,
            "xtick.labelsize": 9,
            "ytick.labelsize": 9,
        }
    )

    fig = plt.figure(figsize=(12.8, 5.7), dpi=180)
    gs = fig.add_gridspec(1, 2, width_ratios=[1.02, 1.05], wspace=0.24)

    ax1 = fig.add_subplot(gs[0, 0])
    levels = np.linspace(float(np.floor(nd.min())), float(np.ceil(nd.max())), 12)
    contour_filled = ax1.contourf(length_grid, rib_grid, nd, levels=80, cmap="turbo")
    contour_lines = ax1.contour(length_grid, rib_grid, nd, levels=levels, colors="#202020", linewidths=0.75)
    ax1.clabel(contour_lines, inline=True, fontsize=8, fmt="%.1f")
    ax1.scatter([min_length], [min_rib], s=34, color="white", edgecolor="#111111", linewidth=1.0, zorder=4)
    ax1.set_xlabel("B: tube length / mm")
    ax1.set_ylabel("C: rib effect coefficient")
    ax1.set_title("(a) Contour plot")
    ax1.set_xlim(100, 500)
    ax1.set_ylim(3, 12)
    fig.colorbar(contour_filled, ax=ax1, fraction=0.046, pad=0.035, label=r"$N_d$ / W")

    ax2 = fig.add_subplot(gs[0, 1], projection="3d")
    surf = ax2.plot_surface(
        length_grid,
        rib_grid,
        nd,
        cmap=cm.turbo,
        linewidth=0.25,
        edgecolor=(0, 0, 0, 0.22),
        antialiased=True,
        alpha=0.96,
    )
    ax2.contour(length_grid, rib_grid, nd, zdir="z", offset=float(nd.min()) - 0.8, levels=levels, cmap=cm.turbo)
    ax2.scatter([min_length], [min_rib], [min_nd], color="white", edgecolor="#111111", s=28)
    ax2.set_xlabel("B: tube length / mm", labelpad=8)
    ax2.set_ylabel("C: rib effect coefficient", labelpad=8)
    ax2.set_zlabel(r"$N_d$ / W", labelpad=6)
    ax2.set_title("(b) 3-D surface plot")
    ax2.set_xlim(100, 500)
    ax2.set_ylim(3, 12)
    ax2.set_zlim(float(nd.min()) - 0.8, float(nd.max()) + 0.8)
    ax2.view_init(elev=28, azim=-132)
    fig.colorbar(surf, ax=ax2, fraction=0.045, pad=0.08, label=r"$N_d$ / W")

    fig.suptitle(
        "Combined effect of tube length and rib effect coefficient on $N_d$\n"
        f"Our Baki-corrected RSM, fixed Dt={fixed_dt:.1f} mm and Ds={fixed_shell:.1f} mm",
        y=1.02,
        fontsize=13,
    )
    fig.text(
        0.5,
        0.015,
        f"Minimum on this slice: L={min_length:.1f} mm, S={min_rib:.2f}, Nd={min_nd:.3f} W",
        ha="center",
        fontsize=9,
    )
    fig.tight_layout(rect=[0, 0.04, 1, 0.97])
    fig.savefig(OUT_FIG, bbox_inches="tight")
    plt.close(fig)

    print(f"Wrote {OUT_FIG}")
    print(f"fixed Dt={fixed_dt} mm, fixed Ds={fixed_shell} mm")
    print(f"slice minimum: L={min_length:.2f} mm, S={min_rib:.3f}, Nd={min_nd:.3f} W")


if __name__ == "__main__":
    main()
