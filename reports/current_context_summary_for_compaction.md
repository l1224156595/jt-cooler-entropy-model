# HX2 熵产优化项目当前上下文总结

更新时间：2026-06-26

本文档用于在对话上下文被压缩后继续工作。后续若出现冲突，以本文件和当前脚本的最新输出为准。

## 1. 当前总目标

本项目的路线是仿照 Liu 文献的工作方式，但用于用户自己的 HX2 一级 JT 回热换热器：

1. 用文献模型思路建立一维分布式换热器模型。
2. 先通过 Ng/Liu 体系的数据和补充文献确认模型处理方式。
3. 再把用户 HX2 的实验数据作为工况输入，把用户自己的几何作为设计对象。
4. 在代表工况 A20 下，对可调几何变量做 DOE 仿真，得到每个设计点的总熵产率 `Nd`。
5. 用二次响应面 RSM 拟合 `Nd`，得到用户自己的 `Nd = ...` 公式。
6. 画 Liu 式残差正态图、RSM 预测 vs 数值结果图、二维等值线图和三维响应面图。
7. 根据响应面寻找熵产最小的工程优化方向。

## 2. 当前采用的模型路线

当前采用的是“文献式壳侧等效流动模型”，不是“低压气体沿每个翅片槽完整走二次螺旋长路径”的模型。

采用该路线的原因：

- Ng/Xue/Liu 体系基本采用一维等效壳侧流通面积和水力直径。
- Ardhapurkar 对微型 J-T 回热器给出低压侧自由流通面积近似：按螺旋管一圈周围的自由面积处理，而不是把翅片总圈数乘进瞬时流通面积。
- Chua 虽讨论 double-helical geometry，但进入模型时仍使用投影面积和等效水力直径。
- Baki 推荐壳侧用 Collins 管束摩擦关联式，也需要壳侧等效面积和水力直径。
- 早先尝试的“二次螺旋单通道”会导致低压侧压降严重失真，必须引入极大旁通比例才不崩溃，因此不作为当前主模型。

## 3. 当前低压侧几何定义

低压侧按壳侧等效流动面积估计：

```text
Ac = 2*pi*Rh*hf*(1 - nf*tf)
hf = (Df - do)/2
Dh = 4*Ac/Pw
Pw = pco + psi + pmo
pco = pi*(0.5*nf*(Df^2 - do^2) + do*(1 - nf*tf))
```

符号含义：

- `Ac`：低压侧等效流通面积。
- `Dh`：低压侧等效水力直径。
- `Rh`：高压翅片管绕内芯的螺旋中心半径。
- `hf`：高压管外侧翅片高度。
- `nf`：翅片密度，单位 `1/m`，沿高压管展开长度计。
- `tf`：翅片厚度，目前取 `0.5 mm`。
- `Df`：翅片包络直径。
- `do`：高压铜管外径，当前为 `6.35 mm`。
- `Pw`：低压侧等效湿周。
- `pco`、`psi`、`pmo`：高压管/翅片、外壳内壁、内芯外壁对低压侧湿周的贡献。

低压侧压降长度当前使用换热器轴向长度 `Lz`，不是高压管总展开长度，也不是翅片槽的二次螺旋总长度。

当前壳侧摩擦关联式：

```text
fc = 0.476*Re^(-0.2)
```

当前热侧摩擦关联式：

```text
fh = 0.046*Re^(-0.2)*(1 + 3.5*di/(2*Rh))
```

其中 `fh` 和 `fc` 均按 Fanning 摩擦系数处理，动量方程中不要再混用 Darcy/Fanning。

## 4. 当前 HX2 几何基准

用户给出的当前 HX2 几何：

- 高压管：1/4 英寸无氧铜管。
- 高压管外径 `do = 6.35 mm`。
- 高压管内径 `di = 5.35 mm`。
- 高压侧流通面积：

```text
Ah = pi*di^2/4 = 22.48 mm^2
```

- 翅片：连续铜带，材料与高压管一致。
- 翅片厚度 `tf = 0.5 mm`。
- 初始翅片密度 `nf = 215 1/m`，沿高压管展开长度计。
- 初始翅片包络直径 `Df = 14 mm`。
- 初始翅片高度 `hf = 7 - 3.175 = 3.825 mm`。
- 初始内芯外径 `Dm = 65 mm`。
- 初始内芯内径 `59 mm`，内芯非实心且抽真空。
- 初始外壳内径 `Ds,i = 94 mm`。
- 初始外壳外径 `99 mm`。
- 外壳和内芯材料：304 不锈钢。
- 外壳外侧温度：`50 K`。
- 初始螺旋中心半径 `Rh = 39.5 mm`。
- 初始轴向长度 `Lz = 510 mm`。
- 高压翅片管绕内芯螺距按 `Df + 1 mm`。
- 高压翅片管绕内芯圈数：

```text
Ncoil = floor(Lz/(Df + 1 mm))
```

注意：

- `Ncoil` 是高压翅片管绕内芯的圈数。
- 翅片绕高压管自身的圈数可由 `nf * tube_length` 估计。
- 这两个圈数不能混淆。

## 5. 壳体/内芯随几何变化的约束

用户希望：

- 夹层径向空间厚度始终比翅片包络直径大 `0.5 mm`。
- 即外壳内壁和内芯外壁之间的径向间隙约为 `Df + 0.5 mm`。
- 外壳壁厚保持 `2.5 mm`。
- 内芯壁厚保持 `3 mm`。
- 若改变 `Df` 或 `Rh`，外壳/内芯随之调整。
- 外壳内径工程上最大可做到 `148 mm`。
- 如果所需外壳内径超过 `148 mm`，则外壳内径钳制为 `148 mm`，再让内芯外径调整以满足夹层间隙。
- 当前模型采用“翅片包络内侧贴近内芯、外侧留 0.5 mm”的几何放置。

## 6. 实验数据与代表工况

实验数据来源：

```text
D:\codex HX2\Stable_HX2.xlsx
```

当前只使用 A2-A40 组。

已生成数据文件：

```text
data/user_hx2_A2_A40_cases.xlsx
data/user_hx2_A2_A40_experimental_balance.xlsx
```

单位：

- 质量流量：`mg/s`
- 压力：`bar`
- 温度：`K`
- 工质：He

当前 RSM 设计选择 A20 作为代表工况。

A20 的含义：

- A20 只提供固定运行边界条件，例如冷热侧入口/出口压力温度、质量流量等。
- A20 不是固定几何。
- 在 DOE 中，每一个几何设计点都放在 A20 工况下运行仿真，得到对应 `Nd`。

后续如果要做更稳健的工程优化，应把 A2-A40 全部工况纳入，做平均熵产、加权熵产或最坏工况熵产优化。

## 7. 当前关键脚本

基础模型：

```text
scripts/liu_heat_exchanger_model.py
```

HX2 数据导入/平衡：

```text
scripts/import_user_hx2_cases.py
scripts/calculate_user_hx2_experimental_balance.py
scripts/user_hx2_model_validation.py
```

当前主线 RSM 脚本：

```text
scripts/user_hx2_fixed_length_shell_cap_rsm.py
scripts/user_hx2_shell_cap_4f_rsm.py
scripts/plot_user_hx2_shell_cap_residuals.py
```

旁通探索脚本，仅作记录，不作为当前主模型：

```text
scripts/scan_user_hx2_bypass_fraction.py
scripts/plot_user_hx2_bypass_scan.py
```

## 8. 当前固定长度工程版 RSM 结果

脚本：

```text
scripts/user_hx2_fixed_length_shell_cap_rsm.py
```

输出：

```text
data/user_hx2_a20_fixed_length_shell_cap_rsm.xlsx
figures/reproduced/user_hx2_rsm/fixed_length_shell_cap/
```

变量：

```text
A = fin density = 180 / 300 / 420 1/m
B = fin envelope diameter = 14 / 32 / 50 mm
C = helix center radius = 39.5 / 48.75 / 58 mm
D = axial length = 510 mm fixed
```

当前结果：

```text
valid runs = 14
invalid runs = 1
RSM mean abs rel err = 0.171%
RSM max abs rel err = 0.431%
```

固定长度当前最优点：

```text
Nd = 35.826 W
A = 420 1/m
B = 14 mm
C = 58 mm
D = 510 mm
shell ID = 131 mm
shell OD = 136 mm
Ac = 1101.200 mm^2
Dh = 5.179 mm
shell_free_fraction = 0.79
fin_channel_gap = 1.88095 mm
fin_height = 3.825 mm
Ncoil = 34
tube_length = 12.401 m
```

工程解释：

- 固定长度下，当前趋势是提高翅片密度、保持较小翅片包络直径、增大螺旋中心半径。
- 当前最优外壳内径约 `131 mm`，小于用户允许的 `148 mm`。
- 因此从工程可制造性看，增大螺旋半径仍是有价值的方向。

## 9. 当前四变量探索版 RSM 结果

脚本：

```text
scripts/user_hx2_shell_cap_4f_rsm.py
```

输出：

```text
data/user_hx2_a20_shell_cap_4f_rsm.xlsx
figures/reproduced/user_hx2_rsm/shell_cap_4f/
```

变量：

```text
A = fin density = 180 / 300 / 420 1/m
B = fin envelope diameter = 14 / 32 / 50 mm
C = helix center radius = 39.5 / 48.75 / 58 mm
D = axial length = 390 / 510 / 630 mm
```

当前结果：

```text
valid runs = 25
invalid runs = 1
RSM mean abs rel err = 0.610%
RSM max abs rel err = 2.489%
```

四变量当前最优点：

```text
Nd = 29.849 W
A = 420 1/m
B = 14 mm
C = 58 mm
D = 630 mm
shell ID = 131 mm
shell OD = 136 mm
Ac = 1101.200 mm^2
Dh = 5.179 mm
Ncoil = 42
tube_length = 15.319 m
```

解释：

- 仿真阶段如果允许增加轴向长度，响应面倾向于把长度推到上限。
- 用户工程上总长度暂时不能增加，因此固定长度结果优先级更高。

## 10. 当前 PDF 报告

最新 PDF 报告：

```text
reports/latex/hx2_literature_shell_equivalent_report.pdf
reports/latex/hx2_literature_shell_equivalent_report.tex
```

这份报告已基于文献式壳侧等效模型更新，应作为当前主报告。

早期报告：

```text
reports/latex/hx2_entropy_optimization_report.pdf
```

早期报告基于更早模型，不应作为当前最终结论。

如果后续要继续改 PDF，应修改：

```text
reports/latex/hx2_literature_shell_equivalent_report.tex
```

## 11. 目前不应再作为结论的旧路线

以下内容只是探索记录，不再作为当前模型结论：

1. 把低压侧视作单条二次螺旋长槽，并使用极长流动长度。
2. 把低压侧瞬时流通面积乘以翅片总圈数。
3. 用旁通比例强行修正二次螺旋单通道，使其压降不过大。

这些路线可保留为讨论低压侧不确定性的证据，但不要作为当前最优结果来源。

## 12. 建议下一步

下一步建议在固定长度 `510 mm` 下做局部细化 DOE/RSM：

```text
nf: 350 / 425 / 500 1/m
Df: 12 / 15 / 18 mm
Rh: 50 / 57.5 / 65 mm
Lz: 510 mm fixed
shell ID <= 148 mm
```

原因：

- 当前固定长度最优点落在 `nf` 上限、`Rh` 上限、`Df` 下限附近。
- 需要确认最优是否继续向更高翅片密度、更大螺旋半径、更小或略小翅片包络方向移动。
- 外壳内径限制为 `148 mm`，因此 `Rh` 可继续增大但必须受壳体约束。

后续更完整路线：

1. 固定长度局部优化。
2. 把 A2-A40 多工况纳入，比较 A20 单工况最优是否稳健。
3. 若用户提供实际冷量或一级负载定义，将 `Nd` 与换热有效性、冷量损失、压降代价一起做多目标评估。
4. 最终更新 LaTeX 报告和 PDF。

## 13. 独立仿真核心模块

已经把 HX2 换热器仿真处理从 RSM/Excel/画图脚本中单独拆出：

```text
hx2_simulation/__init__.py
hx2_simulation/core.py
hx2_simulation/series.py
examples/run_hx2_simulation_core_example.py
examples/run_hx2_series_example.py
reports/hx2_simulation_core_module.md
```

该模块只负责：

```text
几何输入 -> 等效流道几何 -> 一维逆流换热仿真 -> 温度、压降、热量、熵产输出
```

不包含 RSM、DOE、Excel 批处理、画图或优化。

主要接口：

```python
from hx2_simulation import (
    CoolPropFluid,
    HX2GeometryInputs,
    HX2OperatingPoint,
    build_hx2_geometry,
    simulate_hx2,
)
```

当前默认模型特征：

```text
Fluid = Helium through CoolProp
F_enh = 1.2
hot-side friction = Baki corrected Fanning form
cold-side friction = Baki/Collins shell-side Fanning form
cold-pressure effective length factor = 1.0
```

新模块已经用 A20 工况和旧主线 `simulate_case` 做逐项对比：

```text
Q, Th,out, Tc,out, Ph,out, Pc,out, Nt, Nf, Nd 完全一致
```

后续耦合到其他项目时，优先使用 `hx2_simulation/core.py`，不要直接耦合 RSM 脚本。

多级串联入口：

```python
from hx2_simulation import HX2SeriesBoundary, simulate_hx2_series
```

串联级顺序按高压流向排列，低压侧自动反向连接。接口温度通过 `scipy.optimize.least_squares` 求解；如果只有一级，`simulate_hx2_series()` 与 `simulate_hx2()` 完全一致。两级示例已测试可收敛。

## 14. JT 整机静态模型与预冷机 Loadmap

已新增 JT 制冷机静态模型计划文档：

```text
reports/jt_static_model_plan.md
reports/jt_state_point_map.md
```

当前整机结构设想：

```text
1 压缩机高压出口 / HX1 高压入口
-> 2 HX1 高压出口 / PC1 入口
-> 3 PC1 出口 / HX2 高压入口
-> 4 HX2 高压出口 / PC2 入口
-> 5 PC2 出口 / HX3 高压入口
-> 6 HX3 高压出口 / 节流阀入口
-> 7 节流阀出口 / 蒸发器入口
-> 8 蒸发器出口 / HX3 低压入口
-> 9 HX3 低压出口 / HX2 低压入口
-> 10 HX2 低压出口 / HX1 低压入口
-> 11 HX1 低压出口 / 压缩机低压入口
```

状态点和设备连接表已固化为代码：

```text
jt_system/state_points.py
examples/print_jt_state_point_map.py
```

主要接口：

```python
from jt_system import JTStatePoint, empty_state_table, DEVICE_CONNECTIONS
```

预冷机 loadmap 图片已找到：

```text
预冷机loadmap.jpg
```

已从图中数字化 24 个黑点，形成 6x4 表：

```text
Q1 = 0, 15, 30, 50 W
Q2 = 0, 5, 10, 15, 20, 25 W
```

数字化数据：

```text
data/precooler_loadmap_digitized.csv
```

插值模块：

```text
jt_system/__init__.py
jt_system/loadmap.py
examples/run_precooler_loadmap_example.py
```

使用方式：

```python
from jt_system import default_precooler_loadmap

loadmap = default_precooler_loadmap()
T1, T2 = loadmap.temperatures_from_loads(Q1, Q2)
Q1, Q2 = loadmap.loads_from_temperatures(T1, T2)
```

示例已测试：

```text
Q1=50 W, Q2=15 W -> T1=47.13 K, T2=10.54 K
T1=47.13 K, T2=10.54 K -> Q1=50.00 W, Q2=15.00 W
```

注意：当前 loadmap 数据来自图片数字化，是初版近似表；如果后续有原始厂家表格，应替换 CSV。
