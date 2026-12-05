"""COO enterprise risk register, treatment tracking and review history."""
from __future__ import annotations
import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from enterprise_intelligence.store import _session, initialize_database

CATEGORIES={"STRATEGIC","OPERATIONAL","FINANCIAL","HSE","ENVIRONMENTAL","COMMERCIAL","SUPPLY_CHAIN","COMPLIANCE","CYBER"}
STATUSES={"IDENTIFIED","TREATING","ACCEPTED","CLOSED"}
RESPONSES={"AVOID","MITIGATE","TRANSFER","ACCEPT"}
LIKELIHOOD=range(1,6)
IMPACT=range(1,6)

def _now(): return datetime.now(timezone.utc).isoformat()
def _date(value,label):
    try: return date.fromisoformat(str(value)).isoformat()
    except (TypeError,ValueError) as exc: raise ValueError(f"{label} must use YYYY-MM-DD format.") from exc

def _ensure(db_path=None):
    initialize_database(db_path)
    with _session(db_path) as c:
        c.execute("""CREATE TABLE IF NOT EXISTS coo_enterprise_risks (
            id INTEGER PRIMARY KEY AUTOINCREMENT, risk_code TEXT NOT NULL UNIQUE,
            project_id TEXT NOT NULL DEFAULT '', business_unit TEXT NOT NULL,
            category TEXT NOT NULL, title TEXT NOT NULL, cause TEXT NOT NULL DEFAULT '',
            consequence TEXT NOT NULL DEFAULT '', owner TEXT NOT NULL,
            likelihood INTEGER NOT NULL CHECK(likelihood BETWEEN 1 AND 5),
            impact INTEGER NOT NULL CHECK(impact BETWEEN 1 AND 5),
            response TEXT NOT NULL CHECK(response IN ('AVOID','MITIGATE','TRANSFER','ACCEPT')),
            treatment_plan TEXT NOT NULL DEFAULT '', due_date TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('IDENTIFIED','TREATING','ACCEPTED','CLOSED')),
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""")
        c.execute("CREATE INDEX IF NOT EXISTS idx_coo_risks_project_status ON coo_enterprise_risks(project_id,status,due_date)")
        c.execute("""CREATE TABLE IF NOT EXISTS coo_risk_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT, risk_id INTEGER NOT NULL,
            review_date TEXT NOT NULL, reviewer TEXT NOT NULL,
            likelihood INTEGER NOT NULL CHECK(likelihood BETWEEN 1 AND 5),
            impact INTEGER NOT NULL CHECK(impact BETWEEN 1 AND 5),
            control_effectiveness TEXT NOT NULL CHECK(control_effectiveness IN ('EFFECTIVE','PARTIAL','INEFFECTIVE','NOT_ASSESSED')),
            evidence TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            FOREIGN KEY(risk_id) REFERENCES coo_enterprise_risks(id))""")
        c.execute("CREATE INDEX IF NOT EXISTS idx_coo_risk_reviews_risk_date ON coo_risk_reviews(risk_id,review_date,id)")

def _score(likelihood,impact):
    if int(likelihood) not in LIKELIHOOD or int(impact) not in IMPACT:
        raise ValueError("Likelihood and impact must be integers from 1 to 5.")
    score=int(likelihood)*int(impact)
    return score,("CRITICAL" if score>=20 else "HIGH" if score>=12 else "MEDIUM" if score>=6 else "LOW")

def create_risk(*,risk_code,business_unit,category,title,owner,likelihood,impact,due_date,
                project_id="",cause="",consequence="",response="MITIGATE",treatment_plan="",
                status="IDENTIFIED",db_path=None):
    code,unit,cat,title,owner=(str(v).strip() for v in (risk_code,business_unit,category,title,owner))
    if not all((code,unit,cat,title,owner)): raise ValueError("Risk code, business unit, category, title and owner are required.")
    cat,response,status=cat.upper(),str(response).upper(),str(status).upper()
    if cat not in CATEGORIES: raise ValueError("Unsupported risk category.")
    if response not in RESPONSES or status not in STATUSES: raise ValueError("Unsupported response or status.")
    likelihood,impact=int(likelihood),int(impact); _score(likelihood,impact); due=_date(due_date,"Due date")
    _ensure(db_path); now=_now()
    with _session(db_path) as c:
        cur=c.execute("""INSERT INTO coo_enterprise_risks
        (risk_code,project_id,business_unit,category,title,cause,consequence,owner,likelihood,impact,response,treatment_plan,due_date,status,created_at,updated_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (code,str(project_id).strip(),unit,cat,title,str(cause).strip(),str(consequence).strip(),owner,likelihood,impact,response,str(treatment_plan).strip(),due,status,now,now))
        return int(cur.lastrowid)

def list_risks(*,project_id=None,status=None,category=None,db_path=None):
    _ensure(db_path); clauses=[]; params=[]
    for field,value in (("project_id",project_id),("status",status),("category",category)):
        if value and value!="ALL":
            clauses.append(field+" = ?"); params.append(str(value).upper() if field in {"status","category"} else str(value))
    sql="SELECT * FROM coo_enterprise_risks"+(" WHERE "+" AND ".join(clauses) if clauses else "")+" ORDER BY due_date,risk_code"
    with _session(db_path) as c: rows=[dict(r) for r in c.execute(sql,params).fetchall()]
    for row in rows: row["risk_score"],row["risk_level"]=_score(row["likelihood"],row["impact"])
    return rows

def update_risk(risk_id,*,db_path=None,**changes):
    allowed={"owner","response","treatment_plan","due_date","status","likelihood","impact"}
    unknown=set(changes)-allowed
    if unknown: raise ValueError("Unsupported fields: "+", ".join(sorted(unknown)))
    if not changes: raise ValueError("At least one risk field must be supplied.")
    values=dict(changes)
    if "owner" in values and not str(values["owner"]).strip(): raise ValueError("Risk owner cannot be blank.")
    if "response" in values:
        values["response"]=str(values["response"]).upper()
        if values["response"] not in RESPONSES: raise ValueError("Unsupported response.")
    if "status" in values:
        values["status"]=str(values["status"]).upper()
        if values["status"] not in STATUSES: raise ValueError("Unsupported status.")
    if "due_date" in values: values["due_date"]=_date(values["due_date"],"Due date")
    for key in ("likelihood","impact"):
        if key in values: values[key]=int(values[key])
    if "likelihood" in values or "impact" in values:
        _score(values.get("likelihood",1),values.get("impact",1))
    if "owner" in values or "treatment_plan" in values: values={k:str(v).strip() for k,v in values.items() if k in {"owner","treatment_plan"}} | {k:v for k,v in values.items() if k not in {"owner","treatment_plan"}}
    _ensure(db_path)
    with _session(db_path) as c:
        cur=c.execute("UPDATE coo_enterprise_risks SET "+", ".join(k+" = ?" for k in values)+", updated_at = ? WHERE id = ?",
                      [*values.values(),_now(),int(risk_id)])
        if cur.rowcount!=1: raise ValueError("Risk not found.")

def add_risk_review(*,risk_id,review_date,reviewer,likelihood,impact,control_effectiveness="NOT_ASSESSED",evidence="",notes="",db_path=None):
    reviewer=str(reviewer).strip(); effectiveness=str(control_effectiveness).upper()
    if not reviewer: raise ValueError("Reviewer is required.")
    if effectiveness not in {"EFFECTIVE","PARTIAL","INEFFECTIVE","NOT_ASSESSED"}: raise ValueError("Unsupported control effectiveness.")
    likelihood,impact=int(likelihood),int(impact); _score(likelihood,impact); review_date=_date(review_date,"Review date")
    _ensure(db_path)
    with _session(db_path) as c:
        if c.execute("SELECT 1 FROM coo_enterprise_risks WHERE id=?",(int(risk_id),)).fetchone() is None: raise ValueError("Risk not found.")
        cur=c.execute("""INSERT INTO coo_risk_reviews(risk_id,review_date,reviewer,likelihood,impact,control_effectiveness,evidence,notes,created_at)
        VALUES(?,?,?,?,?,?,?,?,?)""",(int(risk_id),review_date,reviewer,likelihood,impact,effectiveness,str(evidence).strip(),str(notes).strip(),_now()))
        return int(cur.lastrowid)

def list_risk_reviews(risk_id,*,db_path=None):
    _ensure(db_path)
    with _session(db_path) as c: return [dict(r) for r in c.execute("SELECT * FROM coo_risk_reviews WHERE risk_id=? ORDER BY review_date DESC,id DESC",(int(risk_id),)).fetchall()]
