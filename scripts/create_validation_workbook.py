from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "jt_cooler_validation_data.xlsx"


ng_rows = [
    # case, Ph_in_MPa, Pc_in_MPa, Mv_SLPM, M_g_s_from_Liu, Th_in_K, Tc_in_K,
    # Tc_out_exp_K, Tc_out_sim_Ng_K, rel_error_percent_from_Ng
    [1, 17.912, 0.17272, 13.927, 0.414, 291.49, 110.36, 282.57, 282.85, 0.0995],
    [2, 16.986, 0.17460, 13.102, 0.390, 291.40, 110.42, 283.73, 282.90, -0.292],
    [3, 16.010, 0.16362, 11.943, 0.359, 292.25, 109.90, 284.77, 284.07, -0.246],
    [4, 14.966, 0.14713, 10.948, 0.326, 292.14, 109.28, 284.90, 284.19, -0.248],
    [5, 14.047, 0.13426, 10.145, 0.302, 291.94, 108.70, 284.98, 284.15, -0.293],
]

liu_rows = [
    # case, Ph_in_MPa, Pc_in_MPa, M_g_s, Th_in_K, Tc_in_K,
    # Tc_out_exp_K_Liu, Tc_out_sim_K_Liu, abs_rel_error_percent_Liu
    [1, 17.912, 0.17272, 0.414, 291.49, 110.36, 282.57, 280.53, 0.72],
    [2, 16.986, 0.17460, 0.390, 291.40, 110.42, 283.73, 280.65, 1.09],
    [3, 16.010, 0.16362, 0.359, 292.25, 109.90, 284.77, 281.86, 1.03],
    [4, 14.966, 0.14713, 0.326, 292.14, 109.28, 284.19, 282.39, 0.63],
    [5, 14.047, 0.13426, 0.302, 291.94, 108.70, 284.15, 282.60, 0.55],
]

geometry_rows = [
    ["Capillary inside diameter", "dci", 0.3, "mm", "Ng Table 1"],
    ["Capillary outside diameter", "dco", 0.5, "mm", "Ng Table 1"],
    ["Mandrel inside diameter", "dmi", 2.3, "mm", "Ng Table 1"],
    ["Mandrel outside diameter", "dmo", 2.5, "mm", "Ng Table 1"],
    ["Shield/shell inside diameter", "dsi", 4.5, "mm", "Ng Table 1; table label appears as mandrel in extracted text"],
    ["Shield outside diameter", "dso", 4.8, "mm", "Ng Table 1"],
    ["Recuperative heat exchanger length", "L", 50.0, "mm", "Ng Table 1"],
]


def style_sheet(ws):
    header_fill = PatternFill("solid", fgColor="D9EAF7")
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    for row in ws.iter_rows():
        for cell in row:
            cell.alignment = Alignment(vertical="center", wrap_text=True)

    widths = {}
    for row in ws.iter_rows():
        for cell in row:
            value = "" if cell.value is None else str(cell.value)
            widths[cell.column] = max(widths.get(cell.column, 0), min(len(value) + 2, 45))
    for col, width in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = max(width, 10)

    ws.freeze_panes = "A2"


def add_table(ws, headers, rows):
    ws.append(headers)
    for row in rows:
        ws.append(row)
    style_sheet(ws)


def main():
    wb = Workbook()
    wb.remove(wb.active)

    readme = wb.create_sheet("README")
    readme.append(["Item", "Content"])
    readme.append(["Purpose", "Validation data for reproducing Liu (2015) model against Ng et al. (2002)."])
    readme.append(["Recommended benchmark", "Use Ng_Table3 experimental Tc_out as the primary validation target."])
    readme.append(["Important note", "Liu_Table1 cases 4 and 5 list experiment values equal to Ng simulation values, not Ng experiment values."])
    readme.append(["Source PDFs", "references/"])
    readme.append(["Extracted text", "extracted_text/"])
    readme.append(["Page images", "figures/"])
    style_sheet(readme)

    ng = wb.create_sheet("Ng_Table3")
    add_table(
        ng,
        [
            "Case",
            "Ph_in_MPa",
            "Pc_in_MPa",
            "Mv_SLPM",
            "M_g_s_from_Liu",
            "Th_in_K",
            "Tc_in_K",
            "Tc_out_exp_K",
            "Tc_out_sim_Ng_K",
            "Rel_error_percent_Ng",
        ],
        ng_rows,
    )

    liu = wb.create_sheet("Liu_Table1")
    add_table(
        liu,
        [
            "Case",
            "Ph_in_MPa",
            "Pc_in_MPa",
            "M_g_s",
            "Th_in_K",
            "Tc_in_K",
            "Tc_out_exp_K_Liu",
            "Tc_out_sim_K_Liu",
            "Abs_rel_error_percent_Liu",
        ],
        liu_rows,
    )

    comparison_rows = []
    liu_by_case = {row[0]: row for row in liu_rows}
    for row in ng_rows:
        case = row[0]
        liu_row = liu_by_case[case]
        note = "Matches Ng experiment"
        if abs(row[7] - liu_row[6]) > 1e-9:
            note = "Mismatch: Liu experiment value equals/approaches Ng simulation value"
        comparison_rows.append(
            [
                case,
                row[7],
                row[8],
                liu_row[6],
                liu_row[7],
                liu_row[6] - row[7],
                note,
            ]
        )

    comp = wb.create_sheet("Comparison")
    add_table(
        comp,
        [
            "Case",
            "Ng_exp_Tc_out_K",
            "Ng_sim_Tc_out_K",
            "Liu_exp_Tc_out_K",
            "Liu_sim_Tc_out_K",
            "Liu_exp_minus_Ng_exp_K",
            "Note",
        ],
        comparison_rows,
    )

    geom = wb.create_sheet("Ng_Geometry")
    add_table(geom, ["Parameter", "Symbol", "Value", "Unit", "Source/Note"], geometry_rows)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT)
    print(OUT)


if __name__ == "__main__":
    main()
