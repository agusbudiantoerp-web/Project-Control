from enterprise_intelligence.data_quality import assess_register_quality


def test_quality_flags_missing_invalid_and_duplicate_operational_rows_without_mutation():
    row = {"project_id": "P1", "record_date": "2026-12-01", "domain": "operations",
           "category": "Production", "item": "Tonnes"}
    rows = [dict(row), dict(row)]
    original = [dict(item) for item in rows]
    result = assess_register_quality({"operations": rows})
    assert result["total_records"] == 2
    assert result["total_issues"] == 1
    assert any(item["issue"] == "POSSIBLE_DUPLICATE" for item in result["issues"])
    assert rows == original


def test_quality_flags_missing_fields_invalid_dates_and_currency_format():
    result = assess_register_quality({
        "finance": [{"project_id": "P1", "record_date": "not-a-date", "record_type": "COST",
                     "currency": "idr", "business_unit": "Mining", "actual_amount": float("nan")}]
    })
    issue_types = {item["issue"] for item in result["issues"]}
    assert "INVALID_DATE" in issue_types
    assert "CURRENCY_NOT_UPPERCASE" in issue_types
    assert "NON_FINITE_NUMERIC" in issue_types


def test_empty_register_is_no_data_not_zero_quality_or_compliance():
    result = assess_register_quality({"operations": [], "finance": []})
    assert result["overall_quality_score_pct"] is None
    assert result["registers_without_data"] == 2
    assert all(row["assessment"] == "NO DATA" for row in result["registers"])


def test_strategy_period_reversal_is_flagged():
    result = assess_register_quality({
        "strategy_kpi": [{"kpi_name": "Safety", "period_start": "2026-12-31",
                          "period_end": "2026-12-01", "target_value": 100, "actual_value": 90}]
    })
    assert any(item["issue"] == "REVERSED_KPI_PERIOD" for item in result["issues"])
