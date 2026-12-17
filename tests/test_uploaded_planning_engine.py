import pandas as pd

from ai_project_control import uploaded_planning_engine as pe


def test_uploaded_engine_sample_cpm_and_evm():
    tasks, links = pe.sample_project()
    result = pe.cpm(tasks, links)
    assert not result.empty
    assert result["critical"].any()
    metrics = pe.evm(4350, 1500, 1400, 1450)
    assert round(metrics["SPI"], 4) == 0.9333
    assert round(metrics["CPI"], 4) == 0.9655


def test_uploaded_engine_boq_mapping_and_reconciliation():
    mapped, summary = pe.map_boq_to_wbs(pe.SAMPLE_BOQ, amount_col="harga")
    assert len(mapped) == len(pe.SAMPLE_BOQ)
    assert {"wbs_code", "wbs_name", "confidence", "status"}.issubset(mapped.columns)
    assert summary is not None
    check = pe.reconcile_totals(mapped, "harga", float(pe.SAMPLE_BOQ["harga"].sum()))
    assert check["ok"]


def test_uploaded_engine_contract_rag_returns_clause_reference():
    index = pe.ContractIndex(pe.SAMPLE_CONTRACT)
    hits = index.search("denda keterlambatan", k=3)
    assert hits
    assert hits[0]["ref"] == "Pasal 9"


def test_uploaded_engine_xer_round_trip():
    tasks, links = pe.sample_project()
    xer = pe.make_xer(tasks, links)
    tables = pe.parse_xer(xer)
    imported_tasks, imported_links = pe.xer_to_schedule(tables)
    assert len(imported_tasks) == len(tasks)
    assert len(imported_links) == len(links)