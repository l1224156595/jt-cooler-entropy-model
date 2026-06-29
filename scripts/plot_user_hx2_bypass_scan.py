from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
from openpyxl import load_workbook

from liu_heat_exchanger_model import ROOT


XLSX = ROOT / "data" / "user_hx2_fixed_length_bypass_scan.xlsx"
OUT = ROOT / "figures" / "reproduced" / "user_hx2_rsm" / "fixed_length_shell_cap" / "bypass_scan_summary.png"


def main() -> None:
    wb = load_workbook(XLSX, data_only=True)
    ws = wb["Summary"]
    headers = [cell.value for cell in ws[1]]
    rows = list(ws.iter_rows(min_row=2, values_only=True))
    beta = np.array([float(row[headers.index("bypass_fraction")]) for row in rows])
    floors = np.array([float(row[headers.index("pressure_floor_runs")]) for row in rows])
    mean_err = np.array([float(row[headers.index("mean_abs_relative_error_percent")]) for row in rows])
    opt_nd = np.array([float(row[headers.index("opt_Nd_RSM_W")]) for row in rows])
    feasible = floors == 0

    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.6), dpi=180)
    axes[0].plot(beta, floors, marker="o", color="#2563eb")
    axes[0].set_xlabel("bypass fraction beta")
    axes[0].set_ylabel("DOE runs hitting pressure floor")
    axes[0].set_title("Pressure feasibility")
    axes[0].grid(True, alpha=0.25)

    axes[1].plot(beta[feasible], opt_nd[feasible], marker="o", color="#16a34a", label="optimum Nd")
    axes[1].set_xlabel("bypass fraction beta")
    axes[1].set_ylabel(r"$N_d$ / W")
    axes[1].set_title("RSM optimum, feasible beta only")
    axes[1].grid(True, alpha=0.25)
    for x, y in zip(beta[feasible], opt_nd[feasible]):
        axes[1].annotate(f"{x:g}", (x, y), textcoords="offset points", xytext=(4, 5), fontsize=8)

    fig.suptitle("HX2 fixed-length bypass scan")
    fig.tight_layout()
    fig.savefig(OUT, bbox_inches="tight")
    plt.close(fig)
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
