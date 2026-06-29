# HX2 换热器仿真核心模块

日期：2026-06-26

## 目的

已将 HX2 换热器仿真处理从响应面/RSM 脚本中单独拆出，形成独立模块：

```text
hx2_simulation/
```

该模块只负责：

```text
几何输入 -> 等效流道几何 -> 一维逆流换热仿真 -> 温度、压降、热量、熵产输出
```

不包含：

```text
RSM
DOE
Excel 批处理
画图
优化搜索
```

## 文件

```text
hx2_simulation/__init__.py
hx2_simulation/core.py
examples/run_hx2_simulation_core_example.py
```

## 主要接口

```python
from hx2_simulation import (
    HX2GeometryInputs,
    HX2OperatingPoint,
    REFPROPFluid,
    build_hx2_geometry,
    simulate_hx2,
)
```

## 几何输入

```python
geom = build_hx2_geometry(
    HX2GeometryInputs(
        fin_density_per_m=215.0,
        fin_envelope_diameter_m=14.0e-3,
        helix_center_radius_m=39.5e-3,
        axial_length_m=510.0e-3,
        shell_side_heat_enhancement_factor=1.2,
    )
)
```

默认几何包含：

```text
tube ID = 5.35 mm
tube OD = 6.35 mm
fin thickness = 0.5 mm
shell ID cap = 148 mm
shell wall = 2.5 mm
mandrel wall = 3.0 mm
outer clearance = 0.5 mm
pitch = fin envelope diameter + 1 mm
```

低压侧流道使用当前文献式壳侧等效模型：

```text
Ac = 2*pi*Rh*hf*(1 - nf*tf)
Dh,c = 4*Ac/Pw
```

低压侧换热增强系数：

```text
F_enh = shell_side_heat_enhancement_factor
```

当前推荐：

```text
F_enh = 1.2
```

## 工况输入

```python
point = HX2OperatingPoint(
    case_id="example",
    mass_flow_kg_s=0.00018,
    hot_inlet_pressure_pa=17.0e5,
    cold_outlet_pressure_pa=0.72e5,
    hot_inlet_temperature_k=49.0,
    cold_inlet_temperature_k=16.0,
)
```

注意：

- `hot_inlet_pressure_pa` 是高压入口压力；
- `cold_outlet_pressure_pa` 是低压出口压力；
- 低压侧为逆流，模型通过 shooting 求低压出口温度，使冷端入口温度满足 `cold_inlet_temperature_k`。

## 运行仿真

```python
result = simulate_hx2(
    point,
    geom,
    property_model=REFPROPFluid("Helium"),
    n_segments=60,
    ambient_temperature_k=50.0,
)
```

## 输出

`result` 包含：

```text
hot_outlet_temperature_k
cold_outlet_temperature_k
hot_outlet_pressure_pa
cold_inlet_pressure_pa
heat_transfer_w
hot_pressure_drop_pa
cold_pressure_drop_pa
nt_w
nf_w
nd_w
hot_temperature_profile_k
cold_temperature_profile_k
hot_pressure_profile_pa
cold_pressure_profile_pa
cell_heat_w
```

## 压降长度参数

当前默认低压侧压降沿轴向长度计算：

```text
cold_pressure_length_factor = 1.0
```

如果以后想做敏感性分析，可以设置：

```python
HX2GeometryInputs(cold_pressure_length_factor=2.0)
```

含义：

```text
Lc,eff = cold_pressure_length_factor * Lz
```

不建议在没有压差实验数据时直接把它改成 `Lt/Lz` 作为主模型；可以作为压降敏感性分析使用。

## 示例

运行：

```powershell
python examples\run_hx2_simulation_core_example.py
```

## 多级串联仿真

如果要把多个换热器串起来，使用：

```python
from hx2_simulation import HX2SeriesBoundary, simulate_hx2_series
```

级的顺序按高压气体流向排列：

```text
stage 1 -> stage 2 -> stage 3
```

低压气体自动按反方向连接：

```text
stage 3 -> stage 2 -> stage 1
```

示例：

```python
stages = [
    build_hx2_geometry(HX2GeometryInputs(...)),
    build_hx2_geometry(HX2GeometryInputs(...)),
]

boundary = HX2SeriesBoundary(
    mass_flow_kg_s=0.00018,
    hot_inlet_pressure_pa=17.0e5,
    hot_inlet_temperature_k=50.0,
    coldest_cold_inlet_temperature_k=12.0,
    warmest_cold_outlet_pressure_pa=0.72e5,
)

result = simulate_hx2_series(
    boundary,
    stages,
    property_model=REFPROPFluid("Helium"),
    n_segments=60,
    ambient_temperature_k=50.0,
)
```

串联输出包括：

```text
result.stage_results
result.hot_outlet_temperature_k
result.cold_outlet_temperature_k
result.total_heat_transfer_w
result.total_hot_pressure_drop_pa
result.total_cold_pressure_drop_pa
result.total_nt_w
result.total_nf_w
result.total_nd_w
result.converged
result.iterations
```

串联接口内部会求解级间低压侧接口温度，使：

```text
上一级低压入口温度 = 下一级低压出口温度
```

压力连接则按低压侧反向流动自动传递：

```text
上一级低压入口压力 = 下一级低压出口压力
```

对应示例脚本：

```powershell
python examples\run_hx2_series_example.py
```

已做验证：

```text
单级 series 结果与 simulate_hx2 单换热器结果完全一致。
两级 example 可收敛，返回每一级和整体结果。
```

## 与旧脚本关系

旧脚本 `scripts/liu_heat_exchanger_model.py` 和 RSM 脚本仍保留用于历史验证、批量优化和画图。

后续耦合到其他项目时，优先使用：

```text
hx2_simulation/core.py
```

## 低压侧压力边界说明

单个换热器模型不能在没有压力边界的情况下同时求出低压侧入口压力和出口压力；阻力模型只能给出两端压差。因此当前接口采用：

```text
cold_outlet_pressure_pa = 低压气体暖端出口压力
```

然后由低压侧阻力模型计算：

```text
cold_pressure_drop_pa = 低压侧压降
cold_inlet_pressure_pa = cold_outlet_pressure_pa + cold_pressure_drop_pa
```

也就是说，如果整机模型中压缩机吸气压力已知，那么一级换热器低压侧出口压力可以作为边界输入；模型会沿低压侧逆流方向向冷端反推入口压力。若未来某个子模型改成已知低压侧入口压力，则接口需要增加另一种边界模式，用入口压力减去压降得到出口压力。
