# JT 制冷机状态点与设备接口定义

日期：2026-06-28

本文件记录当前 JT 制冷机静态模型采用的状态点编号。后续压缩机、回热换热器、预冷器、节流阀、蒸发器和整机求解器都应使用这套编号。

## 1. 状态点编号

| 点号 | 代码名 | 物理位置 |
|---:|---|---|
| 1 | `P1_COMPRESSOR_HP_OUT_HX1_HP_IN` | 压缩机高压出口 = 一级回热换热器 HX1 高压入口 |
| 2 | `P2_HX1_HP_OUT_PC1_IN` | HX1 高压出口 = 一级预冷换热器 PC1 入口 |
| 3 | `P3_PC1_OUT_HX2_HP_IN` | PC1 出口 = 二级回热换热器 HX2 高压入口 |
| 4 | `P4_HX2_HP_OUT_PC2_IN` | HX2 高压出口 = 二级预冷换热器 PC2 入口 |
| 5 | `P5_PC2_OUT_HX3_HP_IN` | PC2 出口 = 三级回热换热器 HX3 高压入口 |
| 6 | `P6_HX3_HP_OUT_THROTTLE_IN` | HX3 高压出口 = 节流阀入口 |
| 7 | `P7_THROTTLE_OUT_EVAPORATOR_IN` | 节流阀出口 = 蒸发器入口 |
| 8 | `P8_EVAPORATOR_OUT_HX3_LP_IN` | 蒸发器出口 = HX3 低压入口 |
| 9 | `P9_HX3_LP_OUT_HX2_LP_IN` | HX3 低压出口 = HX2 低压入口 |
| 10 | `P10_HX2_LP_OUT_HX1_LP_IN` | HX2 低压出口 = HX1 低压入口 |
| 11 | `P11_HX1_LP_OUT_COMPRESSOR_LP_IN` | HX1 低压出口 = 压缩机低压入口 |

## 2. 设备连接关系

| 设备 | 入口点 | 出口点 | 侧别 | 说明 |
|---|---:|---:|---|---|
| HX1 | 1 | 2 | high_pressure | 一级回热换热器高压侧 |
| PC1 | 2 | 3 | high_pressure | 一级预冷换热器 |
| HX2 | 3 | 4 | high_pressure | 二级回热换热器高压侧 |
| PC2 | 4 | 5 | high_pressure | 二级预冷换热器 |
| HX3 | 5 | 6 | high_pressure | 三级回热换热器高压侧 |
| THROTTLE | 6 | 7 | jt_valve | 节流阀，等焓节流 |
| EVAPORATOR | 7 | 8 | low_pressure | 蒸发器，吸收外部热负荷 |
| HX3 | 8 | 9 | low_pressure | 三级回热换热器低压侧 |
| HX2 | 9 | 10 | low_pressure | 二级回热换热器低压侧 |
| HX1 | 10 | 11 | low_pressure | 一级回热换热器低压侧 |

## 3. Python 接口

已固化为代码：

```text
jt_system/state_points.py
```

使用方式：

```python
from jt_system import JTStatePoint, empty_state_table, DEVICE_CONNECTIONS

states = empty_state_table()
states[JTStatePoint.P1_COMPRESSOR_HP_OUT_HX1_HP_IN].pressure_pa = 1.7e6
states[JTStatePoint.P1_COMPRESSOR_HP_OUT_HX1_HP_IN].temperature_k = 300.0
```

可打印表格：

```python
from jt_system import state_point_table_rows, device_connection_rows

for row in state_point_table_rows():
    print(row)

for row in device_connection_rows():
    print(row)
```

## 4. 后续求解器注意事项

整机高压侧是：

```text
1 -> 2 -> 3 -> 4 -> 5 -> 6 -> 7
```

节流后进入蒸发器：

```text
7 -> 8
```

低压侧回流是：

```text
8 -> 9 -> 10 -> 11
```

因此整机稳态求解器需要同时保证：

```text
HX1: 高压 1->2，低压 10->11
HX2: 高压 3->4，低压 9->10
HX3: 高压 5->6，低压 8->9
PC1: 高压 2->3，负荷耦合到脉管一级冷头
PC2: 高压 4->5，负荷耦合到脉管二级冷头
THROTTLE: 6->7 等焓
EVAPORATOR: 7->8 吸热
```

