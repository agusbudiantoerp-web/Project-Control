"""End-to-end regression for risk CSV import -> SQLite -> Monte Carlo cost assessment."""
from io import BytesIO

from ai_project_control.import_service import import_uploaded_dataset
from ai_project_control.project_store import ProjectStore
from ai_project_control.risk_cost_simulation import build_risk_cost_simulation
from ai_project_control.workspace_service import build_workspace_overview


class Upload(BytesIO):
    def __init__(self, name: str, data: bytes):
        super().__init__(data)
        self.name = name


def test_risk_csv_import_persists_and_feeds_cost_monte_carlo(tmp_path):
    database = tmp_path / "risk-integration.sqlite3"
    store = ProjectStore(database)
    store.save_dataset("P-RISK-01", "project_master", [{
        "project_id": "P-RISK-01",
        "project_name": "Risk Integration Test",
        "currency": "IDR",
        "bac": 10_000_000_000,
    }])

    csv_data = (
        "Project ID,Risk ID,Probability,Cost Impact Min,"
        "Cost Impact Most Likely,Cost Impact Max,Risk Type,Currency,"
        "Activity ID,Description\n"
        "P-RISK-01,R-001,0.30,100000000,250000000,500000000,"
        "THREAT,IDR,ACT-002,Illustrative supplier delay exposure\n"
    ).encode("utf-8")
    imported = import_uploaded_dataset(
        store, "P-RISK-01", "risk", Upload("risk-register.csv", csv_data)
    )

    assert imported["status"] == "COMMITTED"
    assert imported["saved_count"] == 1
    persisted = store.load_dataset("P-RISK-01", "risk")
    assert len(persisted) == 1
    assert persisted[0]["risk_id"] == "R-001"
    assert persisted[0]["activity_id"] == "ACT-002"
    assert persisted[0]["cost_impact_max"] == "500000000"

    overview = build_workspace_overview(database, "P-RISK-01")
    assert overview["dataset_counts"]["risk"] == 1
    assert overview["validation"]["status"] == "VALID"

    simulation = build_risk_cost_simulation(
        persisted, 10_000_000_000, "IDR", iterations=10_000, seed=42
    )
    assert simulation["status"] == "ASSESSED"
    assert simulation["risk_count"] == 1
    assert simulation["currency"] == "IDR"
    assert simulation["p50_cost"] <= simulation["p80_cost"] <= simulation["p90_cost"]
    assert simulation["p80_contingency"] == simulation["p80_cost"] - 10_000_000_000


def test_invalid_risk_csv_does_not_persist_or_replace_existing_register(tmp_path):
    database = tmp_path / "risk-invalid-integration.sqlite3"
    store = ProjectStore(database)
    store.save_dataset("P-RISK-02", "project_master", [{
        "project_id": "P-RISK-02",
        "project_name": "Risk Validation Test",
        "currency": "IDR",
        "bac": 1_000_000,
    }])
    store.save_dataset("P-RISK-02", "risk", [{
        "project_id": "P-RISK-02",
        "risk_id": "KEEP-001",
        "probability": 0.1,
        "cost_impact_min": 10,
        "cost_impact_most_likely": 20,
        "cost_impact_max": 30,
        "risk_type": "THREAT",
        "currency": "IDR",
    }])

    invalid_csv = (
        "Project ID,Risk ID,Probability,Cost Impact Min,"
        "Cost Impact Most Likely,Cost Impact Max,Risk Type,Currency\n"
        "P-RISK-02,BAD-001,1.25,10,20,30,THREAT,IDR\n"
    ).encode("utf-8")
    result = import_uploaded_dataset(
        store, "P-RISK-02", "risk", Upload("invalid-risk.csv", invalid_csv),
        mode="replace",
    )

    assert result["status"] == "VALIDATION_FAILED"
    assert any(
        issue["code"] == "PROBABILITY_OUT_OF_RANGE"
        for issue in result["validation"]["issues"]
    )
    assert [row["risk_id"] for row in store.load_dataset("P-RISK-02", "risk")] == [
        "KEEP-001"
    ]
