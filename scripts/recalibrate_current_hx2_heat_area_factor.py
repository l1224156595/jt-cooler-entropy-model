from __future__ import annotations

from pathlib import Path

import numpy as np
from openpyxl import Workbook

from liu_heat_exchanger_model import ROOT, simulate_case
from user_hx2_fixed_length_shell_cap_rsm import geometry_from_design
from user_hx2_model_validation import CoolPropFluid, load_cases, load_experiment_lookup


OUT_FILE = ROOT / "data" / "user_hx2_current_model_heat_area_factor_recalibration.xlsx"
REPORT_FILE = ROOT / "reports" / "user_hx2_current_model_heat_area_factor_recalibration.md"

BASE_DESIGN = {
    "A": 215.0,
    "B": 14.0,
    "C": 39.5,
}


def evaluate_factor(f_enh: float, cases, exp, props, n_segments: int = 60) -> dict[str, float]:
    geom, status, dims = geometry_from_design(
        BASE_DESIGN,
        shell_side_heat_enhancement_factor=f_enh,
    )
    if geom is None:
        raise RuntimeError(status)

    th_errors = []
    tc_errors = []
    nd_values = []
    q_values = []
    for case in cases:
        result = simulate_case(
            case,
            geom,
            n_segments=n_segments,
            ambient_k=50.0,
            property_model=props,
            shooting_iterations=30,
        )
        th_errors.append(result.th_out_k - exp[result.case]["th_out_k"])
        tc_errors.append(result.tc_out_k - exp[result.case]["tc_out_k"])
        nd_values.append(result.nd_w)
        q_values.append(result.heat_w)

    th_errors = np.asarray(th_errors, dtype=float)
    tc_errors = np.asarray(tc_errors, dtype=float)
    all_errors = np.concatenate([th_errors, tc_errors])
    return {
        "F_enh": float(f_enh),
        "n_segments": n_segments,
        "mean_abs_th_error_k": float(np.mean(np.abs(th_errors))),
        "mean_abs_tc_error_k": float(np.mean(np.abs(tc_errors))),
        "combined_mean_abs_error_k": float(np.mean(np.abs(all_errors))),
        "combined_rmse_k": float(np.sqrt(np.mean(all_errors**2))),
        "max_abs_th_error_k": float(np.max(np.abs(th_errors))),
        "max_abs_tc_error_k": float(np.max(np.abs(tc_errors))),
        "mean_th_error_k": float(np.mean(th_errors)),
        "mean_tc_error_k": float(np.mean(tc_errors)),
        "mean_nd_w": float(np.mean(nd_values)),
        "mean_q_w": float(np.mean(q_values)),
        "cold_area_mm2": float(dims["cold_area_mm2"]),
        "cold_dh_mm": float(dims["cold_dh_mm"]),
        "cold_heat_perimeter_m": float(geom.cold_heat_perimeter_override),
    }


def markdown_report(sorted_results: list[dict[str, float]], fine_rows: list[dict[str, float]]) -> str:
    old_row = min(sorted_results, key=lambda row: abs(row["F_enh"] - 0.165))
    best_fine = min(fine_rows, key=lambda row: row["combined_mean_abs_error_k"])
    top_rows = "\n".join(
        (
            f"| {row['F_enh']:.5f} | {row['combined_mean_abs_error_k']:.3f} | "
            f"{row['mean_abs_th_error_k']:.3f} | {row['mean_abs_tc_error_k']:.3f} | "
            f"{row['combined_rmse_k']:.3f} | {row['mean_th_error_k']:+.3f} | {row['mean_tc_error_k']:+.3f} |"
        )
        for row in sorted_results[:8]
    )
    fine_table = "\n".join(
        (
            f"| {row['F_enh']:.3f} | {row['combined_mean_abs_error_k']:.4f} | "
            f"{row['combined_rmse_k']:.4f} | {row['mean_abs_th_error_k']:.4f} | "
            f"{row['mean_abs_tc_error_k']:.4f} | {row['mean_th_error_k']:+.4f} | {row['mean_tc_error_k']:+.4f} |"
        )
        for row in fine_rows
    )
    return f"""# HX2 当前模型低压侧换热增强系数重新校准

日期：2026-06-26

## 目的

早期推荐的 `heat_area_factor = 0.165` 是在旧低压侧几何模型下得到的。当前模型已改为文献式壳侧等效流道：

```text
Ac = 2*pi*Rh*hf*(1 - nf*tf)
Dh,c = 4*Ac/Pw
```

由于当前一维壳侧等效模型没有显式追踪低压气体沿翅片槽的局部螺旋流动、扰动混合和更长接触路径，因此原来的 `heat_area_factor` 不再解释为“翅片效率”或“有效面积比例”，而改称：

```text
F_enh = shell-side heat-transfer enhancement factor
```

中文可称为：低压侧等效换热增强系数。

## 物理解释

`F_enh` 用于补偿当前一维模型未显式解析的低压侧真实流动增强：

- 低压气体会部分沿翅片槽走，而不是完全按壳侧轴向等效路径流过；
- 翅片槽会带来局部导流、扰动和边界层重建；
- 实际低压侧接触路径和换热覆盖程度可能强于当前 `Ac`、`Dh,c`、`Lz` 等效模型；
- 因此 `F_enh > 1` 可以理解为相对于当前一维壳侧基准模型的换热增强，而不是翅片效率超过 100%。

## 校准设置

```text
fin density A = 215 1/m
fin envelope diameter B = 14 mm
helix center radius C = 39.5 mm
axial length = 510 mm
N = 60
cases = A2-A40
```

输出 Excel：

```text
{OUT_FILE.relative_to(ROOT)}
```

## 旧值检查

旧值 `0.165` 在当前模型下误差明显变大：

```text
F_enh = 0.165
combined MAE = {old_row['combined_mean_abs_error_k']:.3f} K
Th,out MAE = {old_row['mean_abs_th_error_k']:.3f} K
Tc,out MAE = {old_row['mean_abs_tc_error_k']:.3f} K
combined RMSE = {old_row['combined_rmse_k']:.3f} K
mean signed Th,out error = {old_row['mean_th_error_k']:+.3f} K
mean signed Tc,out error = {old_row['mean_tc_error_k']:+.3f} K
```

## 粗扫前 8 个候选

| F_enh | combined MAE / K | Th MAE / K | Tc MAE / K | RMSE / K | mean Th err / K | mean Tc err / K |
|---:|---:|---:|---:|---:|---:|---:|
{top_rows}

## 细扫结果

按冷热侧出口温度合并平均绝对误差最小，经验最优约为：

```text
F_enh = {best_fine['F_enh']:.3f}
combined MAE = {best_fine['combined_mean_abs_error_k']:.4f} K
Th,out MAE = {best_fine['mean_abs_th_error_k']:.4f} K
Tc,out MAE = {best_fine['mean_abs_tc_error_k']:.4f} K
combined RMSE = {best_fine['combined_rmse_k']:.4f} K
```

| F_enh | combined MAE / K | RMSE / K | Th MAE / K | Tc MAE / K | mean Th err / K | mean Tc err / K |
|---:|---:|---:|---:|---:|---:|---:|
{fine_table}

## 当前推荐

后续 RSM 优化采用：

```text
F_enh = 1.2
```

注意：`F_enh=1.2` 不是翅片效率，而是低压侧实际翅片槽流动对当前一维壳侧等效模型的经验换热增强系数。

之前基于 `0.165` 得到的 RSM、最优 `Nd` 和响应面图应视为旧版本结果，需要用 `F_enh=1.2` 重新计算。
"""


def write_outputs(results: list[dict[str, float]], fine_results: list[dict[str, float]]) -> None:
    sorted_results = sorted(results, key=lambda row: row["combined_mean_abs_error_k"])
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "F_enh_Coarse_Scan"
    headers = list(sorted_results[0].keys())
    ws.append(headers)
    for row in sorted_results:
        ws.append([row[h] for h in headers])

    fine = wb.create_sheet("F_enh_Fine_Scan")
    fine_headers = list(fine_results[0].keys())
    fine.append(fine_headers)
    for row in fine_results:
        fine.append([row[h] for h in fine_headers])

    best = wb.create_sheet("Best")
    best_row = min(fine_results, key=lambda row: row["combined_mean_abs_error_k"])
    best.append(["Metric", "Value"])
    for key, value in best_row.items():
        best.append([key, value])
    wb.save(OUT_FILE)

    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    REPORT_FILE.write_text(
        markdown_report(sorted_results, fine_results),
        encoding="utf-8",
    )


def main() -> None:
    cases = load_cases()
    exp = load_experiment_lookup()
    props = CoolPropFluid("Helium")
    coarse_factors = np.array([0.04, 0.06, 0.08, 0.10, 0.12, 0.14, 0.155, 0.165, 0.18, 0.20, 0.23, 0.27, 0.32, 0.40, 0.55, 0.75, 1.00])
    fine_factors = np.array([0.85, 0.95, 1.00, 1.05, 1.10, 1.15, 1.20, 1.25, 1.30])

    coarse_results = []
    for i, f_enh in enumerate(coarse_factors, start=1):
        row = evaluate_factor(float(f_enh), cases, exp, props, n_segments=60)
        coarse_results.append(row)
        print(f"[coarse {i:02d}/{len(coarse_factors)}] F_enh={f_enh:.5f}, combined_MAE={row['combined_mean_abs_error_k']:.3f} K")

    fine_results = []
    for i, f_enh in enumerate(fine_factors, start=1):
        row = evaluate_factor(float(f_enh), cases, exp, props, n_segments=60)
        fine_results.append(row)
        print(f"[fine {i:02d}/{len(fine_factors)}] F_enh={f_enh:.5f}, combined_MAE={row['combined_mean_abs_error_k']:.4f} K")

    write_outputs(coarse_results, fine_results)
    best = min(fine_results, key=lambda row: row["combined_mean_abs_error_k"])
    print(f"Wrote {OUT_FILE}")
    print(f"Wrote {REPORT_FILE}")
    print(f"Best current-model F_enh={best['F_enh']:.3f}, combined_MAE={best['combined_mean_abs_error_k']:.4f} K")


if __name__ == "__main__":
    main()
