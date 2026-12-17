"""Smoke tests for the repository-root unified Streamlit application."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from ai_project_control.project_store import ProjectStore


ROOT = Path(__file__).resolve().parents[1]


def _run_page(path: Path, tmp_path, monkeypatch):
    monkeypatch.setenv("PROJECT_CONTROL_DB", str(tmp_path / "workspace.sqlite3"))
    app = AppTest.from_file(str(path), default_timeout=45).run()
    assert not app.exception, "\n".join(str(error.message) for error in app.exception)


def test_primary_workspace_app_renders_without_uncaught_exception(tmp_path, monkeypatch):
    _run_page(ROOT / "app.py", tmp_path, monkeypatch)


@pytest.mark.parametrize(
    "page_name",
    [
        "01_Project_Workspace.py",
        "02_Dated_Cash_Flow.py",
        "03_EVM_Cost_Control.py",
        "04_Telegram_Executive_Report.py",
        "05_Saved_Project_Financial_Control.py",
        "06_Saved_Portfolio_COO_Cockpit.py",
        "10_Integrated_Project_Control_Dashboard.py",
    ],
)
def test_primary_operational_pages_render_without_uncaught_exception(
    page_name, tmp_path, monkeypatch
):
    _run_page(ROOT / "pages" / page_name, tmp_path, monkeypatch)


def test_primary_xer_and_drawing_intake_page_starts_without_exception(tmp_path, monkeypatch):
    _run_page(ROOT / "pages" / "08_Primavera_XER_Drawing_BOQ_Intake.py", tmp_path, monkeypatch)


def test_primary_backup_and_restore_page_starts_without_exception(tmp_path, monkeypatch):
    _run_page(ROOT / "pages" / "07_Workspace_Backup_Audit.py", tmp_path, monkeypatch)


def test_primary_ai_project_advisor_page_starts_without_exception(tmp_path, monkeypatch):
    _run_page(ROOT / "pages" / "09_AI_Project_Advisor.py", tmp_path, monkeypatch)



def _seed_minimal_project(database_path):
    store = ProjectStore(database_path)
    store.save_dataset("SMOKE-PROJECT", "project_master", [{
        "project_id": "SMOKE-PROJECT",
        "project_name": "Smoke Test Project",
        "currency": "IDR",
        "BAC": 1000000,
    }])
    store.save_dataset("SMOKE-PROJECT", "activities", [
        {"project_id": "SMOKE-PROJECT", "activity_id": "SMOKE-A1", "duration_days": 3, "predecessors": ""},
        {"project_id": "SMOKE-PROJECT", "activity_id": "SMOKE-A2", "duration_days": 2, "predecessors": "SMOKE-A1"},
    ])
    store.close()


def test_integrated_project_dashboard_renders_with_saved_project(tmp_path, monkeypatch):
    database_path = tmp_path / "workspace.sqlite3"
    monkeypatch.setenv("PROJECT_CONTROL_DB", str(database_path))
    _seed_minimal_project(database_path)
    app = AppTest.from_file(
        str(ROOT / "pages" / "10_Integrated_Project_Control_Dashboard.py"),
        default_timeout=45,
    ).run()
    submit = next(button for button in app.button if button.label == "Generate integrated project view")
    submit.click().run()
    assert not app.exception, "\n".join(str(error.message) for error in app.exception)


def test_coo_cockpit_renders_portfolio_cash_requirement_controls(tmp_path, monkeypatch):
    database_path = tmp_path / "workspace.sqlite3"
    monkeypatch.setenv("PROJECT_CONTROL_DB", str(database_path))
    _seed_minimal_project(database_path)
    app = AppTest.from_file(
        str(ROOT / "pages" / "06_Saved_Portfolio_COO_Cockpit.py"),
        default_timeout=45,
    ).run()
    load = next(button for button in app.button if button.label == "Load saved portfolio")
    load.click().run()
    assert not app.exception, "\n".join(str(error.message) for error in app.exception)
