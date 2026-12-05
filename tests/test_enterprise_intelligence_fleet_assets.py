import pytest
from enterprise_intelligence.fleet_assets import *
def make_asset(db):
 return add_asset(asset_code="EX-01",asset_name="Excavator",asset_type="EXCAVATOR",business_unit="Mining",owner="Supervisor",commissioned_date="2026-01-01",db_path=db)
def test_asset_register_and_update(tmp_path):
 db=tmp_path/"ei.db";i=make_asset(db);assert list_assets(db_path=db)[0]["asset_code"]=="EX-01"
 update_asset(i,status="UNDER_MAINTENANCE",db_path=db);assert list_assets(db_path=db)[0]["status"]=="UNDER_MAINTENANCE"
def test_duplicate_asset_rejected(tmp_path):
 db=tmp_path/"ei.db";make_asset(db)
 with pytest.raises(Exception):make_asset(db)
def test_invalid_asset_date_rejected(tmp_path):
 with pytest.raises(ValueError):add_asset(asset_code="x",asset_name="x",asset_type="x",business_unit="x",owner="x",commissioned_date="bad",db_path=tmp_path/"ei.db")
def test_meter_monotonic_and_validation(tmp_path):
 db=tmp_path/"ei.db";i=make_asset(db);add_meter_reading(asset_id=i,reading_date="2026-02-01",meter_hours=100,operating_hours=80,db_path=db)
 with pytest.raises(ValueError):add_meter_reading(asset_id=i,reading_date="2026-02-02",meter_hours=90,operating_hours=10,db_path=db)
 with pytest.raises(ValueError):add_meter_reading(asset_id=i,reading_date="2026-02-03",meter_hours=110,operating_hours=111,db_path=db)
def test_unknown_asset_reading_rejected(tmp_path):
 with pytest.raises(ValueError):add_meter_reading(asset_id=99,reading_date="2026-01-01",meter_hours=1,operating_hours=1,db_path=tmp_path/"ei.db")
def test_work_order_lifecycle(tmp_path):
 db=tmp_path/"ei.db";i=make_asset(db);w=add_work_order(work_order_code="WO-1",asset_id=i,work_type="PREVENTIVE",description="Service",priority="HIGH",owner="Planner",planned_date="2026-03-01",db_path=db)
 update_work_order(w,status="COMPLETED",completed_date="2026-03-02",db_path=db);assert list_work_orders(db_path=db)[0]["status"]=="COMPLETED"
def test_completed_order_requires_date(tmp_path):
 db=tmp_path/"ei.db";i=make_asset(db)
 with pytest.raises(ValueError):add_work_order(work_order_code="WO-1",asset_id=i,work_type="INSPECTION",description="Inspect",priority="LOW",owner="x",planned_date="2026-03-01",status="COMPLETED",db_path=db)
def test_order_unknown_asset_rejected(tmp_path):
 with pytest.raises(ValueError):add_work_order(work_order_code="WO-1",asset_id=999,work_type="INSPECTION",description="Inspect",priority="LOW",owner="x",planned_date="2026-03-01",db_path=tmp_path/"ei.db")
def test_currency_isolation_and_availability(tmp_path):
 db=tmp_path/"ei.db";i=make_asset(db);add_meter_reading(asset_id=i,reading_date="2026-02-01",meter_hours=100,operating_hours=80,downtime_hours=20,currency="IDR",cost_amount=1000,db_path=db)
 add_work_order(work_order_code="WO-1",asset_id=i,work_type="CORRECTIVE",description="Repair",priority="HIGH",owner="x",planned_date="2026-02-02",cost_currency="USD",cost_amount=50,db_path=db)
 s=fleet_summary(db);assert s["availability_pct"]==80;assert s["cost_by_currency"]["IDR"]["operating_cost"]==1000;assert s["cost_by_currency"]["USD"]["operating_cost"]==50
def test_isolated_db(tmp_path):
 db=tmp_path/"enterprise.db";make_asset(db)
 import sqlite3
 with sqlite3.connect(db) as c:names={r[0] for r in c.execute("select name from sqlite_master where type='table'")}
 assert "coo_fleet_assets" in names and "project_master" not in names
