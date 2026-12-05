import sqlite3

import pytest

from enterprise_intelligence.business_development import (
    add_due_diligence_item, create_opportunity, due_diligence_summary,
    list_opportunities, list_stage_history, pipeline_summary,
    update_due_diligence_item, update_opportunity,
)


def _create(db, code="BD-001", currency="IDR", stage="LEAD"):
    return create_opportunity(
        opportunity_code=code, title=f"Opportunity {code}", opportunity_type="CONTRACT_BID",
        business_unit="Mining", market="Indonesia", owner="BD Director", currency=currency,
        target_decision_date="2027-03-31", estimated_contract_value=1_000,
        expected_revenue_annual=500, estimated_capex=100,
        expected_ebitda_annual=100, probability_pct=40,
        strategic_fit=5, risk_rating=2, stage=stage, db_path=db,
    )


def test_probability_weighted_pipeline_and_currency_separation(tmp_path):
    db = tmp_path / "enterprise.sqlite3"
    _create(db, "BD-IDR", "IDR")
    _create(db, "BD-USD", "USD")
    rows = list_opportunities(db_path=db)
    assert len(rows) == 2
    assert rows[0]["probability_weighted_contract_value"] == pytest.approx(400)
    assert rows[0]["probability_weighted_annual_revenue"] == pytest.approx(200)
    assert rows[0]["probability_weighted_annual_ebitda"] == pytest.approx(40)
    assert rows[0]["indicative_ebitda_margin_pct"] == pytest.approx(20)
    summary = pipeline_summary(rows)
    assert {r["currency"] for r in summary["by_currency"]} == {"IDR", "USD"}
    assert all(r["weighted_contract_value"] == pytest.approx(400) for r in summary["by_currency"])


def test_stage_changes_are_accountable_and_history_is_retained(tmp_path):
    db = tmp_path / "enterprise.sqlite3"
    opportunity_id = _create(db)
    update_opportunity(opportunity_id, changed_by="COO", rationale="Passed initial screening",
                       stage="FEASIBILITY", probability_pct=55, db_path=db)
    history = list_stage_history(opportunity_id, db_path=db)
    assert len(history) == 2
    assert history[0]["to_stage"] == "LEAD"
    assert history[1]["from_stage"] == "LEAD"
    assert history[1]["to_stage"] == "FEASIBILITY"
    assert history[1]["changed_by"] == "COO"
    assert history[1]["rationale"] == "Passed initial screening"
    row = list_opportunities(db_path=db)[0]
    assert row["probability_pct"] == 55
    assert row["probability_weighted_contract_value"] == pytest.approx(550)


def test_due_diligence_readiness_and_evidence_tracking(tmp_path):
    db = tmp_path / "enterprise.sqlite3"
    opportunity_id = _create(db)
    item_id = add_due_diligence_item(
        opportunity_id=opportunity_id, category="LEGAL", requirement="Review contract terms",
        owner="Legal Counsel", mandatory=True, db_path=db,
    )
    add_due_diligence_item(
        opportunity_id=opportunity_id, category="MARKET", requirement="Validate market demand",
        owner="Commercial Lead", mandatory=True, db_path=db,
    )
    summary = due_diligence_summary(opportunity_id, db_path=db)
    assert summary["dd_mandatory"] == 2
    assert summary["dd_outstanding_mandatory"] == 2
    assert summary["dd_readiness_pct"] == 0
    update_due_diligence_item(item_id, status="SATISFIED", evidence_reference="LEGAL-REVIEW-001",
                              notes="Reviewed by counsel", db_path=db)
    summary = due_diligence_summary(opportunity_id, db_path=db)
    assert summary["dd_satisfied_or_waived"] == 1
    assert summary["dd_outstanding_mandatory"] == 1
    legal = next(r for r in summary["dd_items"] if r["id"] == item_id)
    assert legal["evidence_reference"] == "LEGAL-REVIEW-001"


@pytest.mark.parametrize("kwargs", [
    {"probability_pct": 101},
    {"estimated_contract_value": -1},
    {"expected_revenue_annual": -1},
    {"estimated_capex": -1},
    {"target_decision_date": "31/03/2027"},
    {"currency": "IDR/USD"},
    {"stage": "AUTOMATIC_APPROVAL"},
])
def test_invalid_opportunity_inputs_rejected(tmp_path, kwargs):
    db = tmp_path / "enterprise.sqlite3"
    args = dict(opportunity_code="BAD", title="Bad", opportunity_type="CONTRACT_BID",
                business_unit="Mining", market="Indonesia", owner="Owner", currency="IDR",
                target_decision_date="2027-03-31", db_path=db)
    args.update(kwargs)
    with pytest.raises(ValueError):
        create_opportunity(**args)


def test_invalid_updates_and_due_diligence_rejected(tmp_path):
    db = tmp_path / "enterprise.sqlite3"
    opportunity_id = _create(db)
    with pytest.raises(ValueError):
        update_opportunity(opportunity_id, changed_by="COO", stage="APPROVED", db_path=db)
    with pytest.raises(ValueError):
        update_opportunity(opportunity_id, changed_by=" ", stage="WON", db_path=db)
    with pytest.raises(ValueError):
        add_due_diligence_item(opportunity_id=999, category="LEGAL",
                               requirement="Review", owner="Counsel", db_path=db)
    with pytest.raises(ValueError):
        add_due_diligence_item(opportunity_id=opportunity_id, category="LEGAL",
                               requirement="Review", owner="Counsel", status="DONE", db_path=db)


def test_enterprise_intelligence_database_does_not_modify_legacy_database(tmp_path):
    legacy = tmp_path / "project_control.sqlite3"
    with sqlite3.connect(legacy) as connection:
        connection.execute("CREATE TABLE legacy_marker(value TEXT)")
        connection.execute("INSERT INTO legacy_marker VALUES('preserve')")
    _create(tmp_path / "enterprise.sqlite3")
    with sqlite3.connect(legacy) as connection:
        assert connection.execute("SELECT value FROM legacy_marker").fetchone()[0] == "preserve"
        tables = {r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert tables == {"legacy_marker"}
