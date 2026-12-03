from io import BytesIO
from pathlib import Path
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "EVM_Project-main" / "msp_export.xlsx"

st.set_page_config(page_title="EVM Performance Dashboard", page_icon="📈", layout="wide")
st.title("Earned Value Management")
st.caption("Standalone EVM analysis for Microsoft Project / Excel schedule exports.")

uploaded = st.file_uploader("Upload project workbook (.xlsx)", type=["xlsx"])
if uploaded is None:
    use_sample = st.checkbox("Use repository sample workbook", value=True)
    if not use_sample:
        st.info("Upload an Excel workbook to begin.")
        st.stop()
    try:
        source = pd.read_excel(SAMPLE)
        st.caption("Current source: repository sample workbook")
    except Exception as exc:
        st.error(f"Sample workbook could not be opened: {exc}")
        st.stop()
else:
    try:
        source = pd.read_excel(uploaded)
    except Exception as exc:
        st.error(f"Could not read workbook: {exc}")
        st.stop()

if source.empty:
    st.error("Workbook has no data rows.")
    st.stop()

def locate(*names):
    columns = {str(c).strip().lower().replace(" ", "_"): c for c in source.columns}
    return next((columns[n.lower().replace(" ", "_")] for n in names if n.lower().replace(" ", "_") in columns), None)

baseline_col = locate("Baseline Cost", "Baseline_Cost")
actual_col = locate("Actual Cost", "Actual_Cost")
progress_col = locate("% Complete", "Percent_Complete", "%_Complete")
missing = [name for name, col in [("Baseline Cost", baseline_col), ("Actual Cost", actual_col), ("% Complete", progress_col)] if col is None]
if missing:
    st.error("Missing required columns: " + ", ".join(missing))
    st.write("Available columns:", list(source.columns))
    st.stop()

def numeric(series):
    cleaned = series.astype(str).str.replace(r"[$,]", "", regex=True).str.strip()
    parsed = pd.to_numeric(cleaned, errors="coerce")
    return parsed

baseline = numeric(source[baseline_col])
actual = numeric(source[actual_col])
progress_raw = numeric(source[progress_col])
bad_baseline = int(baseline.isna().sum())
bad_actual = int(actual.isna().sum())
bad_progress = int(progress_raw.isna().sum())
baseline = baseline.fillna(0.0)
actual = actual.fillna(0.0)
# Support both decimal fractions (0–1) and percentage values (0–100).
progress = progress_raw.fillna(0.0)
if progress.max() <= 1.0:
    progress = progress * 100.0
progress = progress.clip(0.0, 100.0)

result = source.copy()
result["PV"] = baseline
result["EV"] = baseline * progress / 100.0
result["AC"] = actual
result["CV"] = result["EV"] - result["AC"]
result["SV"] = result["EV"] - result["PV"]
result["CPI"] = (result["EV"] / result["AC"].replace(0, float("nan"))).round(3)
result["SPI"] = (result["EV"] / result["PV"].replace(0, float("nan"))).round(3)

pv, ev, ac = float(result["PV"].sum()), float(result["EV"].sum()), float(result["AC"].sum())
cpi = ev / ac if ac > 0 else None
spi = ev / pv if pv > 0 else None
cv, sv = ev - ac, ev - pv

st.subheader("Project performance")
k = st.columns(5)
k[0].metric("Planned Value (PV)", f"{pv:,.2f}")
k[1].metric("Earned Value (EV)", f"{ev:,.2f}")
k[2].metric("Actual Cost (AC)", f"{ac:,.2f}")
k[3].metric("Cost Performance (CPI)", f"{cpi:.3f}" if cpi is not None else "N/A")
k[4].metric("Schedule Performance (SPI)", f"{spi:.3f}" if spi is not None else "N/A")
v = st.columns(2)
v[0].metric("Cost Variance (CV)", f"{cv:,.2f}")
v[1].metric("Schedule Variance (SV)", f"{sv:,.2f}")

if bad_baseline or bad_actual or bad_progress:
    st.warning(f"Data quality: {bad_baseline} invalid Baseline Cost, {bad_actual} invalid Actual Cost, {bad_progress} invalid % Complete values. Invalid cells are treated as zero for this analysis; correct the source before using the result.")
if (progress_raw.fillna(0) < 0).any() or (progress_raw.fillna(0) > 100).any():
    st.info("Progress values outside the 0–100% range were clipped. Review the source progress column.")

st.subheader("Project cost performance")
chart = pd.DataFrame({"Metric": ["PV", "EV", "AC"], "Value": [pv, ev, ac]}).set_index("Metric")
st.bar_chart(chart)
st.caption("CPI = EV / AC; SPI = EV / PV. Undefined ratios are displayed as N/A when their denominator is zero.")

with st.expander("Source workbook preview"):
    st.dataframe(source.head(50), use_container_width=True, hide_index=True)
st.subheader("Activity-level EVM")
st.dataframe(result, use_container_width=True, hide_index=True)

buffer = BytesIO()
with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
    result.to_excel(writer, index=False, sheet_name="EVM Data")
    pd.DataFrame([{"PV": pv, "EV": ev, "AC": ac, "CV": cv, "SV": sv, "CPI": cpi, "SPI": spi}]).to_excel(writer, index=False, sheet_name="Project Summary")
st.download_button("Download EVM results (.xlsx)", buffer.getvalue(), "evm_processed_data.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
