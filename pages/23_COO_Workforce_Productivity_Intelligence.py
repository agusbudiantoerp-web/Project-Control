"""COO Workforce Deployment & Productivity Intelligence."""
from datetime import date
import pandas as pd
import streamlit as st
from ai_project_control.access_control import require_access
from enterprise_intelligence.workforce import *
from enterprise_intelligence.store import get_database_path
st.set_page_config(page_title="COO Workforce Productivity",page_icon="👷",layout="wide")
require_access()
st.title("COO Workforce Deployment & Productivity")
st.caption("Manpower deployment · shift records · productive hours · work-package output · labor cost")
st.info("Gunakan kode pekerja internal/pseudonim. Hindari memasukkan NIK, nomor identitas, atau data pribadi sensitif. KPI hanya menghitung catatan berstatus APPROVED.")
with st.sidebar:
 project=st.text_input("Filter Project ID")
 start=st.date_input("From",date(date.today().year,1,1));end=st.date_input("To",date.today())
 if start>end:st.error("Tanggal awal tidak boleh melewati tanggal akhir.")
m=workforce_summary(project_id=project or None,start_date=start.isoformat(),end_date=end.isoformat()) if start<=end else workforce_summary(project_id=project or None)
cols=st.columns(5)
for col,label,value in zip(cols,["Approved records","Headcount shifts","Work hours","Productive hours","Labor productivity"],[m["approved_records"],m["headcount_shifts"],f'{m["work_hours"]:,.1f}',f'{m["productive_hours"]:,.1f}',f'{m["labor_productivity_pct"]:.2f}%' if m["labor_productivity_pct"] is not None else "N/A"]):col.metric(label,value)
tabs=st.tabs(["Daily workforce log","Approval & records","Productivity matrix","Executive cost summary"])
with tabs[0]:
 with st.form("workforce_entry"):
  a,b=st.columns(2);code=a.text_input("Record code");pid=b.text_input("Project ID",value=project);day=a.date_input("Work date",date.today());shift=b.selectbox("Shift",sorted(SHIFTS));emp=a.text_input("Employee code (pseudonymous)");contractor=b.text_input("Contractor");package=a.text_input("Work package");trade=b.text_input("Trade");supervisor=a.text_input("Supervisor");hours=b.number_input("Work hours",min_value=0.0,value=8.0);productive=a.number_input("Productive hours",min_value=0.0,value=6.0);qty=b.number_input("Output quantity",min_value=0.0);unit=a.text_input("Output unit",value="BCM");currency=b.text_input("Currency",value="IDR");cost=a.number_input("Labor cost",min_value=0.0);evidence=b.text_input("Evidence reference");notes=a.text_area("Notes")
  if st.form_submit_button("Save workforce record"):
   try:add_workforce_log(record_code=code,project_id=pid,work_date=day.isoformat(),shift=shift,employee_code=emp,contractor=contractor,work_package=package,trade=trade,supervisor=supervisor,work_hours=hours,productive_hours=productive,output_qty=qty,output_unit=unit,currency=currency,labor_cost=cost,evidence_reference=evidence,notes=notes);st.success("Record saved as SUBMITTED. Approve it in the records tab before it enters KPI.");st.rerun()
   except Exception as e:st.error(str(e))
with tabs[1]:
 rows=list_workforce_logs(project_id=project or None,start_date=start.isoformat(),end_date=end.isoformat()) if start<=end else []
 if rows:st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)
 else:st.info("Belum ada catatan pada rentang tanggal ini.")
 if rows:
  choices={f'{x["record_code"]} · {x["employee_code"]} · {x["work_date"]} · {x["status"]}':x for x in rows}
  chosen=st.selectbox("Select record",list(choices));target=st.selectbox("Set status",sorted(STATUSES),index=2)
  if st.button("Update record status"):
   try:update_workforce_status(choices[chosen]["id"],status=target);st.success("Status updated.");st.rerun()
   except Exception as e:st.error(str(e))
with tabs[2]:
 matrix=productivity_by_package(project_id=project or None)
 if matrix:st.dataframe(pd.DataFrame(matrix),use_container_width=True,hide_index=True)
 else:st.info("Belum ada produktivitas terverifikasi.")
with tabs[3]:
 st.subheader("Labor cost by currency")
 for cur,v in m["labor_cost_by_currency"].items():st.metric(cur,f'{v["labor_cost"]:,.2f}',f'{v["work_hours"]:,.1f} work hours')
 st.subheader("Output by unit")
 for unit,v in m["output_by_unit"].items():st.metric(unit,f'{v["quantity"]:,.2f}',f'{v["productive_hours"]:,.1f} productive hours')
 st.caption("Output per productive hour is compared only within the same work package and output unit. Currency totals are not converted or combined.")
st.caption("Isolated Enterprise Intelligence database: "+str(get_database_path()))
