from __future__ import annotations

from dataclasses import replace

from refprop_backend import get_refprop

from .state_points import JTState, JTStatePoint


def state_from_tp(
    point: JTStatePoint,
    pressure_pa: float,
    temperature_k: float,
    *,
    fluid: str = "Helium",
    note: str = "",
) -> JTState:
    """Complete a thermodynamic state from pressure and temperature."""

    state = get_refprop(fluid).state_tp(temperature_k, pressure_pa)
    return JTState(
        point=point,
        pressure_pa=state.pressure_pa,
        temperature_k=state.temperature_k,
        enthalpy_j_kg=state.enthalpy_j_kg,
        entropy_j_kg_k=state.entropy_j_kg_k,
        vapor_quality=state.quality,
        note=note,
    )


def state_from_ph(
    point: JTStatePoint,
    pressure_pa: float,
    enthalpy_j_kg: float,
    *,
    fluid: str = "Helium",
    note: str = "",
) -> JTState:
    """Complete a thermodynamic state from pressure and enthalpy."""

    state = get_refprop(fluid).state_ph(pressure_pa, enthalpy_j_kg)
    return JTState(
        point=point,
        pressure_pa=state.pressure_pa,
        temperature_k=state.temperature_k,
        enthalpy_j_kg=state.enthalpy_j_kg,
        entropy_j_kg_k=state.entropy_j_kg_k,
        vapor_quality=state.quality,
        note=note,
    )


def state_from_tq(
    point: JTStatePoint,
    temperature_k: float,
    vapor_quality: float,
    *,
    fluid: str = "Helium",
    note: str = "",
) -> JTState:
    """Complete a saturated state from temperature and vapor quality."""

    state = get_refprop(fluid).state_tq(temperature_k, vapor_quality)
    return JTState(
        point=point,
        pressure_pa=state.pressure_pa,
        temperature_k=state.temperature_k,
        enthalpy_j_kg=state.enthalpy_j_kg,
        entropy_j_kg_k=state.entropy_j_kg_k,
        vapor_quality=state.quality,
        note=note,
    )


def state_from_pq(
    point: JTStatePoint,
    pressure_pa: float,
    vapor_quality: float,
    *,
    fluid: str = "Helium",
    note: str = "",
) -> JTState:
    """Complete a saturated state from pressure and vapor quality."""

    state = get_refprop(fluid).state_pq(pressure_pa, vapor_quality)
    return JTState(
        point=point,
        pressure_pa=state.pressure_pa,
        temperature_k=state.temperature_k,
        enthalpy_j_kg=state.enthalpy_j_kg,
        entropy_j_kg_k=state.entropy_j_kg_k,
        vapor_quality=state.quality,
        note=note,
    )


def complete_state_from_existing(state: JTState, *, fluid: str = "Helium") -> JTState:
    """Fill h/s/quality when enough state information exists."""

    if state.pressure_pa is None:
        raise ValueError("State pressure is required.")
    if state.enthalpy_j_kg is not None and state.vapor_quality is not None:
        completed = state_from_ph(
            state.point,
            state.pressure_pa,
            state.enthalpy_j_kg,
            fluid=fluid,
            note=state.note,
        )
        return completed
    if state.temperature_k is not None:
        completed = state_from_tp(
            state.point,
            state.pressure_pa,
            state.temperature_k,
            fluid=fluid,
            note=state.note,
        )
        return completed
    if state.enthalpy_j_kg is not None:
        completed = state_from_ph(
            state.point,
            state.pressure_pa,
            state.enthalpy_j_kg,
            fluid=fluid,
            note=state.note,
        )
        return completed
    raise ValueError("State needs either temperature or enthalpy with pressure.")


def with_note(state: JTState, note: str) -> JTState:
    return replace(state, note=note)
