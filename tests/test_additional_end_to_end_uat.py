"""Additional end-to-end UAT: XER -> workspace -> CPM and UI actions.

Uses a minimal standards-shaped tab-delimited XER fixture for deterministic regression.
"""
from pathlib import Path

from streamlit.testing.v1 import AppTest

from ai_project_control.advanced_import_service import prepare_xer_workspace_import
from ai_project_control.project_store import ProjectStore
from ai_project_control.schedule_engine import calculate_critical_path


ROOT = Path(__file__).resolve().parents[1]


def _seed_project(database_path: Path, project_id: str = "UAT-PROJECT"):
    store = ProjectStore(database_path)
    store.save_dataset(project_id, "project_master", [{
        "project_id": project_id,
        "project_name": "End-to-End UAT Project",
        "currency": "IDR",
        "BAC": 1_000_000_000,
    }])
    store.close()


def test_dated_cashflow_page_submits_default_actual_and_forecast_transactions(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("PROJECT_CONTROL_DB", str(tmp_path / "cashflow-ui.sqlite3"))
    app = AppTest.from_file(
        str(ROOT / "pages" / "02_Dated_Cash_Flow.py"),
        default_timeout=45,
    ).run()
    submit = next(button for button in app.button if button.label == "Build cash-flow forecast")
    submit.click().run()

    assert not app.exception, "\n".join(str(error.message) for error in app.exception)
    assert any(metric.label == "Transactions" and metric.value == "3" for metric in app.metric)
    assert any(metric.label == "Actual" and metric.value == "1" for metric in app.metric)
    assert any(metric.label == "Forecast" and metric.value == "2" for metric in app.metric)


def test_backup_page_prepares_downloadable_snapshot_from_saved_workspace(
    tmp_path, monkeypatch
):
    database_path = tmp_path / "backup-ui.sqlite3"
    monkeypatch.setenv("PROJECT_CONTROL_DB", str(database_path))
    _seed_project(database_path)

    app = AppTest.from_file(
        str(ROOT / "pages" / "07_Workspace_Backup_Audit.py"),
        default_timeout=45,
    ).run()
    prepare = next(button for button in app.button if button.label == "Prepare SQLite backup")
    prepare.click().run()

    assert not app.exception, "\n".join(str(error.message) for error in app.exception)
    assert any("Snapshot SQLite berhasil disiapkan" in item.value for item in app.success)
    backup_key = f"workspace_backup_bytes::{database_path}"
    assert bytes(app.session_state[backup_key]).startswith(b"SQLite format 3\x00")


def test_primavera_xer_import_persists_activities_and_feeds_cpm(tmp_path):
    xer = "\n".join([
        "%T\tPROJECT",
        "%F\tproj_id\tproj_name\tproj_short_name",
        "%R\tP1\tUAT Mining Schedule\tP1",
        "%T\tTASK",
        "%F\ttask_id\ttask_code\tproj_id\ttask_name\ttarget_drtn_hr_cnt",
        "%R\t1\tA1\tP1\tMobilisation\t8",
        "%R\t2\tA2\tP1\tProduction Start\t16",
        "%T\tTASKPRED",
        "%F\ttask_id\tpred_task_id\tpred_type\tlag_hr_cnt",
        "%R\t2\t1\tPR_FS\t8",
        "%E",
        "",
    ]).encode("latin-1")

    prepared = prepare_xer_workspace_import(
        xer,
        project_id="UAT-P6",
        project_name="UAT P6 Schedule",
        currency="IDR",
        source_project_id="P1",
    )
    database_path = tmp_path / "xer-workspace.sqlite3"
    store = ProjectStore(database_path)
    store.save_dataset("UAT-P6", "project_master", [{
        "project_id": "UAT-P6",
        "project_name": "UAT P6 Schedule",
        "currency": "IDR",
        "BAC": 1_000_000,
    }])
    store.save_dataset("UAT-P6", "activities", prepared["activities"], mode="replace")

    reloaded = ProjectStore(database_path).load_dataset("UAT-P6", "activities")
    assert len(reloaded) == 2
    result = calculate_critical_path(reloaded)
    assert result["status"] == "ASSESSED"
    assert result["project_duration_days"] == 4
    assert result["critical_path"] == ["A1", "A2"]



def test_telegram_report_page_composes_preview_without_sending(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("PROJECT_CONTROL_DB", str(tmp_path / "telegram-ui.sqlite3"))
    app = AppTest.from_file(
        str(ROOT / "pages" / "04_Telegram_Executive_Report.py"),
        default_timeout=45,
    ).run()
    app.text_input[0].set_value("UAT Mining Portfolio")
    app.text_input[1].set_value("2026-11-30")
    compose = next(button for button in app.button if button.label == "Generate message")
    compose.click().run()

    assert not app.exception, "\\n".join(str(error.message) for error in app.exception)
    message = app.session_state["telegram_executive_message"]
    assert "UAT Mining Portfolio" in message
    assert "Status date: 2026-11-30" in message
    assert "Screening information only" in message
    assert any(item.label == "I have reviewed this message and authorize sending it to the configured Telegram chat." for item in app.checkbox)


def test_saved_resource_records_feed_capacity_and_boq_schedule_resource_views(tmp_path):
    from ai_project_control.boq_schedule_resource_integration import (
        build_boq_schedule_resource_integration,
    )
    from ai_project_control.resource_loading_summary import build_resource_loading_summary

    database_path = tmp_path / "resource-integration.sqlite3"
    store = ProjectStore(database_path)
    store.save_dataset("UAT-RESOURCE", "project_master", [{
        "project_id": "UAT-RESOURCE",
        "project_name": "Resource Integration UAT",
        "currency": "IDR",
        "BAC": 1_000_000,
    }])
    store.save_dataset("UAT-RESOURCE", "activities", [
        {"project_id": "UAT-RESOURCE", "activity_id": "A1",
         "duration_days": 3, "predecessors": ""},
    ])
    store.save_dataset("UAT-RESOURCE", "boq", [
        {"project_id": "UAT-RESOURCE", "boq_id": "B1", "activity_id": "A1",
         "quantity": 10, "unit": "m3", "unit_rate": 5, "currency": "IDR"},
    ])
    store.save_dataset("UAT-RESOURCE", "resources", [
        {"project_id": "UAT-RESOURCE", "resource_id": "EX-01", "period": "2026-11",
         "activity_id": "A1", "resource_type": "EQUIPMENT",
         "planned_units": 8, "actual_units": 6, "capacity_units": 10, "unit": "hour"},
    ])
    workspace = store.load_project_workspace("UAT-RESOURCE")
    integration = build_boq_schedule_resource_integration(
        workspace["boq"], workspace["activities"], workspace["resources"]
    )
    loading = build_resource_loading_summary(workspace["resources"])

    assert integration["status"] == "ASSESSED"
    assert integration["rows"][0]["planned_resource_units"] == 8
    assert integration["rows"][0]["boq_amount"] == 50
    assert loading["rows"].iloc[0]["status"] == "WITHIN_CAPACITY"
    assert loading["rows"].iloc[0]["planned_utilization_pct"] == 80



def test_drawing_groq_takeoff_normalizes_to_pending_boq_then_persists_after_review(
    tmp_path, monkeypatch
):
    import json
    import pandas as pd
    from ai_project_control import advanced_import_service
    from ai_project_control.core import takeoff_to_boq_draft

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": json.dumps({
                "items": [{
                    "discipline": "Civil",
                    "item_code": "CONC-01",
                    "description": "Concrete footing",
                    "unit": "m3",
                    "quantity": 12.5,
                    "dimensions": "2.5 x 2.0 x 0.5 m",
                    "quantity_formula": "2.5*2.0*0.5*5",
                    "dimension_check": "PASS",
                    "drawing_reference": "S-01 / Detail A",
                    "measurement_method": "Dimension takeoff",
                    "confidence": "Medium",
                    "assumptions": "Five identical footings shown",
                }]
            })}}]}

    monkeypatch.setattr(advanced_import_service.requests, "post", lambda *a, **k: FakeResponse())
    png = bytes([137]) + b"PNG" + bytes([13, 10, 26, 10]) + b"fixture"
    rows = advanced_import_service.analyze_drawing_page_with_groq(
        png, "test-groq-key"
    )
    assert len(rows) == 1
    assert rows[0]["quantity"] == 12.5
    assert rows[0]["review_status"] == "PENDING_REVIEW"
    assert rows[0]["dimension_check"] == "PASS"

    takeoff = pd.DataFrame(rows)
    draft = takeoff_to_boq_draft(takeoff)
    assert draft.loc[0, "budget_quantity"] == 12.5
    assert draft.loc[0, "unit_rate"] == ""
    assert draft.loc[0, "review_status"] == "Pending Review"

    database_path = tmp_path / "drawing-boq-review.sqlite3"
    store = ProjectStore(database_path)
    store.save_dataset("UAT-DRAWING", "project_master", [{
        "project_id": "UAT-DRAWING", "project_name": "Drawing BOQ UAT",
        "currency": "IDR", "BAC": 1000000,
    }])
    store.save_dataset("UAT-DRAWING", "wbs", [{
        "project_id": "UAT-DRAWING", "wbs_id": "W1", "parent_wbs_id": "",
        "wbs_name": "Civil Works",
    }])
    reviewed = rows[0] | {
        "project_id": "UAT-DRAWING", "boq_id": "DWG-UAT-001",
        "wbs_id": "W1", "review_status": "VERIFIED",
        "unit_rate": None, "amount": None,
    }
    store.save_dataset("UAT-DRAWING", "boq", [reviewed], mode="upsert")
    reloaded = store.load_dataset("UAT-DRAWING", "boq")
    assert len(reloaded) == 1
    assert reloaded[0]["wbs_id"] == "W1"
    assert reloaded[0]["review_status"] == "VERIFIED"
    assert reloaded[0]["amount"] is None


def test_ai_project_advisor_page_generates_mocked_groq_advice_from_saved_workspace(
    tmp_path, monkeypatch
):
    from ai_project_control import ai_narrative_advisor

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content":
                "FAKTA: Data progres belum tersedia.\nREKOMENDASI: Lengkapi laporan progres."}}]}

    monkeypatch.setenv("PROJECT_CONTROL_DB", str(tmp_path / "advisor-ui.sqlite3"))
    monkeypatch.setenv("GROQ_API_KEY", "uat-mock-key")
    monkeypatch.setattr(ai_narrative_advisor.requests, "post", lambda *a, **k: FakeResponse())
    _seed_project(tmp_path / "advisor-ui.sqlite3", "UAT-ADVISOR")

    app = AppTest.from_file(
        str(ROOT / "pages" / "09_AI_Project_Advisor.py"),
        default_timeout=45,
    ).run()
    assert not app.exception, "\\n".join(str(error.message) for error in app.exception)
    consent = next(item for item in app.checkbox if "Saya menyetujui metrik proyek" in item.label)
    consent.check().run()
    generate = next(button for button in app.button if button.label == "Generate AI project analysis")
    generate.click().run()

    assert not app.exception, "\\n".join(str(error.message) for error in app.exception)
    result = app.session_state["pc_ai_advisor_result_UAT-ADVISOR"]
    assert result["ok"] is True
    assert "Lengkapi laporan progres" in result["text"]
    assert any("FAKTA:" in item.value for item in app.markdown)


def test_integrated_dashboard_page_generates_persisted_project_snapshot(
    tmp_path, monkeypatch
):
    database_path = tmp_path / "dashboard-ui.sqlite3"
    monkeypatch.setenv("PROJECT_CONTROL_DB", str(database_path))
    store = ProjectStore(database_path)
    store.save_dataset("P-INT-01", "project_master", [{
        "project_id": "P-INT-01", "project_name": "Integrated Test",
        "currency": "IDR", "BAC": 1000,
        "progress_record_mode": "period_delta",
        "actual_cost_record_mode": "period_delta",
    }])
    store.save_dataset("P-INT-01", "progress", [
        {"project_id": "P-INT-01", "activity_id": "A1", "period": "2026-01", "planned_value": 100, "earned_value": 80},
        {"project_id": "P-INT-01", "activity_id": "A2", "period": "2026-01", "planned_value": 100, "earned_value": 90},
        {"project_id": "P-INT-01", "activity_id": "A1", "period": "2026-02", "planned_value": 100, "earned_value": 100},
        {"project_id": "P-INT-01", "activity_id": "A2", "period": "2026-02", "planned_value": 100, "earned_value": 90},
    ])
    store.save_dataset("P-INT-01", "actual_cost", [
        {"project_id": "P-INT-01", "period": "2026-01", "cost_code": "C1", "actual_cost": 150},
        {"project_id": "P-INT-01", "period": "2026-02", "cost_code": "C1", "actual_cost": 120},
    ])
    store.save_dataset("P-INT-01", "activities", [
        {"project_id": "P-INT-01", "activity_id": "A1", "duration_days": 5, "predecessors": ""},
        {"project_id": "P-INT-01", "activity_id": "A2", "duration_days": 3, "predecessors": "A1"},
    ])
    store.save_dataset("P-INT-01", "risk", [{
        "project_id": "P-INT-01", "risk_id": "R1", "probability": 0.5,
        "cost_impact_min": 10, "cost_impact_most_likely": 20, "cost_impact_max": 30,
        "risk_type": "THREAT", "currency": "IDR", "activity_id": "A2",
    }])
    store.close()
    app = AppTest.from_file(
        str(ROOT / "pages" / "10_Integrated_Project_Control_Dashboard.py"),
        default_timeout=60,
    ).run()
    assert not app.exception, "\\n".join(str(error.message) for error in app.exception)
    generate = next(button for button in app.button if button.label == "Generate integrated project view")
    generate.click().run()

    assert not app.exception, "\\n".join(str(error.message) for error in app.exception)
    result = app.session_state["integrated_project_dashboard_result"]
    assert result["project_id"] == "P-INT-01"
    assert result["evm"]["SPI"] == 0.9
    assert result["risk_cost"]["status"] == "ASSESSED"
    assert result["cpm"]["project_duration_days"] == 8
    assert any(metric.label == "P80 contingency" for metric in app.metric)
