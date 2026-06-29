from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jt_system import (
    JTStatePoint,
    evaluate_evaporator_heat_load,
    evaluate_evaporator_target_outlet,
    evaluate_throttle_to_temperature,
    state_from_tp,
)


def main() -> None:
    mass_flow = 0.00018
    throttle_inlet = state_from_tp(
        JTStatePoint.P6_HX3_HP_OUT_THROTTLE_IN,
        pressure_pa=17.0e5,
        temperature_k=5.0,
        note="Example state 6.",
    )
    throttle = evaluate_throttle_to_temperature(
        throttle_inlet,
        target_temperature_k=4.2,
    )
    state7 = throttle.outlet_state

    fixed_load = evaluate_evaporator_heat_load(
        state7,
        mass_flow_kg_s=mass_flow,
        heat_load_w=0.5,
        pressure_drop_pa=0.0,
    )
    print("Specified heat-load mode")
    print(f"T8 = {fixed_load.outlet_state.temperature_k:.6f} K")
    print(f"P8 = {fixed_load.outlet_state.pressure_pa / 1.0e5:.6f} bar")
    print(f"x8 = {fixed_load.outlet_state.vapor_quality}")
    print(f"Qe = {fixed_load.cooling_power_w:.6f} W")

    target_outlet = evaluate_evaporator_target_outlet(
        state7,
        mass_flow_kg_s=mass_flow,
        outlet_temperature_k=4.2,
        outlet_quality=1.0,
    )
    print()
    print("Specified outlet T-quality mode")
    print(f"T8 = {target_outlet.outlet_state.temperature_k:.6f} K")
    print(f"P8 = {target_outlet.outlet_state.pressure_pa / 1.0e5:.6f} bar")
    print(f"x8 = {target_outlet.outlet_state.vapor_quality:.6f}")
    print(f"Qe = {target_outlet.cooling_power_w:.6f} W")
    print(f"evaporator dp = {target_outlet.pressure_drop_pa / 1.0e5:.6f} bar")


if __name__ == "__main__":
    main()
