from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hx2_simulation import (
    HX2GeometryInputs,
    HX2SeriesBoundary,
    REFPROPFluid,
    build_hx2_geometry,
    simulate_hx2_series,
)


def main() -> None:
    stages = [
        build_hx2_geometry(
            HX2GeometryInputs(
                fin_density_per_m=215.0,
                fin_envelope_diameter_m=14.0e-3,
                helix_center_radius_m=39.5e-3,
                axial_length_m=510.0e-3,
                shell_side_heat_enhancement_factor=1.2,
            )
        ),
        build_hx2_geometry(
            HX2GeometryInputs(
                fin_density_per_m=300.0,
                fin_envelope_diameter_m=12.0e-3,
                helix_center_radius_m=45.0e-3,
                axial_length_m=420.0e-3,
                shell_side_heat_enhancement_factor=1.2,
            )
        ),
    ]
    boundary = HX2SeriesBoundary(
        case_id="two_stage_example",
        mass_flow_kg_s=0.00018,
        hot_inlet_pressure_pa=17.0e5,
        hot_inlet_temperature_k=50.0,
        coldest_cold_inlet_temperature_k=12.0,
        warmest_cold_outlet_pressure_pa=0.72e5,
    )
    result = simulate_hx2_series(
        boundary,
        stages,
        property_model=REFPROPFluid("Helium"),
        n_segments=60,
        ambient_temperature_k=50.0,
    )
    print(f"converged = {result.converged}, iterations = {result.iterations}")
    print(f"overall hot outlet T = {result.hot_outlet_temperature_k:.3f} K")
    print(f"overall cold outlet T = {result.cold_outlet_temperature_k:.3f} K")
    print(f"total Q = {result.total_heat_transfer_w:.3f} W")
    print(f"total hot dp = {result.total_hot_pressure_drop_pa / 1e5:.6f} bar")
    print(f"total cold dp = {result.total_cold_pressure_drop_pa / 1e5:.6f} bar")
    print(f"total Nd = {result.total_nd_w:.3f} W")
    for i, stage in enumerate(result.stage_results, start=1):
        print(
            f"stage {i}: Th,out={stage.hot_outlet_temperature_k:.3f} K, "
            f"Tc,out={stage.cold_outlet_temperature_k:.3f} K, "
            f"Q={stage.heat_transfer_w:.3f} W, Nd={stage.nd_w:.3f} W"
        )


if __name__ == "__main__":
    main()
