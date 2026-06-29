# JT 节流阀模块

日期：2026-06-28

## 1. 建模假设

节流阀按绝热、无轴功、无动能位能变化处理，因此：

```text
h7 = h6
```

其中：

```text
6 点 = HX3 高压出口 = 节流阀入口
7 点 = 节流阀出口 = 蒸发器入口
```

当前工质默认为：

```text
Helium
```

物性由 REFPROP 计算。

## 2. 代码文件

```text
jt_system/throttle.py
examples/run_throttle_valve_example.py
```

主要接口：

```python
from jt_system import (
    evaluate_throttle_to_pressure,
    evaluate_throttle_to_temperature,
    apply_throttle_to_pressure,
    apply_throttle_to_temperature,
)
```

## 3. 指定出口压力模式

如果整机模型已经知道蒸发器入口压力或低压侧压力，则使用：

```python
result = evaluate_throttle_to_pressure(
    inlet_state,
    outlet_pressure_pa=...,
)
```

输出状态满足：

```text
P7 = 给定出口压力
h7 = h6
T7 = REFPROP(P7, h7)
```

## 4. 指定 4.2 K 模式

如果希望表达“来流等焓节流到 4.2 K”，则使用：

```python
result = evaluate_throttle_to_temperature(
    inlet_state,
    target_temperature_k=4.2,
)
```

程序会反求：

```text
P7 = REFPROP(T7=4.2 K, h7=h6)
```

然后再生成 7 点完整状态：

```text
T7, P7, h7, s7, quality
```

如果给定的 6 点焓值无法在 4.2 K 下找到物性状态，程序会报错。这种情况意味着“当前节流前状态无法等焓达到目标 4.2 K”，需要调整节流前温度/压力或低压边界。

## 5. 输出

`ThrottleValveResult` 包含：

```text
inlet_state
outlet_state
target_temperature_k
enthalpy_change_j_kg
pressure_drop_pa
```

其中：

```text
enthalpy_change_j_kg = h7 - h6
```

理论上应为 0，仅存在浮点计算误差。
