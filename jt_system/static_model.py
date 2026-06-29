from __future__ import annotations

from dataclasses import dataclass

from hx2_simulation import (
    HX2ColdInletPressureOperatingPoint,
    HX2Geometry,
    HX2SimulationResult,
    REFPROPFluid,
    simulate_hx2_with_cold_inlet_pressure,
)

from .state_points import JTState, JTStatePoint, empty_state_table
from .thermo import state_from_ph, state_from_tp


@dataclass(frozen=True)
class FixedPrecoolerSpec:
    """A first-pass precooler model with prescribed high-pressure outlet T."""

    outlet_temperature_k: float
    pressure_drop_pa: float = 0.0
    name: str = ""


@dataclass(frozen=True)
class JTTrueBoundaryInputs:
    """True external boundaries for prediction-mode JT static simulation."""

    mass_flow_kg_s: float
    high_inlet_pressure_pa: float
    high_inlet_temperature_k: float
    low_cold_inlet_pressure_pa: float
    low_cold_inlet_temperature_k: float
    fluid: str = "Helium"
    case_id: str = ""


@dataclass(frozen=True)
class JTStaticModelConfig:
    hx1_geometry: HX2Geometry
    hx2_geometry: HX2Geometry
    hx3_geometry: HX2Geometry
    pc1: FixedPrecoolerSpec
    pc2: FixedPrecoolerSpec
    evaporator_pressure_drop_pa: float = 0.0
    n_segments: int = 60
    ambient_temperature_k: float = 50.0
    hx_shooting_iterations: int = 30
    hx_pressure_iterations: int = 8
    max_outer_iterations: int = 40
    temperature_tolerance_k: float = 1.0e-4
    pressure_tolerance_pa: float = 1.0e-2
    relaxation: float = 0.55


@dataclass(frozen=True)
class JTTrueBoundaryResult:
    states: dict[JTStatePoint, JTState]
    hx_results: tuple[HX2SimulationResult, HX2SimulationResult, HX2SimulationResult]
    converged: bool
    iterations: int
    max_temperature_residual_k: float
    max_pressure_residual_pa: float
    pc1_heat_removed_w: float
    pc2_heat_removed_w: float
    evaporator_cooling_w: float
    total_hx_heat_transfer_w: float
    total_hot_pressure_drop_pa: float
    total_cold_pressure_drop_pa: float
    total_nd_w: float

    @property
    def predicted_t11_k(self) -> float | None:
        return self.states[JTStatePoint.P11_HX1_LP_OUT_COMPRESSOR_LP_IN].temperature_k

    @property
    def predicted_p11_pa(self) -> float | None:
        return self.states[JTStatePoint.P11_HX1_LP_OUT_COMPRESSOR_LP_IN].pressure_pa


def _cold_outlet_pressure(result: HX2SimulationResult) -> float:
    return float(result.cold_pressure_profile_pa[-1])


def _state_from_hx_hot_out(
    point: JTStatePoint,
    result: HX2SimulationResult,
    *,
    fluid: str,
    note: str,
) -> JTState:
    return state_from_tp(
        point,
        result.hot_outlet_pressure_pa,
        result.hot_outlet_temperature_k,
        fluid=fluid,
        note=note,
    )


def _state_from_hx_cold_out(
    point: JTStatePoint,
    result: HX2SimulationResult,
    *,
    fluid: str,
    note: str,
) -> JTState:
    return state_from_tp(
        point,
        _cold_outlet_pressure(result),
        result.cold_outlet_temperature_k,
        fluid=fluid,
        note=note,
    )


def _apply_fixed_precooler(
    inlet: JTState,
    outlet_point: JTStatePoint,
    spec: FixedPrecoolerSpec,
    *,
    mass_flow_kg_s: float,
    fluid: str,
) -> tuple[JTState, float]:
    if inlet.pressure_pa is None or inlet.enthalpy_j_kg is None:
        raise ValueError("Precooler inlet state must include pressure and enthalpy.")
    outlet_pressure = max(inlet.pressure_pa - spec.pressure_drop_pa, 1.0e3)
    outlet = state_from_tp(
        outlet_point,
        outlet_pressure,
        spec.outlet_temperature_k,
        fluid=fluid,
        note=f"{spec.name or 'Precooler'} prescribed outlet state.",
    )
    heat_removed = mass_flow_kg_s * (inlet.enthalpy_j_kg - outlet.enthalpy_j_kg)
    return outlet, heat_removed


def simulate_jt_true_boundary(
    boundary: JTTrueBoundaryInputs,
    config: JTStaticModelConfig,
) -> JTTrueBoundaryResult:
    """Predict the JT system from true external boundaries.

    Inputs are state 1 on the high-pressure side and state 8 on the
    low-pressure side. State 11 is calculated and should be compared with
    experiment instead of being used as a thermal boundary.
    """

    if not (0.0 < config.relaxation <= 1.0):
        raise ValueError("relaxation must be in (0, 1].")

    props = REFPROPFluid(boundary.fluid)
    m_dot = boundary.mass_flow_kg_s
    t_span = boundary.high_inlet_temperature_k - boundary.low_cold_inlet_temperature_k
    t9 = boundary.low_cold_inlet_temperature_k + 0.35 * t_span
    t10 = boundary.low_cold_inlet_temperature_k + 0.70 * t_span
    p9 = max(boundary.low_cold_inlet_pressure_pa * 0.999, 1.0e3)
    p10 = max(boundary.low_cold_inlet_pressure_pa * 0.998, 1.0e3)

    states: dict[JTStatePoint, JTState] = empty_state_table()
    hx1 = hx2 = hx3 = None
    pc1_heat = pc2_heat = evap_q = 0.0
    max_t_residual = float("inf")
    max_p_residual = float("inf")

    for iteration in range(1, config.max_outer_iterations + 1):
        states[JTStatePoint.P1_COMPRESSOR_HP_OUT_HX1_HP_IN] = state_from_tp(
            JTStatePoint.P1_COMPRESSOR_HP_OUT_HX1_HP_IN,
            boundary.high_inlet_pressure_pa,
            boundary.high_inlet_temperature_k,
            fluid=boundary.fluid,
            note="Specified true high-pressure boundary.",
        )
        states[JTStatePoint.P8_EVAPORATOR_OUT_HX3_LP_IN] = state_from_tp(
            JTStatePoint.P8_EVAPORATOR_OUT_HX3_LP_IN,
            boundary.low_cold_inlet_pressure_pa,
            boundary.low_cold_inlet_temperature_k,
            fluid=boundary.fluid,
            note="Specified true low-pressure cold-end boundary.",
        )

        hx1 = simulate_hx2_with_cold_inlet_pressure(
            HX2ColdInletPressureOperatingPoint(
                case_id=f"{boundary.case_id}:HX1" if boundary.case_id else "HX1",
                mass_flow_kg_s=m_dot,
                hot_inlet_pressure_pa=boundary.high_inlet_pressure_pa,
                cold_inlet_pressure_pa=p10,
                hot_inlet_temperature_k=boundary.high_inlet_temperature_k,
                cold_inlet_temperature_k=t10,
            ),
            config.hx1_geometry,
            property_model=props,
            n_segments=config.n_segments,
            ambient_temperature_k=config.ambient_temperature_k,
            shooting_iterations=config.hx_shooting_iterations,
            pressure_iterations=config.hx_pressure_iterations,
        )
        states[JTStatePoint.P2_HX1_HP_OUT_PC1_IN] = _state_from_hx_hot_out(
            JTStatePoint.P2_HX1_HP_OUT_PC1_IN,
            hx1,
            fluid=boundary.fluid,
            note="HX1 high-pressure outlet.",
        )
        states[JTStatePoint.P11_HX1_LP_OUT_COMPRESSOR_LP_IN] = _state_from_hx_cold_out(
            JTStatePoint.P11_HX1_LP_OUT_COMPRESSOR_LP_IN,
            hx1,
            fluid=boundary.fluid,
            note="Predicted HX1 low-pressure outlet for validation.",
        )

        states[JTStatePoint.P3_PC1_OUT_HX2_HP_IN], pc1_heat = _apply_fixed_precooler(
            states[JTStatePoint.P2_HX1_HP_OUT_PC1_IN],
            JTStatePoint.P3_PC1_OUT_HX2_HP_IN,
            config.pc1,
            mass_flow_kg_s=m_dot,
            fluid=boundary.fluid,
        )

        hx2 = simulate_hx2_with_cold_inlet_pressure(
            HX2ColdInletPressureOperatingPoint(
                case_id=f"{boundary.case_id}:HX2" if boundary.case_id else "HX2",
                mass_flow_kg_s=m_dot,
                hot_inlet_pressure_pa=states[JTStatePoint.P3_PC1_OUT_HX2_HP_IN].pressure_pa,
                cold_inlet_pressure_pa=p9,
                hot_inlet_temperature_k=states[JTStatePoint.P3_PC1_OUT_HX2_HP_IN].temperature_k,
                cold_inlet_temperature_k=t9,
            ),
            config.hx2_geometry,
            property_model=props,
            n_segments=config.n_segments,
            ambient_temperature_k=config.ambient_temperature_k,
            shooting_iterations=config.hx_shooting_iterations,
            pressure_iterations=config.hx_pressure_iterations,
        )
        states[JTStatePoint.P4_HX2_HP_OUT_PC2_IN] = _state_from_hx_hot_out(
            JTStatePoint.P4_HX2_HP_OUT_PC2_IN,
            hx2,
            fluid=boundary.fluid,
            note="HX2 high-pressure outlet.",
        )
        p10_new = _cold_outlet_pressure(hx2)
        t10_new = hx2.cold_outlet_temperature_k
        states[JTStatePoint.P10_HX2_LP_OUT_HX1_LP_IN] = _state_from_hx_cold_out(
            JTStatePoint.P10_HX2_LP_OUT_HX1_LP_IN,
            hx2,
            fluid=boundary.fluid,
            note="HX2 low-pressure outlet / HX1 low-pressure inlet.",
        )

        states[JTStatePoint.P5_PC2_OUT_HX3_HP_IN], pc2_heat = _apply_fixed_precooler(
            states[JTStatePoint.P4_HX2_HP_OUT_PC2_IN],
            JTStatePoint.P5_PC2_OUT_HX3_HP_IN,
            config.pc2,
            mass_flow_kg_s=m_dot,
            fluid=boundary.fluid,
        )

        hx3 = simulate_hx2_with_cold_inlet_pressure(
            HX2ColdInletPressureOperatingPoint(
                case_id=f"{boundary.case_id}:HX3" if boundary.case_id else "HX3",
                mass_flow_kg_s=m_dot,
                hot_inlet_pressure_pa=states[JTStatePoint.P5_PC2_OUT_HX3_HP_IN].pressure_pa,
                cold_inlet_pressure_pa=boundary.low_cold_inlet_pressure_pa,
                hot_inlet_temperature_k=states[JTStatePoint.P5_PC2_OUT_HX3_HP_IN].temperature_k,
                cold_inlet_temperature_k=boundary.low_cold_inlet_temperature_k,
            ),
            config.hx3_geometry,
            property_model=props,
            n_segments=config.n_segments,
            ambient_temperature_k=config.ambient_temperature_k,
            shooting_iterations=config.hx_shooting_iterations,
            pressure_iterations=config.hx_pressure_iterations,
        )
        states[JTStatePoint.P6_HX3_HP_OUT_THROTTLE_IN] = _state_from_hx_hot_out(
            JTStatePoint.P6_HX3_HP_OUT_THROTTLE_IN,
            hx3,
            fluid=boundary.fluid,
            note="HX3 high-pressure outlet / throttle inlet.",
        )
        p9_new = _cold_outlet_pressure(hx3)
        t9_new = hx3.cold_outlet_temperature_k
        states[JTStatePoint.P9_HX3_LP_OUT_HX2_LP_IN] = _state_from_hx_cold_out(
            JTStatePoint.P9_HX3_LP_OUT_HX2_LP_IN,
            hx3,
            fluid=boundary.fluid,
            note="HX3 low-pressure outlet / HX2 low-pressure inlet.",
        )

        p7 = boundary.low_cold_inlet_pressure_pa + config.evaporator_pressure_drop_pa
        states[JTStatePoint.P7_THROTTLE_OUT_EVAPORATOR_IN] = state_from_ph(
            JTStatePoint.P7_THROTTLE_OUT_EVAPORATOR_IN,
            p7,
            states[JTStatePoint.P6_HX3_HP_OUT_THROTTLE_IN].enthalpy_j_kg,
            fluid=boundary.fluid,
            note="Isoenthalpic throttle outlet.",
        )
        evap_q = m_dot * (
            states[JTStatePoint.P8_EVAPORATOR_OUT_HX3_LP_IN].enthalpy_j_kg
            - states[JTStatePoint.P7_THROTTLE_OUT_EVAPORATOR_IN].enthalpy_j_kg
        )

        max_t_residual = max(abs(t9_new - t9), abs(t10_new - t10))
        max_p_residual = max(abs(p9_new - p9), abs(p10_new - p10))
        if (
            max_t_residual < config.temperature_tolerance_k
            and max_p_residual < config.pressure_tolerance_pa
        ):
            break

        relax = config.relaxation
        t9 = (1.0 - relax) * t9 + relax * t9_new
        t10 = (1.0 - relax) * t10 + relax * t10_new
        p9 = max((1.0 - relax) * p9 + relax * p9_new, 1.0e3)
        p10 = max((1.0 - relax) * p10 + relax * p10_new, 1.0e3)

    if hx1 is None or hx2 is None or hx3 is None:
        raise RuntimeError("JT static model failed before first HX evaluation.")

    hx_results = (hx1, hx2, hx3)
    return JTTrueBoundaryResult(
        states=states,
        hx_results=hx_results,
        converged=(
            max_t_residual < config.temperature_tolerance_k
            and max_p_residual < config.pressure_tolerance_pa
        ),
        iterations=iteration,
        max_temperature_residual_k=float(max_t_residual),
        max_pressure_residual_pa=float(max_p_residual),
        pc1_heat_removed_w=float(pc1_heat),
        pc2_heat_removed_w=float(pc2_heat),
        evaporator_cooling_w=float(evap_q),
        total_hx_heat_transfer_w=float(sum(hx.heat_transfer_w for hx in hx_results)),
        total_hot_pressure_drop_pa=float(sum(hx.hot_pressure_drop_pa for hx in hx_results)),
        total_cold_pressure_drop_pa=float(sum(hx.cold_pressure_drop_pa for hx in hx_results)),
        total_nd_w=float(sum(hx.nd_w for hx in hx_results)),
    )
