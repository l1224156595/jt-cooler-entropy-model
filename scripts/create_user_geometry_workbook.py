from __future__ import annotations

from math import floor, pi, sqrt
from pathlib import Path

from openpyxl import Workbook


ROOT = Path(__file__).resolve().parents[1]
OUT_FILE = ROOT / "data" / "user_heat_exchanger_geometry.xlsx"


def main() -> None:
    tube_od_mm = 6.35
    tube_id_mm = 5.35
    fin_envelope_diameter_mm = 14.0
    fin_thickness_mm = 0.5
    fin_density_per_m_tube = 215.0
    mandrel_od_mm = 65.0
    mandrel_id_mm = 59.0
    shell_id_mm = 94.0
    shell_od_mm = 99.0
    axial_length_mm = 510.0
    axial_pitch_mm = fin_envelope_diameter_mm + 1.0
    helix_center_radius_mm = mandrel_od_mm / 2.0 + fin_envelope_diameter_mm / 2.0
    turns = floor(axial_length_mm / axial_pitch_mm)
    circumference_mm = 2.0 * pi * helix_center_radius_mm
    tube_length_circular_mm = turns * circumference_mm
    tube_length_helical_mm = turns * sqrt(circumference_mm**2 + axial_pitch_mm**2)
    fin_height_mm = fin_envelope_diameter_mm / 2.0 - tube_od_mm / 2.0
    fin_pitch_along_tube_mm = 1000.0 / fin_density_per_m_tube

    annulus_area_mm2 = pi * (shell_id_mm**2 - mandrel_od_mm**2) / 4.0
    finned_coil_swept_area_mm2 = pi * (
        (helix_center_radius_mm + fin_envelope_diameter_mm / 2.0) ** 2
        - (helix_center_radius_mm - fin_envelope_diameter_mm / 2.0) ** 2
    )
    nominal_free_area_mm2 = annulus_area_mm2 - finned_coil_swept_area_mm2

    wb = Workbook()
    ws = wb.active
    ws.title = "Geometry_Input"
    ws.append(["Parameter", "Symbol", "Value", "Unit", "Note"])
    rows = [
        ["Working fluid", "fluid", "Helium", "-", "User supplied"],
        ["High-pressure tube outer diameter", "Do", tube_od_mm, "mm", "1/4 inch OFHC copper tube"],
        ["High-pressure tube inner diameter", "Di", tube_id_mm, "mm", "User supplied"],
        ["High-pressure tube material", "-", "OFHC copper", "-", "User supplied"],
        ["Fin envelope diameter", "Df", fin_envelope_diameter_mm, "mm", "Diameter of fin outer envelope viewed axially"],
        ["Fin height", "hf", fin_height_mm, "mm", "Df/2 - Do/2"],
        ["Fin thickness", "tf", fin_thickness_mm, "mm", "User supplied"],
        ["Fin density along tube length", "nf", fin_density_per_m_tube, "1/m", "Continuous helical copper strip"],
        ["Fin pitch along tube length", "sf", fin_pitch_along_tube_mm, "mm", "1000 / nf"],
        ["Fin material", "-", "OFHC copper", "-", "Same as tube"],
        ["Mandrel / inner core outer diameter", "Dmo", mandrel_od_mm, "mm", "304 stainless steel"],
        ["Mandrel / inner core inner diameter", "Dmi", mandrel_id_mm, "mm", "Inside evacuated"],
        ["Shell inner diameter", "Dsi", shell_id_mm, "mm", "304 stainless steel"],
        ["Shell outer diameter", "Dso", shell_od_mm, "mm", "304 stainless steel"],
        ["Shell outside temperature", "Tshell_ext", 50.0, "K", "User supplied boundary temperature"],
        ["Axial length", "Lax", axial_length_mm, "mm", "User supplied"],
        ["Axial pitch", "p", axial_pitch_mm, "mm", "Fin envelope diameter + 1 mm"],
        ["Helix center radius", "Rhel", helix_center_radius_mm, "mm", "Dmo/2 + Df/2"],
        ["Helix center diameter", "Dhel", 2.0 * helix_center_radius_mm, "mm", "2 * Rhel"],
        ["Number of turns", "Nturn", turns, "-", "floor(Lax / p)"],
        ["One-turn circular length", "Lcirc,1", circumference_mm, "mm", "2*pi*Rhel"],
        ["Tube developed length, circular approximation", "Ltube,circ", tube_length_circular_mm, "mm", "Nturn * 2*pi*Rhel"],
        ["Tube developed length, helical correction", "Ltube,helix", tube_length_helical_mm, "mm", "Nturn * sqrt((2*pi*Rhel)^2 + p^2)"],
        ["Annulus gross area", "Aann", annulus_area_mm2, "mm2", "pi/4*(Dsi^2-Dmo^2)"],
        ["Finned coil swept area estimate", "Acoil", finned_coil_swept_area_mm2, "mm2", "Swept annular band of fin envelope"],
        ["Nominal shell-side free area estimate", "Ac_nominal", nominal_free_area_mm2, "mm2", "Aann - Acoil; ignores cotton and detailed fin blockage"],
    ]
    for row in rows:
        ws.append(row)

    assumptions = wb.create_sheet("Model_Assumptions")
    assumptions.append(["Item", "Value", "Note"])
    assumptions_rows = [
        ["Flow arrangement", "counterflow", "High-pressure and low-pressure helium flow in opposite directions"],
        ["Cotton/string flow resistance", "ignored", "No cotton pressure-drop or geometry blockage in first model"],
        ["Cotton/string conduction", "ignored", "No cotton conduction path in first model"],
        ["Axial bypass fraction", 0.0, "Parameter reserved for later tuning; initially zero"],
        ["Inactive straight tube length", 0.0, "All tube length is assumed active heat-transfer length"],
        ["Low-pressure intended path", "between helical fins", "Idealized first model; bypass can be added later"],
        ["Inner core interior", "vacuum", "No gas conduction inside mandrel"],
        ["Material shell/core", "304 stainless steel", "User supplied"],
        ["Property backend target", "CoolProp Helium", "To be used once operating cases are supplied"],
    ]
    for row in assumptions_rows:
        assumptions.append(row)

    needed = wb.create_sheet("Needed_For_Calculation")
    needed.append(["Category", "Required data"])
    needed_rows = [
        ["Operating condition", "High-pressure inlet pressure"],
        ["Operating condition", "Low-pressure inlet/outlet pressure or boundary definition"],
        ["Operating condition", "Mass flow rate"],
        ["Operating condition", "High-pressure inlet temperature"],
        ["Operating condition", "Low-pressure cold-end inlet temperature"],
        ["Operating condition", "External/ambient boundary temperatures if different from 50 K shell outside"],
        ["Experimental validation", "Measured high-pressure outlet temperature"],
        ["Experimental validation", "Measured low-pressure outlet temperature"],
        ["Experimental validation", "Measured high-side pressure drop"],
        ["Experimental validation", "Measured low-side pressure drop"],
        ["Experimental validation", "Cooling load / cold-end heat load if available"],
    ]
    for row in needed_rows:
        needed.append(row)

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT_FILE)
    print(f"Wrote {OUT_FILE}")
    print(f"turns={turns}")
    print(f"tube_length_circular_m={tube_length_circular_mm / 1000.0:.4f}")
    print(f"tube_length_helical_m={tube_length_helical_mm / 1000.0:.4f}")
    print(f"fin_height_mm={fin_height_mm:.4f}")
    print(f"nominal_free_area_mm2={nominal_free_area_mm2:.3f}")


if __name__ == "__main__":
    main()
