import pytest
from enterprise_intelligence.risk import (add_risk_review,create_risk,list_risk_reviews,list_risks,update_risk)


def _risk(db):
    return create_risk(risk_code="R-001",business_unit="Mining",category="OPERATIONAL",title="Fleet availability",
        owner="Operations Manager",likelihood=4,impact=5,due_date="2026-12-20",response="MITIGATE",db_path=db)


def test_create_risk_scoring_and_list_are_isolated(tmp_path):
    db=tmp_path/"ei.sqlite3"
    risk_id=_risk(db)
    rows=list_risks(db_path=db)
    assert rows[0]["id"]==risk_id
    assert rows[0]["risk_score"]==20
    assert rows[0]["risk_level"]=="CRITICAL"
    assert not (tmp_path/"project_control.sqlite3").exists()


def test_update_risk_rejects_invalid_values_and_unknown_fields(tmp_path):
    db=tmp_path/"ei.sqlite3"; risk_id=_risk(db)
    with pytest.raises(ValueError): update_risk(risk_id,likelihood=8,db_path=db)
    with pytest.raises(ValueError): update_risk(risk_id,project_id="rewrite",db_path=db)
    assert list_risks(db_path=db)[0]["likelihood"]==4


def test_review_history_records_reviewer_evidence_and_score_changes(tmp_path):
    db=tmp_path/"ei.sqlite3"; risk_id=_risk(db)
    review_id=add_risk_review(risk_id=risk_id,review_date="2026-12-05",reviewer="COO",
        likelihood=2,impact=3,control_effectiveness="PARTIAL",evidence="INS-42",notes="Mitigation underway",db_path=db)
    update_risk(risk_id,likelihood=2,impact=3,db_path=db)
    history=list_risk_reviews(risk_id,db_path=db)
    assert history[0]["id"]==review_id
    assert history[0]["evidence"]=="INS-42"
    assert list_risks(db_path=db)[0]["risk_score"]==6


def test_invalid_risk_dates_and_review_without_parent_are_rejected(tmp_path):
    db=tmp_path/"ei.sqlite3"
    with pytest.raises(ValueError): _risk(db) if False else create_risk(risk_code="R",business_unit="BU",category="HSE",title="X",owner="Y",likelihood=1,impact=1,due_date="bad",db_path=db)
    with pytest.raises(ValueError): add_risk_review(risk_id=999,review_date="2026-12-05",reviewer="COO",likelihood=1,impact=1,db_path=db)
