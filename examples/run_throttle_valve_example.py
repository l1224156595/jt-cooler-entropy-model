from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jt_system import (
    JTStatePoint,
    evaluate_throttle_to_pressure,
    evaluate_throttle_to_temperature,
    state_from_tp,
)


def main() -> None:
    inlet = state_from_tp(
        JTStatePoint.P6_HX3_HP_OUT_THROTTLE_IN,
        pressure_pa=17.0e5,
        temperature_k=5.0,
        note="Example throttle inlet.",
    )

    to_temperature = evaluate_throttle_to_temperature(
        inlet,
        target_temperature_k=4.2,
    )
    print("Target-temperature mode")
    print(f"T7 = {to_temperature.outlet_state.temperature_k:.6f} K")
    print(f"P7 = {to_temperature.outlet_state.pressure_pa / 1.0e5:.6f} bar")
    print(f"h7 - h6 = {to_temperature.enthalpy_change_j_kg:.9f} J/kg")
    print(f"dp = {to_temperature.pressure_drop_pa / 1.0e5:.6f} bar")

    to_pressure = evaluate_throttle_to_pressure(
        inlet,
        outlet_pressure_pa=to_temperature.outlet_state.pressure_pa,
    )
    print()
    print("Specified-pressure mode")
    print(f"T7 = {to_pressure.outlet_state.temperature_k:.6f} K")
    print(f"P7 = {to_pressure.outlet_state.pressure_pa / 1.0e5:.6f} bar")
    print(f"h7 - h6 = {to_pressure.enthalpy_change_j_kg:.9f} J/kg")


if __name__ == "__main__":
    main()
