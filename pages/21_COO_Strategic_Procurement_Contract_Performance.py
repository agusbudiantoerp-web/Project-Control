"""COO Strategic Procurement & Contract Performance Intelligence."""
from datetime import date
import pandas as pd
import streamlit as st
from ai_project_control.access_control import require_access
from enterprise_intelligence.procurement_contracts import *
from enterprise_intelligence.store import get_database_path
st.set_page_config(page_title="COO Procurement & Contracts",page_icon="📦",layout="wide")
require_access()
st.title("COO Strategic Procurement & Contract Performance")
st.caption("Supplier scorecards · tender bid evaluation · contract obligations · savings realization")
st.info("Decision support only. Tender scoring is not an automatic award. Follow approved procurement policy, delegated authority and conflict-of-interest controls.")
m=procurement_summary(); cols=st.columns(5)
for col,label,key in zip(cols,["Suppliers","Supplier watchlist","Bids","Active contracts","Overdue obligations"],["supplier_count","supplier_watchlist","bid_count","active_contracts","overdue_obligations"]):col.metric(label,m[key])
tabs=st.tabs(["Supplier scorecard","Tender evaluation","Contract control","Savings"])
with tabs[0]:
 rows=list_suppliers()
 if rows:st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)
 else:st.info("Belum ada supplier.")
 with st.expander("Register supplier"):
  with st.form("supplier"):
   a,b=st.columns(2);code=a.text_input("Supplier code");name=b.text_input("Supplier name");cat=a.text_input("Category");country=b.text_input("Country");owner=a.text_input("Owner")
   q=a.number_input("Quality",0.,100.,80.);d=b.number_input("Delivery",0.,100.,80.);h=a.number_input("HSE",0.,100.,80.);cost=b.number_input("Cost competitiveness",0.,100.,80.);resp=a.number_input("Responsiveness",0.,100.,80.);status=b.selectbox("Status",sorted(SUPPLIER_STATUSES));notes=st.text_area("Notes")
   if st.form_submit_button("Save supplier"):
    try:add_supplier(supplier_code=code,supplier_name=name,category=cat,country=country,owner=owner,quality_score=q,delivery_score=d,hse_score=h,cost_score=cost,responsiveness_score=resp,status=status,notes=notes);st.success("Supplier saved.");st.rerun()
    except Exception as e:st.error(str(e))
 st.caption("Score weights: quality 25%, delivery 25%, HSE 20%, cost 20%, responsiveness 10%.")
with tabs[1]:
 rows=list_bids()
 if rows:st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)
 else:st.info("Belum ada tender/bid.")
 with st.form("bid"):
  a,b=st.columns(2);tender=a.text_input("Tender code");supplier=b.text_input("Supplier");currency=a.text_input("Currency",value="IDR");amount=b.number_input("Bid amount",min_value=0.0);tech=a.number_input("Technical score",0.,100.,80.);comm=b.number_input("Commercial score",0.,100.,80.);passed=a.checkbox("Mandatory compliance passed",True);evaluator=b.text_input("Evaluator");status=a.selectbox("Status",sorted(BID_STATUSES));notes=st.text_area("Notes")
  if st.form_submit_button("Save bid evaluation"):
   try:add_bid(tender_code=tender,supplier_name=supplier,currency=currency,bid_amount=amount,technical_score=tech,commercial_score=comm,compliance_pass=passed,evaluator=evaluator,status=status,notes=notes);st.success("Bid recorded.");st.rerun()
   except Exception as e:st.error(str(e))
 st.caption("Indicative score: technical 70% + commercial 30%. Mandatory compliance failure makes a bid ineligible. Compare within same tender and currency.")
with tabs[2]:
 rows=list_contracts()
 if rows:st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)
 else:st.info("Belum ada kontrak.")
 with st.form("contract"):
  a,b=st.columns(2);code=a.text_input("Contract code");title=b.text_input("Title");supplier=a.text_input("Supplier");unit=b.text_input("Business unit");currency=a.text_input("Currency",value="IDR");value=b.number_input("Contract value",min_value=0.0);start=a.date_input("Start date",date.today());end=b.date_input("End date",date.today());owner=a.text_input("Owner");status=b.selectbox("Status",sorted(CONTRACT_STATUSES));variation=a.number_input("Variation value",min_value=0.0);claims=b.number_input("Claims value",min_value=0.0);notes=st.text_area("Notes")
  if st.form_submit_button("Save contract"):
   try:add_contract(contract_code=code,title=title,supplier_name=supplier,business_unit=unit,currency=currency,contract_value=value,start_date=start.isoformat(),end_date=end.isoformat(),owner=owner,status=status,variation_value=variation,claims_value=claims,notes=notes);st.success("Contract saved.");st.rerun()
   except Exception as e:st.error(str(e))
 if rows:
  selected=st.selectbox("Contract for obligation",rows,format_func=lambda r:f'{r["contract_code"]} — {r["title"]}')
  obligations=list_obligations(contract_id=selected["id"])
  if obligations:st.dataframe(pd.DataFrame(obligations),use_container_width=True,hide_index=True)
  with st.form("obligation"):
   item=st.text_input("Obligation / milestone");who=st.text_input("Responsible owner");due=st.date_input("Due date",date.today());state=st.selectbox("Status",["OPEN","IN_PROGRESS","COMPLETED","WAIVED"]);evidence=st.text_input("Evidence reference")
   if st.form_submit_button("Add obligation"):
    try:add_obligation(contract_id=selected["id"],obligation=item,owner=who,due_date=due.isoformat(),status=state,evidence_reference=evidence);st.success("Obligation saved.");st.rerun()
    except Exception as e:st.error(str(e))
with tabs[3]:
 rows=list_savings()
 if rows:st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)
 else:st.info("Belum ada savings.")
 with st.form("saving"):
  a,b=st.columns(2);ref=a.text_input("Reference");supplier=b.text_input("Supplier");category=a.text_input("Category");currency=b.text_input("Currency",value="IDR");base=a.number_input("Baseline",min_value=0.0);award=b.number_input("Awarded amount",min_value=0.0);real=a.number_input("Realized saving",min_value=0.0);owner=b.text_input("Owner");evidence=a.text_input("Evidence reference")
  if st.form_submit_button("Record saving"):
   try:add_saving(reference_code=ref,supplier_name=supplier,category=category,currency=currency,baseline_amount=base,awarded_amount=award,realized_amount=real,owner=owner,evidence_reference=evidence);st.success("Saving recorded.");st.rerun()
   except Exception as e:st.error(str(e))
 for cur,v in m["savings_by_currency"].items():st.metric("Identified saving ("+cur+")",f'{v["identified"]:,.2f}',f'Realized {v["realized"]:,.2f}')
st.caption("Isolated Enterprise Intelligence database: "+str(get_database_path()))
