from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jt_system import default_jt_hx_geometries


def _mm(value_m: float) -> float:
    return value_m * 1000.0


def print_geometry(name: str, geom) -> None:
    inputs = geom.inputs
    print(f"[{name}]")
    print(f"axial_length = {_mm(inputs.axial_length_m):.3f} mm")
    print(f"fin_density = {inputs.fin_density_per_m:.3f} 1/m")
    print(f"fin_envelope_diameter = {_mm(inputs.fin_envelope_diameter_m):.3f} mm")
    print(f"helix_center_radius = {_mm(inputs.helix_center_radius_m):.3f} mm")
    print(f"tube_id / tube_od = {_mm(inputs.tube_id_m):.3f} / {_mm(inputs.tube_od_m):.3f} mm")
    print(f"fin_thickness = {_mm(inputs.fin_thickness_m):.3f} mm")
    print(f"mandrel_od / mandrel_id = {_mm(geom.mandrel_od_m):.3f} / {_mm(geom.mandrel_id_m):.3f} mm")
    print(f"shell_id / shell_od = {_mm(geom.shell_id_m):.3f} / {_mm(geom.shell_od_m):.3f} mm")
    print(f"F_enh = {inputs.shell_side_heat_enhancement_factor:.3f}")
    print(f"turns = {geom.turns}")
    print(f"tube_length = {geom.tube_length_m:.6f} m")
    print(f"cold_area = {geom.cold_area_m2:.9e} m2")
    print(f"cold_Dh = {_mm(geom.cold_hydraulic_diameter_m):.6f} mm")
    print()


def main() -> None:
    geometries = default_jt_hx_geometries()
    print_geometry("HX1", geometries.hx1)
    print_geometry("HX2", geometries.hx2)
    print_geometry("HX3", geometries.hx3)


if __name__ == "__main__":
    main()
