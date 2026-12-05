"""COO strategic objectives, KPI scorecards and initiative tracking."""
from __future__ import annotations
import math
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from enterprise_intelligence.store import _session, initialize_database

DIRECTIONS = {"HIGHER_IS_BETTER", "LOWER_IS_BETTER"}
OBJECTIVE_STATUSES = {"PLANNED", "ACTIVE", "ON_HOLD", "COMPLETED"}
INITIATIVE_STATUSES = {"PLANNED", "IN_PROGRESS", "BLOCKED", "COMPLETED"}

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()

def _date(value: str, label: str) -> str:
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError as exc:
        raise ValueError(f"{label} must use YYYY-MM-DD format.") from exc

def _ensure_tables(db_path: str | Path | None = None) -> None:
    initialize_database(db_path)
    with _session(db_path) as connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS coo_strategic_objectives (
            id INTEGER PRIMARY KEY AUTOINCREMENT, objective_code TEXT NOT NULL UNIQUE,
            business_unit TEXT NOT NULL, pillar TEXT NOT NULL, title TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '', owner TEXT NOT NULL, start_date TEXT NOT NULL,
            end_date TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('PLANNED','ACTIVE','ON_HOLD','COMPLETED')),
            created_at TEXT NOT NULL)""")
        connection.execute("""CREATE TABLE IF NOT EXISTS coo_strategic_kpis (
            id INTEGER PRIMARY KEY AUTOINCREMENT, objective_id INTEGER NOT NULL,
            kpi_name TEXT NOT NULL, period_start TEXT NOT NULL, period_end TEXT NOT NULL,
            target_value REAL NOT NULL, actual_value REAL NOT NULL, unit TEXT NOT NULL DEFAULT '',
            direction TEXT NOT NULL CHECK(direction IN ('HIGHER_IS_BETTER','LOWER_IS_BETTER')),
            weight REAL NOT NULL, owner TEXT NOT NULL, evidence TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL, FOREIGN KEY(objective_id) REFERENCES coo_strategic_objectives(id))""")
        connection.execute("""CREATE TABLE IF NOT EXISTS coo_strategic_initiatives (
            id INTEGER PRIMARY KEY AUTOINCREMENT, objective_id INTEGER NOT NULL,
            title TEXT NOT NULL, owner TEXT NOT NULL, due_date TEXT NOT NULL,
            progress_pct REAL NOT NULL DEFAULT 0, status TEXT NOT NULL CHECK(status IN ('PLANNED','IN_PROGRESS','BLOCKED','COMPLETED')),
            budget_value REAL, currency TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
            FOREIGN KEY(objective_id) REFERENCES coo_strategic_objectives(id))""")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_coo_strategy_kpi_objective_period ON coo_strategic_kpis(objective_id, period_end)")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_coo_strategy_initiative_objective_due ON coo_strategic_initiatives(objective_id, due_date, status)")

def create_objective(*, objective_code: str, business_unit: str, pillar: str, title: str,
                     owner: str, start_date: str, end_date: str, description: str = "",
                     status: str = "ACTIVE", db_path: str | Path | None = None) -> int:
    code, unit, pillar, title, owner = (str(v).strip() for v in (objective_code,business_unit,pillar,title,owner))
    if not all((code,unit,pillar,title,owner)):
        raise ValueError("Objective code, business unit, pillar, title and owner are required.")
    start,end = _date(start_date,"Start date"),_date(end_date,"End date")
    if start > end: raise ValueError("Objective start date must not be after end date.")
    status = str(status).upper()
    if status not in OBJECTIVE_STATUSES: raise ValueError("Unsupported objective status.")
    _ensure_tables(db_path)
    with _session(db_path) as connection:
        cursor=connection.execute("""INSERT INTO coo_strategic_objectives
            (objective_code,business_unit,pillar,title,description,owner,start_date,end_date,status,created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (code,unit,pillar,title,str(description).strip(),owner,start,end,status,_now()))
        return int(cursor.lastrowid)

def list_objectives(*, business_unit: str | None = None, status: str | None = None,
                    db_path: str | Path | None = None) -> list[dict[str,Any]]:
    _ensure_tables(db_path); clauses=[]; params=[]
    if business_unit and business_unit != "ALL": clauses.append("business_unit = ?"); params.append(str(business_unit))
    if status and status != "ALL":
        normalized=str(status).upper()
        if normalized not in OBJECTIVE_STATUSES: raise ValueError("Unsupported objective status.")
        clauses.append("status = ?"); params.append(normalized)
    sql="SELECT * FROM coo_strategic_objectives"+(" WHERE "+" AND ".join(clauses) if clauses else "")+" ORDER BY end_date, objective_code"
    with _session(db_path) as connection: return [dict(r) for r in connection.execute(sql,params).fetchall()]

def create_kpi(*, objective_id: int, kpi_name: str, period_start: str, period_end: str,
               target_value: float, actual_value: float, weight: float, owner: str,
               unit: str = "", direction: str = "HIGHER_IS_BETTER", evidence: str = "",
               db_path: str | Path | None = None) -> int:
    name,owner=str(kpi_name).strip(),str(owner).strip()
    if not name or not owner: raise ValueError("KPI name and owner are required.")
    start,end=_date(period_start,"KPI period start"),_date(period_end,"KPI period end")
    if start>end: raise ValueError("KPI period start must not be after period end.")
    direction=str(direction).upper()
    if direction not in DIRECTIONS: raise ValueError("Unsupported KPI direction.")
    target,actual,weight=float(target_value),float(actual_value),float(weight)
    if not all(math.isfinite(v) for v in (target,actual,weight)): raise ValueError("KPI values must be finite numbers.")
    if target<=0 or weight<=0 or actual<0: raise ValueError("Target and weight must be positive; actual cannot be negative.")
    _ensure_tables(db_path)
    with _session(db_path) as connection:
        if connection.execute("SELECT 1 FROM coo_strategic_objectives WHERE id=?",(int(objective_id),)).fetchone() is None:
            raise ValueError("Strategic objective not found.")
        cursor=connection.execute("""INSERT INTO coo_strategic_kpis
            (objective_id,kpi_name,period_start,period_end,target_value,actual_value,unit,direction,weight,owner,evidence,created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (int(objective_id),name,start,end,target,actual,str(unit).strip(),direction,weight,owner,str(evidence).strip(),_now()))
        return int(cursor.lastrowid)

def create_initiative(*, objective_id: int, title: str, owner: str, due_date: str,
                      progress_pct: float = 0, status: str = "PLANNED",
                      budget_value: float | None = None, currency: str = "",
                      notes: str = "", db_path: str | Path | None = None) -> int:
    title,owner=str(title).strip(),str(owner).strip()
    if not title or not owner: raise ValueError("Initiative title and owner are required.")
    due=_date(due_date,"Initiative due date"); progress=float(progress_pct); status=str(status).upper()
    if not math.isfinite(progress) or not 0<=progress<=100: raise ValueError("Initiative progress must be between 0 and 100.")
    if status not in INITIATIVE_STATUSES: raise ValueError("Unsupported initiative status.")
    if status=="COMPLETED" and progress!=100: raise ValueError("Completed initiatives must have 100% progress.")
    budget=None if budget_value is None else float(budget_value)
    if budget is not None and (not math.isfinite(budget) or budget<0): raise ValueError("Budget must be a finite non-negative number.")
    currency=str(currency).strip().upper()
    if budget is not None and not currency: raise ValueError("Currency is required when a budget is supplied.")
    _ensure_tables(db_path); now=_now()
    with _session(db_path) as connection:
        if connection.execute("SELECT 1 FROM coo_strategic_objectives WHERE id=?",(int(objective_id),)).fetchone() is None:
            raise ValueError("Strategic objective not found.")
        cursor=connection.execute("""INSERT INTO coo_strategic_initiatives
            (objective_id,title,owner,due_date,progress_pct,status,budget_value,currency,notes,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (int(objective_id),title,owner,due,progress,status,budget,currency,str(notes).strip(),now,now))
        return int(cursor.lastrowid)

def list_kpis(*, objective_id: int | None = None, db_path: str | Path | None = None) -> list[dict[str,Any]]:
    _ensure_tables(db_path)
    sql="""SELECT k.*,o.objective_code,o.title AS objective_title,o.business_unit
           FROM coo_strategic_kpis k JOIN coo_strategic_objectives o ON o.id=k.objective_id"""
    params=[]
    if objective_id is not None: sql+=" WHERE k.objective_id=?"; params.append(int(objective_id))
    sql+=" ORDER BY k.period_end DESC,k.id DESC"
    with _session(db_path) as connection: return [dict(r) for r in connection.execute(sql,params).fetchall()]

def list_initiatives(*, objective_id: int | None = None, db_path: str | Path | None = None) -> list[dict[str,Any]]:
    _ensure_tables(db_path)
    sql="""SELECT i.*,o.objective_code,o.title AS objective_title,o.business_unit
           FROM coo_strategic_initiatives i JOIN coo_strategic_objectives o ON o.id=i.objective_id"""
    params=[]
    if objective_id is not None: sql+=" WHERE i.objective_id=?"; params.append(int(objective_id))
    sql+=" ORDER BY i.due_date,i.id"
    with _session(db_path) as connection: return [dict(r) for r in connection.execute(sql,params).fetchall()]

def score_kpi(row: dict[str,Any]) -> dict[str,Any]:
    target,actual,weight=(float(row.get(k) or 0) for k in ("target_value","actual_value","weight"))
    direction=str(row.get("direction") or "HIGHER_IS_BETTER")
    if target<=0 or weight<=0 or actual<0 or direction not in DIRECTIONS:
        raise ValueError("KPI row has invalid target, actual, weight or direction.")
    ratio=actual/target if direction=="HIGHER_IS_BETTER" else (target/actual if actual>0 else 2.0)
    attainment=min(max(ratio,0.0),2.0)*100.0
    status="ON_TRACK" if attainment>=100 else "AT_RISK" if attainment>=80 else "OFF_TRACK"
    return {**row,"attainment_pct":attainment,"performance_status":status}

def summarize_strategy(objectives: list[dict[str,Any]], kpis: list[dict[str,Any]],
                       initiatives: list[dict[str,Any]], *, as_of: date | None = None) -> dict[str,Any]:
    cutoff=as_of or date.today(); scored=[score_kpi(r) for r in kpis]
    total_weight=sum(r["weight"] for r in scored)
    weighted=sum(r["attainment_pct"]*r["weight"] for r in scored)/total_weight if total_weight else None
    overdue=[]
    for row in initiatives:
        if str(row.get("status","")).upper()=="COMPLETED": continue
        try:
            if date.fromisoformat(str(row.get("due_date","")))<cutoff: overdue.append(row)
        except ValueError: continue
    return {
        "objectives":len(objectives),
        "active_objectives":sum(str(r.get("status","")).upper()=="ACTIVE" for r in objectives),
        "kpis":len(scored),"weighted_kpi_attainment_pct":weighted,
        "on_track_kpis":sum(r["performance_status"]=="ON_TRACK" for r in scored),
        "at_risk_kpis":sum(r["performance_status"]=="AT_RISK" for r in scored),
        "off_track_kpis":sum(r["performance_status"]=="OFF_TRACK" for r in scored),
        "initiatives":len(initiatives),
        "blocked_initiatives":sum(str(r.get("status","")).upper()=="BLOCKED" for r in initiatives),
        "overdue_initiatives":len(overdue),
        "initiative_average_progress_pct":sum(float(r.get("progress_pct") or 0) for r in initiatives)/len(initiatives) if initiatives else None,
        "scored_kpis":scored,"overdue_initiative_rows":overdue,
    }
