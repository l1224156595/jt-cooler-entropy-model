from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jt_system import (
    FixedPrecoolerSpec,
    JTStatePoint,
    JTStaticModelConfig,
    JTTrueBoundaryInputs,
    default_jt_hx_geometries,
    simulate_jt_true_boundary,
)


def main() -> None:
    geometries = default_jt_hx_geometries()

    result = simulate_jt_true_boundary(
        JTTrueBoundaryInputs(
            case_id="demo",
            mass_flow_kg_s=0.00018,
            high_inlet_pressure_pa=17.0e5,
            high_inlet_temperature_k=80.0,
            low_cold_inlet_pressure_pa=0.72e5,
            low_cold_inlet_temperature_k=12.0,
        ),
        JTStaticModelConfig(
            hx1_geometry=geometries.hx1,
            hx2_geometry=geometries.hx2,
            hx3_geometry=geometries.hx3,
            pc1=FixedPrecoolerSpec(outlet_temperature_k=45.0, name="PC1"),
            pc2=FixedPrecoolerSpec(outlet_temperature_k=18.0, name="PC2"),
            n_segments=12,
            hx_shooting_iterations=24,
            hx_pressure_iterations=4,
            max_outer_iterations=16,
            temperature_tolerance_k=1.0e-3,
            pressure_tolerance_pa=1.0,
            relaxation=0.6,
        ),
    )

    state11 = result.states[JTStatePoint.P11_HX1_LP_OUT_COMPRESSOR_LP_IN]
    print(f"converged = {result.converged}, iterations = {result.iterations}")
    print(f"max T residual = {result.max_temperature_residual_k:.6f} K")
    print(f"max P residual = {result.max_pressure_residual_pa:.6f} Pa")
    print(f"predicted T11 = {state11.temperature_k:.3f} K")
    print(f"predicted P11 = {state11.pressure_pa / 1.0e5:.6f} bar")
    print(f"PC1 heat removed = {result.pc1_heat_removed_w:.3f} W")
    print(f"PC2 heat removed = {result.pc2_heat_removed_w:.3f} W")
    print(f"evaporator cooling = {result.evaporator_cooling_w:.3f} W")
    print(f"total HX Nd = {result.total_nd_w:.3f} W")


if __name__ == "__main__":
    main()
