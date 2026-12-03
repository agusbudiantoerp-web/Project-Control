"""Command-line EVM workbook processor.

Input columns required: Baseline Cost, Actual Cost and % Complete.
Undefined CPI/SPI values are written as blank Excel cells, never assumed to be 1.0.
"""
from pathlib import Path
import openpyxl

BASE_DIR = Path(__file__).resolve().parent
file_path = BASE_DIR / "msp_export.xlsx"
output_path = BASE_DIR / "evm_processed_data.xlsx"

if not file_path.exists():
    raise FileNotFoundError(f"Could not find input workbook: {file_path}")

wb = openpyxl.load_workbook(file_path, data_only=True)
sheet = wb.active
headers = [cell.value for cell in sheet[1]]

def get_col_idx(*names):
    normalized = {str(value).strip().lower().replace(" ", "_"): i for i, value in enumerate(headers) if value is not None}
    return next((normalized[name.lower().replace(" ", "_")] for name in names if name.lower().replace(" ", "_") in normalized), None)

id_idx = get_col_idx("ID", "id")
baseline_idx = get_col_idx("Baseline Cost", "Baseline_Cost")
actual_idx = get_col_idx("Actual Cost", "Actual_Cost")
progress_idx = get_col_idx("% Complete", "Percent_Complete", "%_Complete")
missing = [name for name, idx in [("Baseline Cost", baseline_idx), ("Actual Cost", actual_idx), ("% Complete", progress_idx)] if idx is None]
if missing:
    raise ValueError("Missing required columns: " + ", ".join(missing))

def parse_number(value):
    if value is None:
        return None
    try:
        return float(str(value).replace("$", "").replace(",", "").strip())
    except (TypeError, ValueError):
        return None

clean_headers = [h for h in headers if h not in ["PV", "EV", "AC", "CV", "SV", "CPI", "SPI", "PV ($)", "EV ($)", "AC ($)", "CV ($)", "SV ($)"]]
new_headers = clean_headers + ["PV", "EV", "AC", "CV", "SV", "CPI", "SPI"]
rows = [new_headers]
for row in sheet.iter_rows(min_row=2, values_only=True):
    if id_idx is not None and row[id_idx] is None:
        continue
    baseline = parse_number(row[baseline_idx])
    actual = parse_number(row[actual_idx])
    progress = parse_number(row[progress_idx])
    if baseline is None or actual is None or progress is None:
        raise ValueError(f"Invalid numeric input in task row {len(rows) + 1}; correct the workbook before processing.")
    if 0 <= progress <= 1:
        progress *= 100
    progress = min(100.0, max(0.0, progress))
    pv = baseline
    ev = baseline * progress / 100.0
    ac = actual
    cv = ev - ac
    sv = ev - pv
    cpi = round(ev / ac, 3) if ac != 0 else None
    spi = round(ev / pv, 3) if pv != 0 else None
    original = [row[headers.index(h)] for h in clean_headers]
    rows.append(original + [pv, ev, ac, cv, sv, cpi, spi])

out_wb = openpyxl.Workbook()
out_sheet = out_wb.active
out_sheet.title = "EVM Data"
for values in rows:
    out_sheet.append(values)
out_wb.save(output_path)
print(f"EVM processing completed: {len(rows) - 1} activities -> {output_path}")
