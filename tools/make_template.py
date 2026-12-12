"""Writes data/template.xlsx: the five sheets with their header rows and no data rows (C2).

    python tools/make_template.py

The headers come from api/columns.py, so renaming a column there renames it here.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from openpyxl import Workbook  # noqa: E402
from openpyxl.styles import Font  # noqa: E402

from api.columns import SHEETS  # noqa: E402

NOTES = {
    "Inventory": "One row per site and chip. gpus_per_machine is usually 8.",
    "Commitments": "GPUs already sold. Dates as 2027-01-19; end is the last day used.",
    "Arrivals": "Machines that are coming. count is GPUs; date is when they can be sold.",
    "Deals": "Deals in progress. brought_by is a partner's name or a seller's name. weeks is the length in periods. chance is 0 to 1.",
    "Partners": "chips_allowed like 'H100, L40S'. max_gpus is one number, or one per chip.",
}


def main() -> None:
    wb = Workbook()
    wb.remove(wb.active)
    for name, cols in SHEETS.items():
        ws = wb.create_sheet(name)
        ws.append(cols)
        for cell in ws[1]:
            cell.font = Font(bold=True)
            ws.column_dimensions[cell.column_letter].width = max(14, len(cell.value) + 4)
        ws.cell(row=1, column=len(cols) + 2, value=NOTES[name]).font = Font(italic=True, color="666666")
    out = ROOT / "data" / "template.xlsx"
    wb.save(out)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
