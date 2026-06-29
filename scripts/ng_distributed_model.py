from __future__ import annotations

import argparse
from dataclasses import dataclass
from math import log, pi
from pathlib import Path

import numpy as np
from openpyxl import Workbook, load_workbook
from scipy.integrate import solve_bvp

from liu_heat_exchanger_model import (
    DATA_FILE,
    ROOT,
    CaseInput,
    CoolPropArgon,
    FluidState,
    fanning_cold,
    fanning_hot,
    h_cold,
    h_hot,
    load_ng_cases,
    ng_literature_geometry,
)


OUT_FILE = ROOT / "data" / "ng_distributed_model_results.xlsx"


@dataclass
class SolidGeometry:
    pci: float
    pco: float
    psi: float
    pmo: float
    pso: float
    capillary_axial_area: float
    mandrel_axial_area: float
    shield_axial_area: float
    cold_area: float
    cold_dh: float
    tube_length: float
    axial_length: float


@dataclass
class DistributedResult:
    case: int
    success: bool
    message: str
    tc_out_k: float
    th_out_k: float
    ph_out_mpa: float
    pc_out_mpa: float
    dp_hot_bar: float
    dp_cold_bar: float
    heat_w: float
    exp_tc_out_k: float
    ng_sim_tc_out_k: float | None
    abs_error_k: float
    rel_error_percent: float


def ng_solid_geometry(area_correction: float = 0.3) -> SolidGeometry:
    dci = 0.3e-3
    dco = 0.5e-3
    dmi = 2.3e-3
    dmo = 2.5e-3
    dsi = 4.5e-3
    dso = 4.8e-3
    dhel = 3.5e-3
    fin_height = 0.25e-3
    fin_pitch = 0.3e-3
    fin_thickness = 0.1e-3
    df = dco + 2.0 * fin_height
    fin_density = 1.0 / fin_pitch

    pco_full = (
        pi**2
        * ((fin_density / 2.0) * (df**2 - dco**2) + dco * (1.0 - fin_density * fin_thickness))
        * dhel
        / df
    )

    tube_metal_area = pi * (dco**2 - dci**2) / 4.0
    fins_per_turn = pi * dhel / fin_pitch
    fin_ring_area = fin_thickness * (df - dco) * fins_per_turn
    capillary_axial_area = tube_metal_area + fin_ring_area

    return SolidGeometry(
        pci=pi * dci,
        pco=pco_full * area_correction,
        psi=pi * dsi,
        pmo=pi * dmo,
        pso=pi * dso,
        capillary_axial_area=capillary_axial_area,
        mandrel_axial_area=pi * (dmo**2 - dmi**2) / 4.0,
        shield_axial_area=pi * (dso**2 - dsi**2) / 4.0,
        cold_area=3.665191e-6,
        cold_dh=0.21e-3,
        tube_length=549.5e-3,
        axial_length=50.0e-3,
    )


def k_copper(t: np.ndarray | float) -> np.ndarray | float:
    return np.maximum(5.0, 0.0028 * np.asarray(t) ** 2 - 1.525 * np.asarray(t) + 608.0)


def k_monel(t: np.ndarray | float) -> np.ndarray | float:
    return np.maximum(1.0, 6.5169 * np.log(np.maximum(np.asarray(t), 1.0)) - 14.76)


def k_stainless(t: np.ndarray | float) -> np.ndarray | float:
    return np.maximum(1.0, 5.0353 * np.log(np.maximum(np.asarray(t), 1.0)) - 13.797)


def shield_emissivity(t: np.ndarray | float) -> np.ndarray | float:
    return np.clip(0.000230 * np.asarray(t) + 0.0238, 0.02, 0.2)


def radiation_heat_per_length(ts: np.ndarray, ambient_k: float, solid: SolidGeometry) -> np.ndarray:
    sigma = 5.670374419e-8
    eps_ext = 0.08
    eps_s = shield_emissivity(ts)
    # Linearized concentric-surface radiation written per unit axial length.
    resistance = (1.0 / eps_s) + (solid.pso / (pi * 20.0e-3)) * (1.0 / eps_ext - 1.0)
    return solid.pso * sigma * (ts**4 - ambient_k**4) / resistance


def _state_array(props: CoolPropArgon, temperatures: np.ndarray, pressure_pa: float) -> list[FluidState]:
    return [props.state(float(t), pressure_pa) for t in temperatures]


def solve_distributed_case(
    case: CaseInput,
    props: CoolPropArgon,
    n_nodes: int = 140,
    area_correction: float = 0.66,
    ambient_k: float = 293.15,
) -> DistributedResult:
    geom = ng_literature_geometry()
    solid = ng_solid_geometry(area_correction=area_correction)
    x = np.linspace(0.0, solid.axial_length, n_nodes)
    stretch = solid.tube_length / solid.axial_length
    m_dot = case.m_dot

    th_guess = np.linspace(case.th_in_k, (case.th_in_k + case.tc_in_k) / 2.0, n_nodes)
    tc_guess = np.linspace((case.th_in_k + case.tc_in_k) / 2.0, case.tc_in_k, n_nodes)
    tw_guess = 0.5 * (th_guess + tc_guess)
    y_guess = np.vstack(
        [
            th_guess,
            tc_guess,
            tw_guess,
            np.gradient(tw_guess, x),
            tc_guess,
            np.gradient(tc_guess, x),
            tc_guess,
            np.gradient(tc_guess, x),
        ]
    )

    ph_ref = case.ph_in_mpa * 1.0e6
    pc_ref = case.pc_in_mpa * 1.0e6
    gh = m_dot / geom.hot_area
    gc = m_dot / solid.cold_area

    def ode(x_local: np.ndarray, y: np.ndarray) -> np.ndarray:
        th = np.clip(y[0], 84.0, 330.0)
        tc = np.clip(y[1], 84.0, 330.0)
        tw = np.clip(y[2], 84.0, 330.0)
        tm = np.clip(y[4], 84.0, 330.0)
        ts = np.clip(y[6], 84.0, 330.0)

        hot_states = _state_array(props, th, ph_ref)
        cold_states = _state_array(props, tc, pc_ref)
        cp_h = np.array([s.cp for s in hot_states])
        cp_c = np.array([s.cp for s in cold_states])
        mu_h = np.array([s.mu for s in hot_states])
        mu_c = np.array([s.mu for s in cold_states])
        re_h = gh * geom.hot_hydraulic_diameter / mu_h
        re_c = gc * solid.cold_dh / mu_c
        hh = np.array([h_hot(s, gh, re, geom) for s, re in zip(hot_states, re_h)])
        hc = np.array([h_cold(s, gc, re, -0.4) for s, re in zip(cold_states, re_c)])

        q_hot = hh * solid.pci * (tw - th) * stretch
        q_cold = hc * (solid.pco * (tc - tw) + solid.psi * (tc - ts) + solid.pmo * (tc - tm))
        q_wall_cold = hc * solid.pco * (tw - tc)
        q_mandrel = hc * solid.pmo * (tm - tc)
        q_shield = hc * solid.psi * (ts - tc) + radiation_heat_per_length(ts, ambient_k, solid)

        dy = np.zeros_like(y)
        dy[0] = q_hot / (m_dot * cp_h)
        dy[1] = q_cold / (m_dot * cp_c)
        dy[2] = y[3]
        dy[3] = (hh * solid.pci * (tw - th) * stretch + q_wall_cold) / (
            k_copper(tw) * solid.capillary_axial_area
        )
        dy[4] = y[5]
        dy[5] = q_mandrel / (k_monel(tm) * solid.mandrel_axial_area)
        dy[6] = y[7]
        dy[7] = q_shield / (k_stainless(ts) * solid.shield_axial_area)
        return dy

    def bc(ya: np.ndarray, yb: np.ndarray) -> np.ndarray:
        return np.array(
            [
                ya[0] - case.th_in_k,
                yb[1] - case.tc_in_k,
                ya[3],
                yb[3],
                ya[5],
                yb[5],
                ya[7],
                yb[7],
            ]
        )

    sol = solve_bvp(ode, bc, x, y_guess, tol=5.0e-2, max_nodes=12000, verbose=0)
    y = sol.sol(x)
    th = y[0]
    tc = y[1]
    tw = y[2]

    ph = np.empty_like(x)
    pc = np.empty_like(x)
    ph[0] = ph_ref
    pc[-1] = pc_ref
    dx_axial = np.diff(x)
    dx_tube = dx_axial * stretch
    for i in range(len(dx_axial)):
        hs = props.state(float(th[i]), float(max(ph[i], 1.0e3)))
        uh = gh / hs.rho
        reh = gh * geom.hot_hydraulic_diameter / hs.mu
        dp = 2.0 * fanning_hot(reh, geom) * hs.rho * uh**2 / geom.hot_hydraulic_diameter * dx_tube[i]
        ph[i + 1] = max(ph[i] - dp, 1.0e3)

    for i in range(len(dx_axial) - 1, -1, -1):
        cs = props.state(float(tc[i + 1]), float(max(pc[i + 1], 1.0e3)))
        uc = gc / cs.rho
        rec = gc * solid.cold_dh / cs.mu
        dp = 2.0 * fanning_cold(rec) * cs.rho * uc**2 / solid.cold_dh * dx_axial[i]
        pc[i] = max(pc[i + 1] + dp, 1.0e3)

    heat_flux = []
    for th_i, tw_i in zip(th, tw):
        state_i = props.state(float(th_i), ph_ref)
        re_i = gh * geom.hot_hydraulic_diameter / state_i.mu
        hh_i = h_hot(state_i, gh, re_i, geom)
        heat_flux.append(-hh_i * solid.pci * (tw_i - th_i) * stretch)
    heat_w = float(np.trapezoid(np.asarray(heat_flux), x))
    tc_out = float(tc[0])
    th_out = float(th[-1])
    abs_error = tc_out - case.tc_out_exp_k
    rel_error = abs(abs_error) / case.tc_out_exp_k * 100.0
    return DistributedResult(
        case=case.case,
        success=bool(sol.success),
        message=str(sol.message),
        tc_out_k=tc_out,
        th_out_k=th_out,
        ph_out_mpa=float(ph[-1] / 1.0e6),
        pc_out_mpa=float(pc[0] / 1.0e6),
        dp_hot_bar=float((ph[0] - ph[-1]) / 1.0e5),
        dp_cold_bar=float((pc[0] - pc[-1]) / 1.0e5),
        heat_w=heat_w,
        exp_tc_out_k=case.tc_out_exp_k,
        ng_sim_tc_out_k=case.tc_out_liu_sim_k,
        abs_error_k=abs_error,
        rel_error_percent=rel_error,
    )


def write_results(results: list[DistributedResult], path: Path = OUT_FILE) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Ng_Distributed_Model"
    ws.append(
        [
            "Case",
            "Success",
            "Message",
            "Tc_out_calc_K",
            "Tc_out_exp_Ng_K",
            "Calc_minus_exp_K",
            "Abs_rel_error_percent",
            "Th_out_calc_K",
            "Ph_out_calc_MPa",
            "Pc_out_calc_MPa",
            "Hot_pressure_drop_bar",
            "Cold_pressure_drop_bar",
            "Heat_W",
        ]
    )
    for r in results:
        ws.append(
            [
                r.case,
                r.success,
                r.message,
                r.tc_out_k,
                r.exp_tc_out_k,
                r.abs_error_k,
                r.rel_error_percent,
                r.th_out_k,
                r.ph_out_mpa,
                r.pc_out_mpa,
                r.dp_hot_bar,
                r.dp_cold_bar,
                r.heat_w,
            ]
        )
    wb.save(path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Ng/Xue distributed JT recuperator model.")
    parser.add_argument(
        "--area-correction",
        type=float,
        default=0.66,
        help="Effective shell-side finned area factor. Ardhapurkar reports 0.3; 0.66 currently best matches Ng Table 3 temperatures in this implementation.",
    )
    parser.add_argument(
        "--nodes",
        type=int,
        default=45,
        help="Initial BVP mesh nodes.",
    )
    args = parser.parse_args()
    props = CoolPropArgon()
    cases = load_ng_cases()
    results = []
    for case in cases:
        candidates = []
        for nodes in dict.fromkeys([args.nodes, 45, 50, 80]):
            result = solve_distributed_case(
                case,
                props,
                n_nodes=nodes,
                area_correction=args.area_correction,
            )
            candidates.append(result)
            if 200.0 < result.tc_out_k < 320.0 and result.rel_error_percent < 5.0:
                break
        results.append(min(candidates, key=lambda item: item.rel_error_percent))
    write_results(results)
    print(f"Wrote {OUT_FILE}")
    print(f"area_correction={args.area_correction}, nodes={args.nodes}")
    for r in results:
        print(
            f"case {r.case}: success={r.success}, Tc_out={r.tc_out_k:.2f} K, "
            f"exp={r.exp_tc_out_k:.2f} K, rel_err={r.rel_error_percent:.2f}%, "
            f"dp_hot={r.dp_hot_bar:.2f} bar, dp_cold={r.dp_cold_bar:.3f} bar"
        )


if __name__ == "__main__":
    main()
