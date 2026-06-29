# JT 静态模型压缩机模块

日期：2026-06-28

## 1. 当前建模定位

当前压缩机模块先作为边界条件模块，而不是完整压缩机性能模型。

用户输入：

```text
压缩机高压出口压力
压缩机高压出口温度
质量流量
```

这些输入直接定义状态点：

```text
1 = 压缩机高压出口 = 一级回热换热器 HX1 高压入口
```

压缩机从状态点 11 吸入低压回气：

```text
11 = HX1 低压出口 = 压缩机低压入口
```

## 2. Python 文件

```text
jt_system/compressor.py
jt_system/thermo.py
examples/run_compressor_boundary_example.py
```

## 3. 主要接口

```python
from jt_system import (
    CompressorBoundary,
    apply_compressor_boundary,
    evaluate_compressor_boundary,
)
```

## 4. 用法

```python
from jt_system import (
    CompressorBoundary,
    JTStatePoint,
    apply_compressor_boundary,
    empty_state_table,
    state_from_tp,
)

states = empty_state_table()

states[JTStatePoint.P11_HX1_LP_OUT_COMPRESSOR_LP_IN] = state_from_tp(
    JTStatePoint.P11_HX1_LP_OUT_COMPRESSOR_LP_IN,
    pressure_pa=0.72e5,
    temperature_k=45.0,
)

result = apply_compressor_boundary(
    states,
    CompressorBoundary(
        mass_flow_kg_s=0.00018,
        high_outlet_pressure_pa=17.0e5,
        high_outlet_temperature_k=300.0,
    ),
)
```

模块会写入：

```text
states[1] = 压缩机高压出口状态
states[11] = 已补全 h/s/quality 的压缩机低压入口状态，如果 11 点已有 P/T 或 P/h
```

## 5. 输出

```text
outlet_state
inlet_state
pressure_ratio
specific_enthalpy_rise_j_kg
helium_enthalpy_rise_w
```

其中：

```text
helium_enthalpy_rise_w = m_dot * (h1 - h11)
```

注意这个值是氦气焓升，不等同于电功率。若要得到压缩机电功率，后续需要加入压缩机效率、电机效率、散热和油冷等模型。

## 6. 后续扩展建议

当前模块不预测高压出口温度和压力，因为这两个量由用户输入。后续如果需要压缩机真实性能，可以增加：

```text
等熵压缩模型
等熵效率
容积效率
电机效率
压缩机热泄漏/冷却
给定低压入口和高压压力时预测高压出口温度
```

