from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from openpyxl import load_workbook
from scipy.stats import norm


ROOT = Path(__file__).resolve().parents[1]
INPUT_FILE = ROOT / "data" / "user_hx2_model_validation.xlsx"
OUT_DIR = ROOT / "figures" / "reproduced"
OUT_FIG = OUT_DIR / "user_hx2_model_accuracy_plots.png"


def load_validation_data() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    wb = load_workbook(INPUT_FILE, data_only=True)
    ws = wb["HX2_Model_Validation"]
    headers = [cell.value for cell in ws[1]]
    idx = {name: i for i, name in enumerate(headers)}

    actual = []
    predicted = []
    stream_id = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        actual.append(float(row[idx["Th_out_exp_K"]]))
        predicted.append(float(row[idx["Th_out_model_K"]]))
        stream_id.append("High-pressure outlet")

        actual.append(float(row[idx["Tc_out_exp_K"]]))
        predicted.append(float(row[idx["Tc_out_model_K"]]))
        stream_id.append("Low-pressure outlet")

    return np.asarray(actual), np.asarray(predicted), np.asarray(stream_id)


def internally_standardized_residuals(residuals: np.ndarray) -> np.ndarray:
    centered = residuals - np.mean(residuals)
    std = np.std(centered, ddof=1)
    if std <= 0:
        return centered
    return centered / std


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    actual, predicted, stream = load_validation_data()
    residuals = predicted - actual
    std_residuals = internally_standardized_residuals(residuals)

    mae = float(np.mean(np.abs(residuals)))
    rmse = float(np.sqrt(np.mean(residuals**2)))
    max_abs = float(np.max(np.abs(residuals)))

    high_mask = stream == "High-pressure outlet"
    low_mask = stream == "Low-pressure outlet"

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.4, 5.5), dpi=180)

    order = np.argsort(std_residuals)
    sorted_res = std_residuals[order]
    n = len(sorted_res)
    probabilities = (np.arange(1, n + 1) - 0.5) / n
    normal_scores = norm.ppf(probabilities)

    ax1.scatter(
        sorted_res,
        probabilities * 100.0,
        s=34,
        c=["#2563eb" if item == "High-pressure outlet" else "#dc2626" for item in stream[order]],
        edgecolor="black",
        linewidth=0.55,
        alpha=0.9,
    )
    fit = np.polyfit(normal_scores, sorted_res, 1)
    ref_scores = np.linspace(normal_scores.min(), normal_scores.max(), 100)
    ref_res = fit[0] * ref_scores + fit[1]
    ref_prob = norm.cdf(ref_scores) * 100.0
    ax1.plot(ref_res, ref_prob, color="#ef4444", linewidth=1.1)
    ax1.set_xlabel("Standardized residuals")
    ax1.set_ylabel("Normal % probability")
    ax1.set_title("(a) Normal plot of residuals")
    ax1.grid(True, alpha=0.22)
    ax1.set_ylim(0, 100)

    min_axis = min(float(actual.min()), float(predicted.min())) - 2.0
    max_axis = max(float(actual.max()), float(predicted.max())) + 2.0
    line = np.linspace(min_axis, max_axis, 100)

    ax2.scatter(
        actual[high_mask],
        predicted[high_mask],
        marker="s",
        s=38,
        color="#2563eb",
        edgecolor="black",
        linewidth=0.55,
        label="High-pressure outlet",
    )
    ax2.scatter(
        actual[low_mask],
        predicted[low_mask],
        marker="o",
        s=38,
        color="#dc2626",
        edgecolor="black",
        linewidth=0.55,
        label="Low-pressure outlet",
    )
    ax2.plot(line, line, color="black", linewidth=1.2, label="y = x")
    ax2.plot(line, line + 2.0, color="#666666", linestyle="--", linewidth=1.0, label="+/-2 K")
    ax2.plot(line, line - 2.0, color="#666666", linestyle="--", linewidth=1.0)
    ax2.set_xlabel("Experimental actual outlet temperature / K")
    ax2.set_ylabel("Model predicted outlet temperature / K")
    ax2.set_title("(b) Model predictions versus experimental results")
    ax2.set_xlim(min_axis, max_axis)
    ax2.set_ylim(min_axis, max_axis)
    ax2.grid(True, alpha=0.22)
    ax2.legend(frameon=False, loc="upper left")

    fig.suptitle("HX2 Model Accuracy, A2-A40", fontsize=13, y=1.02)
    fig.text(
        0.5,
        0.015,
        f"MAE={mae:.3f} K, RMSE={rmse:.3f} K, max abs error={max_abs:.3f} K; "
        "current model uses heat_area_factor=0.165 and bypass_fraction=0",
        ha="center",
        fontsize=9,
    )
    fig.tight_layout(rect=[0, 0.04, 1, 0.97])
    fig.savefig(OUT_FIG, bbox_inches="tight")
    plt.close(fig)

    print(f"Wrote {OUT_FIG}")
    print(f"MAE={mae:.3f} K")
    print(f"RMSE={rmse:.3f} K")
    print(f"max_abs_error={max_abs:.3f} K")


if __name__ == "__main__":
    main()
