"""COO workforce deployment and labor productivity intelligence."""
from __future__ import annotations
import math
from datetime import date,datetime,timezone
from enterprise_intelligence.store import _session,initialize_database
SHIFTS={"DAY","NIGHT","ROTATION"}
STATUSES={"DRAFT","SUBMITTED","APPROVED","REJECTED"}
def _now():return datetime.now(timezone.utc).isoformat()
def _req(v,n):
 s=str(v or "").strip()
 if not s:raise ValueError(n+" is required.")
 return s
def _num(v,n):
 try:x=float(v)
 except (TypeError,ValueError) as e:raise ValueError(n+" must be numeric.") from e
 if not math.isfinite(x) or x<0:raise ValueError(n+" must be finite and non-negative.")
 return x
def _day(v):
 try:return date.fromisoformat(str(v)).isoformat()
 except (TypeError,ValueError) as e:raise ValueError("Work date must use YYYY-MM-DD.") from e
def _ensure(db=None):
 initialize_database(db)
 with _session(db) as c:
  c.execute("""CREATE TABLE IF NOT EXISTS coo_workforce_logs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,record_code TEXT NOT NULL UNIQUE,project_id TEXT NOT NULL,
  work_date TEXT NOT NULL,shift TEXT NOT NULL,employee_code TEXT NOT NULL,contractor TEXT NOT NULL DEFAULT '',
  work_package TEXT NOT NULL,trade TEXT NOT NULL,supervisor TEXT NOT NULL,work_hours REAL NOT NULL,
  productive_hours REAL NOT NULL,output_qty REAL NOT NULL,output_unit TEXT NOT NULL,
  currency TEXT NOT NULL,labor_cost REAL NOT NULL,status TEXT NOT NULL,evidence_reference TEXT NOT NULL DEFAULT '',
  notes TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,updated_at TEXT NOT NULL,
  UNIQUE(project_id,work_date,shift,employee_code,work_package))""")
  c.execute("CREATE INDEX IF NOT EXISTS idx_coo_workforce_project_date ON coo_workforce_logs(project_id,work_date)")
def add_workforce_log(*,record_code,project_id,work_date,shift,employee_code,work_package,trade,supervisor,
 work_hours,productive_hours,output_qty,output_unit,currency="IDR",labor_cost=0,contractor="",status="SUBMITTED",
 evidence_reference="",notes="",db_path=None):
 shift=str(shift).upper();status=str(status).upper()
 if shift not in SHIFTS:raise ValueError("Unsupported shift.")
 if status not in STATUSES:raise ValueError("Unsupported record status.")
 day=_day(work_date);hours=_num(work_hours,"Work hours");productive=_num(productive_hours,"Productive hours")
 output=_num(output_qty,"Output quantity");cost=_num(labor_cost,"Labor cost")
 if hours<=0:raise ValueError("Work hours must be greater than zero.")
 if productive>hours:raise ValueError("Productive hours cannot exceed work hours.")
 _ensure(db_path)
 with _session(db_path) as c:
  cur=c.execute("""INSERT INTO coo_workforce_logs(record_code,project_id,work_date,shift,employee_code,contractor,
  work_package,trade,supervisor,work_hours,productive_hours,output_qty,output_unit,currency,labor_cost,status,
  evidence_reference,notes,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
  (_req(record_code,"Record code"),_req(project_id,"Project ID"),day,shift,_req(employee_code,"Employee code"),
   str(contractor).strip(),_req(work_package,"Work package"),_req(trade,"Trade"),_req(supervisor,"Supervisor"),
   hours,productive,output,_req(output_unit,"Output unit"),_req(currency,"Currency").upper(),cost,status,
   str(evidence_reference).strip(),str(notes).strip(),_now(),_now()))
  return int(cur.lastrowid)
def list_workforce_logs(*,project_id=None,start_date=None,end_date=None,status=None,db_path=None):
 _ensure(db_path);w=[];p=[]
 if project_id:w.append("project_id=?");p.append(str(project_id).strip())
 if start_date:w.append("work_date>=?");p.append(_day(start_date))
 if end_date:w.append("work_date<=?");p.append(_day(end_date))
 if start_date and end_date and str(start_date)>str(end_date):raise ValueError("Start date cannot be after end date.")
 if status and status!="ALL":
  status=str(status).upper()
  if status not in STATUSES:raise ValueError("Unsupported status.")
  w.append("status=?");p.append(status)
 sql="SELECT * FROM coo_workforce_logs"+(" WHERE "+" AND ".join(w) if w else "")+" ORDER BY work_date DESC,shift,employee_code"
 with _session(db_path) as c:return [dict(x) for x in c.execute(sql,p)]
def update_workforce_status(record_id,*,status,db_path=None):
 status=str(status).upper()
 if status not in STATUSES:raise ValueError("Unsupported status.")
 _ensure(db_path)
 with _session(db_path) as c:
  cur=c.execute("UPDATE coo_workforce_logs SET status=?,updated_at=? WHERE id=?",(status,_now(),int(record_id)))
  if cur.rowcount!=1:raise ValueError("Workforce record not found.")
def workforce_summary(*,project_id=None,start_date=None,end_date=None,db_path=None):
 rows=list_workforce_logs(project_id=project_id,start_date=start_date,end_date=end_date,status="APPROVED",db_path=db_path)
 hours=sum(x["work_hours"] for x in rows);productive=sum(x["productive_hours"] for x in rows)
 output={};cost={}
 for x in rows:
  key=x["output_unit"];v=output.setdefault(key,{"quantity":0.0,"productive_hours":0.0})
  v["quantity"]+=x["output_qty"];v["productive_hours"]+=x["productive_hours"]
  z=cost.setdefault(x["currency"],{"labor_cost":0.0,"work_hours":0.0});z["labor_cost"]+=x["labor_cost"];z["work_hours"]+=x["work_hours"]
 return {"approved_records":len(rows),"headcount_shifts":len({(x["work_date"],x["shift"],x["employee_code"]) for x in rows}),
 "work_hours":hours,"productive_hours":productive,"nonproductive_hours":hours-productive,
 "labor_productivity_pct":round(100*productive/hours,2) if hours else None,
 "output_by_unit":output,"labor_cost_by_currency":cost}
def productivity_by_package(*,project_id=None,db_path=None):
 rows=list_workforce_logs(project_id=project_id,status="APPROVED",db_path=db_path);groups={}
 for x in rows:
  k=(x["work_package"],x["output_unit"]);v=groups.setdefault(k,{"work_package":k[0],"output_unit":k[1],"output_qty":0.0,"productive_hours":0.0,"work_hours":0.0,"records":0})
  v["output_qty"]+=x["output_qty"];v["productive_hours"]+=x["productive_hours"];v["work_hours"]+=x["work_hours"];v["records"]+=1
 for v in groups.values():v["output_per_productive_hour"]=round(v["output_qty"]/v["productive_hours"],4) if v["productive_hours"] else None
 return list(groups.values())
