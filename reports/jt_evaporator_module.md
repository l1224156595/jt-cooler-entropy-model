# JT 蒸发器模块

日期：2026-06-28

## 1. 位置

蒸发器连接节流阀出口和三级回热换热器低压入口：

```text
7 点 = 节流阀出口 = 蒸发器入口
8 点 = 蒸发器出口 = HX3 低压入口
```

蒸发器的基本能量方程为：

```text
Qe = m_dot * (h8 - h7)
```

其中 `Qe > 0` 表示氦气吸收外部热负载，也就是产生制冷量。

## 2. 代码文件

```text
jt_system/evaporator.py
examples/run_evaporator_example.py
```

主要接口：

```python
from jt_system import (
    evaluate_evaporator_heat_load,
    evaluate_evaporator_target_outlet,
    apply_evaporator_heat_load,
    apply_evaporator_target_outlet,
)
```

物性统一使用 REFPROP。

## 3. 模式一：输入热负载

用户给定：

```text
7 点状态
质量流量 m_dot
热负载 Qe
蒸发器压降，可先设为 0
```

程序计算：

```text
h8 = h7 + Qe / m_dot
P8 = P7 - DeltaP_evap
T8, x8 = REFPROP(P8, h8)
```

接口：

```python
result = evaluate_evaporator_heat_load(
    state7,
    mass_flow_kg_s=...,
    heat_load_w=...,
    pressure_drop_pa=0.0,
)
```

## 4. 模式二：输入出口温度和干度

用户给定：

```text
7 点状态
质量流量 m_dot
蒸发器出口温度 T8
蒸发器出口干度 x8
```

程序计算：

```text
P8, h8 = REFPROP(T8, x8)
Qe = m_dot * (h8 - h7)
DeltaP_evap = P7 - P8
```

接口：

```python
result = evaluate_evaporator_target_outlet(
    state7,
    mass_flow_kg_s=...,
    outlet_temperature_k=4.2,
    outlet_quality=1.0,
)
```

如果设定 `T8=4.2 K, x8=1.0`，含义是蒸发器出口为 4.2 K 饱和气体。若设定 `x8 < 1`，则表示出口仍有液相余量。

## 5. 输出

`EvaporatorResult` 包含：

```text
inlet_state
outlet_state
mass_flow_kg_s
cooling_power_w
pressure_drop_pa
mode
```

后续整机模型中，`outlet_state` 会写入 8 点，并作为 HX3 低压侧入口。

