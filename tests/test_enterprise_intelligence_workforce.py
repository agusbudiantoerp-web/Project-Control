import pytest
from enterprise_intelligence.workforce import *
def add(db,**kw):
 d=dict(record_code="R-1",project_id="P-1",work_date="2026-02-01",shift="DAY",employee_code="E-001",work_package="Road 01",trade="Operator",supervisor="Supervisor",work_hours=8,productive_hours=6,output_qty=120,output_unit="BCM",currency="IDR",labor_cost=500000,db_path=db);d.update(kw);return add_workforce_log(**d)
def test_log_and_approval_summary(tmp_path):
 db=tmp_path/"ei.db";i=add(db);assert workforce_summary(db_path=db)["approved_records"]==0
 update_workforce_status(i,status="APPROVED",db_path=db);s=workforce_summary(db_path=db)
 assert s["headcount_shifts"]==1 and s["labor_productivity_pct"]==75
 assert s["output_by_unit"]["BCM"]["quantity"]==120
def test_work_hours_validation(tmp_path):
 with pytest.raises(ValueError):add(tmp_path/"ei.db",work_hours=0)
 with pytest.raises(ValueError):add(tmp_path/"ei.db",productive_hours=9)
def test_unique_employee_shift_package(tmp_path):
 db=tmp_path/"ei.db";add(db)
 with pytest.raises(Exception):add(db)
def test_currency_isolation(tmp_path):
 db=tmp_path/"ei.db";i=add(db,currency="USD",labor_cost=20);update_workforce_status(i,status="APPROVED",db_path=db)
 s=workforce_summary(db_path=db);assert s["labor_cost_by_currency"]["USD"]["labor_cost"]==20
def test_productivity_by_package(tmp_path):
 db=tmp_path/"ei.db";i=add(db);update_workforce_status(i,status="APPROVED",db_path=db)
 p=productivity_by_package(db_path=db);assert p[0]["output_per_productive_hour"]==20
def test_invalid_shift_and_date(tmp_path):
 with pytest.raises(ValueError):add(tmp_path/"ei.db",shift="MID")
 with pytest.raises(ValueError):add(tmp_path/"ei.db",work_date="not-date")
def test_date_filter_and_range(tmp_path):
 db=tmp_path/"ei.db";i=add(db);update_workforce_status(i,status="APPROVED",db_path=db)
 assert len(list_workforce_logs(start_date="2026-02-01",end_date="2026-02-01",db_path=db))==1
 with pytest.raises(ValueError):list_workforce_logs(start_date="2026-03-01",end_date="2026-02-01",db_path=db)
def test_isolated_enterprise_database(tmp_path):
 db=tmp_path/"enterprise.db";add(db)
 import sqlite3
 with sqlite3.connect(db) as c:n={x[0] for x in c.execute("select name from sqlite_master where type='table'")}
 assert "coo_workforce_logs" in n and "project_master" not in n
