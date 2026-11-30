"""Streamlit smoke tests for critical operational pages.

These tests verify that the pages start and render against an isolated workspace.
They do not simulate real Telegram delivery or live Gemini/Groq API requests.
"""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "page_name",
    [
        "04_Telegram_Executive_Report.py",
        "07_Workspace_Backup_Audit.py",
        "08_Primavera_XER_Drawing_BOQ_Intake.py",
        "10_Integrated_Project_Control_Dashboard.py",
    ],
)
def test_critical_operational_page_renders_without_exception(
    tmp_path, monkeypatch, page_name
):
    database_path = tmp_path / f"{page_name}.sqlite3"
    monkeypatch.setenv("PROJECT_CONTROL_DB", str(database_path))
    page_path = REPOSITORY_ROOT / "pages" / page_name

    app = AppTest.from_file(str(page_path), default_timeout=90).run()

    assert not app.exception, (
        f"{page_name} raised while rendering:\n"
        + "\n".join(str(item.message) for item in app.exception)
    )
