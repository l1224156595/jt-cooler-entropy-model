# JT Cooler Entropy Generation Project

本项目用于复现 Liu (2015) 的 Joule-Thomson cryocooler 回热换热器模型，并使用 Ng et al. (2002) 的实验数据进行验证，之后再替换为自己的换热器数据计算。

## Folder Structure

- `references/`: 原始文献 PDF。
- `extracted_text/`: 从 PDF 提取出的纯文本，方便搜索公式、表格和段落。
- `figures/`: 从 PDF 渲染出的关键页面截图，用于人工核对表格。
- `data/`: 已整理的模型输入、验证数据和后续计算数据。
- `scripts/`: 数据整理、模型计算和后处理脚本。
- `reports/`: 后续放验证报告、模型说明和计算结果汇总。

## Current Data Files

- `data/jt_cooler_validation_data.xlsx`: Ng et al. (2002) 与 Liu (2015) 的验证数据整理表。
- `data/liu_model_initial_results.xlsx`: 当前 Python 模型计算结果。

该 Excel 包含：

- `README`: 数据说明和使用建议。
- `Ng_Table3`: Ng et al. (2002) Table 3 原始实验数据和 Ng 自己的模拟结果。
- `Liu_Table1`: Liu (2015) Table 1 引用的验证数据和 Liu 模型计算结果。
- `Comparison`: Ng 与 Liu 表格逐组对照。
- `Ng_Geometry`: Ng et al. (2002) Table 1 中的换热器几何参数。

## Validation Rule

后续复现模型时，建议以 `Ng_Table3` 中的 `Tc_out_exp_K` 作为主要实验验证基准。

注意：Liu (2015) Table 1 的第 4、5 组 `Tc_out` 实验值与 Ng et al. (2002) Table 3 的实验值不一致，更接近或等于 Ng 表中的模拟值。因此第 4、5 组应优先采用 Ng 原文实验值：

- Case 4: `Tc_out_exp = 284.90 K`
- Case 5: `Tc_out_exp = 284.98 K`

## Next Steps

1. 从 Liu (2015) 和 Ng et al. (2002) 提取完整控制方程、边界条件和物性/传热/压降关联式。
2. 建立可运行的数学模型。
3. 使用 `data/jt_cooler_validation_data.xlsx` 的 Ng 原始实验数据验证模型。
4. 验证通过后，建立自己的换热器输入数据表并计算。

## Python Modeling Route

本项目主线采用 Python 处理：

- 几何、工况、验证数据：Excel 文件保存。
- 模型计算：`scripts/liu_heat_exchanger_model.py`。
- 真实氩气物性：优先使用 `CoolProp`。
- EES：作为文献方法参考工具，不作为主流程依赖。

运行示例：

```powershell
python scripts\liu_heat_exchanger_model.py --property-backend coolprop --geometry default
python scripts\liu_heat_exchanger_model.py --property-backend coolprop --geometry calibrated
python scripts\liu_heat_exchanger_model.py --property-backend coolprop --geometry ng_literature
python scripts\ng_distributed_model.py
python scripts\redo_liu_workflow.py --friction liu_ng_legacy
python scripts\redo_liu_workflow.py --friction baki_corrected
python scripts\import_user_hx2_cases.py
python scripts\calculate_user_hx2_experimental_balance.py
python scripts\user_hx2_model_validation.py
```

注意：`calibrated` 几何是早期基于理想气体物性得到的有效参数。接入 CoolProp 后需要重新校准，并进一步修正压降与冷侧等效通道模型。

当前用于复现 Liu Table 1 simulation 列的命令：

```powershell
python scripts\liu_heat_exchanger_model.py --property-backend coolprop --geometry liu_fitted
```

当前 `liu_fitted` 等效参数：

- `tube_length = 145 mm`
- `S = 4.8`

这组参数可以把五组 `Tc,out` 复现到约 `1 K` 以内，但它是等效几何复现，后续仍需用真实螺旋展开长度、翅片面积比、冷侧水力直径和热损失模型进一步替换。

`ng_literature` 几何使用 Ardhapurkar & Atrey (2014)、Baki (2018/2019) 和 Chua et al. (2006) 补齐的 Ng 换热器几何参数，包括 `tube_length = 549.5 mm`、`Ac = 3.665191 mm2`、`Dh,ssf = 0.21 mm` 和冷侧有效换热面积修正系数 `0.3`。数据充分性判断见 `reports/ng_supplement_literature_sufficiency.md`。

`scripts/ng_distributed_model.py` 是更接近 Ng/Xue/Ardhapurkar 的分布式模型，包含热气、冷气、带翅片毛细管、mandrel 和 shield 五个温度场，以及固体导热和 shield 辐射项。当前用 `area_correction = 0.66` 可将 Ng 五组 `Tc,out` 验证误差压到约 `0.00%–0.73%`，结果写入 `data/ng_distributed_model_results.xlsx`。该系数是当前 Python 实现下的验证校准值；Ardhapurkar 文中给出的原始面积修正参考值为 `0.3`。

`scripts/redo_liu_workflow.py` 按 Liu 的 26 组 Box-Behnken 设计点重新计算 `Nd`、拟合二次响应面并求最优点。结果见 `reports/liu_style_redo_workflow.md`。当前 `baki_corrected` 摩擦口径的内部 RSM 平均误差为 `1.639%`，`liu_ng_legacy` 口径为 `2.612%`。

HX2 用户数据已经进入第一轮验证：

- 几何输入：`data/user_heat_exchanger_geometry.xlsx`
- A2-A40 实验数据：`data/user_hx2_A2_A40_cases.xlsx`
- 实验焓差热平衡：`data/user_hx2_A2_A40_experimental_balance.xlsx`
- 第一版模型验证：`data/user_hx2_model_validation.xlsx`
- 报告：`reports/user_hx2_experimental_balance.md`、`reports/user_hx2_model_validation.md`

当前 HX2 未校准模型对 A2-A40 的平均出口温度误差约为：高压侧 `2.012 K`，低压侧 `2.763 K`。误差方向显示模型换热偏强，下一步应优先校准有效翅片换热面积系数或低压侧旁路比例。
