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


def test_integrated_dashboard_carries_forward_latest_cumulative_snapshots(tmp_path):
    db = tmp_path / "cumulative_s_curve.sqlite3"
    store = ProjectStore(db)
    store.save_dataset("P-SNAPSHOT", "project_master", [{
        "project_id": "P-SNAPSHOT", "project_name": "Snapshot Test",
        "currency": "IDR", "BAC": 1000,
        "progress_record_mode": "cumulative_snapshot",
        "actual_cost_record_mode": "cumulative_snapshot",
    }])
    store.save_dataset("P-SNAPSHOT", "progress", [
        {"project_id": "P-SNAPSHOT", "activity_id": "A1", "period": "2026-01",
         "planned_value": 100, "earned_value": 80},
        {"project_id": "P-SNAPSHOT", "activity_id": "A2", "period": "2026-01",
         "planned_value": 200, "earned_value": 180},
        {"project_id": "P-SNAPSHOT", "activity_id": "A1", "period": "2026-02",
         "planned_value": 150, "earned_value": 120},
    ])
    store.save_dataset("P-SNAPSHOT", "actual_cost", [
        {"project_id": "P-SNAPSHOT", "cost_code": "C1", "period": "2026-01",
         "actual_cost": 100},
        {"project_id": "P-SNAPSHOT", "cost_code": "C2", "period": "2026-01",
         "actual_cost": 200},
        {"project_id": "P-SNAPSHOT", "cost_code": "C1", "period": "2026-02",
         "actual_cost": 150},
    ])
    store.close()

    result = build_integrated_project_dashboard(db, "P-SNAPSHOT", as_of_period="2026-02")
    assert result["evm"]["PV"] == 350
    assert result["evm"]["EV"] == 300
    assert result["evm"]["AC"] == 350
    assert result["s_curve"] == [
        {"period": "2026-01", "planned_value": 300, "earned_value": 260, "actual_cost": 300},
        {"period": "2026-02", "planned_value": 350, "earned_value": 300, "actual_cost": 350},
    ]


def test_integrated_dashboard_s_curve_uses_union_of_progress_and_cost_periods(tmp_path):
    db = tmp_path / "disjoint_periods.sqlite3"
    store = ProjectStore(db)
    store.save_dataset("P-DISJOINT", "project_master", [{
        "project_id": "P-DISJOINT", "project_name": "Disjoint Periods",
        "currency": "IDR", "BAC": 1000,
        "progress_record_mode": "period_delta",
        "actual_cost_record_mode": "period_delta",
    }])
    store.save_dataset("P-DISJOINT", "progress", [
        {"project_id": "P-DISJOINT", "activity_id": "A1", "period": "2026-01",
         "planned_value": 100, "earned_value": 80},
        {"project_id": "P-DISJOINT", "activity_id": "A1", "period": "2026-03",
         "planned_value": 50, "earned_value": 40},
    ])
    store.save_dataset("P-DISJOINT", "actual_cost", [
        {"project_id": "P-DISJOINT", "cost_code": "C1", "period": "2026-02",
         "actual_cost": 60},
    ])
    store.close()

    result = build_integrated_project_dashboard(db, "P-DISJOINT", as_of_period="2026-03")
    assert result["s_curve"] == [
        {"period": "2026-01", "planned_value": 100, "earned_value": 80, "actual_cost": None},
        {"period": "2026-02", "planned_value": 100, "earned_value": 80, "actual_cost": 60},
        {"period": "2026-03", "planned_value": 150, "earned_value": 120, "actual_cost": 60},
    ]


def test_integrated_dashboard_cumulative_cost_s_curve_uses_cost_code_identity(tmp_path):
    db = tmp_path / "shared_activity_cost_codes.sqlite3"
    store = ProjectStore(db)
    store.save_dataset("P-COST-CODES", "project_master", [{
        "project_id": "P-COST-CODES", "project_name": "Shared Activity Cost Codes",
        "currency": "IDR", "BAC": 1000,
        "progress_record_mode": "cumulative_snapshot",
        "actual_cost_record_mode": "cumulative_snapshot",
    }])
    store.save_dataset("P-COST-CODES", "progress", [
        {"project_id": "P-COST-CODES", "activity_id": "A1", "boq_id": "B1",
         "period": "2026-01", "planned_value": 100, "earned_value": 80},
    ])
    store.save_dataset("P-COST-CODES", "actual_cost", [
        {"project_id": "P-COST-CODES", "cost_code": "C1", "activity_id": "A1",
         "boq_id": "B1", "period": "2026-01", "actual_cost": 100},
        {"project_id": "P-COST-CODES", "cost_code": "C1", "activity_id": "A1",
         "boq_id": "B1", "period": "2026-02", "actual_cost": 150},
        {"project_id": "P-COST-CODES", "cost_code": "C2", "activity_id": "A1",
         "boq_id": "B1", "period": "2026-01", "actual_cost": 200},
    ])
    store.close()

    result = build_integrated_project_dashboard(db, "P-COST-CODES", as_of_period="2026-02")
    assert result["evm"]["AC"] == 350
    assert result["s_curve"] == [
        {"period": "2026-01", "planned_value": 100, "earned_value": 80, "actual_cost": 300},
        {"period": "2026-02", "planned_value": 100, "earned_value": 80, "actual_cost": 350},
    ]


def test_integrated_dashboard_s_curve_does_not_display_mixed_currency_values(tmp_path):
    db = tmp_path / "mixed_currency_s_curve.sqlite3"
    store = ProjectStore(db)
    store.save_dataset("P-MIXED-CURRENCY", "project_master", [{
        "project_id": "P-MIXED-CURRENCY", "project_name": "Mixed Currency",
        "currency": "IDR", "BAC": 1000,
    }])
    store.save_dataset("P-MIXED-CURRENCY", "progress", [{
        "project_id": "P-MIXED-CURRENCY", "activity_id": "A1", "period": "2026-01",
        "planned_value": 100, "earned_value": 80, "currency": "USD",
    }])
    store.save_dataset("P-MIXED-CURRENCY", "actual_cost", [{
        "project_id": "P-MIXED-CURRENCY", "cost_code": "C1", "period": "2026-01",
        "actual_cost": 90, "currency": "USD",
    }])
    store.close()

    result = build_integrated_project_dashboard(db, "P-MIXED-CURRENCY", as_of_period="2026-01")
    assert result["evm"]["PV"] is None
    assert result["evm"]["EV"] is None
    assert result["evm"]["AC"] is None
    assert result["s_curve"] == [
        {"period": "2026-01", "planned_value": None, "earned_value": None, "actual_cost": None},
    ]


def test_integrated_dashboard_defaults_blank_evm_record_modes_to_period_delta(tmp_path):
    db = tmp_path / "blank_record_modes.sqlite3"
    store = ProjectStore(db)
    store.save_dataset("P-BLANK-MODE", "project_master", [{
        "project_id": "P-BLANK-MODE", "project_name": "Blank Mode",
        "currency": "IDR", "BAC": 1000,
        "progress_record_mode": None,
        "actual_cost_record_mode": "",
    }])
    store.save_dataset("P-BLANK-MODE", "progress", [{
        "project_id": "P-BLANK-MODE", "activity_id": "A1", "period": "2026-01",
        "planned_value": 100, "earned_value": 80,
    }])
    store.save_dataset("P-BLANK-MODE", "actual_cost", [{
        "project_id": "P-BLANK-MODE", "cost_code": "C1", "period": "2026-01",
        "actual_cost": 90,
    }])
    store.close()

    result = build_integrated_project_dashboard(db, "P-BLANK-MODE", as_of_period="2026-01")
    assert result["evm"]["PV"] == 100
    assert result["evm"]["EV"] == 80
    assert result["evm"]["AC"] == 90
