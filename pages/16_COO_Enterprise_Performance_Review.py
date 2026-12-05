"""COO Enterprise Performance Review & Board Pack — read-only integration."""
from __future__ import annotations
from datetime import date
import pandas as pd
import streamlit as st

from ai_project_control.access_control import require_access
from enterprise_intelligence.actions import list_actions
from enterprise_intelligence.finance import list_financial_records
from enterprise_intelligence.review import build_enterprise_review
from enterprise_intelligence.store import get_database_path,list_records
from enterprise_intelligence.strategy import list_initiatives,list_kpis,list_objectives

st.set_page_config(page_title="COO Enterprise Performance Review",page_icon="📊",layout="wide")
require_access()
st.title("COO Enterprise Performance Review & Board Pack")
st.caption("Consolidated, read-only management review across operations, finance, strategy, corrective actions and executive escalations.")
st.info("This is a management review layer over existing Enterprise Intelligence registers. It does not write to source records, approve transactions, alter project baselines or replace statutory financial reporting.")

ops=list_records(); finance=list_financial_records(); actions=list_actions()
projects=sorted({str(r.get("project_id") or "").strip() for r in ops+finance+actions if str(r.get("project_id") or "").strip()})
scope_options=["ALL"]+projects
scope=st.selectbox("Project scope",scope_options)
if scope!="ALL":
    ops=[r for r in ops if r.get("project_id")==scope]
    finance=[r for r in finance if r.get("project_id")==scope]
    actions=[r for r in actions if r.get("project_id")==scope]

dates=[]
for row in ops+finance:
    try: dates.append(date.fromisoformat(str(row.get("record_date",""))))
    except ValueError: pass
if dates:
    low,high=min(dates),max(dates)
else:
    low,high=date.today(),date.today()
c1,c2=st.columns(2)
period_start=c1.date_input("Review period — start",value=low,min_value=low,max_value=high)
period_end=c2.date_input("Review period — end",value=high,min_value=low,max_value=high)
if period_start>period_end:
    st.error("Start date must not be after end date."); st.stop()

objectives=list_objectives(); kpis=list_kpis(); initiatives=list_initiatives()
review=build_enterprise_review(operational_records=ops,financial_records=finance,
    objectives=objectives,kpis=kpis,initiatives=initiatives,actions=actions,
    start_date=period_start,end_date=period_end,as_of=period_end)
st.caption(f"Scope: {scope} · Period: {period_start.isoformat()} to {period_end.isoformat()} · As of: {period_end.isoformat()}")

st.subheader("Executive attention")
m=st.columns(5)
m[0].metric("Management attention items",review["management_attention_count"])
m[1].metric("Critical escalations",review["escalations"]["critical"])
m[2].metric("High escalations",review["escalations"]["high"])
m[3].metric("Off-track strategic KPIs",review["strategy"]["off_track_kpis"])
m[4].metric("Overdue / blocked actions",review["actions"]["overdue"]+review["actions"]["blocked"])

st.subheader("Enterprise engine coverage")
coverage=pd.DataFrame([{"Management domain":label,"Data available": "Available" if available else "No records in period"}
 for label,available in review["coverage"].items()])
st.dataframe(coverage,use_container_width=True,hide_index=True)
st.caption("Missing records indicate unavailable evidence, not zero performance or proof of compliance.")

tabs=st.tabs(["Operations & HSE","Financial Performance","Strategy & Delivery","Actions & Decisions"])
with tabs[0]:
    op=review["operational"]
    st.subheader("Operating performance")
    cols=st.columns(4)
    for col,label,key in zip(cols,["Production attainment","Equipment utilization","Procurement fulfillment","Vendor on-time delivery"],
      ["production_attainment_pct","equipment_utilization_pct","procurement_fulfillment_pct","vendor_on_time_pct"]):
        value=op[key]; col.metric(label,"Not assessed" if value is None else f"{value:,.1f}%")
    cols=st.columns(4)
    cols[0].metric("Safety incidents",f'{op["safety_incidents"]:,.0f}')
    cols[1].metric("Inspection closure","Not assessed" if op["inspection_closure_pct"] is None else f'{op["inspection_closure_pct"]:,.1f}%')
    cols[2].metric("Environmental non-compliance",f'{op["environmental_non_compliance"]:,.0f}')
    cols[3].metric("Operational exceptions",op["risk_count"])
    if op["risks"]:
        risk=pd.DataFrame([{"Reason":r["risk_reason"],"Project":r.get("project_id"),"Domain":r.get("domain"),
          "Item":r.get("item"),"Owner":r.get("owner"),"Due date":r.get("due_date")} for r in op["risks"]])
        st.dataframe(risk,use_container_width=True,hide_index=True)
        st.download_button("Export operating exceptions",risk.to_csv(index=False).encode("utf-8-sig"),"coo_review_operating_exceptions.csv","text/csv")
    else: st.info("No operational exception records were identified in this period.")
with tabs[1]:
    fin=review["financial"]
    st.subheader("Project & business financial performance")
    st.caption("All amounts remain separated by currency. No implicit FX conversion or cross-currency consolidation.")
    if fin["by_currency"]:
        frame=pd.DataFrame(fin["budget_cost_variance_by_currency"])
        st.dataframe(frame,use_container_width=True,hide_index=True)
        st.download_button("Export financial review",frame.to_csv(index=False).encode("utf-8-sig"),"coo_review_financial_by_currency.csv","text/csv")
        cash=[r for r in review["financial"]["by_currency"] if r["currency"]]
        st.caption("Cash flow and contract values are distinct from revenue; inspect the financial register for detailed records.")
    else: st.info("No financial records were recorded in the selected period.")
with tabs[2]:
    strat=review["strategy"]
    st.subheader("Strategic execution")
    a,b,c,d=st.columns(4)
    a.metric("Objectives",strat["objectives"]); b.metric("Weighted KPI attainment","Not assessed" if strat["weighted_kpi_attainment_pct"] is None else f'{strat["weighted_kpi_attainment_pct"]:.1f}%')
    c.metric("At-risk KPIs",strat["at_risk_kpis"]); d.metric("Off-track KPIs",strat["off_track_kpis"])
    a,b,c=st.columns(3); a.metric("Initiatives",strat["initiatives"]); b.metric("Overdue initiatives",strat["overdue_initiatives"]); c.metric("Blocked initiatives",strat["blocked_initiatives"])
    if strat["scored_kpis"]:
        kpi=pd.DataFrame([{"Objective":r.get("objective_code"),"KPI":r.get("kpi_name"),"Attainment %":round(r["attainment_pct"],2),
          "Status":r["performance_status"],"Owner":r.get("owner"),"Period end":r.get("period_end")} for r in strat["scored_kpis"]])
        st.dataframe(kpi,use_container_width=True,hide_index=True)
        st.download_button("Export strategic scorecard",kpi.to_csv(index=False).encode("utf-8-sig"),"coo_review_strategy_scorecard.csv","text/csv")
    else: st.info("No KPI measurements overlap the selected review period.")
    if strat["overdue_initiative_rows"]:
        st.dataframe(pd.DataFrame(strat["overdue_initiative_rows"]),use_container_width=True,hide_index=True)
with tabs[3]:
    st.subheader("Management action health")
    a,b,c=st.columns(3); a.metric("Active actions",review["actions"]["active"]); b.metric("Overdue actions",review["actions"]["overdue"]); c.metric("Blocked actions",review["actions"]["blocked"])
    if review["decision_queue"]:
        queue=pd.DataFrame([{"Level":r["escalation_level"],"Project":r["project_id"],"Type":r["item_type"],
          "Decision item":r["title"],"Trigger":r["trigger"],"Owner":r["owner"],"Due":r["due_date"],
          "Action ID":r["action_id"],"Recommended management decision":r["recommended_decision"]} for r in review["decision_queue"]])
        st.dataframe(queue,use_container_width=True,hide_index=True)
        st.download_button("Export executive decision queue",queue.to_csv(index=False).encode("utf-8-sig"),"coo_review_decision_queue.csv","text/csv")
    else: st.success("No escalation trigger was identified in the selected review period.")

st.subheader("Executive review notes")
st.markdown("- Review high and critical escalations first, then off-track KPIs and overdue initiatives.\n- Confirm each reported figure against its originating register and approved source evidence.\n- Missing data is not interpreted as zero, compliant or on target.\n- Strategic objectives and initiatives are portfolio-wide; operational and financial records follow the selected project scope.")
st.caption(f"Read-only integration · Enterprise Intelligence database: {get_database_path()} · No source record is modified.")
