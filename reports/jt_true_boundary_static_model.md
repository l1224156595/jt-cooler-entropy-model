# JT 制冷机真实边界预测模式

日期：2026-06-28

## 1. 建模原则

本阶段只采用真实边界预测模式，不把实验测得的一级低压出口温度/压力作为模型输入。

模型输入为：

```text
1 点：一级换热器高压入口，也就是压缩机高压出口
8 点：蒸发器出口，也就是三级换热器低压入口
质量流量
三级回热换热器几何
预冷器出口温度设定
```

模型输出包括：

```text
11 点：一级换热器低压出口，也就是压缩机低压入口
```

因此实验测得的 `T11, P11` 应作为验证量，而不是热边界输入。

## 2. 当前代码

```text
jt_system/static_model.py
examples/run_jt_true_boundary_static_example.py
```

主要接口：

```python
from jt_system import (
    FixedPrecoolerSpec,
    JTStaticModelConfig,
    JTTrueBoundaryInputs,
    simulate_jt_true_boundary,
)
```

## 3. 外层与内层迭代

每个换热器内部仍然按原来的一维逆流模型计算：

```text
温度场 shooting
压降迭代
局部物性更新
```

整机外层再迭代低压侧级间状态：

```text
9 点：HX3 低压出口 = HX2 低压入口
10 点：HX2 低压出口 = HX1 低压入口
```

外层流程为：

```text
猜测 T9, P9, T10, P10
运行 HX1
运行 PC1
运行 HX2，得到新的 T10, P10
运行 PC2
运行 HX3，得到新的 T9, P9
松弛更新 T9, P9, T10, P10
直到级间状态残差收敛
```

所以嵌套迭代是可以实现的。计算会比单换热器慢很多，但逻辑上没有问题；后续正式算例可以把控制体数量、外层迭代次数、松弛因子作为可调参数。

## 4. 低压侧压力边界

为了支持真实边界，新增了单换热器包装：

```python
simulate_hx2_with_cold_inlet_pressure(...)
```

它允许输入低压侧冷端入口压力，并由换热器压降模型计算低压侧暖端出口压力。

整机预测时低压侧压力沿流动方向计算：

```text
P8 -> P9 -> P10 -> P11
```

最后的 `P11` 可与实验测得的压缩机吸气压力比较。

## 5. 预冷器当前简化

当前预冷器先采用固定出口温度模型：

```python
FixedPrecoolerSpec(outlet_temperature_k=...)
```

程序会计算预冷器需要移走的热量：

```text
Q_pc = m_dot * (h_in - h_out)
```

下一步可将该热量输入脉管预冷机 loadmap，判断设定的预冷出口温度是否与冷头负载能力一致。

## 6. 验证量

整机预测后重点比较：

```text
T11_model vs T11_exp
P11_model vs P11_exp
PC1/PC2 所需冷量 vs 脉管 loadmap
中间测点温度/压力，如果实验有
```

