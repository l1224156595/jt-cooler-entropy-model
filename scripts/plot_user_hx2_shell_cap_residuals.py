from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from openpyxl import load_workbook
from scipy.stats import norm

from liu_heat_exchanger_model import ROOT


CASES = [
    (
        ROOT / "data" / "user_hx2_a20_fixed_length_shell_cap_rsm.xlsx",
        ROOT / "figures" / "reproduced" / "user_hx2_rsm" / "fixed_length_shell_cap" / "residual_normal_plot.png",
        "HX2 A20 fixed length: normal plot of residuals",
    ),
    (
        ROOT / "data" / "user_hx2_a20_shell_cap_4f_rsm.xlsx",
        ROOT / "figures" / "reproduced" / "user_hx2_rsm" / "shell_cap_4f" / "residual_normal_plot.png",
        "HX2 A20 shell cap 4-factor: normal plot of residuals",
    ),
]


def residuals_from_workbook(path: Path) -> np.ndarray:
    wb = load_workbook(path, data_only=True)
    ws = wb["A20_BBD_Runs"]
    headers = [cell.value for cell in ws[1]]
    residual_index = headers.index("Residual_Nd_minus_RSM_W")
    status_index = headers.index("status")
    values = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row[status_index] == "valid" and row[residual_index] is not None:
            values.append(float(row[residual_index]))
    return np.asarray(values, dtype=float)


def plot_residuals(residuals: np.ndarray, out_path: Path, title: str) -> None:
    standardized = (residuals - np.mean(residuals)) / np.std(residuals, ddof=1)
    sorted_res = np.sort(standardized)
    n = len(sorted_res)
    probabilities = (np.arange(1, n + 1) - 0.5) / n
    normal_scores = norm.ppf(probabilities)
    fit = np.polyfit(sorted_res, normal_scores, 1)
    ref_x = np.linspace(sorted_res.min(), sorted_res.max(), 100)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    plt.figure(figsize=(6.7, 5.7), dpi=180)
    plt.scatter(sorted_res, normal_scores, s=38, color="#22c55e", edgecolor="black", linewidth=0.65)
    plt.plot(ref_x, fit[0] * ref_x + fit[1], color="#ef4444", linewidth=1.1)
    ticks = np.array([1, 2, 5, 10, 20, 30, 50, 70, 80, 90, 95, 98, 99], dtype=float)
    plt.yticks(norm.ppf(ticks / 100.0), [f"{item:g}" for item in ticks])
    plt.ylim(norm.ppf(0.005), norm.ppf(0.995))
    plt.xlabel("Internally studentized residuals")
    plt.ylabel("Normal % probability")
    plt.title(title)
    plt.grid(True, alpha=0.22)
    plt.tight_layout()
    plt.savefig(out_path, bbox_inches="tight")
    plt.close()


def main() -> None:
    for xlsx_path, out_path, title in CASES:
        residuals = residuals_from_workbook(xlsx_path)
        plot_residuals(residuals, out_path, title)
        print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()
