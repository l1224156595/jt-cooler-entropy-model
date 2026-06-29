from __future__ import annotations

from dataclasses import dataclass

from refprop_backend import get_refprop

from .state_points import JTState, JTStatePoint
from .thermo import complete_state_from_existing, state_from_ph


@dataclass(frozen=True)
class ThrottleValveResult:
    inlet_state: JTState
    outlet_state: JTState
    target_temperature_k: float | None
    enthalpy_change_j_kg: float
    pressure_drop_pa: float | None


def evaluate_throttle_to_pressure(
    inlet_state: JTState,
    outlet_pressure_pa: float,
    *,
    fluid: str = "Helium",
) -> ThrottleValveResult:
    """Evaluate an isenthalpic JT valve with specified outlet pressure."""

    inlet = complete_state_from_existing(inlet_state, fluid=fluid)
    if inlet.enthalpy_j_kg is None:
        raise ValueError("Throttle inlet enthalpy is required.")
    outlet = state_from_ph(
        JTStatePoint.P7_THROTTLE_OUT_EVAPORATOR_IN,
        outlet_pressure_pa,
        inlet.enthalpy_j_kg,
        fluid=fluid,
        note="Isoenthalpic throttle outlet at specified pressure.",
    )
    dp = (
        inlet.pressure_pa - outlet.pressure_pa
        if inlet.pressure_pa is not None and outlet.pressure_pa is not None
        else None
    )
    return ThrottleValveResult(
        inlet_state=inlet,
        outlet_state=outlet,
        target_temperature_k=None,
        enthalpy_change_j_kg=outlet.enthalpy_j_kg - inlet.enthalpy_j_kg,
        pressure_drop_pa=dp,
    )


def evaluate_throttle_to_temperature(
    inlet_state: JTState,
    *,
    target_temperature_k: float = 4.2,
    fluid: str = "Helium",
) -> ThrottleValveResult:
    """Evaluate an isenthalpic JT valve targeting an outlet temperature.

    The inlet enthalpy is held constant. REFPROP is then used to solve the
    outlet pressure that makes ``T_out = target_temperature_k`` at that same
    enthalpy. This is the most direct representation of "throttle to 4.2 K".
    """

    inlet = complete_state_from_existing(inlet_state, fluid=fluid)
    if inlet.enthalpy_j_kg is None:
        raise ValueError("Throttle inlet enthalpy is required.")
    try:
        outlet_pressure = get_refprop(fluid).pressure_for_temperature_enthalpy(
            target_temperature_k,
            inlet.enthalpy_j_kg,
        )
    except Exception as exc:
        raise ValueError(
            "The specified inlet enthalpy cannot be throttled to the target "
            f"temperature {target_temperature_k:.6g} K with REFPROP fluid {fluid}."
        ) from exc

    outlet = state_from_ph(
        JTStatePoint.P7_THROTTLE_OUT_EVAPORATOR_IN,
        outlet_pressure,
        inlet.enthalpy_j_kg,
        fluid=fluid,
        note=f"Isoenthalpic throttle outlet targeting {target_temperature_k:.6g} K.",
    )
    dp = (
        inlet.pressure_pa - outlet.pressure_pa
        if inlet.pressure_pa is not None and outlet.pressure_pa is not None
        else None
    )
    return ThrottleValveResult(
        inlet_state=inlet,
        outlet_state=outlet,
        target_temperature_k=target_temperature_k,
        enthalpy_change_j_kg=outlet.enthalpy_j_kg - inlet.enthalpy_j_kg,
        pressure_drop_pa=dp,
    )


def apply_throttle_to_pressure(
    states: dict[JTStatePoint, JTState],
    outlet_pressure_pa: float,
    *,
    fluid: str = "Helium",
) -> ThrottleValveResult:
    """Read state 6, write state 7, using specified outlet pressure."""

    inlet = states[JTStatePoint.P6_HX3_HP_OUT_THROTTLE_IN]
    result = evaluate_throttle_to_pressure(inlet, outlet_pressure_pa, fluid=fluid)
    states[JTStatePoint.P6_HX3_HP_OUT_THROTTLE_IN] = result.inlet_state
    states[JTStatePoint.P7_THROTTLE_OUT_EVAPORATOR_IN] = result.outlet_state
    return result


def apply_throttle_to_temperature(
    states: dict[JTStatePoint, JTState],
    *,
    target_temperature_k: float = 4.2,
    fluid: str = "Helium",
) -> ThrottleValveResult:
    """Read state 6, write state 7, targeting outlet temperature."""

    inlet = states[JTStatePoint.P6_HX3_HP_OUT_THROTTLE_IN]
    result = evaluate_throttle_to_temperature(
        inlet,
        target_temperature_k=target_temperature_k,
        fluid=fluid,
    )
    states[JTStatePoint.P6_HX3_HP_OUT_THROTTLE_IN] = result.inlet_state
    states[JTStatePoint.P7_THROTTLE_OUT_EVAPORATOR_IN] = result.outlet_state
    return result
