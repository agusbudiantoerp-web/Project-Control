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
