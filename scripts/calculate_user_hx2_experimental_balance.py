from __future__ import annotations

from pathlib import Path

import numpy as np
from openpyxl import Workbook, load_workbook

try:
    from CoolProp.CoolProp import PropsSI
except ImportError as exc:  # pragma: no cover
    raise RuntimeError("CoolProp is required: python -m pip install CoolProp") from exc


ROOT = Path(__file__).resolve().parents[1]
INPUT_FILE = ROOT / "data" / "user_hx2_A2_A40_cases.xlsx"
OUT_FILE = ROOT / "data" / "user_hx2_A2_A40_experimental_balance.xlsx"
FLUID = "Helium"


def hmass(t_k: float, p_bar: float) -> float:
    return float(PropsSI("Hmass", "T", float(t_k), "P", float(p_bar) * 1.0e5, FLUID))


def cpmass(t_k: float, p_bar: float) -> float:
    return float(PropsSI("Cpmass", "T", float(t_k), "P", float(p_bar) * 1.0e5, FLUID))


def main() -> None:
    wb_in = load_workbook(INPUT_FILE, data_only=True)
    ws_in = wb_in["HX2_A2_A40_normalized"]
    headers = [cell.value for cell in ws_in[1]]
    idx = {name: i for i, name in enumerate(headers)}

    rows = []
    for row in ws_in.iter_rows(min_row=2, values_only=True):
        case = row[idx["case"]]
        m_dot = float(row[idx["m_dot_kg_s"]])
        ph = float(row[idx["ph_in_bar"]])
        pc_in = float(row[idx["pc_in_bar"]])
        pc_out = float(row[idx["pc_out_bar"]])
        th_in = float(row[idx["th_in_k"]])
        th_out = float(row[idx["th_out_k"]])
        tc_in = float(row[idx["tc_in_k"]])
        tc_out = float(row[idx["tc_out_k"]])

        h_hi = hmass(th_in, ph)
        h_ho = hmass(th_out, ph)
        h_ci = hmass(tc_in, pc_in)
        h_co = hmass(tc_out, pc_out)

        q_hot = m_dot * (h_hi - h_ho)
        q_cold = m_dot * (h_co - h_ci)
        q_balance = q_cold - q_hot
        q_mean = 0.5 * (abs(q_hot) + abs(q_cold))
        balance_percent = q_balance / q_mean * 100.0 if q_mean > 0 else float("nan")

        cp_h_mean = cpmass(0.5 * (th_in + th_out), ph)
        cp_c_mean = cpmass(0.5 * (tc_in + tc_out), 0.5 * (pc_in + pc_out))
        c_hot = m_dot * cp_h_mean
        c_cold = m_dot * cp_c_mean
        c_min = min(c_hot, c_cold)
        q_max_simple = c_min * max(th_in - tc_in, 0.0)
        effectiveness_simple = q_hot / q_max_simple if q_max_simple > 0 else float("nan")

        rows.append(
            [
                case,
                m_dot * 1.0e6,
                ph,
                pc_in,
                pc_out,
                th_in,
                th_out,
                tc_in,
                tc_out,
                h_hi,
                h_ho,
                h_ci,
                h_co,
                q_hot,
                q_cold,
                q_balance,
                balance_percent,
                effectiveness_simple,
                cp_h_mean,
                cp_c_mean,
            ]
        )

    wb = Workbook()
    ws = wb.active
    ws.title = "Experimental_Balance"
    ws.append(
        [
            "case",
            "m_dot_mg_s",
            "ph_bar_level",
            "pc_in_bar_level",
            "pc_out_bar_level",
            "th_in_k",
            "th_out_k",
            "tc_in_k",
            "tc_out_k",
            "h_hot_in_J_kg",
            "h_hot_out_J_kg",
            "h_cold_in_J_kg",
            "h_cold_out_J_kg",
            "Q_hot_released_W",
            "Q_cold_absorbed_W",
            "Q_cold_minus_Q_hot_W",
            "energy_balance_difference_percent",
            "simple_effectiveness_from_Qhot",
            "cp_hot_mean_J_kgK",
            "cp_cold_mean_J_kgK",
        ]
    )
    for row in rows:
        ws.append(row)

    q_hot_values = np.array([row[13] for row in rows], dtype=float)
    q_cold_values = np.array([row[14] for row in rows], dtype=float)
    balance_values = np.array([row[15] for row in rows], dtype=float)
    eff_values = np.array([row[17] for row in rows], dtype=float)

    summary = wb.create_sheet("Summary")
    summary.append(["Metric", "Value"])
    summary.append(["case_count", len(rows)])
    summary.append(["fluid", FLUID])
    summary.append(["mean_Q_hot_released_W", float(np.mean(q_hot_values))])
    summary.append(["mean_Q_cold_absorbed_W", float(np.mean(q_cold_values))])
    summary.append(["mean_Q_cold_minus_Q_hot_W", float(np.mean(balance_values))])
    summary.append(["max_abs_Q_balance_W", float(np.max(np.abs(balance_values)))])
    summary.append(["mean_simple_effectiveness", float(np.nanmean(eff_values))])
    summary.append(["pressure_note", "Experimental pressure drop is unresolved; pressure levels are used for enthalpy reconstruction. Model pressure drops should be predicted separately."])
    summary.append(["cooling_load_note", "For this first-stage recuperator, heat duty is reconstructed from measured helium enthalpy changes; no separate cooling-load input is required for this balance table."])

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT_FILE)

    print(f"Wrote {OUT_FILE}")
    print(f"cases={len(rows)}")
    print(f"mean Q_hot={np.mean(q_hot_values):.3f} W")
    print(f"mean Q_cold={np.mean(q_cold_values):.3f} W")
    print(f"mean Q_cold-Q_hot={np.mean(balance_values):+.3f} W")
    print(f"max |balance|={np.max(np.abs(balance_values)):.3f} W")
    print(f"mean simple effectiveness={np.nanmean(eff_values):.3f}")


if __name__ == "__main__":
    main()
