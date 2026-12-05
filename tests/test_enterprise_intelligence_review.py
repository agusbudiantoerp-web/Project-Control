from datetime import date
import pytest
from enterprise_intelligence.review import build_enterprise_review


def test_review_combines_domains_and_keeps_currency_separate():
    operational=[
      {"domain":"operations","project_id":"P1","record_date":"2026-12-03","category":"Production","item":"Tonnes","metric_1":900,"metric_2":1000,"metric_3":0,"metric_4":0,"status":"OPEN","direction":"HIGHER_IS_BETTER"},
      {"domain":"hse","project_id":"P1","record_date":"2026-12-03","category":"Environment","item":"Permit finding","metric_1":1,"metric_2":0,"metric_3":0,"metric_4":0,"status":"OPEN","direction":"HIGHER_IS_BETTER","owner":"HSE"},
    ]
    financial=[
      {"record_date":"2026-12-03","currency":"IDR","record_type":"REVENUE","project_id":"P1","business_unit":"Mining","budget_amount":1000,"actual_amount":900,"forecast_amount":950},
      {"record_date":"2026-12-03","currency":"IDR","record_type":"COST","project_id":"P1","business_unit":"Mining","budget_amount":500,"actual_amount":600,"forecast_amount":620},
      {"record_date":"2026-12-03","currency":"USD","record_type":"REVENUE","project_id":"P1","business_unit":"Mining","budget_amount":100,"actual_amount":80,"forecast_amount":90},
    ]
    result=build_enterprise_review(operational_records=operational,financial_records=financial,
      objectives=[],kpis=[],initiatives=[],actions=[],start_date=date(2026,12,1),end_date=date(2026,12,5))
    assert result["operational"]["production_attainment_pct"]==90
    assert result["financial"]["currencies"]==["IDR","USD"]
    assert result["financial"]["by_currency"][0]["gross_margin_actual"]==300
    assert result["escalations"]["critical"]==1
    assert result["management_attention_count"]==1


def test_review_filters_reporting_period_and_does_not_mutate_inputs():
    op={"domain":"operations","project_id":"P1","record_date":"2026-11-30","category":"Production","item":"Tonnes","metric_1":100,"metric_2":100,"status":"OPEN"}
    finance={"record_date":"2026-12-01","currency":"IDR","record_type":"COST","project_id":"P1","business_unit":"Mining","budget_amount":100,"actual_amount":120,"forecast_amount":130}
    original_op=dict(op); original_fin=dict(finance)
    result=build_enterprise_review(operational_records=[op],financial_records=[finance],
      objectives=[],kpis=[],initiatives=[],actions=[],start_date=date(2026,12,1),end_date=date(2026,12,31))
    assert result["operational_record_count"]==0
    assert result["financial_record_count"]==1
    assert op==original_op and finance==original_fin


def test_review_period_reversal_rejected():
    with pytest.raises(ValueError,match="Start date"):
      build_enterprise_review(operational_records=[],financial_records=[],objectives=[],kpis=[],
        initiatives=[],actions=[],start_date=date(2026,12,31),end_date=date(2026,12,1))


def test_strategy_kpis_selected_by_period_and_action_blockers_counted():
    kpis=[{"period_start":"2026-12-01","period_end":"2026-12-31","target_value":100,"actual_value":50,
      "weight":1,"direction":"HIGHER_IS_BETTER","kpi_name":"Safety closure"},
      {"period_start":"2026-10-01","period_end":"2026-10-31","target_value":100,"actual_value":100,
      "weight":1,"direction":"HIGHER_IS_BETTER","kpi_name":"Old KPI"}]
    actions=[{"id":4,"project_id":"P1","status":"BLOCKED","priority":"HIGH","due_date":"2026-12-30","owner":"PM"}]
    result=build_enterprise_review(operational_records=[],financial_records=[],objectives=[],kpis=kpis,
      initiatives=[],actions=actions,start_date=date(2026,12,1),end_date=date(2026,12,31))
    assert result["strategy"]["kpis"]==1
    assert result["actions"]["blocked"]==1
    assert result["escalations"]["high"]==1
