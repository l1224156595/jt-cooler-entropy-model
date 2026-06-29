from __future__ import annotations

from copy import replace
from pathlib import Path

from openpyxl import Workbook

from liu_heat_exchanger_model import ROOT, default_ng_geometry, load_ng_cases, simulate_case


OUT_FILE = ROOT / "data" / "effective_geometry_scan.xlsx"


def main() -> None:
    base = default_ng_geometry()
    cases = load_ng_cases()

    tube_lengths_mm = [50, 100, 150, 200, 250, 300, 350, 400, 450, 500, 600, 800, 1000]
    rib_effects = [1, 2, 3, 4, 5, 6, 8, 10, 12]

    wb = Workbook()
    ws = wb.active
    ws.title = "Scan"
    ws.append(
        [
            "Tube_length_mm",
            "Rib_effect_S",
            "Mean_abs_error_K",
            "Mean_rel_error_percent",
            "Case1_Tc_out_K",
            "Case2_Tc_out_K",
            "Case3_Tc_out_K",
            "Case4_Tc_out_K",
            "Case5_Tc_out_K",
        ]
    )

    best = None
    for length_mm in tube_lengths_mm:
        for rib in rib_effects:
            geom = replace(base, tube_length=length_mm / 1000.0, rib_effect=float(rib))
            results = [simulate_case(case, geom, n_segments=200) for case in cases]
            mae = sum(abs(r.abs_error_k) for r in results) / len(results)
            mre = sum(r.rel_error_percent for r in results) / len(results)
            row = [
                length_mm,
                rib,
                mae,
                mre,
                *[r.tc_out_k for r in results],
            ]
            ws.append(row)
            if best is None or mae < best[0]:
                best = (mae, mre, length_mm, rib)

    wb.save(OUT_FILE)
    print(f"Wrote {OUT_FILE}")
    if best:
        print(
            f"Best in scan: tube_length={best[2]} mm, S={best[3]}, "
            f"MAE={best[0]:.2f} K, MRE={best[1]:.2f}%"
        )


if __name__ == "__main__":
    main()
