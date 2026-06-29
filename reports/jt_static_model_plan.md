# JT 制冷机静态模型计划

日期：2026-06-28

## 1. 目标

建立一个 JT 制冷机稳态/静态模型。希望用户输入整体边界条件：

```text
高压压力
高压入口温度
低压压力
低压出口/回气温度
质量流量
```

模型输出整机各状态点：

```text
温度 T
压力 P
焓 h
熵 s
节流后干度 x
各级换热量 Q
各级压降 dp
各级熵产 Nd
蒸发器制冷量 Q_evap
预冷机一级/二级冷头温度和负荷
```

## 2. 初步系统结构

当前设想的流路：

```text
压缩机出口高压气体
  -> 一级回热换热器 HX1 高压侧
  -> 一级预冷换热器 PC1，由两级脉管制冷机一级冷头提供冷量
  -> 二级预冷换热器 PC2，由两级脉管制冷机二级冷头提供冷量
  -> 第三级回热换热器 HX3 高压侧
  -> 节流阀，等焓节流
  -> 蒸发器，吸收外部热负荷并输出制冷量
  -> 低压气体沿 HX3、HX2/HX1 等换热器低压侧逆流返回压缩机吸气侧
```

更抽象地写：

```text
HP: compressor -> HX1 -> PC1 -> PC2 -> HX3 -> valve -> evaporator
LP: evaporator -> HX3 -> HX1 -> compressor suction
```

具体有几级回热换热器可以后续调整；现在已经有 `hx2_simulation` 模块可作为任意一级回热换热器 block。

## 3. 已有模块

### 3.1 回热换热器模块

已有独立模块：

```text
hx2_simulation/
```

核心接口：

```python
from hx2_simulation import (
    HX2GeometryInputs,
    HX2OperatingPoint,
    build_hx2_geometry,
    simulate_hx2,
    simulate_hx2_series,
)
```

功能：

```text
给定几何和边界工况，计算单级或多级逆流回热换热器的出口温度、压降、换热量、熵产和沿程分布。
```

当前关键模型设置：

```text
工质：Helium
物性：CoolProp
低压侧流道：文献式壳侧等效 Ac, Dh
低压侧换热增强：F_enh = 1.2
热侧摩擦：Baki corrected Fanning form
冷侧摩擦：Baki/Collins shell-side Fanning form
```

### 3.2 预冷机 loadmap 模块

待建立模块：

```text
jt_system/loadmap.py
```

数据来源：

```text
预冷机loadmap.jpg
```

图中坐标：

```text
横轴：First Stage Temperature T1 / K
纵轴：Second Stage Temperature T2 / K
```

图中黑点形成 6×4 表：

```text
Q1 = 0, 15, 30, 50 W
Q2 = 0, 5, 10, 15, 20, 25 W
```

其中：

```text
Q1 = 一级冷头负荷
Q2 = 二级冷头负荷
T1 = 一级冷头温度
T2 = 二级冷头温度
```

模块应支持：

```python
T1, T2 = loadmap.temperatures_from_loads(Q1, Q2)
Q1, Q2 = loadmap.loads_from_temperatures(T1, T2)
```

第一种方向用于整机稳态求解中根据预冷负荷反算冷头温度；第二种方向用于根据给定冷头温度查询可用冷量。

## 4. 待建立模块建议

### 4.1 压缩机模块

初版建议作为边界模块：

```text
输入：Ph_out, Th_out, Pl_in, m_dot
输出：高压入口状态、低压回气状态约束
```

后续可增加：

```text
等熵效率
容积效率
压缩机功耗
出口温度预测
回气温度限制
```

### 4.2 节流阀模块

节流阀应采用等焓节流：

```text
h_after = h_before
P_after = low_pressure
```

输出：

```text
T_after
quality x
liquid fraction
gas fraction
```

### 4.3 蒸发器模块

建议支持两种模式：

```text
模式 A：给定外部热负荷 Q_load，求蒸发器出口状态
模式 B：给定蒸发器出口状态，如饱和气或指定过热度，反算可用制冷量
```

制冷量：

```text
Q_evap = m_dot * (h_evap_out - h_throttle_out)
```

### 4.4 整机求解器

整机不能简单单向计算，因为高压侧和低压侧逆流耦合，预冷负荷和冷头温度也耦合。建议使用非线性方程组求解：

```text
unknowns:
  各级低压/高压接口温度
  节流后状态
  蒸发器出口状态
  T1, T2
  Q1, Q2

residuals:
  回热换热器接口连续
  预冷器热平衡
  loadmap: T1,T2 与 Q1,Q2 匹配
  节流阀等焓
  蒸发器能量方程
```

Python 实现建议：

```text
scipy.optimize.root 或 scipy.optimize.least_squares
```

## 5. 状态点建议

可先定义如下状态点：

```text
0  压缩机出口 / HX1 高压入口
1  HX1 高压出口 / PC1 入口
2  PC1 出口 / PC2 入口
3  PC2 出口 / HX3 高压入口
4  HX3 高压出口 / 节流阀入口
5  节流阀出口 / 蒸发器入口
6  蒸发器出口 / HX3 低压入口
7  HX3 低压出口 / HX1 低压入口
8  HX1 低压出口 / 压缩机吸气
```

如果之后有更多回热器，可以扩展状态点编号。

## 6. 当前实施顺序

建议下一步按以下顺序推进：

```text
1. 从 loadmap 图片数字化 6×4 数据表；
2. 封装预冷机 loadmap 插值模块；
3. 建立节流阀模块；
4. 建立蒸发器模块；
5. 搭建整机状态点数据结构；
6. 用简化预冷器热平衡接入 loadmap；
7. 用 nonlinear solver 求整机稳态。
```

