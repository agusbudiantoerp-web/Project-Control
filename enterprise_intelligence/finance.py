"""Currency-safe COO financial and business performance intelligence."""
from __future__ import annotations
import math
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from enterprise_intelligence.store import _session, initialize_database

RECORD_TYPES={"REVENUE","COST","CASH_IN","CASH_OUT","CONTRACT_BASE_VALUE","VARIATION_ORDER"}
PERIOD_TYPES={"MONTHLY","QUARTERLY","ANNUAL","AD_HOC"}

def _now(): return datetime.now(timezone.utc).isoformat()

def _validate_date(value):
    try: return date.fromisoformat(str(value)).isoformat()
    except ValueError as exc: raise ValueError("Record date must use YYYY-MM-DD format.") from exc

def _ensure_tables(db_path=None):
    initialize_database(db_path)
    with _session(db_path) as c:
        c.execute("""CREATE TABLE IF NOT EXISTS coo_financial_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT, record_date TEXT NOT NULL,
            period_type TEXT NOT NULL CHECK(period_type IN ('MONTHLY','QUARTERLY','ANNUAL','AD_HOC')),
            project_id TEXT NOT NULL,business_unit TEXT NOT NULL,
            record_type TEXT NOT NULL CHECK(record_type IN ('REVENUE','COST','CASH_IN','CASH_OUT','CONTRACT_BASE_VALUE','VARIATION_ORDER')),
            category TEXT NOT NULL,description TEXT NOT NULL DEFAULT '',currency TEXT NOT NULL,
            budget_amount REAL NOT NULL DEFAULT 0,actual_amount REAL NOT NULL DEFAULT 0,
            forecast_amount REAL NOT NULL DEFAULT 0,source_reference TEXT NOT NULL DEFAULT '',
            owner TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL)""")
        c.execute("CREATE INDEX IF NOT EXISTS idx_coo_finance_scope_date ON coo_financial_records(project_id,business_unit,record_date,currency)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_coo_finance_type_currency ON coo_financial_records(record_type,currency,record_date)")

def create_financial_record(*,record_date,project_id,business_unit,record_type,category,currency,
    budget_amount=0,actual_amount=0,forecast_amount=0,period_type="MONTHLY",description="",
    source_reference="",owner="",db_path=None):
    project_id,business_unit=str(project_id).strip(),str(business_unit).strip()
    category,currency=str(category).strip(),str(currency).strip().upper()
    record_type,period_type=str(record_type).upper(),str(period_type).upper()
    if not all((project_id,business_unit,category,currency)): raise ValueError("Project ID, business unit, category and currency are required.")
    if record_type not in RECORD_TYPES: raise ValueError("Unsupported financial record type.")
    if period_type not in PERIOD_TYPES: raise ValueError("Unsupported reporting period type.")
    record_date=_validate_date(record_date)
    amounts=[float(budget_amount),float(actual_amount),float(forecast_amount)]
    if not all(math.isfinite(v) and v>=0 for v in amounts): raise ValueError("Budget, actual and forecast amounts must be finite non-negative numbers.")
    if record_type in {"CASH_IN","CASH_OUT","CONTRACT_BASE_VALUE","VARIATION_ORDER"} and amounts[0]!=0:
        raise ValueError("Budget amount is reserved for revenue and cost records.")
    _ensure_tables(db_path)
    with _session(db_path) as c:
        cur=c.execute("""INSERT INTO coo_financial_records
        (record_date,period_type,project_id,business_unit,record_type,category,description,currency,
         budget_amount,actual_amount,forecast_amount,source_reference,owner,created_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (record_date,period_type,project_id,business_unit,record_type,category,str(description).strip(),
         currency,*amounts,str(source_reference).strip(),str(owner).strip(),_now()))
        return int(cur.lastrowid)

def list_financial_records(*,project_id=None,business_unit=None,currency=None,record_type=None,
    start_date=None,end_date=None,db_path=None):
    _ensure_tables(db_path); clauses=[]; params=[]
    for field,value in (("project_id",project_id),("business_unit",business_unit),("currency",currency)):
        if value and value!="ALL": clauses.append(f"{field} = ?"); params.append(str(value).upper() if field=="currency" else str(value))
    if record_type and record_type!="ALL":
        kind=str(record_type).upper()
        if kind not in RECORD_TYPES: raise ValueError("Unsupported financial record type.")
        clauses.append("record_type = ?"); params.append(kind)
    if start_date: clauses.append("record_date >= ?"); params.append(_validate_date(start_date))
    if end_date: clauses.append("record_date <= ?"); params.append(_validate_date(end_date))
    if start_date and end_date and start_date>end_date: raise ValueError("Start date must not be after end date.")
    sql="SELECT * FROM coo_financial_records"+(" WHERE "+" AND ".join(clauses) if clauses else "")+" ORDER BY record_date DESC,id DESC"
    with _session(db_path) as c: return [dict(r) for r in c.execute(sql,params).fetchall()]

def _sum(rows,field): return sum(float(r.get(field) or 0) for r in rows)

def _group_summary(rows,keys):
    groups={}
    for row in rows: groups.setdefault(tuple(str(row.get(k) or "") for k in keys),[]).append(row)
    result=[]
    for key,group in sorted(groups.items()):
        kinds={kind:[r for r in group if r["record_type"]==kind] for kind in RECORD_TYPES}
        rev,cost=kinds["REVENUE"],kinds["COST"]
        cashin,cashout=kinds["CASH_IN"],kinds["CASH_OUT"]
        ra,ca=_sum(rev,"actual_amount"),_sum(cost,"actual_amount")
        rf,cf=_sum(rev,"forecast_amount"),_sum(cost,"forecast_amount")
        result.append({**dict(zip(keys,key)),
          "revenue_budget":_sum(rev,"budget_amount"),"revenue_actual":ra,"revenue_forecast":rf,
          "cost_budget":_sum(cost,"budget_amount"),"cost_actual":ca,"cost_forecast":cf,
          "gross_margin_actual":ra-ca,"gross_margin_pct":(ra-ca)/ra*100 if ra else None,
          "gross_margin_forecast":rf-cf,"cash_in_actual":_sum(cashin,"actual_amount"),
          "cash_out_actual":_sum(cashout,"actual_amount"),
          "net_cash_actual":_sum(cashin,"actual_amount")-_sum(cashout,"actual_amount"),
          "net_cash_forecast":_sum(cashin,"forecast_amount")-_sum(cashout,"forecast_amount"),
          "contract_base_value":_sum(kinds["CONTRACT_BASE_VALUE"],"actual_amount"),
          "variation_order_value":_sum(kinds["VARIATION_ORDER"],"actual_amount"),"record_count":len(group)})
    return result

def build_financial_snapshot(records):
    currencies=sorted({str(r.get("currency") or "UNSPECIFIED") for r in records})
    by_currency=_group_summary(records,("currency",))
    by_project=_group_summary(records,("currency","project_id"))
    by_business_unit=_group_summary(records,("currency","business_unit"))
    return {"record_count":len(records),"currencies":currencies,"by_currency":by_currency,
      "by_project":by_project,"by_business_unit":by_business_unit,
      "budget_cost_variance_by_currency":[{**r,
       "cost_variance_actual_vs_budget":r["cost_actual"]-r["cost_budget"],
       "cost_budget_utilization_pct":r["cost_actual"]/r["cost_budget"]*100 if r["cost_budget"] else None,
       "revenue_variance_actual_vs_budget":r["revenue_actual"]-r["revenue_budget"]} for r in by_currency]}

def build_monthly_cashflow(records):
    groups={}
    for r in records:
        if r.get("record_type") not in {"CASH_IN","CASH_OUT"}: continue
        groups.setdefault((str(r.get("currency") or "UNSPECIFIED"),str(r.get("record_date",""))[:7]),[]).append(r)
    result=[]
    for (currency,month),group in sorted(groups.items()):
        ins=[r for r in group if r["record_type"]=="CASH_IN"]; outs=[r for r in group if r["record_type"]=="CASH_OUT"]
        incoming,outgoing=_sum(ins,"actual_amount"),_sum(outs,"actual_amount")
        result.append({"currency":currency,"month":month,"cash_in_actual":incoming,"cash_out_actual":outgoing,
          "net_cash_actual":incoming-outgoing,"net_cash_forecast":_sum(ins,"forecast_amount")-_sum(outs,"forecast_amount")})
    return result
