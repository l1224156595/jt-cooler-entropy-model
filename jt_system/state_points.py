from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum


class JTStatePoint(IntEnum):
    """Canonical steady-state points for the JT cryocooler model."""

    P1_COMPRESSOR_HP_OUT_HX1_HP_IN = 1
    P2_HX1_HP_OUT_PC1_IN = 2
    P3_PC1_OUT_HX2_HP_IN = 3
    P4_HX2_HP_OUT_PC2_IN = 4
    P5_PC2_OUT_HX3_HP_IN = 5
    P6_HX3_HP_OUT_THROTTLE_IN = 6
    P7_THROTTLE_OUT_EVAPORATOR_IN = 7
    P8_EVAPORATOR_OUT_HX3_LP_IN = 8
    P9_HX3_LP_OUT_HX2_LP_IN = 9
    P10_HX2_LP_OUT_HX1_LP_IN = 10
    P11_HX1_LP_OUT_COMPRESSOR_LP_IN = 11


STATE_POINT_DESCRIPTIONS: dict[JTStatePoint, str] = {
    JTStatePoint.P1_COMPRESSOR_HP_OUT_HX1_HP_IN: "压缩机高压出口 = 一级回热换热器 HX1 高压入口",
    JTStatePoint.P2_HX1_HP_OUT_PC1_IN: "HX1 高压出口 = 一级预冷换热器 PC1 入口",
    JTStatePoint.P3_PC1_OUT_HX2_HP_IN: "PC1 出口 = 二级回热换热器 HX2 高压入口",
    JTStatePoint.P4_HX2_HP_OUT_PC2_IN: "HX2 高压出口 = 二级预冷换热器 PC2 入口",
    JTStatePoint.P5_PC2_OUT_HX3_HP_IN: "PC2 出口 = 三级回热换热器 HX3 高压入口",
    JTStatePoint.P6_HX3_HP_OUT_THROTTLE_IN: "HX3 高压出口 = 节流阀入口",
    JTStatePoint.P7_THROTTLE_OUT_EVAPORATOR_IN: "节流阀出口 = 蒸发器入口",
    JTStatePoint.P8_EVAPORATOR_OUT_HX3_LP_IN: "蒸发器出口 = HX3 低压入口",
    JTStatePoint.P9_HX3_LP_OUT_HX2_LP_IN: "HX3 低压出口 = HX2 低压入口",
    JTStatePoint.P10_HX2_LP_OUT_HX1_LP_IN: "HX2 低压出口 = HX1 低压入口",
    JTStatePoint.P11_HX1_LP_OUT_COMPRESSOR_LP_IN: "HX1 低压出口 = 压缩机低压入口",
}


@dataclass(frozen=True)
class JTDeviceConnection:
    device: str
    inlet: JTStatePoint
    outlet: JTStatePoint
    side: str
    description: str


DEVICE_CONNECTIONS: tuple[JTDeviceConnection, ...] = (
    JTDeviceConnection(
        device="HX1",
        inlet=JTStatePoint.P1_COMPRESSOR_HP_OUT_HX1_HP_IN,
        outlet=JTStatePoint.P2_HX1_HP_OUT_PC1_IN,
        side="high_pressure",
        description="一级回热换热器高压侧",
    ),
    JTDeviceConnection(
        device="PC1",
        inlet=JTStatePoint.P2_HX1_HP_OUT_PC1_IN,
        outlet=JTStatePoint.P3_PC1_OUT_HX2_HP_IN,
        side="high_pressure",
        description="一级预冷换热器",
    ),
    JTDeviceConnection(
        device="HX2",
        inlet=JTStatePoint.P3_PC1_OUT_HX2_HP_IN,
        outlet=JTStatePoint.P4_HX2_HP_OUT_PC2_IN,
        side="high_pressure",
        description="二级回热换热器高压侧",
    ),
    JTDeviceConnection(
        device="PC2",
        inlet=JTStatePoint.P4_HX2_HP_OUT_PC2_IN,
        outlet=JTStatePoint.P5_PC2_OUT_HX3_HP_IN,
        side="high_pressure",
        description="二级预冷换热器",
    ),
    JTDeviceConnection(
        device="HX3",
        inlet=JTStatePoint.P5_PC2_OUT_HX3_HP_IN,
        outlet=JTStatePoint.P6_HX3_HP_OUT_THROTTLE_IN,
        side="high_pressure",
        description="三级回热换热器高压侧",
    ),
    JTDeviceConnection(
        device="THROTTLE",
        inlet=JTStatePoint.P6_HX3_HP_OUT_THROTTLE_IN,
        outlet=JTStatePoint.P7_THROTTLE_OUT_EVAPORATOR_IN,
        side="jt_valve",
        description="节流阀，等焓节流",
    ),
    JTDeviceConnection(
        device="EVAPORATOR",
        inlet=JTStatePoint.P7_THROTTLE_OUT_EVAPORATOR_IN,
        outlet=JTStatePoint.P8_EVAPORATOR_OUT_HX3_LP_IN,
        side="low_pressure",
        description="蒸发器，吸收外部热负荷",
    ),
    JTDeviceConnection(
        device="HX3",
        inlet=JTStatePoint.P8_EVAPORATOR_OUT_HX3_LP_IN,
        outlet=JTStatePoint.P9_HX3_LP_OUT_HX2_LP_IN,
        side="low_pressure",
        description="三级回热换热器低压侧",
    ),
    JTDeviceConnection(
        device="HX2",
        inlet=JTStatePoint.P9_HX3_LP_OUT_HX2_LP_IN,
        outlet=JTStatePoint.P10_HX2_LP_OUT_HX1_LP_IN,
        side="low_pressure",
        description="二级回热换热器低压侧",
    ),
    JTDeviceConnection(
        device="HX1",
        inlet=JTStatePoint.P10_HX2_LP_OUT_HX1_LP_IN,
        outlet=JTStatePoint.P11_HX1_LP_OUT_COMPRESSOR_LP_IN,
        side="low_pressure",
        description="一级回热换热器低压侧",
    ),
)


@dataclass
class JTState:
    """Thermodynamic state container used by the future static model."""

    point: JTStatePoint
    pressure_pa: float | None = None
    temperature_k: float | None = None
    enthalpy_j_kg: float | None = None
    entropy_j_kg_k: float | None = None
    vapor_quality: float | None = None
    note: str = ""


def empty_state_table() -> dict[JTStatePoint, JTState]:
    return {point: JTState(point=point) for point in JTStatePoint}


def state_point_table_rows() -> list[tuple[int, str, str]]:
    return [
        (int(point), point.name, STATE_POINT_DESCRIPTIONS[point])
        for point in JTStatePoint
    ]


def device_connection_rows() -> list[tuple[str, int, int, str, str]]:
    return [
        (
            connection.device,
            int(connection.inlet),
            int(connection.outlet),
            connection.side,
            connection.description,
        )
        for connection in DEVICE_CONNECTIONS
    ]
