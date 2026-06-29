from __future__ import annotations

import argparse
from dataclasses import dataclass
from math import pi
from pathlib import Path

import numpy as np
from openpyxl import Workbook, load_workbook

from liu_heat_exchanger_model import CaseInput, FluidState, Geometry, ROOT, simulate_case

try:
    from CoolProp.CoolProp import PropsSI
except ImportError as exc:  # pragma: no cover
    raise RuntimeError("CoolProp is required: python -m pip install CoolProp") from exc


CASES_FILE = ROOT / "data" / "user_hx2_A2_A40_cases.xlsx"
OUT_FILE = ROOT / "data" / "user_hx2_model_validation.xlsx"


@dataclass
class HX2GeometrySummary:
    tube_id_m: float
    tube_od_m: float
    fin_envelope_diameter_m: float
    fin_thickness_m: float
    fin_density_per_m_tube: float
    mandrel_od_m: float
    shell_id_m: float
    tube_length_m: float
    axial_length_m: float
    helix_diameter_m: float
    cold_area_m2: float
    cold_dh_m: float
    cold_heat_perimeter_m: float
    heat_area_factor: float
    bypass_fraction: float


class CoolPropFluid:
    def __init__(self, fluid: str) -> None:
        self.fluid = fluid
        self._cache: dict[tuple[float, float], FluidState] = {}

    def state(self, temperature_k: float, pressure_pa: float) -> FluidState:
        t = round(max(float(temperature_k), 2.3), 3)
        p = round(max(float(pressure_pa), 1.0), 1)
        key = (t, p)
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        rho = PropsSI("Dmass", "T", t, "P", p, self.fluid)
        cp = PropsSI("Cpmass", "T", t, "P", p, self.fluid)
        mu = PropsSI("VISCOSITY", "T", t, "P", p, self.fluid)
        k = PropsSI("CONDUCTIVITY", "T", t, "P", p, self.fluid)
        state = FluidState(rho=rho, cp=cp, mu=mu, k=k, pr=cp * mu / k)
        self._cache[key] = state
        return state


def hx2_geometry(heat_area_factor: float = 1.0, bypass_fraction: float = 0.0) -> tuple[Geometry, HX2GeometrySummary]:
    tube_od = 6.35e-3
    tube_id = 5.35e-3
    fin_envelope_diameter = 14.0e-3
    fin_thickness = 0.5e-3
    fin_density = 215.0
    mandrel_od = 65.0e-3
    shell_id = 94.0e-3
    axial_length = 510.0e-3
    helix_radius = 39.5e-3
    helix_diameter = 2.0 * helix_radius
    turns = 34
    pitch = 15.0e-3
    one_turn_length = (2.0 * pi * helix_radius) ** 2 + pitch**2
    tube_length = turns * one_turn_length**0.5

    annulus_area = pi * (shell_id**2 - mandrel_od**2) / 4.0
    swept_area = pi * ((helix_radius + fin_envelope_diameter / 2.0) ** 2 - (helix_radius - fin_envelope_diameter / 2.0) ** 2)
    cold_area = max(annulus_area - swept_area, 1.0e-8)
    active_cold_area = cold_area * (1.0 - bypass_fraction)

    wetted_perimeter = pi * shell_id + pi * mandrel_od + 2.0 * pi * helix_diameter
    cold_dh = 4.0 * active_cold_area / wetted_perimeter

    fin_perimeter = pi * (
        0.5 * fin_density * (fin_envelope_diameter**2 - tube_od**2)
        + tube_od * (1.0 - fin_density * fin_thickness)
    )

    geom = Geometry(
        tube_id=tube_id,
        tube_od=tube_od,
        mandrel_od=mandrel_od,
        shell_id=shell_id,
        tube_length=tube_length,
        axial_length=axial_length,
        wall_k=450.0,
        helix_diameter=helix_diameter,
        cold_area_override=active_cold_area,
        cold_dh_override=cold_dh,
        cold_heat_perimeter_override=fin_perimeter * heat_area_factor,
        cold_heat_uses_axial_length=False,
        hot_friction_coefficient=0.046,
        cold_friction_coefficient=0.476,
        cold_re_exponent=-0.4,
    )
    summary = HX2GeometrySummary(
        tube_id_m=tube_id,
        tube_od_m=tube_od,
        fin_envelope_diameter_m=fin_envelope_diameter,
        fin_thickness_m=fin_thickness,
        fin_density_per_m_tube=fin_density,
        mandrel_od_m=mandrel_od,
        shell_id_m=shell_id,
        tube_length_m=tube_length,
        axial_length_m=axial_length,
        helix_diameter_m=helix_diameter,
        cold_area_m2=active_cold_area,
        cold_dh_m=cold_dh,
        cold_heat_perimeter_m=fin_perimeter * heat_area_factor,
        heat_area_factor=heat_area_factor,
        bypass_fraction=bypass_fraction,
    )
    return geom, summary


def load_cases() -> list[CaseInput]:
    wb = load_workbook(CASES_FILE, data_only=True)
    ws = wb["HX2_A2_A40_normalized"]
    headers = [cell.value for cell in ws[1]]
    idx = {name: i for i, name in enumerate(headers)}
    cases = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        label = str(row[idx["case"]])
        cases.append(
            CaseInput(
                case=int(label[1:]),
                ph_in_mpa=float(row[idx["ph_in_bar"]]) * 0.1,
                pc_in_mpa=float(row[idx["pc_out_bar"]]) * 0.1,
                m_dot_g_s=float(row[idx["m_dot_mg_s"]]) / 1000.0,
                th_in_k=float(row[idx["th_in_k"]]),
                tc_in_k=float(row[idx["tc_in_k"]]),
                tc_out_exp_k=float(row[idx["tc_out_k"]]),
                tc_out_liu_sim_k=None,
            )
        )
    return cases


def load_experiment_lookup() -> dict[int, dict[str, float]]:
    wb = load_workbook(CASES_FILE, data_only=True)
    ws = wb["HX2_A2_A40_normalized"]
    headers = [cell.value for cell in ws[1]]
    idx = {name: i for i, name in enumerate(headers)}
    lookup = {}
    for row in ws.iter_rows(min_row=2, values_only=True):
        case = int(str(row[idx["case"]])[1:])
        lookup[case] = {
            "th_out_k": float(row[idx["th_out_k"]]),
            "tc_out_k": float(row[idx["tc_out_k"]]),
            "ph_bar": float(row[idx["ph_in_bar"]]),
            "pc_bar": float(row[idx["pc_out_bar"]]),
        }
    return lookup


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate first-pass HX2 model against A2-A40 experiments.")
    parser.add_argument("--heat-area-factor", type=float, default=1.0)
    parser.add_argument("--bypass-fraction", type=float, default=0.0)
    args = parser.parse_args()

    geom, geom_summary = hx2_geometry(
        heat_area_factor=args.heat_area_factor,
        bypass_fraction=args.bypass_fraction,
    )
    props = CoolPropFluid("Helium")
    cases = load_cases()
    exp = load_experiment_lookup()
    results = [
        simulate_case(case, geom, n_segments=120, ambient_k=50.0, property_model=props, shooting_iterations=35)
        for case in cases
    ]

    wb = Workbook()
    ws = wb.active
    ws.title = "HX2_Model_Validation"
    ws.append(
        [
            "case",
            "m_dot_g_s",
            "Th_in_exp_K",
            "Tc_in_exp_K",
            "Th_out_exp_K",
            "Th_out_model_K",
            "Th_out_model_minus_exp_K",
            "Tc_out_exp_K",
            "Tc_out_model_K",
            "Tc_out_model_minus_exp_K",
            "Ph_level_exp_bar",
            "Ph_out_model_bar",
            "Hot_dp_model_bar",
            "Pc_level_exp_bar",
            "Pc_in_model_bar",
            "Cold_dp_model_bar",
            "Q_model_W",
            "Nt_W",
            "Nf_W",
            "Nd_W",
        ]
    )
    th_errors = []
    tc_errors = []
    for case, result in zip(cases, results):
        exp_case = exp[result.case]
        th_error = result.th_out_k - exp_case["th_out_k"]
        tc_error = result.tc_out_k - exp_case["tc_out_k"]
        th_errors.append(th_error)
        tc_errors.append(tc_error)
        ws.append(
            [
                f"A{result.case}",
                case.m_dot_g_s,
                case.th_in_k,
                case.tc_in_k,
                exp_case["th_out_k"],
                result.th_out_k,
                th_error,
                exp_case["tc_out_k"],
                result.tc_out_k,
                tc_error,
                exp_case["ph_bar"],
                result.ph_out_mpa * 10.0,
                exp_case["ph_bar"] - result.ph_out_mpa * 10.0,
                exp_case["pc_bar"],
                result.pc_out_mpa * 10.0,
                result.pc_out_mpa * 10.0 - exp_case["pc_bar"],
                result.heat_w,
                result.nt_w,
                result.nf_w,
                result.nd_w,
            ]
        )

    summary = wb.create_sheet("Summary")
    summary.append(["Metric", "Value"])
    summary.append(["case_count", len(results)])
    summary.append(["fluid", "Helium"])
    summary.append(["model", "Fast counterflow model with HX2 geometry and Baki-corrected friction"])
    summary.append(["heat_area_factor", geom_summary.heat_area_factor])
    summary.append(["bypass_fraction", geom_summary.bypass_fraction])
    summary.append(["mean_abs_Th_out_error_K", float(np.mean(np.abs(th_errors)))])
    summary.append(["mean_abs_Tc_out_error_K", float(np.mean(np.abs(tc_errors)))])
    summary.append(["max_abs_Th_out_error_K", float(np.max(np.abs(th_errors)))])
    summary.append(["max_abs_Tc_out_error_K", float(np.max(np.abs(tc_errors)))])
    summary.append(["pressure_note", "Experimental pressure drop is unresolved; model pressure drops are predictions."])

    geo = wb.create_sheet("Geometry_Used")
    geo.append(["Parameter", "Value", "Unit"])
    for key, value in geom_summary.__dict__.items():
        unit = "m" if key.endswith("_m") else ("m2" if key.endswith("_m2") else "-")
        geo.append([key, value, unit])

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT_FILE)
    print(f"Wrote {OUT_FILE}")
    print(f"heat_area_factor = {geom_summary.heat_area_factor:.4f}")
    print(f"bypass_fraction = {geom_summary.bypass_fraction:.4f}")
    print(f"mean abs Th_out error = {np.mean(np.abs(th_errors)):.3f} K")
    print(f"mean abs Tc_out error = {np.mean(np.abs(tc_errors)):.3f} K")
    print(f"max abs Th_out error = {np.max(np.abs(th_errors)):.3f} K")
    print(f"max abs Tc_out error = {np.max(np.abs(tc_errors)):.3f} K")


if __name__ == "__main__":
    main()
