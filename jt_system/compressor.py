from __future__ import annotations

from dataclasses import dataclass

from .state_points import JTState, JTStatePoint
from .thermo import complete_state_from_existing, state_from_tp, with_note


@dataclass(frozen=True)
class CompressorBoundary:
    """Compressor boundary inputs for the static JT model.

    The current compressor module is a boundary-condition module: it does not
    predict discharge pressure or discharge temperature. Those two quantities
    are specified by the user and define state point 1.
    """

    mass_flow_kg_s: float
    high_outlet_pressure_pa: float
    high_outlet_temperature_k: float
    fluid: str = "Helium"


@dataclass(frozen=True)
class CompressorResult:
    inlet_state: JTState | None
    outlet_state: JTState
    pressure_ratio: float | None
    specific_enthalpy_rise_j_kg: float | None
    helium_enthalpy_rise_w: float | None


def evaluate_compressor_boundary(
    boundary: CompressorBoundary,
    suction_state: JTState | None = None,
) -> CompressorResult:
    """Evaluate compressor inlet/outlet states.

    Parameters
    ----------
    boundary:
        Known mass flow and compressor high-pressure discharge state.
    suction_state:
        Optional state point 11 from the low-pressure return line. If provided
        with pressure and temperature or pressure and enthalpy, the module also
        reports helium enthalpy rise across the compressor.
    """

    outlet = state_from_tp(
        JTStatePoint.P1_COMPRESSOR_HP_OUT_HX1_HP_IN,
        boundary.high_outlet_pressure_pa,
        boundary.high_outlet_temperature_k,
        fluid=boundary.fluid,
        note="Compressor high-pressure discharge; specified boundary.",
    )

    inlet_completed: JTState | None = None
    pressure_ratio: float | None = None
    specific_rise: float | None = None
    power: float | None = None

    if suction_state is not None:
        inlet_completed = complete_state_from_existing(suction_state, fluid=boundary.fluid)
        inlet_completed = with_note(
            inlet_completed,
            "Compressor low-pressure suction from HX1 low-pressure outlet.",
        )
        pressure_ratio = (
            outlet.pressure_pa / inlet_completed.pressure_pa
            if inlet_completed.pressure_pa and inlet_completed.pressure_pa > 0.0
            else None
        )
        if inlet_completed.enthalpy_j_kg is not None:
            specific_rise = outlet.enthalpy_j_kg - inlet_completed.enthalpy_j_kg
            power = boundary.mass_flow_kg_s * specific_rise

    return CompressorResult(
        inlet_state=inlet_completed,
        outlet_state=outlet,
        pressure_ratio=pressure_ratio,
        specific_enthalpy_rise_j_kg=specific_rise,
        helium_enthalpy_rise_w=power,
    )


def apply_compressor_boundary(
    states: dict[JTStatePoint, JTState],
    boundary: CompressorBoundary,
) -> CompressorResult:
    """Fill state 1 and, when available, complete state 11 in a state table."""

    suction = states.get(JTStatePoint.P11_HX1_LP_OUT_COMPRESSOR_LP_IN)
    has_suction_data = (
        suction is not None
        and suction.pressure_pa is not None
        and (suction.temperature_k is not None or suction.enthalpy_j_kg is not None)
    )
    result = evaluate_compressor_boundary(
        boundary,
        suction_state=suction if has_suction_data else None,
    )
    states[JTStatePoint.P1_COMPRESSOR_HP_OUT_HX1_HP_IN] = result.outlet_state
    if result.inlet_state is not None:
        states[JTStatePoint.P11_HX1_LP_OUT_COMPRESSOR_LP_IN] = result.inlet_state
    return result
