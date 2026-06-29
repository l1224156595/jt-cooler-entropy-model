from __future__ import annotations

from dataclasses import dataclass
from math import floor, log, pi

import numpy as np

from refprop_backend import RefpropFluid


@dataclass(frozen=True)
class FluidState:
    rho: float
    cp: float
    mu: float
    k: float
    pr: float


class REFPROPFluid:
    """Backward-compatible name for the REFPROP fluid wrapper.

    Parameters are SI: temperature in K, pressure in Pa.  The historical class
    name is retained so existing scripts keep working, but all properties are
    now evaluated by REFPROP.
    """

    def __init__(self, fluid: str = "Helium") -> None:
        self.fluid = fluid
        self._refprop = RefpropFluid(fluid)
        self._cache: dict[tuple[float, float], FluidState] = {}

    def state(self, temperature_k: float, pressure_pa: float) -> FluidState:
        t = round(max(float(temperature_k), 2.3), 3)
        p = round(max(float(pressure_pa), 1.0), 1)
        key = (t, p)
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        rp_state = self._refprop.state_tp(t, p)
        state = FluidState(
            rho=rp_state.density_kg_m3,
            cp=rp_state.cp_j_kg_k,
            mu=rp_state.viscosity_pa_s,
            k=rp_state.conductivity_w_m_k,
            pr=rp_state.prandtl,
        )
        self._cache[key] = state
        return state


CoolPropFluid = REFPROPFluid


@dataclass(frozen=True)
class HX2OperatingPoint:
    """Boundary conditions for one counterflow simulation."""

    mass_flow_kg_s: float
    hot_inlet_pressure_pa: float
    cold_outlet_pressure_pa: float
    hot_inlet_temperature_k: float
    cold_inlet_temperature_k: float
    case_id: str = ""


@dataclass(frozen=True)
class HX2ColdInletPressureOperatingPoint:
    """Boundary conditions with low-pressure cold-end pressure specified.

    This form is useful for whole-system prediction: the low-pressure stream
    enters a recuperator at its cold end, and the warm-end outlet pressure is
    calculated from the pressure-drop model.
    """

    mass_flow_kg_s: float
    hot_inlet_pressure_pa: float
    cold_inlet_pressure_pa: float
    hot_inlet_temperature_k: float
    cold_inlet_temperature_k: float
    case_id: str = ""


@dataclass(frozen=True)
class HX2GeometryInputs:
    """Engineering geometry inputs.

    All values are SI. The fin density is per meter of high-pressure tube
    developed length.
    """

    fin_density_per_m: float = 215.0
    fin_envelope_diameter_m: float = 14.0e-3
    helix_center_radius_m: float = 39.5e-3
    axial_length_m: float = 510.0e-3
    tube_id_m: float = 5.35e-3
    tube_od_m: float = 6.35e-3
    fin_thickness_m: float = 0.5e-3
    mandrel_wall_m: float = 3.0e-3
    shell_wall_m: float = 2.5e-3
    radial_clearance_m: float = 0.5e-3
    shell_id_cap_m: float = 148.0e-3
    pitch_extra_m: float = 1.0e-3
    shell_side_heat_enhancement_factor: float = 1.2
    wall_thermal_conductivity_w_m_k: float = 450.0
    cold_pressure_length_factor: float = 1.0


@dataclass(frozen=True)
class HX2Geometry:
    inputs: HX2GeometryInputs
    mandrel_od_m: float
    mandrel_id_m: float
    shell_id_m: float
    shell_od_m: float
    tube_length_m: float
    turns: int
    cold_area_m2: float
    cold_hydraulic_diameter_m: float
    cold_heat_perimeter_m: float
    fin_height_m: float
    fin_channel_gap_m: float
    shell_free_fraction: float
    shell_capped: bool

    @property
    def hot_area_m2(self) -> float:
        return pi * self.inputs.tube_id_m**2 / 4.0

    @property
    def hot_hydraulic_diameter_m(self) -> float:
        return self.inputs.tube_id_m

    @property
    def hot_helix_diameter_m(self) -> float:
        return 2.0 * self.inputs.helix_center_radius_m


@dataclass(frozen=True)
class HX2SimulationResult:
    case_id: str
    hot_outlet_temperature_k: float
    cold_outlet_temperature_k: float
    hot_outlet_pressure_pa: float
    cold_inlet_pressure_pa: float
    heat_transfer_w: float
    hot_pressure_drop_pa: float
    cold_pressure_drop_pa: float
    nt_w: float
    nf_w: float
    nd_w: float
    hot_temperature_profile_k: tuple[float, ...]
    cold_temperature_profile_k: tuple[float, ...]
    hot_pressure_profile_pa: tuple[float, ...]
    cold_pressure_profile_pa: tuple[float, ...]
    cell_heat_w: tuple[float, ...]


def build_hx2_geometry(inputs: HX2GeometryInputs = HX2GeometryInputs()) -> HX2Geometry:
    d_f = inputs.fin_envelope_diameter_m
    r_h = inputs.helix_center_radius_m
    d_o = inputs.tube_od_m
    t_f = inputs.fin_thickness_m
    n_f = inputs.fin_density_per_m

    fin_inner_radius = r_h - d_f / 2.0
    fin_outer_radius = r_h + d_f / 2.0
    shell_inner_radius_needed = fin_outer_radius + inputs.radial_clearance_m
    shell_inner_radius_cap = inputs.shell_id_cap_m / 2.0
    shell_inner_radius = min(shell_inner_radius_needed, shell_inner_radius_cap)
    shell_capped = shell_inner_radius_needed > shell_inner_radius_cap + 1.0e-12
    if fin_outer_radius > shell_inner_radius + 1.0e-12:
        raise ValueError("Fin envelope exceeds shell inner diameter cap.")

    mandrel_radius = shell_inner_radius - d_f - inputs.radial_clearance_m
    if mandrel_radius > fin_inner_radius + 1.0e-12:
        raise ValueError("Mandrel intersects fin envelope.")
    if mandrel_radius <= inputs.mandrel_wall_m:
        raise ValueError("Mandrel wall makes inner diameter nonpositive.")

    fin_height = (d_f - d_o) / 2.0
    if fin_height <= 0.0:
        raise ValueError("Fin envelope diameter must be larger than tube OD.")

    fin_pitch_along_tube = 1.0 / n_f
    fin_channel_gap = fin_pitch_along_tube - t_f
    if fin_channel_gap <= 0.0:
        raise ValueError("Fin density and thickness block the fin channel.")

    pitch = d_f + inputs.pitch_extra_m
    turns = max(floor(inputs.axial_length_m / pitch), 1)
    tube_length = turns * ((2.0 * pi * r_h) ** 2 + pitch**2) ** 0.5

    mandrel_od = 2.0 * mandrel_radius
    mandrel_id = mandrel_od - 2.0 * inputs.mandrel_wall_m
    shell_id = 2.0 * shell_inner_radius
    shell_od = shell_id + 2.0 * inputs.shell_wall_m

    free_fraction = max(1.0 - n_f * t_f, 1.0e-6)
    cold_area = max(2.0 * pi * r_h * fin_height * free_fraction, 1.0e-12)
    fin_perimeter = pi * (
        0.5 * n_f * (d_f**2 - d_o**2)
        + d_o * (1.0 - n_f * t_f)
    )
    wetted_perimeter = fin_perimeter + pi * shell_id + pi * mandrel_od
    cold_dh = 4.0 * cold_area / wetted_perimeter
    cold_heat_perimeter = fin_perimeter * inputs.shell_side_heat_enhancement_factor

    return HX2Geometry(
        inputs=inputs,
        mandrel_od_m=mandrel_od,
        mandrel_id_m=mandrel_id,
        shell_id_m=shell_id,
        shell_od_m=shell_od,
        tube_length_m=tube_length,
        turns=turns,
        cold_area_m2=cold_area,
        cold_hydraulic_diameter_m=cold_dh,
        cold_heat_perimeter_m=cold_heat_perimeter,
        fin_height_m=fin_height,
        fin_channel_gap_m=fin_channel_gap,
        shell_free_fraction=free_fraction,
        shell_capped=shell_capped,
    )


def _fanning_hot(re: float, geom: HX2Geometry) -> float:
    re = max(re, 1.0)
    return 0.046 * re ** (-0.2) * (
        1.0 + 3.5 * geom.inputs.tube_id_m / geom.hot_helix_diameter_m
    )


def _fanning_cold(re: float) -> float:
    return 0.476 * max(re, 1.0) ** (-0.2)


def _h_hot(state: FluidState, mass_flux: float, re: float, geom: HX2Geometry) -> float:
    return (
        0.023
        * state.cp
        * mass_flux
        * max(re, 1.0) ** (-0.2)
        * state.pr ** (-2.0 / 3.0)
        * (1.0 + 3.5 * geom.inputs.tube_id_m / geom.hot_helix_diameter_m)
    )


def _h_cold(state: FluidState, mass_flux: float, re: float) -> float:
    return 0.26 * state.cp * mass_flux * max(re, 1.0) ** (-0.4) * state.pr ** (-2.0 / 3.0)


def _cell_ua(geom: HX2Geometry, dx_tube: float, hh: float, hc: float) -> float:
    hot_area = pi * geom.inputs.tube_id_m * dx_tube
    cold_area = geom.cold_heat_perimeter_m * dx_tube
    r_hot = 1.0 / max(hh * hot_area, 1.0e-12)
    r_cold = 1.0 / max(hc * cold_area, 1.0e-12)
    r_wall = log(geom.inputs.tube_od_m / geom.inputs.tube_id_m) / (
        2.0 * pi * geom.inputs.wall_thermal_conductivity_w_m_k * dx_tube
    )
    return 1.0 / (r_hot + r_wall + r_cold)


def simulate_hx2(
    operating_point: HX2OperatingPoint,
    geometry: HX2Geometry,
    property_model: REFPROPFluid | None = None,
    n_segments: int = 60,
    ambient_temperature_k: float = 50.0,
    shooting_iterations: int = 30,
) -> HX2SimulationResult:
    """Run the standalone 1D counterflow HX2 model."""

    props = property_model or REFPROPFluid("Helium")
    n = n_segments
    dx_tube = geometry.tube_length_m / n
    dx_axial = geometry.inputs.axial_length_m / n
    cold_pressure_dx = dx_axial * geometry.inputs.cold_pressure_length_factor

    ph_assumed = operating_point.hot_inlet_pressure_pa
    pc_assumed = operating_point.cold_outlet_pressure_pa
    m_dot = operating_point.mass_flow_kg_s

    def local_transport(th_local: float, tc_local: float) -> tuple[float, float, float]:
        hot_state = props.state(th_local, ph_assumed)
        cold_state = props.state(tc_local, pc_assumed)
        gh = m_dot / geometry.hot_area_m2
        gc = m_dot / geometry.cold_area_m2
        reh = gh * geometry.hot_hydraulic_diameter_m / hot_state.mu
        rec = gc * geometry.cold_hydraulic_diameter_m / cold_state.mu
        hh = _h_hot(hot_state, gh, reh, geometry)
        hc = _h_cold(cold_state, gc, rec)
        ua = _cell_ua(geometry, dx_tube, hh, hc)
        return ua, hot_state.cp, cold_state.cp

    def integrate_temperature(cold_out_guess: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        th = np.empty(n + 1)
        tc = np.empty(n + 1)
        q_cells = np.empty(n)
        th[0] = operating_point.hot_inlet_temperature_k
        tc[0] = cold_out_guess
        for j in range(n):
            ua, cp_h, cp_c = local_transport(th[j], tc[j])
            q = ua * (th[j] - tc[j])
            th[j + 1] = th[j] - q / (m_dot * cp_h)
            tc[j + 1] = tc[j] - q / (m_dot * cp_c)
            q_cells[j] = q
        return th, tc, q_cells

    low = operating_point.cold_inlet_temperature_k
    high = operating_point.hot_inlet_temperature_k
    best_th, best_tc, best_q = integrate_temperature((low + high) / 2.0)
    for _ in range(shooting_iterations):
        mid = (low + high) / 2.0
        th_try, tc_try, q_try = integrate_temperature(mid)
        residual = tc_try[-1] - operating_point.cold_inlet_temperature_k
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
    ph[0] = operating_point.hot_inlet_pressure_pa
    pc_reverse[0] = operating_point.cold_outlet_pressure_pa
    min_pressure_pa = 1.0e3
    nt = 0.0
    dp_hot_total = 0.0
    dp_cold_total = 0.0

    for j in range(n):
        hot_state = props.state(th[j], max(ph[j], min_pressure_pa))
        cold_state = props.state(tc[n - j], max(pc_reverse[j], min_pressure_pa))
        gh = m_dot / geometry.hot_area_m2
        gc = m_dot / geometry.cold_area_m2
        uh = gh / hot_state.rho
        uc = gc / cold_state.rho
        reh = gh * geometry.hot_hydraulic_diameter_m / hot_state.mu
        rec = gc * geometry.cold_hydraulic_diameter_m / cold_state.mu

        dp_hot = (
            2.0
            * _fanning_hot(reh, geometry)
            * hot_state.rho
            * uh**2
            / geometry.inputs.tube_id_m
            * dx_tube
        )
        dp_cold = (
            2.0
            * _fanning_cold(rec)
            * cold_state.rho
            * uc**2
            / geometry.cold_hydraulic_diameter_m
            * cold_pressure_dx
        )
        ph[j + 1] = max(ph[j] - dp_hot, min_pressure_pa)
        # Low-pressure gas flows from cold inlet to warm outlet.  The pressure
        # boundary supplied to this standalone model is the warm-end outlet
        # pressure, so marching backward toward the cold inlet increases
        # pressure by the frictional drop.
        pc_reverse[j + 1] = max(pc_reverse[j] + dp_cold, min_pressure_pa)
        dp_hot_total += dp_hot
        dp_cold_total += dp_cold

        t_hot_mean = max((th[j] + th[j + 1]) / 2.0, 1.0)
        t_cold_mean = max((tc[j] + tc[j + 1]) / 2.0, 1.0)
        nt += ambient_temperature_k * (1.0 / t_cold_mean - 1.0 / t_hot_mean) * best_q[j]

    hot_mean = props.state(float(np.nanmean(th)), float(np.nanmean(ph)))
    cold_mean = props.state(float(np.nanmean(tc)), float(np.nanmean(pc_reverse)))
    nf = ambient_temperature_k * (
        m_dot * dp_hot_total / (hot_mean.rho * max(float(np.nanmean(th)), 1.0))
        + m_dot * dp_cold_total / (cold_mean.rho * max(float(np.nanmean(tc)), 1.0))
    )

    # pc_reverse is stored from cold outlet toward cold inlet. Reverse it so the
    # returned cold pressure profile aligns with cold flow from inlet to outlet.
    cold_pressure_profile = tuple(float(v) for v in pc_reverse[::-1])

    return HX2SimulationResult(
        case_id=operating_point.case_id,
        hot_outlet_temperature_k=float(th[-1]),
        cold_outlet_temperature_k=float(tc[0]),
        hot_outlet_pressure_pa=float(ph[-1]),
        cold_inlet_pressure_pa=float(pc_reverse[-1]),
        heat_transfer_w=q_total,
        hot_pressure_drop_pa=float(dp_hot_total),
        cold_pressure_drop_pa=float(dp_cold_total),
        nt_w=float(nt),
        nf_w=float(nf),
        nd_w=float(nt + nf),
        hot_temperature_profile_k=tuple(float(v) for v in th),
        cold_temperature_profile_k=tuple(float(v) for v in tc[::-1]),
        hot_pressure_profile_pa=tuple(float(v) for v in ph),
        cold_pressure_profile_pa=cold_pressure_profile,
        cell_heat_w=tuple(float(v) for v in best_q),
    )


def simulate_hx2_with_cold_inlet_pressure(
    operating_point: HX2ColdInletPressureOperatingPoint,
    geometry: HX2Geometry,
    property_model: REFPROPFluid | None = None,
    n_segments: int = 60,
    ambient_temperature_k: float = 50.0,
    shooting_iterations: int = 30,
    pressure_iterations: int = 8,
    pressure_tolerance_pa: float = 1.0e-3,
) -> HX2SimulationResult:
    """Run HX2 while specifying the low-pressure cold-end inlet pressure.

    Internally, :func:`simulate_hx2` uses the low-pressure warm-end outlet
    pressure as the pressure boundary. This wrapper iterates on that outlet
    pressure until the calculated cold-end inlet pressure matches the specified
    value. The returned ``cold_pressure_profile`` still runs from low-pressure
    inlet to low-pressure outlet.
    """

    props = property_model or REFPROPFluid("Helium")
    target_pin = operating_point.cold_inlet_pressure_pa
    p_out = max(target_pin * 0.999, 1.0e3)
    result: HX2SimulationResult | None = None

    for _ in range(max(pressure_iterations, 1)):
        trial = HX2OperatingPoint(
            case_id=operating_point.case_id,
            mass_flow_kg_s=operating_point.mass_flow_kg_s,
            hot_inlet_pressure_pa=operating_point.hot_inlet_pressure_pa,
            cold_outlet_pressure_pa=p_out,
            hot_inlet_temperature_k=operating_point.hot_inlet_temperature_k,
            cold_inlet_temperature_k=operating_point.cold_inlet_temperature_k,
        )
        result = simulate_hx2(
            trial,
            geometry,
            property_model=props,
            n_segments=n_segments,
            ambient_temperature_k=ambient_temperature_k,
            shooting_iterations=shooting_iterations,
        )
        corrected_p_out = max(target_pin - result.cold_pressure_drop_pa, 1.0e3)
        if abs(corrected_p_out - p_out) < pressure_tolerance_pa:
            if abs(result.cold_inlet_pressure_pa - target_pin) < pressure_tolerance_pa:
                return result
        p_out = 0.5 * p_out + 0.5 * corrected_p_out

    if result is None:
        raise RuntimeError("HX pressure iteration failed before first evaluation.")

    final = HX2OperatingPoint(
        case_id=operating_point.case_id,
        mass_flow_kg_s=operating_point.mass_flow_kg_s,
        hot_inlet_pressure_pa=operating_point.hot_inlet_pressure_pa,
        cold_outlet_pressure_pa=max(target_pin - result.cold_pressure_drop_pa, 1.0e3),
        hot_inlet_temperature_k=operating_point.hot_inlet_temperature_k,
        cold_inlet_temperature_k=operating_point.cold_inlet_temperature_k,
    )
    return simulate_hx2(
        final,
        geometry,
        property_model=props,
        n_segments=n_segments,
        ambient_temperature_k=ambient_temperature_k,
        shooting_iterations=shooting_iterations,
    )
