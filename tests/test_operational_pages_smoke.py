"""Streamlit smoke tests for all primary application pages.

These tests verify startup/rendering against isolated SQLite workspaces.
They do not simulate real Telegram delivery or live Gemini/Groq API requests.
"""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
PAGE_NAMES = [
    "app.py",
    "01_Project_Workspace.py",
    "02_Dated_Cash_Flow.py",
    "03_EVM_Cost_Control.py",
    "04_Telegram_Executive_Report.py",
    "05_Saved_Project_Financial_Control.py",
    "06_Saved_Portfolio_COO_Cockpit.py",
    "07_Workspace_Backup_Audit.py",
    "08_Primavera_XER_Drawing_BOQ_Intake.py",
    "09_AI_Project_Advisor.py",
    "10_Integrated_Project_Control_Dashboard.py",
]


@pytest.mark.parametrize("page_name", PAGE_NAMES)
def test_application_page_renders_without_exception(
    tmp_path, monkeypatch, page_name
):
    database_path = tmp_path / f"{Path(page_name).stem}.sqlite3"
    monkeypatch.setenv("PROJECT_CONTROL_DB", str(database_path))
    page_path = (
        REPOSITORY_ROOT / page_name
        if page_name == "app.py"
        else REPOSITORY_ROOT / "pages" / page_name
    )

    app = AppTest.from_file(str(page_path), default_timeout=90).run()

    assert not app.exception, (
        f"{page_name} raised while rendering:\n"
        + "\n".join(str(item.message) for item in app.exception)
    )
