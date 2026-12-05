from datetime import date

from enterprise_intelligence.cockpit import build_cockpit_snapshot


def row(domain, category, **values):
    base = {
        "domain": domain, "project_id": "P1", "category": category, "item": "test",
        "metric_1": 0, "metric_2": 0, "metric_3": 0, "metric_4": 0,
        "status": "OPEN", "direction": "HIGHER_IS_BETTER", "currency": "IDR",
        "due_date": "", "owner": "", "notes": "",
    }
    base.update(values)
    return base


def test_snapshot_calculates_operating_kpis_and_flags_exceptions():
    records = [
        row("operations", "Production", metric_1=900, metric_2=1000),
        row("operations", "Equipment", metric_1=80, metric_2=100),
        row("procurement", "Procurement", metric_1=100, metric_3=75),
        row("procurement", "Inventory", metric_1=5, metric_2=10, item="Diesel"),
        row("procurement", "Vendor Performance", metric_1=8, metric_2=10),
        row("hse", "Safety Incident", metric_1=2),
        row("hse", "Inspection", metric_2=1, metric_3=8, metric_4=10),
        row("hse", "Environment", metric_1=1),
        row("commercial", "Revenue", metric_1=1000, metric_2=700),
        row("corporate", "Strategic KPI", metric_1=100, metric_2=90, metric_3=50),
        row("corporate", "Department KPI", metric_1=10, metric_2=8, metric_3=50,
            direction="LOWER_IS_BETTER"),
        row("operations", "Manpower", status="AT_RISK", due_date="2026-12-01"),
    ]
    snapshot = build_cockpit_snapshot(records, as_of=date(2026, 12, 5))
    assert snapshot["total_records"] == 12
    assert snapshot["production_attainment_pct"] == 90
    assert snapshot["equipment_utilization_pct"] == 80
    assert snapshot["procurement_fulfillment_pct"] == 75
    assert snapshot["vendor_on_time_pct"] == 80
    assert snapshot["inventory_below_reorder_count"] == 1
    assert snapshot["safety_incidents"] == 2
    assert snapshot["inspection_closure_pct"] == 80
    assert snapshot["environmental_non_compliance"] == 1
    assert snapshot["weighted_kpi_achievement_pct"] == 107.5
    assert snapshot["gross_contribution_by_currency"] == [{
        "currency": "IDR", "revenue": 1000, "cost_of_revenue": 700, "gross_contribution": 300
    }]
    assert snapshot["overdue_count"] == 1
    assert snapshot["risk_count"] >= 4


def test_snapshot_keeps_currency_totals_separate_and_handles_missing_denominators():
    records = [
        row("commercial", "Revenue", metric_1=100, metric_2=60, currency="IDR"),
        row("commercial", "Revenue", metric_1=50, metric_2=20, currency="USD"),
        row("operations", "Production", metric_1=10, metric_2=0),
    ]
    snapshot = build_cockpit_snapshot(records, as_of=date(2026, 12, 5))
    assert snapshot["production_attainment_pct"] is None
    assert [r["currency"] for r in snapshot["gross_contribution_by_currency"]] == ["IDR", "USD"]
    assert [r["gross_contribution"] for r in snapshot["gross_contribution_by_currency"]] == [40, 30]


def test_snapshot_does_not_mutate_source_records():
    source = row("operations", "Production", metric_1=10, metric_2=20)
    original = dict(source)
    build_cockpit_snapshot([source], as_of=date(2026, 12, 5))
    assert source == original


def test_period_filter_is_inclusive_and_does_not_mutate_records():
    from enterprise_intelligence.cockpit import filter_records_by_period

    first = row("operations", "Production", record_date="2026-11-30", metric_1=10, metric_2=20)
    middle = row("operations", "Production", record_date="2026-12-01", metric_1=15, metric_2=20)
    last = row("operations", "Production", record_date="2026-12-31", metric_1=20, metric_2=20)
    original = dict(middle)
    selected = filter_records_by_period(
        [first, middle, last], date(2026, 12, 1), date(2026, 12, 31)
    )
    assert selected == [middle, last]
    assert middle == original


def test_period_filter_rejects_reversed_dates_and_skips_invalid_source_dates():
    import pytest
    from enterprise_intelligence.cockpit import filter_records_by_period

    valid = row("operations", "Production", record_date="2026-12-05")
    invalid = row("operations", "Production", record_date="not-a-date")
    assert filter_records_by_period(
        [valid, invalid], date(2026, 12, 1), date(2026, 12, 10)
    ) == [valid]
    with pytest.raises(ValueError):
        filter_records_by_period([valid], date(2026, 12, 10), date(2026, 12, 1))
