from __future__ import annotations

import argparse
from dataclasses import dataclass
from math import log, pi
from pathlib import Path

import numpy as np
from openpyxl import load_workbook

try:
    from CoolProp.CoolProp import PropsSI
except ImportError:  # pragma: no cover - exercised when CoolProp is absent.
    PropsSI = None


ROOT = Path(__file__).resolve().parents[1]
DATA_FILE = ROOT / "data" / "jt_cooler_validation_data.xlsx"
OUT_FILE = ROOT / "data" / "liu_model_initial_results.xlsx"


@dataclass
class FluidState:
    rho: float
    cp: float
    mu: float
    k: float
    pr: float


@dataclass
class Geometry:
    tube_id: float
    tube_od: float
    mandrel_od: float
    shell_id: float
    tube_length: float
    axial_length: float
    rib_effect: float = 1.0
    wall_k: float = 16.0
    helix_diameter: float | None = None
    cold_area_factor: float = 1.0
    cold_dh_factor: float = 1.0
    cold_re_exponent: float = -0.2
    cold_area_override: float | None = None
    cold_dh_override: float | None = None
    cold_heat_perimeter_override: float | None = None
    cold_heat_uses_axial_length: bool = False
    hot_friction_coefficient: float = 0.184
    cold_friction_coefficient: float = 0.184

    @property
    def hot_area(self) -> float:
        return pi * self.tube_id**2 / 4.0

    @property
    def cold_area(self) -> float:
        if self.cold_area_override is not None:
            return max(self.cold_area_override, 1.0e-12)
        annulus = pi * (self.shell_id**2 - self.mandrel_od**2) / 4.0
        tube_solid_projection = pi * self.tube_od**2 / 4.0
        return max((annulus - tube_solid_projection) * self.cold_area_factor, 1.0e-12)

    @property
    def hot_hydraulic_diameter(self) -> float:
        return self.tube_id

    @property
    def hot_helix_diameter(self) -> float:
        if self.helix_diameter is not None:
            return self.helix_diameter
        return max(self.mandrel_od + self.tube_od, self.tube_id)

    @property
    def cold_hydraulic_diameter(self) -> float:
        if self.cold_dh_override is not None:
            return max(self.cold_dh_override, 1.0e-12)
        wetted_perimeter = pi * (self.shell_id + self.mandrel_od + self.tube_od)
        return max(4.0 * self.cold_area / wetted_perimeter * self.cold_dh_factor, 1.0e-12)

    def hot_heat_area(self, dx: float) -> float:
        return pi * self.tube_id * dx

    def cold_heat_area(self, dx: float) -> float:
        if self.cold_heat_perimeter_override is not None:
            return self.cold_heat_perimeter_override * dx
        return self.rib_effect * pi * self.tube_od * dx


@dataclass
class CaseInput:
    case: int
    ph_in_mpa: float
    pc_in_mpa: float
    m_dot_g_s: float
    th_in_k: float
    tc_in_k: float
    tc_out_exp_k: float
    tc_out_liu_sim_k: float | None = None

    @property
    def m_dot(self) -> float:
        return self.m_dot_g_s / 1000.0


@dataclass
class SimulationResult:
    case: int
    tc_out_k: float
    th_out_k: float
    ph_out_mpa: float
    pc_out_mpa: float
    heat_w: float
    nt_w: float
    nf_w: float
    nd_w: float
    exp_tc_out_k: float
    liu_sim_tc_out_k: float | None
    abs_error_k: float
    rel_error_percent: float
    liu_sim_error_k: float | None


class ArgonIdealFallback:
    """Replace with CoolProp/REFPROP for final validation against Liu's EES+NIST model."""

    r_specific = 208.13
    cp_const = 520.3
    t_ref = 273.15
    mu_ref = 2.23e-5
    sutherland = 144.0
    pr_const = 0.67

    def state(self, temperature_k: float, pressure_pa: float) -> FluidState:
        t = max(temperature_k, 50.0)
        p = max(pressure_pa, 1.0)
        rho = p / (self.r_specific * t)
        mu = self.mu_ref * (t / self.t_ref) ** 1.5 * (self.t_ref + self.sutherland) / (t + self.sutherland)
        cp = self.cp_const
        pr = self.pr_const
        k = cp * mu / pr
        return FluidState(rho=rho, cp=cp, mu=mu, k=k, pr=pr)


class CoolPropArgon:
    """Argon properties from CoolProp.

    This is the preferred Python backend for Liu-style validation because Liu
    used EES with NIST real-fluid properties.
    """

    fluid = "Argon"

    def __init__(self) -> None:
        if PropsSI is None:
            raise RuntimeError(
                "CoolProp is not installed. Install it with: python -m pip install CoolProp"
            )
        self._cache: dict[tuple[float, float], FluidState] = {}

    def state(self, temperature_k: float, pressure_pa: float) -> FluidState:
        t = round(max(float(temperature_k), 83.806), 1)
        p = round(max(float(pressure_pa), 1.0), -3)
        key = (t, p)
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        rho = PropsSI("Dmass", "T", t, "P", p, self.fluid)
        cp = PropsSI("Cpmass", "T", t, "P", p, self.fluid)
        mu = PropsSI("VISCOSITY", "T", t, "P", p, self.fluid)
        k = PropsSI("CONDUCTIVITY", "T", t, "P", p, self.fluid)
        pr = cp * mu / k
        state = FluidState(rho=rho, cp=cp, mu=mu, k=k, pr=pr)
        self._cache[key] = state
        return state


def make_property_model(name: str):
    normalized = name.strip().lower()
    if normalized in {"coolprop", "cp"}:
        return CoolPropArgon()
    if normalized in {"ideal", "fallback", "ideal-gas"}:
        return ArgonIdealFallback()
    raise ValueError(f"Unknown property backend: {name}")


def fanning_hot(re: float, geom: Geometry) -> float:
    re = max(re, 1.0)
    return geom.hot_friction_coefficient * re ** (-0.2) * (1.0 + 3.5 * geom.tube_id / geom.hot_helix_diameter)


def fanning_cold(re: float, geom: Geometry | None = None) -> float:
    re = max(re, 1.0)
    coefficient = geom.cold_friction_coefficient if geom is not None else 0.184
    return coefficient * re ** (-0.2)


def h_hot(state: FluidState, mass_flux: float, re: float, geom: Geometry) -> float:
    return (
        0.023
        * state.cp
        * mass_flux
        * max(re, 1.0) ** (-0.2)
        * state.pr ** (-2.0 / 3.0)
        * (1.0 + 3.5 * geom.tube_id / geom.hot_helix_diameter)
    )


def h_cold(state: FluidState, mass_flux: float, re: float, re_exponent: float = -0.2) -> float:
    return 0.26 * state.cp * mass_flux * max(re, 1.0) ** re_exponent * state.pr ** (-2.0 / 3.0)


def counterflow_effectiveness(ua: float, c_hot: float, c_cold: float) -> float:
    c_min = min(c_hot, c_cold)
    c_max = max(c_hot, c_cold)
    if ua <= 0.0 or c_min <= 0.0:
        return 0.0
    ntu = ua / c_min
    cr = c_min / c_max
    if abs(1.0 - cr) < 1.0e-9:
        return ntu / (1.0 + ntu)
    exp_term = np.exp(-ntu * (1.0 - cr))
    return float((1.0 - exp_term) / (1.0 - cr * exp_term))


def cell_ua(geom: Geometry, dx_tube: float, dx_axial: float, hh: float, hc: float) -> float:
    ah = geom.hot_heat_area(dx_tube)
    cold_dx = dx_axial if geom.cold_heat_uses_axial_length else dx_tube
    ac = geom.cold_heat_area(cold_dx)
    r_hot = 1.0 / max(hh * ah, 1.0e-12)
    r_cold = 1.0 / max(hc * ac, 1.0e-12)
    r_wall = log(geom.tube_od / geom.tube_id) / (2.0 * pi * geom.wall_k * dx_tube)
    return 1.0 / (r_hot + r_wall + r_cold)


def simulate_case(
    case: CaseInput,
    geom: Geometry,
    n_segments: int = 100,
    ambient_k: float = 293.15,
    property_model: ArgonIdealFallback | None = None,
    shooting_iterations: int = 35,
) -> SimulationResult:
    props = property_model or ArgonIdealFallback()
    n = n_segments
    dx_tube = geom.tube_length / n
    dx_axial = geom.axial_length / n

    ph_assumed = case.ph_in_mpa * 1.0e6
    pc_assumed = case.pc_in_mpa * 1.0e6

    def local_transport(th_local: float, tc_local: float) -> tuple[float, float, float]:
        hot_state = props.state(th_local, ph_assumed)
        cold_state = props.state(tc_local, pc_assumed)
        gh = case.m_dot / geom.hot_area
        gc = case.m_dot / geom.cold_area
        reh = gh * geom.hot_hydraulic_diameter / hot_state.mu
        rec = gc * geom.cold_hydraulic_diameter / cold_state.mu

        hh = h_hot(hot_state, gh, reh, geom)
        hc = h_cold(cold_state, gc, rec, geom.cold_re_exponent)
        ua = cell_ua(geom, dx_tube, dx_axial, hh, hc)
        return ua, hot_state.cp, cold_state.cp

    def integrate_temperature(tc_out_guess: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        th = np.empty(n + 1)
        tc = np.empty(n + 1)
        q_cells = np.empty(n)
        th[0] = case.th_in_k
        tc[0] = tc_out_guess
        for j in range(n):
            ua, cp_h, cp_c = local_transport(th[j], tc[j])
            q = ua * (th[j] - tc[j])
            ch = case.m_dot * cp_h
            cc = case.m_dot * cp_c
            th[j + 1] = th[j] - q / ch
            # x follows hot flow. Cold flow is opposite, so Tc decreases
            # when marching from hot end toward the cold inlet.
            tc[j + 1] = tc[j] - q / cc
            q_cells[j] = q
        return th, tc, q_cells

    low = case.tc_in_k
    high = case.th_in_k
    best_th, best_tc, best_q = integrate_temperature((low + high) / 2.0)
    for _ in range(shooting_iterations):
        mid = (low + high) / 2.0
        th_try, tc_try, q_try = integrate_temperature(mid)
        residual = tc_try[-1] - case.tc_in_k
        best_th, best_tc, best_q = th_try, tc_try, q_try
        if abs(residual) < 1.0e-8:
            break
        if residual > 0.0:
            high = mid
        else:
            low = mid

    th = best_th
    tc = best_tc
    q_total = float(np.sum(best_q))

    ph = np.empty(n + 1)
    pc_reverse = np.empty(n + 1)
    ph[0] = case.ph_in_mpa * 1.0e6
    pc_reverse[0] = case.pc_in_mpa * 1.0e6
    min_pressure_pa = 1.0e3
    nt = 0.0
    dp_hot_total = 0.0
    dp_cold_total = 0.0

    for j in range(n):
        hot_state = props.state(th[j], max(ph[j], min_pressure_pa))
        cold_state = props.state(tc[n - j], max(pc_reverse[j], min_pressure_pa))

        gh = case.m_dot / geom.hot_area
        gc = case.m_dot / geom.cold_area
        uh = gh / hot_state.rho
        uc = gc / cold_state.rho
        reh = gh * geom.hot_hydraulic_diameter / hot_state.mu
        rec = gc * geom.cold_hydraulic_diameter / cold_state.mu

        ff = fanning_hot(reh, geom)
        fc = fanning_cold(rec, geom)
        dp_hot = 2.0 * ff * hot_state.rho * uh**2 / geom.tube_id * dx_tube
        dp_cold = 2.0 * fc * cold_state.rho * uc**2 / geom.cold_hydraulic_diameter * dx_axial
        ph[j + 1] = max(ph[j] - dp_hot, min_pressure_pa)
        pc_reverse[j + 1] = max(pc_reverse[j] - dp_cold, min_pressure_pa)

        dp_hot_total += dp_hot
        dp_cold_total += dp_cold
        t_hot_mean = max((th[j] + th[j + 1]) / 2.0, 1.0)
        t_cold_mean = max((tc[j] + tc[j + 1]) / 2.0, 1.0)
        nt += ambient_k * (1.0 / t_cold_mean - 1.0 / t_hot_mean) * best_q[j]

    hot_mean = props.state(float(np.nanmean(th)), float(np.nanmean(ph)))
    cold_mean = props.state(float(np.nanmean(tc)), float(np.nanmean(pc_reverse)))
    nf = ambient_k * (
        case.m_dot * dp_hot_total / (hot_mean.rho * max(float(np.nanmean(th)), 1.0))
        + case.m_dot * dp_cold_total / (cold_mean.rho * max(float(np.nanmean(tc)), 1.0))
    )

    tc_out = float(tc[0])
    abs_error = tc_out - case.tc_out_exp_k
    rel_error = abs(abs_error) / case.tc_out_exp_k * 100.0
    liu_sim_error = (
        tc_out - case.tc_out_liu_sim_k
        if case.tc_out_liu_sim_k is not None
        else None
    )
    return SimulationResult(
        case=case.case,
        tc_out_k=tc_out,
        th_out_k=float(th[-1]),
        ph_out_mpa=float(ph[-1] / 1.0e6),
        pc_out_mpa=float(pc_reverse[-1] / 1.0e6),
        heat_w=q_total,
        nt_w=nt,
        nf_w=nf,
        nd_w=nt + nf,
        exp_tc_out_k=case.tc_out_exp_k,
        liu_sim_tc_out_k=case.tc_out_liu_sim_k,
        abs_error_k=abs_error,
        rel_error_percent=rel_error,
        liu_sim_error_k=liu_sim_error,
    )


def load_ng_cases(path: Path = DATA_FILE) -> list[CaseInput]:
    wb = load_workbook(path, data_only=True)
    ng_ws = wb["Ng_Table3"]
    liu_ws = wb["Liu_Table1"]
    ng_headers = [cell.value for cell in ng_ws[1]]
    liu_headers = [cell.value for cell in liu_ws[1]]
    ng_idx = {name: i for i, name in enumerate(ng_headers)}
    liu_idx = {name: i for i, name in enumerate(liu_headers)}
    liu_by_case = {
        int(row[liu_idx["Case"]]): row
        for row in liu_ws.iter_rows(min_row=2, values_only=True)
    }
    cases = []
    for row in ng_ws.iter_rows(min_row=2, values_only=True):
        case_no = int(row[ng_idx["Case"]])
        liu_row = liu_by_case.get(case_no)
        cases.append(
            CaseInput(
                case=case_no,
                ph_in_mpa=float(row[ng_idx["Ph_in_MPa"]]),
                pc_in_mpa=float(row[ng_idx["Pc_in_MPa"]]),
                m_dot_g_s=float(row[ng_idx["M_g_s_from_Liu"]]),
                th_in_k=float(row[ng_idx["Th_in_K"]]),
                tc_in_k=float(row[ng_idx["Tc_in_K"]]),
                tc_out_exp_k=float(row[ng_idx["Tc_out_exp_K"]]),
                tc_out_liu_sim_k=(
                    float(liu_row[liu_idx["Tc_out_sim_K_Liu"]])
                    if liu_row is not None
                    else None
                ),
            )
        )
    return cases


def default_ng_geometry() -> Geometry:
    return Geometry(
        tube_id=0.3e-3,
        tube_od=0.5e-3,
        mandrel_od=2.5e-3,
        shell_id=4.5e-3,
        tube_length=50.0e-3,
        axial_length=50.0e-3,
        rib_effect=1.0,
    )


def calibrated_ng_geometry() -> Geometry:
    """Effective geometry that matches Ng Table 3 within the Liu-style model.

    Ng Table 1 reports the recuperator axial package length as 50 mm. Liu's
    model factor L is tube length, and S is the finned outside/inside area ratio.
    These effective values are an initial calibration against Ng Table 3.
    """

    geom = default_ng_geometry()
    return Geometry(
        tube_id=geom.tube_id,
        tube_od=geom.tube_od,
        mandrel_od=geom.mandrel_od,
        shell_id=geom.shell_id,
        tube_length=500.0e-3,
        axial_length=geom.axial_length,
        rib_effect=7.0,
        wall_k=geom.wall_k,
        helix_diameter=geom.hot_helix_diameter,
        cold_area_factor=geom.cold_area_factor,
        cold_dh_factor=geom.cold_dh_factor,
    )


def liu_fitted_geometry() -> Geometry:
    """Effective geometry fitted to Liu Table 1 simulation values with CoolProp."""

    geom = default_ng_geometry()
    return Geometry(
        tube_id=geom.tube_id,
        tube_od=geom.tube_od,
        mandrel_od=geom.mandrel_od,
        shell_id=geom.shell_id,
        tube_length=145.0e-3,
        axial_length=geom.axial_length,
        rib_effect=4.8,
        wall_k=geom.wall_k,
        helix_diameter=geom.hot_helix_diameter,
        cold_area_factor=geom.cold_area_factor,
        cold_dh_factor=geom.cold_dh_factor,
    )


def ng_literature_geometry() -> Geometry:
    """Ng validation geometry reconstructed from supplementary literature.

    The main dimensions are from Ardhapurkar and Atrey (2014). The cold-side
    hydraulic diameter follows Baki (2018/2019). Ardhapurkar's area correction
    factor of 0.3 is applied to the finned outside heat-transfer perimeter.
    """

    cold_area = 3.665191e-6
    cold_dh_baki = 0.21e-3
    finned_outer_perimeter = 54.694058e-3
    cold_area_correction = 0.3
    return Geometry(
        tube_id=0.3e-3,
        tube_od=0.5e-3,
        mandrel_od=2.5e-3,
        shell_id=4.5e-3,
        tube_length=549.5e-3,
        axial_length=50.0e-3,
        rib_effect=1.0,
        wall_k=16.0,
        helix_diameter=3.5e-3,
        cold_area_override=cold_area,
        cold_dh_override=cold_dh_baki,
        cold_heat_perimeter_override=finned_outer_perimeter * cold_area_correction,
        cold_heat_uses_axial_length=True,
    )


def write_results(results: list[SimulationResult], path: Path = OUT_FILE) -> None:
    wb = load_workbook(DATA_FILE)
    if "Initial_Model_Results" in wb.sheetnames:
        del wb["Initial_Model_Results"]
    ws = wb.create_sheet("Initial_Model_Results")
    headers = [
        "Case",
        "Tc_out_calc_K",
        "Tc_out_sim_Liu_K",
        "Calc_minus_Liu_sim_K",
        "Tc_out_exp_Ng_K",
        "Calc_minus_exp_K",
        "Abs_rel_error_percent",
        "Th_out_calc_K",
        "Ph_out_calc_MPa",
        "Pc_out_calc_MPa",
        "Heat_W",
        "Nt_W",
        "Nf_W",
        "Nd_W",
        "Note",
    ]
    ws.append(headers)
    for result in results:
        ws.append(
            [
                result.case,
                result.tc_out_k,
                result.liu_sim_tc_out_k,
                result.liu_sim_error_k,
                result.exp_tc_out_k,
                result.abs_error_k,
                result.rel_error_percent,
                result.th_out_k,
                result.ph_out_mpa,
                result.pc_out_mpa,
                result.heat_w,
                result.nt_w,
                result.nf_w,
                result.nd_w,
                "Python Liu-style model. Check geometry and property backend before using as validation evidence.",
            ]
        )
    wb.save(path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Liu-style JT recuperator validation cases.")
    parser.add_argument(
        "--property-backend",
        default="coolprop" if PropsSI is not None else "ideal",
        choices=["coolprop", "ideal"],
        help="Fluid property backend. Use coolprop for real Argon properties.",
    )
    parser.add_argument(
        "--geometry",
        default="liu_fitted",
        choices=["default", "calibrated", "liu_fitted", "ng_literature"],
        help="Use Ng reported axial geometry or the initial fitted effective geometry.",
    )
    args = parser.parse_args()

    if args.geometry == "calibrated":
        geom = calibrated_ng_geometry()
    elif args.geometry == "liu_fitted":
        geom = liu_fitted_geometry()
    elif args.geometry == "ng_literature":
        geom = ng_literature_geometry()
    else:
        geom = default_ng_geometry()
    property_model = make_property_model(args.property_backend)
    cases = load_ng_cases()
    results = [simulate_case(case, geom, property_model=property_model) for case in cases]
    write_results(results)
    print(f"Wrote {OUT_FILE}")
    print(f"property_backend={args.property_backend}, geometry={args.geometry}")
    for r in results:
        print(
            f"case {r.case}: Tc_out={r.tc_out_k:.2f} K, "
            f"liu_sim={r.liu_sim_tc_out_k:.2f} K, "
            f"diff_liu={r.liu_sim_error_k:+.2f} K, "
            f"exp={r.exp_tc_out_k:.2f} K, rel_err_exp={r.rel_error_percent:.2f}%"
        )


if __name__ == "__main__":
    main()
