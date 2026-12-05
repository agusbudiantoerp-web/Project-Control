"""COO Performance & Strategic Planning — strategy register and scorecard."""
from __future__ import annotations
from datetime import date
import sqlite3
import pandas as pd
import streamlit as st
from ai_project_control.access_control import require_access
from enterprise_intelligence.store import get_database_path
from enterprise_intelligence.strategy import (
    create_initiative, create_kpi, create_objective, list_initiatives,
    list_kpis, list_objectives, summarize_strategy,
)

st.set_page_config(page_title="COO Performance & Strategic Planning",page_icon="🎯",layout="wide")
require_access()
st.title("COO Performance & Strategic Planning")
st.caption("Corporate objectives, weighted KPI scorecards and strategic initiative delivery.")
st.info("Management decision-support only. KPI thresholds and weights are explicit management inputs; this page does not approve budgets or modify operational source records.")

objectives=list_objectives(); kpis=list_kpis(); initiatives=list_initiatives()
summary=summarize_strategy(objectives,kpis,initiatives,as_of=date.today())
metrics=st.columns(5)
metrics[0].metric("Strategic objectives",summary["objectives"])
metrics[1].metric("Weighted KPI attainment","—" if summary["weighted_kpi_attainment_pct"] is None else f'{summary["weighted_kpi_attainment_pct"]:.1f}%')
metrics[2].metric("KPIs off track",summary["off_track_kpis"])
metrics[3].metric("Initiatives overdue",summary["overdue_initiatives"])
metrics[4].metric("Blocked initiatives",summary["blocked_initiatives"])
tabs=st.tabs(["Strategy Register","KPI Scorecard","Strategic Initiatives","Governance"])

with tabs[0]:
    st.subheader("Strategic objectives")
    with st.form("create_strategic_objective"):
        c1,c2=st.columns(2); code=c1.text_input("Objective code",placeholder="STR-001")
        unit=c2.text_input("Business unit",placeholder="Mining / Construction / Corporate")
        pillar=st.selectbox("Strategic pillar",["Operational Excellence","Financial Performance","HSE & Sustainability","Commercial Growth","People & Organization","Digital Transformation"])
        title=st.text_input("Objective title"); description=st.text_area("Strategic intent / expected outcome")
        c3,c4=st.columns(2); owner=c3.text_input("Accountable executive / owner")
        status=c4.selectbox("Lifecycle status",["ACTIVE","PLANNED","ON_HOLD","COMPLETED"])
        c5,c6=st.columns(2); start=c5.date_input("Start date",value=date.today())
        end=c6.date_input("Target completion date",value=date(date.today().year,12,31))
        submitted=st.form_submit_button("Create strategic objective",type="primary")
    if submitted:
        try:
            oid=create_objective(objective_code=code,business_unit=unit,pillar=pillar,title=title,
                description=description,owner=owner,status=status,start_date=start.isoformat(),end_date=end.isoformat())
            st.success(f"Objective #{oid} created."); st.rerun()
        except (ValueError,sqlite3.IntegrityError) as exc:
            st.error(str(exc))
    if objectives:
        frame=pd.DataFrame([{"ID":r["id"],"Code":r["objective_code"],"Business unit":r["business_unit"],
            "Pillar":r["pillar"],"Objective":r["title"],"Owner":r["owner"],"Start":r["start_date"],
            "End":r["end_date"],"Status":r["status"]} for r in objectives])
        st.dataframe(frame,use_container_width=True,hide_index=True)
        st.download_button("Export strategy register CSV",frame.to_csv(index=False).encode("utf-8-sig"),"coo_strategic_objectives.csv","text/csv")

with tabs[1]:
    st.subheader("Record KPI measurement")
    if not objectives: st.warning("Create a strategic objective before recording its KPIs.")
    else:
        opts={f'{r["objective_code"]} — {r["title"]}':r["id"] for r in objectives}
        with st.form("create_strategic_kpi"):
            selected=st.selectbox("Linked strategic objective",list(opts)); name=st.text_input("KPI name")
            c1,c2=st.columns(2); target=c1.number_input("Target",min_value=0.000001,value=100.0)
            actual=c2.number_input("Actual",min_value=0.0,value=0.0)
            c3,c4=st.columns(2); weight=c3.number_input("Weight",min_value=0.000001,value=1.0)
            unit_name=c4.text_input("Unit",value="%")
            direction=st.selectbox("Performance direction",["HIGHER_IS_BETTER","LOWER_IS_BETTER"])
            c5,c6=st.columns(2); period_start=c5.date_input("KPI period start",value=date.today())
            period_end=c6.date_input("KPI period end",value=date.today())
            owner=st.text_input("KPI owner"); evidence=st.text_area("Evidence / source reference")
            submitted=st.form_submit_button("Save KPI measurement",type="primary")
        if submitted:
            try:
                kid=create_kpi(objective_id=opts[selected],kpi_name=name,period_start=period_start.isoformat(),
                    period_end=period_end.isoformat(),target_value=target,actual_value=actual,weight=weight,
                    owner=owner,unit=unit_name,direction=direction,evidence=evidence)
                st.success(f"KPI measurement #{kid} saved."); st.rerun()
            except ValueError as exc: st.error(str(exc))
    if kpis:
        frame=pd.DataFrame([{"Objective":r["objective_code"],"KPI":r["kpi_name"],
            "Period":f'{r["period_start"]} — {r["period_end"]}',"Target":r["target_value"],
            "Actual":r["actual_value"],"Unit":r["unit"],"Direction":r["direction"],
            "Weight":r["weight"],"Attainment %":round(r["attainment_pct"],2),
            "Status":r["performance_status"],"Owner":r["owner"],"Evidence":r["evidence"]}
            for r in summary["scored_kpis"]])
        st.dataframe(frame,use_container_width=True,hide_index=True)
        st.download_button("Export KPI scorecard CSV",frame.to_csv(index=False).encode("utf-8-sig"),"coo_strategic_kpi_scorecard.csv","text/csv")

with tabs[2]:
    st.subheader("Strategic initiative portfolio")
    if not objectives: st.warning("Create a strategic objective before adding initiatives.")
    else:
        opts={f'{r["objective_code"]} — {r["title"]}':r["id"] for r in objectives}
        with st.form("create_strategic_initiative"):
            selected=st.selectbox("Linked objective",list(opts)); title=st.text_input("Initiative / program")
            owner=st.text_input("Initiative owner"); due=st.date_input("Due date",value=date.today())
            c1,c2=st.columns(2); progress=c1.number_input("Progress (%)",min_value=0.0,max_value=100.0,value=0.0)
            status=c2.selectbox("Status",["PLANNED","IN_PROGRESS","BLOCKED","COMPLETED"])
            c3,c4=st.columns(2); budget=c3.number_input("Optional budget",min_value=0.0,value=0.0)
            currency=c4.selectbox("Budget currency",["","IDR","USD","AUD","SGD","EUR"])
            notes=st.text_area("Dependencies / expected benefit / notes")
            submitted=st.form_submit_button("Create initiative")
        if submitted:
            try:
                iid=create_initiative(objective_id=opts[selected],title=title,owner=owner,due_date=due.isoformat(),
                    progress_pct=progress,status=status,budget_value=budget if currency else None,currency=currency,notes=notes)
                st.success(f"Initiative #{iid} created."); st.rerun()
            except ValueError as exc: st.error(str(exc))
    if initiatives:
        frame=pd.DataFrame([{"Objective":r["objective_code"],"Initiative":r["title"],"Owner":r["owner"],
            "Due":r["due_date"],"Progress %":r["progress_pct"],"Status":r["status"],
            "Budget":r["budget_value"],"Currency":r["currency"],"Notes":r["notes"]} for r in initiatives])
        st.dataframe(frame,use_container_width=True,hide_index=True)
        st.download_button("Export initiatives CSV",frame.to_csv(index=False).encode("utf-8-sig"),"coo_strategic_initiatives.csv","text/csv")

with tabs[3]:
    st.subheader("Strategic performance governance")
    st.markdown("- **ON_TRACK:** KPI attainment at or above 100%.\n- **AT_RISK:** KPI attainment from 80% to below 100%.\n- **OFF_TRACK:** KPI attainment below 80%.\n- Attainment is capped at 200% for weighted portfolio scoring.\n- Lower-is-better KPIs use target divided by actual; zero actual is treated as full capped attainment.\n- Budget values are displayed with their declared currency and are never summed across currencies.\n- KPI reporting periods and evidence must be reviewed before executive decisions.")
    if summary["overdue_initiative_rows"]:
        st.warning(f'{summary["overdue_initiatives"]} initiative(s) are overdue as of {date.today().isoformat()}.')
        st.dataframe(pd.DataFrame(summary["overdue_initiative_rows"]),use_container_width=True,hide_index=True)
    st.caption("Weights and status bands are management policy settings, not externally certified benchmarks.")
st.caption(f"Isolated strategy data store: {get_database_path()}")
