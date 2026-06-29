from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jt_system import (
    CompressorBoundary,
    JTStatePoint,
    apply_compressor_boundary,
    empty_state_table,
    state_from_tp,
)


def main() -> None:
    states = empty_state_table()
    states[JTStatePoint.P11_HX1_LP_OUT_COMPRESSOR_LP_IN] = state_from_tp(
        JTStatePoint.P11_HX1_LP_OUT_COMPRESSOR_LP_IN,
        pressure_pa=0.72e5,
        temperature_k=45.0,
        note="Example compressor suction state.",
    )

    result = apply_compressor_boundary(
        states,
        CompressorBoundary(
            mass_flow_kg_s=0.00018,
            high_outlet_pressure_pa=17.0e5,
            high_outlet_temperature_k=300.0,
        ),
    )

    print(f"P1 = {result.outlet_state.pressure_pa / 1e5:.3f} bar")
    print(f"T1 = {result.outlet_state.temperature_k:.3f} K")
    print(f"h1 = {result.outlet_state.enthalpy_j_kg:.3f} J/kg")
    print(f"pressure ratio = {result.pressure_ratio:.3f}")
    print(f"helium enthalpy rise = {result.helium_enthalpy_rise_w:.3f} W")


if __name__ == "__main__":
    main()
