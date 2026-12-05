import pytest

from enterprise_intelligence.capital_allocation import (
    allocate_opportunity, calculate_metrics, create_opportunity, create_scenario,
    list_opportunities, scenario_summary, update_allocation_status,
)


def _opportunity(db, code="CAP-001", currency="IDR", capex=100.0):
    return create_opportunity(
        opportunity_code=code, business_unit="Mining", title=f"Opportunity {code}",
        owner="Project Director", currency=currency, capex=capex, discount_rate_pct=10,
        annual_cashflows=[60, 60, 60], strategic_fit=5, risk_rating=2, readiness=4,
        db_path=db,
    )


def test_metrics_calculate_npv_irr_payback_and_profitability_index():
    metrics = calculate_metrics(100, [60, 60, 60], 10)
    assert metrics["npv"] == pytest.approx(49.211, abs=0.01)
    assert metrics["irr_pct"] == pytest.approx(36.3, abs=0.2)
    assert metrics["payback_years"] == pytest.approx(1.6667, abs=0.0001)
    assert metrics["profitability_index"] > 1
    assert metrics["financially_viable"] is True


def test_opportunity_register_isolated_and_priority_score_explained(tmp_path):
    db = tmp_path / "enterprise.sqlite3"
    opportunity_id = _opportunity(db)
    rows = list_opportunities(db_path=db)
    assert rows[0]["id"] == opportunity_id
    assert rows[0]["currency"] == "IDR"
    assert rows[0]["financially_viable"] is True
    assert rows[0]["priority_score"] == pytest.approx(91.0)
    assert not (tmp_path / "project_control.sqlite3").exists()


@pytest.mark.parametrize("kwargs", [
    {"capex": 0},
    {"discount_rate_pct": 101},
    {"annual_cashflows": []},
    {"annual_cashflows": [-1, 2]},
])
def test_invalid_opportunity_financial_assumptions_rejected(tmp_path, kwargs):
    db = tmp_path / "enterprise.sqlite3"
    args = dict(opportunity_code="BAD", business_unit="BU", title="Bad", owner="Owner",
                currency="IDR", capex=100, discount_rate_pct=10, annual_cashflows=[20, 30],
                strategic_fit=3, risk_rating=3, readiness=3, db_path=db)
    args.update(kwargs)
    with pytest.raises(ValueError):
        create_opportunity(**args)


def test_scenario_currency_isolation_and_approved_budget_guard(tmp_path):
    db = tmp_path / "enterprise.sqlite3"
    op_id = _opportunity(db, capex=80)
    usd_id = _opportunity(db, code="CAP-USD", currency="USD", capex=80)
    scenario_id = create_scenario(scenario_code="SC-1", title="FY27 capital plan",
                                  currency="IDR", budget=100, owner="COO", db_path=db)
    with pytest.raises(ValueError, match="currencies"):
        allocate_opportunity(scenario_id=scenario_id, opportunity_id=usd_id,
                             proposed_amount=20, status="DRAFT", db_path=db)
    allocation_id = allocate_opportunity(scenario_id=scenario_id, opportunity_id=op_id,
                                         proposed_amount=80, status="APPROVED", db_path=db)
    with pytest.raises(ValueError, match="exceed"):
        allocate_opportunity(scenario_id=scenario_id, opportunity_id=_opportunity(
            db, code="CAP-002", capex=50), proposed_amount=30, status="APPROVED", db_path=db)
    summary = scenario_summary(scenario_id, db_path=db)
    assert summary["approved_allocations"] == 80
    assert summary["remaining_budget"] == 20
    assert summary["allocation_count"] == 1
    update_allocation_status(allocation_id, status="DEFERRED", db_path=db)
    assert scenario_summary(scenario_id, db_path=db)["approved_allocations"] == 0


def test_invalid_currency_and_scenario_values_are_rejected(tmp_path):
    db = tmp_path / "enterprise.sqlite3"
    with pytest.raises(ValueError):
        _opportunity(db, currency="IDR/USD")
    with pytest.raises(ValueError):
        create_scenario(scenario_code="S", title="Scenario", currency="IDR",
                        budget=-1, owner="COO", db_path=db)
