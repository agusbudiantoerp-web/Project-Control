"""Tests for integrated project dashboard assembly and missing-data handling."""
from ai_project_control.integrated_project_dashboard import build_integrated_project_dashboard
from ai_project_control.project_store import ProjectStore


def _seed_workspace(path):
    store = ProjectStore(path)
    store.save_dataset("P-INT-01", "project_master", [{
        "project_id": "P-INT-01", "project_name": "Integrated Test",
        "currency": "IDR", "BAC": 1000,
        "progress_record_mode": "period_delta",
        "actual_cost_record_mode": "period_delta",
    }])
    store.save_dataset("P-INT-01", "progress", [
        {"project_id":"P-INT-01","activity_id":"A1","period":"2026-01","planned_value":100,"earned_value":80},
        {"project_id":"P-INT-01","activity_id":"A2","period":"2026-01","planned_value":100,"earned_value":90},
        {"project_id":"P-INT-01","activity_id":"A1","period":"2026-02","planned_value":100,"earned_value":100},
        {"project_id":"P-INT-01","activity_id":"A2","period":"2026-02","planned_value":100,"earned_value":90},
    ])
    store.save_dataset("P-INT-01", "actual_cost", [
        {"project_id":"P-INT-01","period":"2026-01","cost_code":"C1","actual_cost":150},
        {"project_id":"P-INT-01","period":"2026-02","cost_code":"C1","actual_cost":120},
    ])
    store.save_dataset("P-INT-01", "activities", [
        {"project_id":"P-INT-01","activity_id":"A1","duration_days":5,"predecessors":""},
        {"project_id":"P-INT-01","activity_id":"A2","duration_days":3,"predecessors":"A1"},
    ])
    store.save_dataset("P-INT-01", "risk", [{
        "project_id":"P-INT-01","risk_id":"R1","probability":0.5,
        "cost_impact_min":10,"cost_impact_most_likely":20,"cost_impact_max":30,
        "risk_type":"THREAT","currency":"IDR","activity_id":"A2",
    }])
    store.close()


def test_integrated_dashboard_combines_evm_cpm_risk_and_s_curve(tmp_path):
    db = tmp_path / "integrated.sqlite3"
    _seed_workspace(db)
    result = build_integrated_project_dashboard(db, "P-INT-01", as_of_period="2026-02")
    assert result["evm"]["status"] == "ASSESSED"
    assert result["evm"]["PV"] == 400
    assert result["evm"]["EV"] == 360
    assert result["evm"]["AC"] == 270
    assert result["evm"]["SPI"] == 0.9
    assert result["cpm"]["project_duration_days"] == 8
    assert result["risk_cost"]["status"] == "ASSESSED"
    assert result["risk_cost"]["risk_count"] == 1
    assert [row["period"] for row in result["s_curve"]] == ["2026-01", "2026-02"]
    assert result["s_curve"][-1]["planned_value"] == 400
    assert result["s_curve"][-1]["earned_value"] == 360
    assert result["s_curve"][-1]["actual_cost"] == 270


def test_integrated_dashboard_keeps_missing_evidence_unassessed(tmp_path):
    db = tmp_path / "empty_evidence.sqlite3"
    store = ProjectStore(db)
    store.save_dataset("P-INT-02", "project_master", [{
        "project_id":"P-INT-02","project_name":"Data Gap","currency":"IDR","BAC":1000,
    }])
    store.close()
    result = build_integrated_project_dashboard(db, "P-INT-02")
    assert result["evm"]["status"] == "INSUFFICIENT_DATA"
    assert result["cost_forecast"]["status"] == "INSUFFICIENT_DATA"
    assert result["cpm"]["status"] == "NO_ACTIVITIES"
    assert result["risk_cost"]["status"] == "NO_RISKS"
    assert result["s_curve"] == []


def test_integrated_dashboard_rejects_unknown_project(tmp_path):
    db = tmp_path / "unknown.sqlite3"
    result = None
    try:
        result = build_integrated_project_dashboard(db, "MISSING")
    except ValueError as exc:
        assert "not saved" in str(exc)
    else:
        assert result is None


def test_integrated_dashboard_keeps_resource_history_separate_by_period(tmp_path):
    db = tmp_path / "resource_history.sqlite3"
    store = ProjectStore(db)
    store.save_dataset("P-RESOURCE-HISTORY", "project_master", [{
        "project_id": "P-RESOURCE-HISTORY", "project_name": "Resource History",
        "currency": "IDR", "BAC": 1000,
    }])
    store.save_dataset("P-RESOURCE-HISTORY", "activities", [{
        "project_id": "P-RESOURCE-HISTORY", "activity_id": "A1", "duration_days": 5,
    }])
    store.save_dataset("P-RESOURCE-HISTORY", "resources", [
        {"project_id": "P-RESOURCE-HISTORY", "resource_id": "EX1", "activity_id": "A1",
         "resource_type": "EQUIPMENT", "planned_units": 10, "capacity_units": 12,
         "unit": "hour", "period": "2026-01"},
        {"project_id": "P-RESOURCE-HISTORY", "resource_id": "EX1", "activity_id": "A1",
         "resource_type": "EQUIPMENT", "planned_units": 15, "capacity_units": 12,
         "unit": "hour", "period": "2026-02"},
    ])
    store.close()

    result = build_integrated_project_dashboard(db, "P-RESOURCE-HISTORY")
    row = result["boq_schedule_resource"]["rows"][0]
    assert result["boq_schedule_resource"]["status"] == "ASSESSED"
    assert row["resource_count"] == 1
    assert row["resource_record_count"] == 2
    assert row["resource_periods"] == "2026-01, 2026-02"
    assert row["planned_resource_units"] is None
    assert row["planned_resource_units_by_unit"] == (
        "2026-01 | EQUIPMENT/hour: 10; 2026-02 | EQUIPMENT/hour: 15"
    )
    assert result["resource_loading"]["status"] == "ASSESSED"
