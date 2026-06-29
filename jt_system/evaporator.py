from __future__ import annotations

from dataclasses import dataclass

from .state_points import JTState, JTStatePoint
from .thermo import complete_state_from_existing, state_from_ph, state_from_tq


@dataclass(frozen=True)
class EvaporatorResult:
    inlet_state: JTState
    outlet_state: JTState
    mass_flow_kg_s: float
    cooling_power_w: float
    pressure_drop_pa: float | None
    mode: str


def evaluate_evaporator_heat_load(
    inlet_state: JTState,
    *,
    mass_flow_kg_s: float,
    heat_load_w: float,
    pressure_drop_pa: float = 0.0,
    fluid: str = "Helium",
) -> EvaporatorResult:
    """Apply a specified heat load to the evaporator.

    The heat load is positive when heat is absorbed by the helium stream.
    """

    if mass_flow_kg_s <= 0.0:
        raise ValueError("mass_flow_kg_s must be positive.")
    inlet = complete_state_from_existing(inlet_state, fluid=fluid)
    if inlet.pressure_pa is None or inlet.enthalpy_j_kg is None:
        raise ValueError("Evaporator inlet needs pressure and enthalpy.")
    outlet_pressure = max(inlet.pressure_pa - pressure_drop_pa, 1.0)
    outlet_enthalpy = inlet.enthalpy_j_kg + heat_load_w / mass_flow_kg_s
    outlet = state_from_ph(
        JTStatePoint.P8_EVAPORATOR_OUT_HX3_LP_IN,
        outlet_pressure,
        outlet_enthalpy,
        fluid=fluid,
        note="Evaporator outlet from specified heat load.",
    )
    return EvaporatorResult(
        inlet_state=inlet,
        outlet_state=outlet,
        mass_flow_kg_s=mass_flow_kg_s,
        cooling_power_w=float(heat_load_w),
        pressure_drop_pa=inlet.pressure_pa - outlet.pressure_pa,
        mode="specified_heat_load",
    )


def evaluate_evaporator_target_outlet(
    inlet_state: JTState,
    *,
    mass_flow_kg_s: float,
    outlet_temperature_k: float,
    outlet_quality: float,
    fluid: str = "Helium",
) -> EvaporatorResult:
    """Set evaporator outlet by saturated temperature and vapor quality.

    REFPROP determines the outlet pressure from ``T_out`` and ``x_out``. The
    required cooling power is then ``m_dot * (h8 - h7)``.
    """

    if mass_flow_kg_s <= 0.0:
        raise ValueError("mass_flow_kg_s must be positive.")
    inlet = complete_state_from_existing(inlet_state, fluid=fluid)
    if inlet.enthalpy_j_kg is None:
        raise ValueError("Evaporator inlet enthalpy is required.")
    outlet = state_from_tq(
        JTStatePoint.P8_EVAPORATOR_OUT_HX3_LP_IN,
        outlet_temperature_k,
        outlet_quality,
        fluid=fluid,
        note="Evaporator outlet from specified saturated T and quality.",
    )
    cooling = mass_flow_kg_s * (outlet.enthalpy_j_kg - inlet.enthalpy_j_kg)
    dp = (
        inlet.pressure_pa - outlet.pressure_pa
        if inlet.pressure_pa is not None and outlet.pressure_pa is not None
        else None
    )
    return EvaporatorResult(
        inlet_state=inlet,
        outlet_state=outlet,
        mass_flow_kg_s=mass_flow_kg_s,
        cooling_power_w=float(cooling),
        pressure_drop_pa=dp,
        mode="specified_outlet_temperature_quality",
    )


def apply_evaporator_heat_load(
    states: dict[JTStatePoint, JTState],
    *,
    mass_flow_kg_s: float,
    heat_load_w: float,
    pressure_drop_pa: float = 0.0,
    fluid: str = "Helium",
) -> EvaporatorResult:
    """Read state 7 and write state 8 for a specified heat load."""

    inlet = states[JTStatePoint.P7_THROTTLE_OUT_EVAPORATOR_IN]
    result = evaluate_evaporator_heat_load(
        inlet,
        mass_flow_kg_s=mass_flow_kg_s,
        heat_load_w=heat_load_w,
        pressure_drop_pa=pressure_drop_pa,
        fluid=fluid,
    )
    states[JTStatePoint.P7_THROTTLE_OUT_EVAPORATOR_IN] = result.inlet_state
    states[JTStatePoint.P8_EVAPORATOR_OUT_HX3_LP_IN] = result.outlet_state
    return result


def apply_evaporator_target_outlet(
    states: dict[JTStatePoint, JTState],
    *,
    mass_flow_kg_s: float,
    outlet_temperature_k: float,
    outlet_quality: float,
    fluid: str = "Helium",
) -> EvaporatorResult:
    """Read state 7 and write state 8 for a specified outlet T/x."""

    inlet = states[JTStatePoint.P7_THROTTLE_OUT_EVAPORATOR_IN]
    result = evaluate_evaporator_target_outlet(
        inlet,
        mass_flow_kg_s=mass_flow_kg_s,
        outlet_temperature_k=outlet_temperature_k,
        outlet_quality=outlet_quality,
        fluid=fluid,
    )
    states[JTStatePoint.P7_THROTTLE_OUT_EVAPORATOR_IN] = result.inlet_state
    states[JTStatePoint.P8_EVAPORATOR_OUT_HX3_LP_IN] = result.outlet_state
    return result
