from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from openpyxl import Workbook


ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "figures" / "reproduced"
OUT_XLSX = ROOT / "data" / "liu_rsm_validation.xlsx"
OUT_FIG = OUT_DIR / "liu_rsm_nd_numerical_vs_predicted.png"


TABLE3_ROWS = [
    # run, Dt_mm, L_mm, S, Ds_mm, Nd_numerical_W
    [1, 0.3, 300, 7.5, 5.0, 20.079],
    [2, 0.4, 100, 7.5, 5.0, 19.553],
    [3, 0.4, 500, 7.5, 10.0, 18.462],
    [4, 0.5, 300, 12.0, 7.5, 23.170],
    [5, 0.3, 300, 12.0, 7.5, 21.187],
    [6, 0.5, 300, 3.0, 7.5, 18.122],
    [7, 0.4, 100, 7.5, 10.0, 21.151],
    [8, 0.3, 100, 7.5, 7.5, 20.416],
    [9, 0.4, 300, 7.5, 7.5, 18.473],
    [10, 0.3, 300, 7.5, 10.0, 21.908],
    [11, 0.4, 300, 3.0, 10.0, 18.652],
    [12, 0.4, 300, 3.0, 5.0, 18.152],
    [13, 0.4, 300, 7.5, 7.5, 18.473],
    [14, 0.4, 500, 12.0, 7.5, 19.812],
    [15, 0.4, 300, 12.0, 5.0, 19.324],
    [16, 0.3, 300, 3.0, 7.5, 21.492],
    [17, 0.3, 500, 7.5, 7.5, 22.427],
    [18, 0.4, 300, 7.5, 7.5, 18.473],
    [19, 0.4, 500, 7.5, 5.0, 17.370],
    [20, 0.4, 100, 12.0, 7.5, 22.953],
    [21, 0.4, 300, 7.5, 7.5, 18.473],
    [22, 0.4, 300, 12.0, 10.0, 21.213],
    [23, 0.5, 300, 7.5, 10.0, 19.362],
    [24, 0.5, 500, 7.5, 7.5, 17.238],
    [25, 0.4, 500, 3.0, 7.5, 18.280],
    [26, 0.4, 300, 7.5, 7.5, 18.473],
]


def code_variables(dt_mm: float, length_mm: float, rib_s: float, shell_mm: float) -> tuple[float, float, float, float]:
    a = (dt_mm - 0.4) / 0.1
    b = (length_mm - 300.0) / 200.0
    c = (rib_s - 7.5) / 4.5
    d = (shell_mm - 7.5) / 2.5
    return a, b, c, d


def liu_rsm_nd(a: float, b: float, c: float, d: float) -> float:
    return (
        18.47
        - 0.53 * a
        - 1.16 * b
        + 1.10 * c
        + 0.56 * d
        - 2.12 * a * b
        + 1.34 * a * c
        - 0.51 * a * d
        - 0.41 * b * c
        - 0.13 * b * d
        + 0.35 * c * d
        + 1.71 * a**2
        + 0.77 * b**2
        + 0.89 * c**2
        - 0.027 * d**2
    )


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    for run, dt, length, rib, shell, nd_num in TABLE3_ROWS:
        a, b, c, d = code_variables(dt, length, rib, shell)
        nd_rsm = liu_rsm_nd(a, b, c, d)
        abs_err = nd_rsm - nd_num
        rel_err = abs(abs_err) / nd_num * 100.0
        rows.append([run, dt, length, rib, shell, a, b, c, d, nd_num, nd_rsm, abs_err, rel_err])

    nd_num = np.array([row[9] for row in rows])
    nd_rsm = np.array([row[10] for row in rows])
    rel_err = np.array([row[12] for row in rows])

    wb = Workbook()
    ws = wb.active
    ws.title = "RSM_Validation"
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
            "Nd_numerical_W",
            "Nd_RSM_W",
            "RSM_minus_numerical_W",
            "Abs_relative_error_percent",
        ]
    )
    for row in rows:
        ws.append(row)

    summary = wb.create_sheet("Summary")
    summary.append(["Metric", "Value"])
    summary.append(["Mean_abs_relative_error_percent", float(np.mean(rel_err))])
    summary.append(["Max_abs_relative_error_percent", float(np.max(rel_err))])
    summary.append(["RMSE_W", float(np.sqrt(np.mean((nd_rsm - nd_num) ** 2)))])
    summary.append(["R2", float(1.0 - np.sum((nd_rsm - nd_num) ** 2) / np.sum((nd_num - np.mean(nd_num)) ** 2))])
    wb.save(OUT_XLSX)

    min_axis = min(float(nd_num.min()), float(nd_rsm.min())) - 0.5
    max_axis = max(float(nd_num.max()), float(nd_rsm.max())) + 0.5
    x_line = np.linspace(min_axis, max_axis, 100)

    plt.figure(figsize=(7.2, 6.0), dpi=180)
    plt.scatter(nd_num, nd_rsm, s=42, color="#1f77b4", edgecolor="white", linewidth=0.7, label="BBD runs")
    plt.plot(x_line, x_line, color="#222222", linewidth=1.2, label="y = x")
    plt.plot(x_line, x_line * 1.02, color="#777777", linestyle="--", linewidth=1.0, label="+/-2%")
    plt.plot(x_line, x_line * 0.98, color="#777777", linestyle="--", linewidth=1.0)
    for row in rows:
        plt.annotate(str(row[0]), (row[9], row[10]), xytext=(4, 3), textcoords="offset points", fontsize=7)
    plt.xlabel("Nd numerical / W")
    plt.ylabel("Nd RSM predicted / W")
    plt.title("Liu Table 3 RSM Validation")
    plt.xlim(min_axis, max_axis)
    plt.ylim(min_axis, max_axis)
    plt.grid(True, alpha=0.25)
    plt.legend(frameon=False, loc="upper left")
    plt.tight_layout()
    plt.savefig(OUT_FIG)
    plt.close()

    print(f"Wrote {OUT_XLSX}")
    print(f"Wrote {OUT_FIG}")
    print(f"mean abs rel err = {np.mean(rel_err):.3f}%")
    print(f"max abs rel err = {np.max(rel_err):.3f}%")


if __name__ == "__main__":
    main()
