from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook, load_workbook


SOURCE_FILE = Path(r"D:\codex HX2\Stable_HX2.xlsx")
OUT_FILE = Path(__file__).resolve().parents[1] / "data" / "user_hx2_A2_A40_cases.xlsx"


def main() -> None:
    source = load_workbook(SOURCE_FILE, data_only=True)
    ws = source["HX2"]
    headers = [cell.value for cell in ws[1]]
    rows = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        group = str(row[0])
        if not group.startswith("A"):
            continue
        index = int(group[1:])
        if 2 <= index <= 40:
            rows.append(row)

    wb = Workbook()
    out = wb.active
    out.title = "HX2_A2_A40_raw"
    out.append(headers)
    for row in rows:
        out.append(row)

    normalized = wb.create_sheet("HX2_A2_A40_normalized")
    normalized.append(
        [
            "case",
            "m_dot_mg_s",
            "m_dot_kg_s",
            "ph_in_bar",
            "ph_out_bar_assumed",
            "pc_in_bar",
            "pc_out_bar",
            "th_in_k",
            "th_out_k",
            "tc_in_k",
            "tc_out_k",
            "fluid",
            "pressure_drop_assumption",
            "note",
        ]
    )
    idx = {name: i for i, name in enumerate(headers)}
    for row in rows:
        m_mg_s = float(row[idx["流量"]])
        normalized.append(
            [
                row[idx["组别"]],
                m_mg_s,
                m_mg_s * 1.0e-6,
                float(row[idx["高压进口压力"]]),
                float(row[idx["高压出口压力"]]),
                float(row[idx["低压进口压力"]]),
                float(row[idx["低压出口压力"]]),
                float(row[idx["高压进口温度"]]),
                float(row[idx["高压出口温度"]]),
                float(row[idx["低压进口温度"]]),
                float(row[idx["低压出口温度"]]),
                "Helium",
                "Experimental HX pressure drop is not resolved; imported pressures are measured pressure levels. The model will still calculate pressure drops.",
                "Imported from Stable_HX2.xlsx HX2 sheet; only A2-A40 retained.",
            ]
        )

    summary = wb.create_sheet("README")
    summary.append(["Item", "Value"])
    summary.append(["source_file", str(SOURCE_FILE)])
    summary.append(["source_sheet", "HX2"])
    summary.append(["included_groups", "A2-A40"])
    summary.append(["flow_unit_source", "mg/s"])
    summary.append(["pressure_unit_source", "bar"])
    summary.append(["temperature_unit_source", "K"])
    summary.append(["fluid", "Helium"])
    summary.append(["pressure_drop_assumption", "Experiment does not resolve HX pressure drops; imported pressures are treated as measured pressure levels. The model will still calculate pressure drops."])
    summary.append(["cooling_load_note", "For this recuperator stage, heat duty can be calculated from helium enthalpy change if both stream inlet/outlet states are measured."])

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT_FILE)
    print(f"Wrote {OUT_FILE}")
    print(f"Imported {len(rows)} cases")


if __name__ == "__main__":
    main()
