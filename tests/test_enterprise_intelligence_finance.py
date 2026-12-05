from enterprise_intelligence.finance import build_financial_snapshot,build_monthly_cashflow,create_financial_record,list_financial_records
import sqlite3
import pytest

def _add(db,kind,currency="IDR",project="P-01",unit="Mining",budget=0,actual=0,forecast=0,date="2026-12-01"):
    return create_financial_record(record_date=date,project_id=project,business_unit=unit,record_type=kind,
      category="Test",currency=currency,budget_amount=budget,actual_amount=actual,forecast_amount=forecast,db_path=db)

def test_currency_safe_profitability_budget_and_contracts(tmp_path):
    db=tmp_path/"enterprise.sqlite3"
    _add(db,"REVENUE",budget=1000,actual=900,forecast=1100); _add(db,"COST",budget=600,actual=650,forecast=700)
    _add(db,"CONTRACT_BASE_VALUE",actual=2000); _add(db,"VARIATION_ORDER",actual=250)
    _add(db,"REVENUE",currency="USD",budget=100,actual=80,forecast=90)
    s=build_financial_snapshot(list_financial_records(db_path=db))
    assert s["currencies"]==["IDR","USD"]
    idr=next(r for r in s["by_currency"] if r["currency"]=="IDR")
    assert idr["gross_margin_actual"]==250 and idr["gross_margin_pct"]==pytest.approx(27.7777778)
    assert idr["contract_base_value"]==2000 and idr["variation_order_value"]==250
    assert next(r for r in s["by_currency"] if r["currency"]=="USD")["revenue_actual"]==80

def test_cashflow_actual_forecast_and_currency_segregation(tmp_path):
    db=tmp_path/"enterprise.sqlite3"
    _add(db,"CASH_IN",actual=500,forecast=600,date="2026-12-01")
    _add(db,"CASH_OUT",actual=200,forecast=250,date="2026-12-18")
    _add(db,"CASH_IN",currency="USD",actual=50,forecast=60)
    rows=build_monthly_cashflow(list_financial_records(db_path=db)); idr=next(r for r in rows if r["currency"]=="IDR")
    assert idr["net_cash_actual"]==300 and idr["net_cash_forecast"]==350 and len(rows)==2

def test_cost_variance_and_budget_utilization(tmp_path):
    db=tmp_path/"enterprise.sqlite3"; _add(db,"COST",budget=100,actual=125)
    row=build_financial_snapshot(list_financial_records(db_path=db))["budget_cost_variance_by_currency"][0]
    assert row["cost_variance_actual_vs_budget"]==25 and row["cost_budget_utilization_pct"]==125

def test_invalid_amount_type_and_date_rejected(tmp_path):
    db=tmp_path/"enterprise.sqlite3"
    with pytest.raises(ValueError,match="non-negative"): _add(db,"COST",actual=-1)
    with pytest.raises(ValueError,match="Unsupported"): _add(db,"DIVIDEND",actual=1)
    with pytest.raises(ValueError,match="YYYY-MM-DD"):
        create_financial_record(record_date="01/12/2026",project_id="P",business_unit="Mining",record_type="COST",category="Fuel",currency="IDR",db_path=db)

def test_legacy_project_control_database_is_untouched(tmp_path):
    legacy=tmp_path/"project_control.sqlite3"
    with sqlite3.connect(legacy) as c: c.execute("CREATE TABLE legacy_marker(value TEXT)"); c.execute("INSERT INTO legacy_marker VALUES('preserve')")
    _add(tmp_path/"enterprise.sqlite3","REVENUE",actual=100)
    with sqlite3.connect(legacy) as c:
        assert c.execute("SELECT value FROM legacy_marker").fetchone()==("preserve",)
        assert c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()==[("legacy_marker",)]
