"""COO Fleet, Equipment & Asset Reliability Intelligence."""
from datetime import date
import pandas as pd
import streamlit as st
from ai_project_control.access_control import require_access
from enterprise_intelligence.fleet_assets import *
from enterprise_intelligence.store import get_database_path
st.set_page_config(page_title="COO Fleet & Asset Intelligence",page_icon="🚜",layout="wide")
require_access()
st.title("COO Fleet, Equipment & Asset Reliability")
st.caption("Asset register · utilization · operating cost · fuel · downtime · maintenance work orders")
st.info("Management decision support. This page does not dispatch equipment or authorize maintenance spending.")
m=fleet_summary();cols=st.columns(5)
for col,label,value in zip(cols,["Assets","Active","Under maintenance","Open work orders","Overdue work orders"],[m["asset_count"],m["active_assets"],m["maintenance_assets"],m["open_work_orders"],m["overdue_work_orders"]]):col.metric(label,value)
if m["availability_pct"] is not None:st.metric("Recorded operating availability",f'{m["availability_pct"]:.2f}%')
tabs=st.tabs(["Asset register","Meter & operating log","Maintenance work orders","Executive summary"])
with tabs[0]:
 rows=list_assets()
 if rows:st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)
 else:st.info("Belum ada aset terdaftar.")
 with st.form("fleet_asset"):
  a,b=st.columns(2);code=a.text_input("Asset code");name=b.text_input("Asset name");kind=a.text_input("Asset type");unit=b.text_input("Business unit");owner=a.text_input("Owner");project=b.text_input("Project ID");location=a.text_input("Location");commissioned=b.date_input("Commissioned date",date.today());planned=a.number_input("Planned hours",min_value=0.0);status=b.selectbox("Status",sorted(ASSET_STATUSES));notes=st.text_area("Notes")
  if st.form_submit_button("Register asset"):
   try:add_asset(asset_code=code,asset_name=name,asset_type=kind,business_unit=unit,owner=owner,project_id=project,location=location,commissioned_date=commissioned.isoformat(),planned_hours=planned,status=status,notes=notes);st.success("Asset registered.");st.rerun()
   except Exception as e:st.error(str(e))
with tabs[1]:
 assets=list_assets()
 if assets:
  selected=st.selectbox("Asset",assets,format_func=lambda x:f'{x["asset_code"]} — {x["asset_name"]}')
  readings=list_readings(asset_id=selected["id"])
  if readings:st.dataframe(pd.DataFrame(readings),use_container_width=True,hide_index=True)
  with st.form("fleet_reading"):
   a,b=st.columns(2);day=a.date_input("Reading date",date.today());meter=b.number_input("Cumulative meter hours",min_value=0.0);operating=a.number_input("Operating hours in period",min_value=0.0);down=b.number_input("Downtime hours in period",min_value=0.0);fuel=a.number_input("Fuel litres",min_value=0.0);currency=b.text_input("Cost currency",value="IDR");cost=a.number_input("Operating cost",min_value=0.0);evidence=b.text_input("Evidence reference")
   if st.form_submit_button("Save meter reading"):
    try:add_meter_reading(asset_id=selected["id"],reading_date=day.isoformat(),meter_hours=meter,operating_hours=operating,downtime_hours=down,fuel_litres=fuel,currency=currency,cost_amount=cost,evidence_reference=evidence);st.success("Reading saved.");st.rerun()
    except Exception as e:st.error(str(e))
 else:st.info("Register an asset before entering readings.")
with tabs[2]:
 orders=list_work_orders()
 if orders:st.dataframe(pd.DataFrame(orders),use_container_width=True,hide_index=True)
 assets=list_assets()
 if assets:
  with st.form("fleet_work_order"):
   a,b=st.columns(2);code=a.text_input("Work order code");asset=b.selectbox("Asset",assets,format_func=lambda x:f'{x["asset_code"]} — {x["asset_name"]}');kind=a.selectbox("Work type",sorted(WORK_TYPES));priority=b.selectbox("Priority",["LOW","MEDIUM","HIGH","CRITICAL"]);desc=a.text_input("Description");owner=b.text_input("Responsible owner");planned=a.date_input("Planned date",date.today());currency=b.text_input("Cost currency",value="IDR");cost=a.number_input("Cost amount",min_value=0.0);evidence=b.text_input("Evidence reference")
   if st.form_submit_button("Create work order"):
    try:add_work_order(work_order_code=code,asset_id=asset["id"],work_type=kind,description=desc,priority=priority,owner=owner,planned_date=planned.isoformat(),cost_currency=currency,cost_amount=cost,evidence_reference=evidence);st.success("Work order created.");st.rerun()
    except Exception as e:st.error(str(e))
 else:st.info("Register an asset before creating a work order.")
with tabs[3]:
 st.subheader("Maintenance backlog")
 if orders:st.dataframe(pd.DataFrame([x for x in orders if x["status"] in {"OPEN","IN_PROGRESS"}]),use_container_width=True,hide_index=True)
 else:st.info("Belum ada work order.")
 st.subheader("Cost by currency")
 for cur,v in m["cost_by_currency"].items():st.metric(cur,f'{v["operating_cost"]:,.2f}',f'Fuel {v["fuel_litres"]:,.2f} L')
 st.caption("Availability uses recorded operating hours divided by operating plus downtime hours. It is not calendar availability. Costs are kept separate by currency.")
st.caption("Isolated Enterprise Intelligence database: "+str(get_database_path()))
