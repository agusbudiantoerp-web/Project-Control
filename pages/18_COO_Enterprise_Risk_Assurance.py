"""COO Enterprise Risk & Assurance — isolated register and review history."""
from datetime import date
import pandas as pd
import streamlit as st
from ai_project_control.access_control import require_access
from enterprise_intelligence.risk import (CATEGORIES, RESPONSES, STATUSES, add_risk_review,
    create_risk, list_risk_reviews, list_risks, update_risk)
from enterprise_intelligence.store import get_database_path

st.set_page_config(page_title="COO Enterprise Risk & Assurance",page_icon="🛡️",layout="wide")
require_access()
st.title("COO Enterprise Risk & Assurance")
st.caption("Enterprise risk register, treatment ownership, scoring and evidence-based review history.")
st.info("Risk scoring is a management screening tool, not a statutory risk assessment or independent assurance opinion. This module does not alter operational source records.")
risks=list_risks()
projects=sorted({r["project_id"] for r in risks if r["project_id"]})
scope=st.selectbox("Project scope",["ALL"]+projects)
visible=[r for r in risks if scope=="ALL" or r["project_id"]==scope]
critical=sum(r["risk_level"]=="CRITICAL" for r in visible)
high=sum(r["risk_level"]=="HIGH" for r in visible)
a,b,c,d=st.columns(4)
a.metric("Risks registered",len(visible)); b.metric("Critical",critical); c.metric("High",high)
d.metric("Treating / identified",sum(r["status"] in {"TREATING","IDENTIFIED"} for r in visible))
st.subheader("Risk register")
if visible:
    table=pd.DataFrame([{**r,"risk_score":r["risk_score"]} for r in visible])
    st.dataframe(table,use_container_width=True,hide_index=True)
    st.download_button("Export risk register",table.to_csv(index=False).encode("utf-8-sig"),"coo_enterprise_risk_register.csv","text/csv")
else: st.info("No risk records yet. Register an initial risk below.")
with st.expander("Register a new enterprise risk",expanded=not bool(visible)):
    with st.form("create_risk"):
        x1,x2=st.columns(2)
        code=x1.text_input("Risk code"); unit=x2.text_input("Business unit")
        category=x1.selectbox("Category",sorted(CATEGORIES)); title=x2.text_input("Risk title")
        project=x1.text_input("Project ID (optional)"); owner=x2.text_input("Accountable owner")
        cause=x1.text_area("Risk cause"); consequence=x2.text_area("Potential consequence")
        likelihood=x1.selectbox("Likelihood (1–5)",[1,2,3,4,5],index=2)
        impact=x2.selectbox("Impact (1–5)",[1,2,3,4,5],index=2)
        response=x1.selectbox("Response",sorted(RESPONSES),index=1)
        status=x2.selectbox("Status",sorted(STATUSES))
        due=st.date_input("Treatment due date",value=date.today())
        treatment=st.text_area("Treatment / mitigation plan")
        submitted=st.form_submit_button("Save risk")
        if submitted:
            try:
                create_risk(risk_code=code,business_unit=unit,category=category,title=title,owner=owner,
                    likelihood=likelihood,impact=impact,due_date=due.isoformat(),project_id=project,
                    cause=cause,consequence=consequence,response=response,status=status,treatment_plan=treatment)
                st.success("Risk registered."); st.rerun()
            except (ValueError,Exception) as exc: st.error(f"Could not save risk: {exc}")
if visible:
    st.subheader("Update treatment and status")
    labels={f'{r["risk_code"]} — {r["title"]}':r for r in visible}
    selected=st.selectbox("Select risk",list(labels))
    current=labels[selected]
    with st.form("update_risk"):
        owner=st.text_input("Accountable owner",value=current["owner"])
        response=st.selectbox("Response",sorted(RESPONSES),index=sorted(RESPONSES).index(current["response"]))
        status=st.selectbox("Status",sorted(STATUSES),index=sorted(STATUSES).index(current["status"]))
        due=st.date_input("Treatment due date",value=date.fromisoformat(current["due_date"]))
        plan=st.text_area("Treatment plan",value=current["treatment_plan"])
        if st.form_submit_button("Update risk"):
            try:
                update_risk(current["id"],owner=owner,response=response,status=status,due_date=due.isoformat(),treatment_plan=plan)
                st.success("Risk updated."); st.rerun()
            except Exception as exc: st.error(f"Could not update risk: {exc}")
    st.subheader("Periodic risk review")
    with st.form("risk_review"):
        reviewer=st.text_input("Reviewer")
        review_date=st.date_input("Review date",value=date.today())
        x1,x2=st.columns(2)
        likelihood=x1.selectbox("Current likelihood (1–5)",[1,2,3,4,5],index=current["likelihood"]-1)
        impact=x2.selectbox("Current impact (1–5)",[1,2,3,4,5],index=current["impact"]-1)
        effectiveness=st.selectbox("Control effectiveness",["NOT_ASSESSED","EFFECTIVE","PARTIAL","INEFFECTIVE"])
        evidence=st.text_input("Evidence reference"); notes=st.text_area("Review notes")
        if st.form_submit_button("Record review"):
            try:
                add_risk_review(risk_id=current["id"],review_date=review_date.isoformat(),reviewer=reviewer,
                    likelihood=likelihood,impact=impact,control_effectiveness=effectiveness,evidence=evidence,notes=notes)
                update_risk(current["id"],likelihood=likelihood,impact=impact)
                st.success("Risk review recorded."); st.rerun()
            except Exception as exc: st.error(f"Could not record review: {exc}")
    history=list_risk_reviews(current["id"])
    st.subheader("Review history")
    if history: st.dataframe(pd.DataFrame(history),use_container_width=True,hide_index=True)
    else: st.caption("No reviews recorded for this risk.")
st.markdown("""
**Scoring guide:** 1–4 LOW · 5–11 MEDIUM · 12–19 HIGH · 20–25 CRITICAL.
Likelihood and impact are both rated from 1 to 5. Risk acceptance remains a management decision and should be supported by documented rationale and delegated authority.
""")
st.caption(f"Read-only source integration · Enterprise Intelligence database: {get_database_path()}")
