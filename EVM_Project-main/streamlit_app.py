import pandas as pd
import streamlit as st
from io import BytesIO

st.set_page_config(page_title="EVM Performance Dashboard", page_icon="📈", layout="wide")
st.title("Earned Value Management")
st.caption("Upload an Excel schedule export to calculate project and activity-level EVM.")
uploaded=st.file_uploader("Upload project workbook (.xlsx)",type=["xlsx"])
if uploaded is None:
    if not st.checkbox("Use repository sample workbook",value=True):
        st.info("Upload an Excel workbook to begin."); st.stop()
    source=pd.read_excel("EVM_Project-main/msp_export.xlsx")
else:
    try: source=pd.read_excel(uploaded)
    except Exception as exc: st.error(f"Could not read workbook: {exc}"); st.stop()
st.subheader("Source preview")
st.dataframe(source.head(25),use_container_width=True)
def locate(*names):
    cols={str(c).strip().lower().replace(" ","_"):c for c in source.columns}
    return next((cols[n.lower().replace(" ","_")] for n in names if n.lower().replace(" ","_") in cols),None)
bcol=locate("Baseline Cost","Baseline_Cost")
acol=locate("Actual Cost","Actual_Cost")
pcol=locate("% Complete","Percent_Complete","%_Complete")
missing=[n for n,c in [("Baseline Cost",bcol),("Actual Cost",acol),("% Complete",pcol)] if c is None]
if missing:
    st.error("Missing required columns: "+", ".join(missing)); st.stop()
def num(s):
    return pd.to_numeric(s.astype(str).str.replace(r"[$,]","",regex=True).str.strip(),errors="coerce").fillna(0.0)
out=source.copy()
baseline,actual,progress=num(source[bcol]),num(source[acol]),num(source[pcol])
progress=progress.where(progress>1,progress*100).clip(0,100)
out["PV ($)"]=baseline; out["EV ($)"]=baseline*progress/100; out["AC ($)"]=actual
out["CV ($)"]=out["EV ($)"]-out["AC ($)"]; out["SV ($)"]=out["EV ($)"]-out["PV ($)"]
out["CPI"]=(out["EV ($)"]/out["AC ($)"].replace(0,float("nan"))).round(3)
out["SPI"]=(out["EV ($)"]/out["PV ($)"].replace(0,float("nan"))).round(3)
pv,ev,ac=float(out["PV ($)"].sum()),float(out["EV ($)"].sum()),float(out["AC ($)"].sum())
cpi=ev/ac if ac else None; spi=ev/pv if pv else None
st.subheader("Project performance")
c=st.columns(5)
c[0].metric("PV",f"$"+"{pv:,.0f}"); c[1].metric("EV",f"$"+"{ev:,.0f}")
c[2].metric("AC",f"$"+"{ac:,.0f}"); c[3].metric("CPI",f"{cpi:.3f}" if cpi is not None else "N/A")
c[4].metric("SPI",f"{spi:.3f}" if spi is not None else "N/A")
c=st.columns(2); c[0].metric("Cost Variance",f"$"+"{ev-ac:,.0f}"); c[1].metric("Schedule Variance",f"$"+"{ev-pv:,.0f}")
st.subheader("Calculated activity EVM")
st.dataframe(out,use_container_width=True)
buf=BytesIO()
with pd.ExcelWriter(buf,engine="openpyxl") as writer: out.to_excel(writer,index=False,sheet_name="EVM Data")
st.download_button("Download EVM results (.xlsx)",buf.getvalue(),"evm_processed_data.xlsx")
st.caption("CPI/SPI are N/A when the denominator is zero; undefined ratios are not assumed to equal 1.0.")
