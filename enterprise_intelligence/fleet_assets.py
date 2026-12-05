"""COO fleet, equipment and asset reliability intelligence."""
from __future__ import annotations
import math
from datetime import date,datetime,timezone
from enterprise_intelligence.store import _session,initialize_database
ASSET_STATUSES={"ACTIVE","STANDBY","UNDER_MAINTENANCE","RETIRED"}
WORK_STATUSES={"OPEN","IN_PROGRESS","COMPLETED","CANCELLED"}
WORK_TYPES={"PREVENTIVE","CORRECTIVE","INSPECTION","OVERHAUL"}
def _now(): return datetime.now(timezone.utc).isoformat()
def _req(v,n):
 s=str(v or "").strip()
 if not s: raise ValueError(n+" is required.")
 return s
def _num(v,n):
 try:x=float(v)
 except (TypeError,ValueError) as e: raise ValueError(n+" must be numeric.") from e
 if not math.isfinite(x) or x<0: raise ValueError(n+" must be finite and non-negative.")
 return x
def _day(v,n):
 try:return date.fromisoformat(str(v)).isoformat()
 except (TypeError,ValueError) as e:raise ValueError(n+" must use YYYY-MM-DD.") from e
def _ensure(db=None):
 initialize_database(db)
 with _session(db) as c:
  c.execute("""CREATE TABLE IF NOT EXISTS coo_fleet_assets(id INTEGER PRIMARY KEY AUTOINCREMENT,asset_code TEXT UNIQUE NOT NULL,asset_name TEXT NOT NULL,asset_type TEXT NOT NULL,project_id TEXT NOT NULL DEFAULT '',business_unit TEXT NOT NULL,owner TEXT NOT NULL,location TEXT NOT NULL DEFAULT '',commissioned_date TEXT NOT NULL,planned_hours REAL NOT NULL DEFAULT 0,status TEXT NOT NULL,notes TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,updated_at TEXT NOT NULL)""")
  c.execute("""CREATE TABLE IF NOT EXISTS coo_fleet_readings(id INTEGER PRIMARY KEY AUTOINCREMENT,asset_id INTEGER NOT NULL,reading_date TEXT NOT NULL,meter_hours REAL NOT NULL,operating_hours REAL NOT NULL,downtime_hours REAL NOT NULL,fuel_litres REAL NOT NULL,currency TEXT NOT NULL,cost_amount REAL NOT NULL,evidence_reference TEXT NOT NULL DEFAULT '',notes TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,FOREIGN KEY(asset_id) REFERENCES coo_fleet_assets(id))""")
  c.execute("""CREATE TABLE IF NOT EXISTS coo_fleet_work_orders(id INTEGER PRIMARY KEY AUTOINCREMENT,work_order_code TEXT UNIQUE NOT NULL,asset_id INTEGER NOT NULL,work_type TEXT NOT NULL,description TEXT NOT NULL,priority TEXT NOT NULL,owner TEXT NOT NULL,planned_date TEXT NOT NULL,completed_date TEXT NOT NULL DEFAULT '',status TEXT NOT NULL,cost_currency TEXT NOT NULL,cost_amount REAL NOT NULL DEFAULT 0,evidence_reference TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,updated_at TEXT NOT NULL,FOREIGN KEY(asset_id) REFERENCES coo_fleet_assets(id))""")
  c.execute("CREATE INDEX IF NOT EXISTS idx_coo_fleet_readings_asset_date ON coo_fleet_readings(asset_id,reading_date)")
  c.execute("CREATE INDEX IF NOT EXISTS idx_coo_fleet_work_asset_status ON coo_fleet_work_orders(asset_id,status,planned_date)")
def add_asset(*,asset_code,asset_name,asset_type,business_unit,owner,commissioned_date,project_id="",location="",planned_hours=0,status="ACTIVE",notes="",db_path=None):
 status=str(status).upper()
 if status not in ASSET_STATUSES:raise ValueError("Unsupported asset status.")
 _ensure(db_path)
 with _session(db_path) as c:
  x=c.execute("INSERT INTO coo_fleet_assets(asset_code,asset_name,asset_type,project_id,business_unit,owner,location,commissioned_date,planned_hours,status,notes,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",(_req(asset_code,"Asset code"),_req(asset_name,"Asset name"),_req(asset_type,"Asset type"),str(project_id).strip(),_req(business_unit,"Business unit"),_req(owner,"Owner"),str(location).strip(),_day(commissioned_date,"Commissioned date"),_num(planned_hours,"Planned hours"),status,str(notes).strip(),_now(),_now()))
  return int(x.lastrowid)
def list_assets(*,project_id=None,status=None,db_path=None):
 _ensure(db_path);w=[];p=[]
 if project_id:w.append("project_id=?");p.append(str(project_id).strip())
 if status and status!="ALL":
  status=str(status).upper()
  if status not in ASSET_STATUSES:raise ValueError("Unsupported asset status.")
  w.append("status=?");p.append(status)
 sql="SELECT * FROM coo_fleet_assets"+(" WHERE "+" AND ".join(w) if w else "")+" ORDER BY asset_code"
 with _session(db_path) as c:return [dict(x) for x in c.execute(sql,p)]
def update_asset(asset_id,*,db_path=None,**changes):
 allowed={"owner","location","status","planned_hours","notes"}
 if not changes or set(changes)-allowed:raise ValueError("Unsupported asset update.")
 if "status" in changes:
  changes["status"]=str(changes["status"]).upper()
  if changes["status"] not in ASSET_STATUSES:raise ValueError("Unsupported asset status.")
 if "planned_hours" in changes:changes["planned_hours"]=_num(changes["planned_hours"],"Planned hours")
 if "owner" in changes:changes["owner"]=_req(changes["owner"],"Owner")
 _ensure(db_path)
 with _session(db_path) as c:
  x=c.execute("UPDATE coo_fleet_assets SET "+",".join(k+"=?" for k in changes)+",updated_at=? WHERE id=?",[ *changes.values(),_now(),int(asset_id)])
  if x.rowcount!=1:raise ValueError("Asset not found.")
def add_meter_reading(*,asset_id,reading_date,meter_hours,operating_hours,downtime_hours=0,fuel_litres=0,currency="IDR",cost_amount=0,evidence_reference="",notes="",db_path=None):
 day=_day(reading_date,"Reading date");meter=_num(meter_hours,"Meter hours");op=_num(operating_hours,"Operating hours");down=_num(downtime_hours,"Downtime hours")
 fuel=_num(fuel_litres,"Fuel litres");cost=_num(cost_amount,"Cost amount");cur=_req(currency,"Currency").upper()
 if op>meter:raise ValueError("Operating hours cannot exceed cumulative meter hours.")
 _ensure(db_path)
 with _session(db_path) as c:
  if not c.execute("SELECT 1 FROM coo_fleet_assets WHERE id=?",(int(asset_id),)).fetchone():raise ValueError("Asset not found.")
  prev=c.execute("SELECT MAX(meter_hours) FROM coo_fleet_readings WHERE asset_id=?",(int(asset_id),)).fetchone()[0]
  if prev is not None and meter<prev:raise ValueError("Meter reading cannot move backwards.")
  x=c.execute("INSERT INTO coo_fleet_readings(asset_id,reading_date,meter_hours,operating_hours,downtime_hours,fuel_litres,currency,cost_amount,evidence_reference,notes,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",(int(asset_id),day,meter,op,down,fuel,cur,cost,str(evidence_reference).strip(),str(notes).strip(),_now()))
  return int(x.lastrowid)
def list_readings(*,asset_id=None,db_path=None):
 _ensure(db_path);sql="SELECT r.*,a.asset_code,a.asset_name FROM coo_fleet_readings r JOIN coo_fleet_assets a ON a.id=r.asset_id";p=[]
 if asset_id is not None:sql+=" WHERE r.asset_id=?";p=[int(asset_id)]
 with _session(db_path) as c:return [dict(x) for x in c.execute(sql+" ORDER BY reading_date DESC,id DESC",p)]
def add_work_order(*,work_order_code,asset_id,work_type,description,priority,owner,planned_date,cost_currency="IDR",cost_amount=0,status="OPEN",completed_date="",evidence_reference="",db_path=None):
 kind=str(work_type).upper();state=str(status).upper();prio=str(priority).upper()
 if kind not in WORK_TYPES or state not in WORK_STATUSES or prio not in {"LOW","MEDIUM","HIGH","CRITICAL"}:raise ValueError("Unsupported work type, status or priority.")
 planned=_day(planned_date,"Planned date");done=_day(completed_date,"Completed date") if completed_date else ""
 if state=="COMPLETED" and not done:raise ValueError("Completed work orders require a completed date.")
 if done and done<planned:raise ValueError("Completed date precedes planned date.")
 _ensure(db_path)
 with _session(db_path) as c:
  if not c.execute("SELECT 1 FROM coo_fleet_assets WHERE id=?",(int(asset_id),)).fetchone():raise ValueError("Asset not found.")
  x=c.execute("INSERT INTO coo_fleet_work_orders(work_order_code,asset_id,work_type,description,priority,owner,planned_date,completed_date,status,cost_currency,cost_amount,evidence_reference,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(_req(work_order_code,"Work order code"),int(asset_id),kind,_req(description,"Description"),prio,_req(owner,"Owner"),planned,done,state,_req(cost_currency,"Currency").upper(),_num(cost_amount,"Cost amount"),str(evidence_reference).strip(),_now(),_now()))
  return int(x.lastrowid)
def update_work_order(work_order_id,*,db_path=None,**changes):
 allowed={"owner","priority","planned_date","completed_date","status","cost_amount","evidence_reference"}
 if not changes or set(changes)-allowed:raise ValueError("Unsupported work order update.")
 if "status" in changes:
  changes["status"]=str(changes["status"]).upper()
  if changes["status"] not in WORK_STATUSES:raise ValueError("Unsupported work order status.")
 if "priority" in changes:
  changes["priority"]=str(changes["priority"]).upper()
  if changes["priority"] not in {"LOW","MEDIUM","HIGH","CRITICAL"}:raise ValueError("Unsupported priority.")
 for k in ("planned_date","completed_date"):
  if k in changes and changes[k]:changes[k]=_day(changes[k],k)
 if "cost_amount" in changes:changes["cost_amount"]=_num(changes["cost_amount"],"Cost amount")
 if "owner" in changes:changes["owner"]=_req(changes["owner"],"Owner")
 _ensure(db_path)
 with _session(db_path) as c:
  x=c.execute("UPDATE coo_fleet_work_orders SET "+",".join(k+"=?" for k in changes)+",updated_at=? WHERE id=?",[ *changes.values(),_now(),int(work_order_id)])
  if x.rowcount!=1:raise ValueError("Work order not found.")
def list_work_orders(*,asset_id=None,status=None,db_path=None):
 _ensure(db_path);sql="SELECT w.*,a.asset_code,a.asset_name FROM coo_fleet_work_orders w JOIN coo_fleet_assets a ON a.id=w.asset_id";w=[];p=[]
 if asset_id is not None:w.append("w.asset_id=?");p.append(int(asset_id))
 if status and status!="ALL":
  status=str(status).upper()
  if status not in WORK_STATUSES:raise ValueError("Unsupported work order status.")
  w.append("w.status=?");p.append(status)
 if w:sql+=" WHERE "+" AND ".join(w)
 with _session(db_path) as c:return [dict(x) for x in c.execute(sql+" ORDER BY planned_date,id",p)]
def fleet_summary(db_path=None):
 a=list_assets(db_path=db_path);r=list_readings(db_path=db_path);w=list_work_orders(db_path=db_path);cost={}
 for x in r:
  z=cost.setdefault(x["currency"],{"operating_cost":0.0,"fuel_litres":0.0});z["operating_cost"]+=x["cost_amount"];z["fuel_litres"]+=x["fuel_litres"]
 for x in w:cost.setdefault(x["cost_currency"],{"operating_cost":0.0,"fuel_litres":0.0})["operating_cost"]+=x["cost_amount"]
 op=sum(x["operating_hours"] for x in r);down=sum(x["downtime_hours"] for x in r);den=op+down
 return {"asset_count":len(a),"active_assets":sum(x["status"]=="ACTIVE" for x in a),"maintenance_assets":sum(x["status"]=="UNDER_MAINTENANCE" for x in a),"open_work_orders":sum(x["status"] in {"OPEN","IN_PROGRESS"} for x in w),"overdue_work_orders":sum(x["status"] in {"OPEN","IN_PROGRESS"} and x["planned_date"]<date.today().isoformat() for x in w),"operating_hours":op,"downtime_hours":down,"availability_pct":round(100*op/den,2) if den else None,"cost_by_currency":cost}
