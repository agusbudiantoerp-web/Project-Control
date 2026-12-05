"""COO Financial & Business Performance Intelligence."""
from __future__ import annotations
from datetime import date
import pandas as pd
import streamlit as st
from ai_project_control.access_control import require_access
from enterprise_intelligence.store import get_database_path
from enterprise_intelligence.finance import RECORD_TYPES,build_financial_snapshot,build_monthly_cashflow,create_financial_record,list_financial_records

st.set_page_config(page_title="COO Financial & Business Intelligence",page_icon="💹",layout="wide")
require_access()
st.title("COO Financial & Business Performance Intelligence")
st.caption("Project profitability, business-unit performance, contract values, cost control and cash-flow visibility.")
st.warning("Decision-support register. Manually supplied data must be reconciled to approved finance, ERP, bank and contract records. No live integration or automatic approval is performed.")
tabs=st.tabs(["Executive Financial Overview","Financial Data Register","Project & Business Unit","Cash Flow & Governance"])
with tabs[1]:
    st.subheader("Add a financial performance record")
    with st.form("coo_financial_record_form"):
        c1,c2,c3=st.columns(3); record_date=c1.date_input("Record / reporting date",value=date.today())
        project_id=c2.text_input("Project ID",placeholder="PRJ-001"); business_unit=c3.text_input("Business unit",placeholder="Mining / Construction")
        c4,c5,c6=st.columns(3); record_type=c4.selectbox("Record type",sorted(RECORD_TYPES))
        category=c5.text_input("Category",placeholder="Fuel / Plant hire / Certified revenue")
        currency=c6.selectbox("Currency",["IDR","USD","AUD","SGD","EUR","SAR","AED"])
        c7,c8,c9=st.columns(3); budget=c7.number_input("Budget amount",min_value=0.0,value=0.0)
        actual=c8.number_input("Actual amount",min_value=0.0,value=0.0); forecast=c9.number_input("Forecast amount",min_value=0.0,value=0.0)
        period_type=st.selectbox("Reporting period",["MONTHLY","QUARTERLY","ANNUAL","AD_HOC"])
        description=st.text_area("Description / business context")
        c10,c11=st.columns(2); source=c10.text_input("Source reference",placeholder="Invoice / contract / ledger")
        owner=c11.text_input("Responsible owner")
        submitted=st.form_submit_button("Save financial record",type="primary")
    if submitted:
        try:
            rid=create_financial_record(record_date=record_date.isoformat(),project_id=project_id,business_unit=business_unit,
                record_type=record_type,category=category,currency=currency,budget_amount=budget,actual_amount=actual,
                forecast_amount=forecast,period_type=period_type,description=description,source_reference=source,owner=owner)
            st.success(f"Financial record #{rid} saved."); st.rerun()
        except ValueError as exc: st.error(str(exc))
records=list_financial_records(); snapshot=build_financial_snapshot(records)
with tabs[0]:
    st.subheader("Portfolio financial overview")
    st.caption("All amounts remain in their original currency. No exchange rate or consolidated equivalent is assumed.")
    a,b,c=st.columns(3); a.metric("Financial records",snapshot["record_count"])
    b.metric("Currencies represented",len(snapshot["currencies"])); c.metric("Projects represented",len({r["project_id"] for r in records}))
    if snapshot["by_currency"]:
        frame=pd.DataFrame(snapshot["budget_cost_variance_by_currency"])
        st.dataframe(frame,use_container_width=True,hide_index=True)
        st.download_button("Export currency financial summary CSV",frame.to_csv(index=False).encode("utf-8-sig"),"coo_financial_summary_by_currency.csv","text/csv")
    else: st.info("No financial records yet. Add validated records in the Financial Data Register tab.")
    st.markdown("**Definitions**")
    st.markdown("- Gross margin = recorded revenue actual less recorded cost actual; not necessarily statutory gross profit.\n- Cost variance = actual cost less budget; positive means over budget.\n- Cash movement uses only CASH_IN and CASH_OUT; revenue is not automatically treated as cash received.\n- Contract base value and variation orders are separate from recognized revenue.")
with tabs[2]:
    st.subheader("Project and business-unit performance")
    if records:
        x,y=st.columns(2); projects=["ALL"]+sorted({r["project_id"] for r in records}); units=["ALL"]+sorted({r["business_unit"] for r in records})
        selected_project=x.selectbox("Project scope",projects); selected_unit=y.selectbox("Business-unit scope",units)
        scoped=[r for r in records if (selected_project=="ALL" or r["project_id"]==selected_project) and (selected_unit=="ALL" or r["business_unit"]==selected_unit)]
        ss=build_financial_snapshot(scoped)
        if ss["by_project"]: st.dataframe(pd.DataFrame(ss["by_project"]),use_container_width=True,hide_index=True)
        if ss["by_business_unit"]: st.dataframe(pd.DataFrame(ss["by_business_unit"]),use_container_width=True,hide_index=True)
        st.download_button("Export scoped financial records CSV",pd.DataFrame(scoped).to_csv(index=False).encode("utf-8-sig"),"coo_financial_records_scoped.csv","text/csv")
    else: st.info("No records available for project or business-unit analysis.")
with tabs[3]:
    st.subheader("Cash-flow analysis"); cashflow=build_monthly_cashflow(records)
    if cashflow:
        cf=pd.DataFrame(cashflow); st.dataframe(cf,use_container_width=True,hide_index=True)
        st.download_button("Export monthly cash-flow CSV",cf.to_csv(index=False).encode("utf-8-sig"),"coo_monthly_cashflow.csv","text/csv")
    else: st.info("Add CASH_IN and CASH_OUT records to activate monthly cash-flow reporting.")
    st.subheader("Financial governance checks")
    for label,detail in [
      ("Currency segregation","Each summary retains original currency; no implicit FX conversion."),
      ("Revenue vs cash","Revenue and cash receipts are distinct record types."),
      ("Contract value vs revenue","Contract values and variation orders are not counted as recognized revenue."),
      ("Source traceability","Source reference and accountable owner are captured."),
      ("Data provenance","Manual inputs require reconciliation to authoritative systems.")]:
        st.markdown(f"- **{label}:** {detail}")
st.caption(f"Isolated financial data store: {get_database_path()}")
