from pathlib import Path
import sys
import pandas as pd
import streamlit as st

APP_DIR=Path(__file__).resolve().parent
sys.path.insert(0,str(APP_DIR))
import pmcontrols as pm

st.set_page_config(page_title="PM Controls Workbench",page_icon="🧮",layout="wide")
st.title("PM Controls Workbench")
st.caption("Critical Path Method, PERT schedule-risk simulation and Earned Value Management.")
mode=st.sidebar.selectbox("Analysis",["Critical Path (CPM)","PERT + Monte Carlo","Earned Value (EVM)"])
if mode!="Earned Value (EVM)":
    if mode=="Critical Path (CPM)":
        sample=pd.DataFrame([{"id":"A","predecessors":"","duration":2},{"id":"B","predecessors":"","duration":3},{"id":"C","predecessors":"A","duration":2},{"id":"D","predecessors":"B","duration":4},{"id":"E","predecessors":"C","duration":4},{"id":"F","predecessors":"C","duration":3},{"id":"G","predecessors":"D;E","duration":5},{"id":"H","predecessors":"F;G","duration":2}])
    else:
        sample=pd.DataFrame([{"id":"A","predecessors":"","a":1,"m":2,"b":4},{"id":"B","predecessors":"A","a":2,"m":3,"b":7},{"id":"C","predecessors":"A","a":1,"m":2,"b":5},{"id":"D","predecessors":"B;C","a":2,"m":4,"b":8}])
    upload=st.file_uploader("Upload activity CSV (optional)",type=["csv"])
    if upload:
        try: sample=pd.read_csv(upload)
        except Exception as exc: st.error(f"CSV read failed: {exc}"); st.stop()
    edited=st.data_editor(sample,num_rows="dynamic",use_container_width=True)
    if st.button("Run analysis",type="primary"):
        activities=[]
        for row in edited.to_dict("records"):
            item=dict(row); item["id"]=str(item["id"]).strip()
            raw=item.get("predecessors","")
            item["predecessors"]=[p.strip() for p in str(raw or "").replace(",", ";").split(";") if p.strip()]
            activities.append(item)
        try:
            result=pm.cpm(activities) if mode=="Critical Path (CPM)" else pm.pert(activities)
            st.write(result.summary()); st.json(result.stats)
            st.dataframe(result.table,use_container_width=True)
            st.download_button("Download results CSV",result.table.to_csv(index=False),"pmcontrols_results.csv")
        except Exception as exc: st.error(f"Analysis failed: {exc}")
else:
    st.info("Baseline-aware EVM requires a PMB JSON exported by pmcontrols.plan(...).")
    pmb=st.file_uploader("Performance Measurement Baseline (.json)",type=["json"])
    c=st.columns(3); ev=c[0].number_input("Earned Value",min_value=0.0,value=30000.0)
    ac=c[1].number_input("Actual Cost",min_value=0.0,value=35000.0)
    at=c[2].number_input("Actual period",min_value=0.0,value=4.0)
    if st.button("Calculate EVM",type="primary"):
        if not pmb: st.warning("Upload a PMB JSON first.")
        else:
            try:
                import tempfile
                with tempfile.NamedTemporaryFile(suffix=".json") as tmp:
                    tmp.write(pmb.getvalue()); tmp.flush()
                    result=pm.evm(tmp.name,ev=ev,ac=ac,at=at)
                st.write(result.summary()); st.json(result.stats); st.dataframe(result.table,use_container_width=True)
            except Exception as exc: st.error(f"EVM calculation failed: {exc}")
