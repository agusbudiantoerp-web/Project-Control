from datetime import date
import sqlite3
import pytest
from enterprise_intelligence.strategy import (
    create_initiative, create_kpi, create_objective, list_initiatives,
    list_kpis, list_objectives, score_kpi, summarize_strategy,
)

def _objective(db):
    return create_objective(objective_code="STR-01",business_unit="Mining",
        pillar="Operational Excellence",title="Improve unit productivity",owner="COO",
        start_date="2026-01-01",end_date="2026-12-31",db_path=db)

def test_objective_kpi_and_initiative_persist_and_link(tmp_path):
    db=tmp_path/"enterprise.sqlite3"; oid=_objective(db)
    create_kpi(objective_id=oid,kpi_name="Production attainment",period_start="2026-12-01",
        period_end="2026-12-31",target_value=100,actual_value=105,weight=2,owner="Operations",unit="%",db_path=db)
    create_initiative(objective_id=oid,title="Fleet optimization",owner="Project Manager",
        due_date="2026-12-20",progress_pct=40,status="IN_PROGRESS",db_path=db)
    assert list_objectives(db_path=db)[0]["objective_code"]=="STR-01"
    assert list_kpis(db_path=db)[0]["objective_id"]==oid
    assert list_initiatives(db_path=db)[0]["objective_id"]==oid

def test_duplicate_objective_code_and_invalid_period_rejected(tmp_path):
    db=tmp_path/"enterprise.sqlite3"; _objective(db)
    with pytest.raises(sqlite3.IntegrityError): _objective(db)
    with pytest.raises(ValueError,match="must not be after"):
        create_objective(objective_code="STR-02",business_unit="Mining",pillar="Safety",
            title="Improve safety",owner="HSE",start_date="2026-12-31",end_date="2026-01-01",db_path=db)

def test_kpi_direction_weighting_and_status_bands():
    assert score_kpi({"target_value":100,"actual_value":110,"weight":2,"direction":"HIGHER_IS_BETTER"})["performance_status"]=="ON_TRACK"
    lower=score_kpi({"target_value":10,"actual_value":12,"weight":1,"direction":"LOWER_IS_BETTER"})
    assert lower["attainment_pct"]==pytest.approx(83.333333)
    assert lower["performance_status"]=="AT_RISK"
    assert score_kpi({"target_value":100,"actual_value":60,"weight":1,"direction":"HIGHER_IS_BETTER"})["performance_status"]=="OFF_TRACK"

def test_weighted_summary_and_overdue_initiatives(tmp_path):
    db=tmp_path/"enterprise.sqlite3"; oid=_objective(db)
    create_kpi(objective_id=oid,kpi_name="Output",period_start="2026-12-01",period_end="2026-12-31",
        target_value=100,actual_value=120,weight=3,owner="Ops",db_path=db)
    create_kpi(objective_id=oid,kpi_name="Cost",period_start="2026-12-01",period_end="2026-12-31",
        target_value=100,actual_value=90,weight=1,owner="Finance",direction="LOWER_IS_BETTER",db_path=db)
    create_initiative(objective_id=oid,title="Late workstream",owner="PM",due_date="2026-12-01",
        progress_pct=50,status="IN_PROGRESS",db_path=db)
    s=summarize_strategy(list_objectives(db_path=db),list_kpis(db_path=db),list_initiatives(db_path=db),as_of=date(2026,12,5))
    assert s["weighted_kpi_attainment_pct"]==pytest.approx(117.7777777778)
    assert s["overdue_initiatives"]==1 and s["active_objectives"]==1

def test_completed_initiative_and_budget_currency_validation(tmp_path):
    db=tmp_path/"enterprise.sqlite3"; oid=_objective(db)
    with pytest.raises(ValueError,match="100%"):
        create_initiative(objective_id=oid,title="Complete",owner="PM",due_date="2026-12-20",
            progress_pct=90,status="COMPLETED",db_path=db)
    with pytest.raises(ValueError,match="Currency"):
        create_initiative(objective_id=oid,title="Budgeted",owner="PM",due_date="2026-12-20",
            budget_value=1000,db_path=db)

def test_strategy_tables_do_not_touch_legacy_database(tmp_path):
    legacy=tmp_path/"project_control.sqlite3"
    with sqlite3.connect(legacy) as c:
        c.execute("CREATE TABLE legacy_marker (value TEXT)")
        c.execute("INSERT INTO legacy_marker VALUES ('keep')")
    _objective(tmp_path/"enterprise.sqlite3")
    with sqlite3.connect(legacy) as c:
        assert c.execute("SELECT value FROM legacy_marker").fetchone()==("keep",)
        assert c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()==[("legacy_marker",)]
