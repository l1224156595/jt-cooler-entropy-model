from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .core import (
    HX2Geometry,
    HX2OperatingPoint,
    HX2SimulationResult,
    REFPROPFluid,
    simulate_hx2,
)

try:
    from scipy.optimize import least_squares
except ImportError:  # pragma: no cover
    least_squares = None


@dataclass(frozen=True)
class HX2SeriesBoundary:
    """Boundary conditions for a series of counterflow heat exchangers.

    Stages are ordered by high-pressure flow direction: warm side to cold side.
    Low-pressure flow is connected in the opposite direction.
    """

    mass_flow_kg_s: float
    hot_inlet_pressure_pa: float
    hot_inlet_temperature_k: float
    coldest_cold_inlet_temperature_k: float
    warmest_cold_outlet_pressure_pa: float
    case_id: str = ""


@dataclass(frozen=True)
class HX2SeriesResult:
    case_id: str
    converged: bool
    iterations: int
    max_temperature_residual_k: float
    stage_results: tuple[HX2SimulationResult, ...]
    hot_outlet_temperature_k: float
    hot_outlet_pressure_pa: float
    cold_outlet_temperature_k: float
    coldest_cold_inlet_pressure_pa: float
    total_heat_transfer_w: float
    total_hot_pressure_drop_pa: float
    total_cold_pressure_drop_pa: float
    total_nt_w: float
    total_nf_w: float
    total_nd_w: float


def _initial_cold_inlet_guesses(
    boundary: HX2SeriesBoundary,
    geometries: list[HX2Geometry],
) -> np.ndarray:
    n = len(geometries)
    # A mild warm-to-cold ramp is more stable than one flat guess.
    warm_guess = 0.5 * (
        boundary.hot_inlet_temperature_k + boundary.coldest_cold_inlet_temperature_k
    )
    return np.linspace(warm_guess, boundary.coldest_cold_inlet_temperature_k, n)


def simulate_hx2_series(
    boundary: HX2SeriesBoundary,
    geometries: list[HX2Geometry] | tuple[HX2Geometry, ...],
    property_model: REFPROPFluid | None = None,
    n_segments: int = 60,
    ambient_temperature_k: float = 50.0,
    shooting_iterations: int = 30,
    series_iterations: int = 80,
    tolerance_k: float = 1.0e-5,
    relaxation: float = 0.6,
    use_least_squares: bool = True,
) -> HX2SeriesResult:
    """Simulate multiple HX2 blocks connected in series.

    High-pressure gas flows through stages in list order. Low-pressure gas
    returns in reverse order. The unknown interface temperatures on the
    low-pressure side are solved by fixed-point iteration.
    """

    stage_geometries = list(geometries)
    if not stage_geometries:
        raise ValueError("At least one heat exchanger geometry is required.")
    if not (0.0 < relaxation <= 1.0):
        raise ValueError("relaxation must be in (0, 1].")

    props = property_model or REFPROPFluid("Helium")
    n_stages = len(stage_geometries)

    def run_chain(cold_inlet_temps: np.ndarray) -> list[HX2SimulationResult]:
        stage_results = []
        hot_t = boundary.hot_inlet_temperature_k
        hot_p = boundary.hot_inlet_pressure_pa
        cold_outlet_p = boundary.warmest_cold_outlet_pressure_pa

        for index, geom in enumerate(stage_geometries):
            point = HX2OperatingPoint(
                case_id=f"{boundary.case_id}:stage{index + 1}" if boundary.case_id else f"stage{index + 1}",
                mass_flow_kg_s=boundary.mass_flow_kg_s,
                hot_inlet_pressure_pa=hot_p,
                cold_outlet_pressure_pa=cold_outlet_p,
                hot_inlet_temperature_k=hot_t,
                cold_inlet_temperature_k=float(cold_inlet_temps[index]),
            )
            result = simulate_hx2(
                point,
                geom,
                property_model=props,
                n_segments=n_segments,
                ambient_temperature_k=ambient_temperature_k,
                shooting_iterations=shooting_iterations,
            )
            stage_results.append(result)
            hot_t = result.hot_outlet_temperature_k
            hot_p = result.hot_outlet_pressure_pa
            cold_outlet_p = result.cold_inlet_pressure_pa
        return stage_results

    if n_stages == 1:
        cold_inlet_temps = np.array([boundary.coldest_cold_inlet_temperature_k], dtype=float)
        stage_results = run_chain(cold_inlet_temps)
        max_residual = 0.0
        iteration = 1
        converged = True
    elif use_least_squares and least_squares is not None:
        initial = _initial_cold_inlet_guesses(boundary, stage_geometries)[:-1]
        lower = np.full(n_stages - 1, 2.3)
        upper = np.full(
            n_stages - 1,
            max(boundary.hot_inlet_temperature_k, boundary.coldest_cold_inlet_temperature_k) + 50.0,
        )
        eval_count = 0
        last_results: list[HX2SimulationResult] = []

        def residuals(interface_temps: np.ndarray) -> np.ndarray:
            nonlocal eval_count, last_results
            eval_count += 1
            cold_inlet_temps = np.empty(n_stages, dtype=float)
            cold_inlet_temps[:-1] = interface_temps
            cold_inlet_temps[-1] = boundary.coldest_cold_inlet_temperature_k
            last_results = run_chain(cold_inlet_temps)
            return np.asarray(
                [
                    last_results[index + 1].cold_outlet_temperature_k - cold_inlet_temps[index]
                    for index in range(n_stages - 1)
                ],
                dtype=float,
            )

        solve = least_squares(
            residuals,
            initial,
            bounds=(lower, upper),
            xtol=tolerance_k,
            ftol=tolerance_k,
            gtol=tolerance_k,
            max_nfev=series_iterations,
        )
        final_residual = residuals(solve.x)
        max_residual = float(np.max(np.abs(final_residual)))
        stage_results = last_results
        iteration = eval_count
        converged = bool(solve.success and max_residual < max(10.0 * tolerance_k, 1.0e-4))
    else:
        cold_inlet_temps = _initial_cold_inlet_guesses(boundary, stage_geometries)
        cold_inlet_temps[-1] = boundary.coldest_cold_inlet_temperature_k
        stage_results: list[HX2SimulationResult] = []
        max_residual = float("inf")

        for iteration in range(1, series_iterations + 1):
            stage_results = run_chain(cold_inlet_temps)

            updated = cold_inlet_temps.copy()
            for index in range(n_stages - 1):
                # Low-pressure interface: warm-end outlet of colder stage becomes
                # cold-end inlet of the warmer stage.
                updated[index] = stage_results[index + 1].cold_outlet_temperature_k
            updated[-1] = boundary.coldest_cold_inlet_temperature_k

            delta = updated - cold_inlet_temps
            max_residual = float(np.max(np.abs(delta)))
            cold_inlet_temps = cold_inlet_temps + relaxation * delta
            cold_inlet_temps[-1] = boundary.coldest_cold_inlet_temperature_k
            if max_residual < tolerance_k:
                break
        converged = max_residual < tolerance_k

    final = stage_results[-1]
    first = stage_results[0]

    total_heat = sum(stage.heat_transfer_w for stage in stage_results)
    total_hot_dp = sum(stage.hot_pressure_drop_pa for stage in stage_results)
    total_cold_dp = sum(stage.cold_pressure_drop_pa for stage in stage_results)
    total_nt = sum(stage.nt_w for stage in stage_results)
    total_nf = sum(stage.nf_w for stage in stage_results)

    return HX2SeriesResult(
        case_id=boundary.case_id,
        converged=converged,
        iterations=iteration,
        max_temperature_residual_k=max_residual,
        stage_results=tuple(stage_results),
        hot_outlet_temperature_k=final.hot_outlet_temperature_k,
        hot_outlet_pressure_pa=final.hot_outlet_pressure_pa,
        cold_outlet_temperature_k=first.cold_outlet_temperature_k,
        coldest_cold_inlet_pressure_pa=final.cold_inlet_pressure_pa,
        total_heat_transfer_w=float(total_heat),
        total_hot_pressure_drop_pa=float(total_hot_dp),
        total_cold_pressure_drop_pa=float(total_cold_dp),
        total_nt_w=float(total_nt),
        total_nf_w=float(total_nf),
        total_nd_w=float(total_nt + total_nf),
    )
