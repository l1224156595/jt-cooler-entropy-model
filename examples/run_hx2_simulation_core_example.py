from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hx2_simulation import (
    HX2GeometryInputs,
    HX2OperatingPoint,
    REFPROPFluid,
    build_hx2_geometry,
    simulate_hx2,
)


def main() -> None:
    geom = build_hx2_geometry(
        HX2GeometryInputs(
            fin_density_per_m=215.0,
            fin_envelope_diameter_m=14.0e-3,
            helix_center_radius_m=39.5e-3,
            axial_length_m=510.0e-3,
            shell_side_heat_enhancement_factor=1.2,
        )
    )
    point = HX2OperatingPoint(
        case_id="example",
        mass_flow_kg_s=0.00018,
        hot_inlet_pressure_pa=17.0e5,
        cold_outlet_pressure_pa=0.72e5,
        hot_inlet_temperature_k=49.0,
        cold_inlet_temperature_k=16.0,
    )
    result = simulate_hx2(
        point,
        geom,
        property_model=REFPROPFluid("Helium"),
        n_segments=60,
        ambient_temperature_k=50.0,
    )
    print(f"Q = {result.heat_transfer_w:.3f} W")
    print(f"Th,out = {result.hot_outlet_temperature_k:.3f} K")
    print(f"Tc,out = {result.cold_outlet_temperature_k:.3f} K")
    print(f"hot dp = {result.hot_pressure_drop_pa / 1.0e5:.6f} bar")
    print(f"cold dp = {result.cold_pressure_drop_pa / 1.0e5:.6f} bar")
    print(f"Nd = {result.nd_w:.3f} W")


if __name__ == "__main__":
    main()
