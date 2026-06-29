from __future__ import annotations

from copy import replace

from openpyxl import Workbook

from liu_heat_exchanger_model import (
    ROOT,
    CoolPropArgon,
    default_ng_geometry,
    load_ng_cases,
    simulate_case,
)


OUT_FILE = ROOT / "data" / "coolprop_geometry_calibration.xlsx"


def score(results, target: str) -> float:
    errors = []
    for result in results:
        if target == "liu":
            target_value = result.case_input.tc_out_liu_sim_k  # type: ignore[attr-defined]
        else:
            target_value = result.exp_tc_out_k
        errors.append(abs(result.tc_out_k - target_value))
    return sum(errors) / len(errors)


def main() -> None:
    base = default_ng_geometry()
    cases = load_ng_cases()
    props = CoolPropArgon()

    # Coarse but fast enough for the current model. We are fitting only the
    # missing effective tube length and finned outside/inside area ratio.
    tube_lengths_mm = [120, 160, 200, 240, 280, 320, 360, 400, 450, 500, 550]
    rib_effects = [3, 4, 5, 6, 7, 8, 9, 10, 11, 12]

    wb = Workbook()
    ws = wb.active
    ws.title = "Calibration"
    ws.append(
        [
            "Tube_length_mm",
            "Rib_effect_S",
            "MAE_to_Liu_sim_K",
            "MAE_to_Ng_exp_K",
            "Case1_calc_K",
            "Case2_calc_K",
            "Case3_calc_K",
            "Case4_calc_K",
            "Case5_calc_K",
            "Case1_Liu_sim_K",
            "Case2_Liu_sim_K",
            "Case3_Liu_sim_K",
            "Case4_Liu_sim_K",
            "Case5_Liu_sim_K",
            "Case1_Ng_exp_K",
            "Case2_Ng_exp_K",
            "Case3_Ng_exp_K",
            "Case4_Ng_exp_K",
            "Case5_Ng_exp_K",
        ]
    )

    best_liu = None
    best_exp = None
    for length_mm in tube_lengths_mm:
        for rib in rib_effects:
            geom = replace(base, tube_length=length_mm / 1000.0, rib_effect=rib)
            results = [
                simulate_case(case, geom, n_segments=30, property_model=props)
                for case in cases
            ]
            for result, case in zip(results, cases):
                result.case_input = case  # attach for scoring/reporting
            mae_liu = score(results, "liu")
            mae_exp = score(results, "exp")
            ws.append(
                [
                    length_mm,
                    rib,
                    mae_liu,
                    mae_exp,
                    *[r.tc_out_k for r in results],
                    *[c.tc_out_liu_sim_k for c in cases],
                    *[c.tc_out_exp_k for c in cases],
                ]
            )
            if best_liu is None or mae_liu < best_liu[0]:
                best_liu = (mae_liu, mae_exp, length_mm, rib, [r.tc_out_k for r in results])
            if best_exp is None or mae_exp < best_exp[1]:
                best_exp = (mae_liu, mae_exp, length_mm, rib, [r.tc_out_k for r in results])

    summary = wb.create_sheet("Summary")
    summary.append(["Target", "MAE_to_Liu_sim_K", "MAE_to_Ng_exp_K", "Tube_length_mm", "Rib_effect_S", "Calculated_Tc_out_K"])
    if best_liu:
        summary.append(["Liu simulation", best_liu[0], best_liu[1], best_liu[2], best_liu[3], ", ".join(f"{v:.3f}" for v in best_liu[4])])
    if best_exp:
        summary.append(["Ng experiment", best_exp[0], best_exp[1], best_exp[2], best_exp[3], ", ".join(f"{v:.3f}" for v in best_exp[4])])

    wb.save(OUT_FILE)
    print(f"Wrote {OUT_FILE}")
    print(f"Best Liu target: MAE={best_liu[0]:.3f} K, L={best_liu[2]} mm, S={best_liu[3]}")
    print(f"Best exp target: MAE={best_exp[1]:.3f} K, L={best_exp[2]} mm, S={best_exp[3]}")


if __name__ == "__main__":
    main()
