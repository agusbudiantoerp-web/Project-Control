import pytest
from enterprise_intelligence.procurement_contracts import *
def test_supplier_score_and_validation(tmp_path):
 db=tmp_path/"ei.sqlite3"
 sid=add_supplier(supplier_code="S1",supplier_name="Vendor",category="Mining",owner="Buyer",quality_score=90,delivery_score=80,hse_score=100,cost_score=70,responsiveness_score=80,db_path=db)
 assert list_suppliers(db_path=db)[0]["performance_score"]==84.5
 update_supplier(sid,status="CONDITIONAL",db_path=db)
 assert list_suppliers(db_path=db)[0]["status"]=="CONDITIONAL"
 with pytest.raises(ValueError):add_supplier(supplier_code="S2",supplier_name="Bad",category="X",owner="Y",quality_score=101,delivery_score=1,hse_score=1,cost_score=1,responsiveness_score=1,db_path=db)
def test_bid_compliance_gate_and_weight(tmp_path):
 db=tmp_path/"ei.sqlite3"
 add_bid(tender_code="T1",supplier_name="A",currency="IDR",bid_amount=100,technical_score=90,commercial_score=80,compliance_pass=True,evaluator="COO",db_path=db)
 add_bid(tender_code="T1",supplier_name="B",currency="IDR",bid_amount=90,technical_score=100,commercial_score=100,compliance_pass=False,evaluator="COO",db_path=db)
 rows=list_bids(db_path=db);assert rows[0]["weighted_score"]==87 and rows[0]["eligible"];assert not rows[1]["eligible"]
def test_contract_obligation_and_date_validation(tmp_path):
 db=tmp_path/"ei.sqlite3"
 cid=add_contract(contract_code="C1",title="Hauling",supplier_name="Vendor",business_unit="Mining",currency="IDR",contract_value=1000,start_date="2026-01-01",end_date="2027-01-01",owner="Manager",db_path=db)
 oid=add_obligation(contract_id=cid,obligation="Monthly report",owner="Admin",due_date="2026-12-01",evidence_reference="DOC-1",db_path=db)
 assert list_obligations(contract_id=cid,db_path=db)[0]["id"]==oid
 with pytest.raises(ValueError):add_obligation(contract_id=999,obligation="bad",owner="X",due_date="2026-12-01",db_path=db)
 with pytest.raises(ValueError):add_contract(contract_code="C2",title="X",supplier_name="V",business_unit="BU",currency="IDR",contract_value=1,start_date="2027-01-02",end_date="2027-01-01",owner="O",db_path=db)
def test_savings_currency_separation_and_guardrails(tmp_path):
 db=tmp_path/"ei.sqlite3"
 add_saving(reference_code="A",supplier_name="V",category="Fuel",currency="IDR",baseline_amount=1000,awarded_amount=800,realized_amount=100,owner="Buyer",db_path=db)
 add_saving(reference_code="B",supplier_name="V",category="Parts",currency="USD",baseline_amount=100,awarded_amount=70,realized_amount=10,owner="Buyer",db_path=db)
 rows=list_savings(db_path=db);assert {r["currency"] for r in rows}=={"IDR","USD"}
 assert next(r for r in rows if r["currency"]=="IDR")["identified_saving"]==200
 with pytest.raises(ValueError):add_saving(reference_code="C",supplier_name="V",category="X",currency="IDR",baseline_amount=10,awarded_amount=20,owner="Buyer",db_path=db)
def test_isolation_and_summary(tmp_path):
 db=tmp_path/"ei.sqlite3"
 add_supplier(supplier_code="S1",supplier_name="Vendor",category="Mining",owner="Buyer",quality_score=90,delivery_score=80,hse_score=100,cost_score=70,responsiveness_score=80,db_path=db)
 assert procurement_summary(db)["supplier_count"]==1
 assert not (tmp_path/"project_control.sqlite3").exists()
