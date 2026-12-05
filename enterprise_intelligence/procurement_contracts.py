"""COO procurement and contract intelligence; isolated from the legacy project database."""
from __future__ import annotations
import math
from datetime import date,datetime,timezone
from enterprise_intelligence.store import _session,initialize_database
SUPPLIER_STATUSES={"ACTIVE","CONDITIONAL","SUSPENDED","BLACKLISTED"}
BID_STATUSES={"DRAFT","EVALUATED","AWARDED","REJECTED","CANCELLED"}
CONTRACT_STATUSES={"DRAFT","ACTIVE","AT_RISK","COMPLETED","TERMINATED"}
OBLIGATION_STATUSES={"OPEN","IN_PROGRESS","COMPLETED","OVERDUE","WAIVED"}
def _now(): return datetime.now(timezone.utc).isoformat()
def _req(v,n):
 s=str(v or "").strip()
 if not s: raise ValueError(n+" is required.")
 return s
def _date(v,n):
 try:return date.fromisoformat(str(v)).isoformat()
 except (TypeError,ValueError) as e:raise ValueError(n+" must use YYYY-MM-DD.") from e
def _num(v,n,maximum=None):
 try:x=float(v)
 except (TypeError,ValueError) as e:raise ValueError(n+" must be numeric.") from e
 if not math.isfinite(x) or x<0 or (maximum is not None and x>maximum):raise ValueError(n+" is outside its valid range.")
 return x
def _ensure(db=None):
 initialize_database(db)
 with _session(db) as c:
  c.execute("""CREATE TABLE IF NOT EXISTS coo_procurement_suppliers(id INTEGER PRIMARY KEY,supplier_code TEXT UNIQUE NOT NULL,supplier_name TEXT NOT NULL,category TEXT NOT NULL,country TEXT NOT NULL,owner TEXT NOT NULL,quality_score REAL NOT NULL,delivery_score REAL NOT NULL,hse_score REAL NOT NULL,cost_score REAL NOT NULL,responsiveness_score REAL NOT NULL,status TEXT NOT NULL,notes TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL)""")
  c.execute("""CREATE TABLE IF NOT EXISTS coo_procurement_bids(id INTEGER PRIMARY KEY,tender_code TEXT NOT NULL,supplier_name TEXT NOT NULL,currency TEXT NOT NULL,bid_amount REAL NOT NULL,technical_score REAL NOT NULL,commercial_score REAL NOT NULL,compliance_pass INTEGER NOT NULL,status TEXT NOT NULL,evaluator TEXT NOT NULL,notes TEXT NOT NULL,created_at TEXT NOT NULL)""")
  c.execute("""CREATE TABLE IF NOT EXISTS coo_procurement_contracts(id INTEGER PRIMARY KEY,contract_code TEXT UNIQUE NOT NULL,title TEXT NOT NULL,supplier_name TEXT NOT NULL,business_unit TEXT NOT NULL,currency TEXT NOT NULL,contract_value REAL NOT NULL,start_date TEXT NOT NULL,end_date TEXT NOT NULL,owner TEXT NOT NULL,status TEXT NOT NULL,variation_value REAL NOT NULL,claims_value REAL NOT NULL,notes TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL)""")
  c.execute("""CREATE TABLE IF NOT EXISTS coo_procurement_obligations(id INTEGER PRIMARY KEY,contract_id INTEGER NOT NULL,obligation TEXT NOT NULL,owner TEXT NOT NULL,due_date TEXT NOT NULL,status TEXT NOT NULL,evidence_reference TEXT NOT NULL,notes TEXT NOT NULL,created_at TEXT NOT NULL,FOREIGN KEY(contract_id) REFERENCES coo_procurement_contracts(id))""")
  c.execute("""CREATE TABLE IF NOT EXISTS coo_procurement_savings(id INTEGER PRIMARY KEY,reference_code TEXT NOT NULL,supplier_name TEXT NOT NULL,category TEXT NOT NULL,currency TEXT NOT NULL,baseline_amount REAL NOT NULL,awarded_amount REAL NOT NULL,realized_amount REAL NOT NULL,status TEXT NOT NULL,owner TEXT NOT NULL,evidence_reference TEXT NOT NULL,created_at TEXT NOT NULL)""")
def add_supplier(*,supplier_code,supplier_name,category,owner,quality_score,delivery_score,hse_score,cost_score,responsiveness_score,country="",status="ACTIVE",notes="",db_path=None):
 vals=[_num(v,"Score",100) for v in (quality_score,delivery_score,hse_score,cost_score,responsiveness_score)];status=str(status).upper()
 if status not in SUPPLIER_STATUSES:raise ValueError("Unsupported supplier status.")
 _ensure(db_path)
 with _session(db_path) as c:
  x=c.execute("INSERT INTO coo_procurement_suppliers(supplier_code,supplier_name,category,country,owner,quality_score,delivery_score,hse_score,cost_score,responsiveness_score,status,notes,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(_req(supplier_code,"Supplier code"),_req(supplier_name,"Supplier name"),_req(category,"Category"),str(country),_req(owner,"Owner"),*vals,status,str(notes),_now(),_now()))
  return x.lastrowid
def list_suppliers(*,db_path=None):
 _ensure(db_path)
 with _session(db_path) as c:rows=[dict(x) for x in c.execute("SELECT * FROM coo_procurement_suppliers ORDER BY supplier_name")]
 for r in rows:r["performance_score"]=round(sum(r[k]*w for k,w in zip(("quality_score","delivery_score","hse_score","cost_score","responsiveness_score"),(.25,.25,.20,.20,.10))),2)
 return rows
def update_supplier(supplier_id,*,db_path=None,**changes):
 allowed={"owner","status","notes","quality_score","delivery_score","hse_score","cost_score","responsiveness_score"}
 if not changes or set(changes)-allowed:raise ValueError("Unsupported supplier update.")
 if "status" in changes and changes["status"] not in SUPPLIER_STATUSES:raise ValueError("Unsupported status.")
 for k in set(changes)&{"quality_score","delivery_score","hse_score","cost_score","responsiveness_score"}:changes[k]=_num(changes[k],k,100)
 _ensure(db_path)
 with _session(db_path) as c:
  x=c.execute("UPDATE coo_procurement_suppliers SET "+",".join(k+"=?" for k in changes)+",updated_at=? WHERE id=?",[ *changes.values(),_now(),int(supplier_id)])
  if x.rowcount!=1:raise ValueError("Supplier not found.")
def add_bid(*,tender_code,supplier_name,currency,bid_amount,technical_score,commercial_score,compliance_pass,evaluator,status="EVALUATED",notes="",db_path=None):
 tech=_num(technical_score,"Technical score",100);comm=_num(commercial_score,"Commercial score",100);status=str(status).upper()
 if status not in BID_STATUSES:raise ValueError("Unsupported bid status.")
 _ensure(db_path)
 with _session(db_path) as c:
  x=c.execute("INSERT INTO coo_procurement_bids(tender_code,supplier_name,currency,bid_amount,technical_score,commercial_score,compliance_pass,status,evaluator,notes,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",(_req(tender_code,"Tender code"),_req(supplier_name,"Supplier"),_req(currency,"Currency").upper(),_num(bid_amount,"Bid amount"),tech,comm,int(bool(compliance_pass)),status,_req(evaluator,"Evaluator"),str(notes),_now()))
  return x.lastrowid
def list_bids(*,db_path=None):
 _ensure(db_path)
 with _session(db_path) as c:rows=[dict(x) for x in c.execute("SELECT * FROM coo_procurement_bids ORDER BY tender_code,id")]
 for r in rows:r["weighted_score"]=round(r["technical_score"]*.7+r["commercial_score"]*.3,2);r["eligible"]=bool(r["compliance_pass"]) and r["status"] not in {"REJECTED","CANCELLED"}
 return rows
def add_contract(*,contract_code,title,supplier_name,business_unit,currency,contract_value,start_date,end_date,owner,status="ACTIVE",variation_value=0,claims_value=0,notes="",db_path=None):
 start=_date(start_date,"Start date");end=_date(end_date,"End date")
 if end<start:raise ValueError("End date precedes start date.")
 status=str(status).upper()
 if status not in CONTRACT_STATUSES:raise ValueError("Unsupported contract status.")
 _ensure(db_path)
 with _session(db_path) as c:
  x=c.execute("INSERT INTO coo_procurement_contracts(contract_code,title,supplier_name,business_unit,currency,contract_value,start_date,end_date,owner,status,variation_value,claims_value,notes,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(_req(contract_code,"Contract code"),_req(title,"Title"),_req(supplier_name,"Supplier"),_req(business_unit,"Business unit"),_req(currency,"Currency").upper(),_num(contract_value,"Contract value"),start,end,_req(owner,"Owner"),status,_num(variation_value,"Variation"),_num(claims_value,"Claims"),str(notes),_now(),_now()))
  return x.lastrowid
def list_contracts(*,db_path=None):
 _ensure(db_path)
 with _session(db_path) as c:rows=[dict(x) for x in c.execute("SELECT * FROM coo_procurement_contracts ORDER BY end_date")]
 for r in rows:r["adjusted_value"]=r["contract_value"]+r["variation_value"];r["days_to_expiry"]=(date.fromisoformat(r["end_date"])-date.today()).days;r["expiry_flag"]="EXPIRED" if r["days_to_expiry"]<0 else "EXPIRING_90D" if r["days_to_expiry"]<=90 else "OK"
 return rows
def add_obligation(*,contract_id,obligation,owner,due_date,status="OPEN",evidence_reference="",notes="",db_path=None):
 status=str(status).upper()
 if status not in OBLIGATION_STATUSES:raise ValueError("Unsupported obligation status.")
 _ensure(db_path)
 with _session(db_path) as c:
  if not c.execute("SELECT 1 FROM coo_procurement_contracts WHERE id=?",(int(contract_id),)).fetchone():raise ValueError("Contract not found.")
  x=c.execute("INSERT INTO coo_procurement_obligations(contract_id,obligation,owner,due_date,status,evidence_reference,notes,created_at) VALUES(?,?,?,?,?,?,?,?)",(int(contract_id),_req(obligation,"Obligation"),_req(owner,"Owner"),_date(due_date,"Due date"),status,str(evidence_reference),str(notes),_now()))
  return x.lastrowid
def list_obligations(*,contract_id=None,db_path=None):
 _ensure(db_path);sql="SELECT o.*,c.contract_code,c.title AS contract_title FROM coo_procurement_obligations o JOIN coo_procurement_contracts c ON c.id=o.contract_id";p=[]
 if contract_id is not None:sql+=" WHERE contract_id=?";p=[int(contract_id)]
 with _session(db_path) as c:rows=[dict(x) for x in c.execute(sql+" ORDER BY due_date",p)]
 for r in rows:r["status_effective"]="OVERDUE" if r["status"] in {"OPEN","IN_PROGRESS"} and r["due_date"]<date.today().isoformat() else r["status"]
 return rows
def add_saving(*,reference_code,supplier_name,category,currency,baseline_amount,awarded_amount,realized_amount=0,status="TRACKING",owner,evidence_reference="",db_path=None):
 base=_num(baseline_amount,"Baseline");award=_num(awarded_amount,"Awarded");real=_num(realized_amount,"Realized")
 if award>base or real>base-award:raise ValueError("Awarded and realized savings exceed the baseline opportunity.")
 _ensure(db_path)
 with _session(db_path) as c:
  x=c.execute("INSERT INTO coo_procurement_savings(reference_code,supplier_name,category,currency,baseline_amount,awarded_amount,realized_amount,status,owner,evidence_reference,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",(_req(reference_code,"Reference"),_req(supplier_name,"Supplier"),_req(category,"Category"),_req(currency,"Currency").upper(),base,award,real,str(status).upper(),_req(owner,"Owner"),str(evidence_reference),_now()))
  return x.lastrowid
def list_savings(*,db_path=None):
 _ensure(db_path)
 with _session(db_path) as c:rows=[dict(x) for x in c.execute("SELECT * FROM coo_procurement_savings ORDER BY id DESC")]
 for r in rows:r["identified_saving"]=r["baseline_amount"]-r["awarded_amount"];r["realization_pct"]=round(100*r["realized_amount"]/r["identified_saving"],2) if r["identified_saving"] else 0
 return rows
def procurement_summary(db_path=None):
 s=list_suppliers(db_path=db_path);b=list_bids(db_path=db_path);c=list_contracts(db_path=db_path);o=list_obligations(db_path=db_path);v=list_savings(db_path=db_path);by={}
 for r in v:
  x=by.setdefault(r["currency"],{"identified":0.0,"realized":0.0});x["identified"]+=r["identified_saving"];x["realized"]+=r["realized_amount"]
 return {"supplier_count":len(s),"supplier_watchlist":sum(x["performance_score"]<70 or x["status"]!="ACTIVE" for x in s),"bid_count":len(b),"non_compliant_bids":sum(not x["eligible"] for x in b),"active_contracts":sum(x["status"] in {"ACTIVE","AT_RISK"} for x in c),"expiring_contracts":sum(x["expiry_flag"]!="OK" for x in c),"overdue_obligations":sum(x["status_effective"]=="OVERDUE" for x in o),"savings_by_currency":by}
