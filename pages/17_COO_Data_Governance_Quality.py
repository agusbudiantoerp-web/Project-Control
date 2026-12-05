"""COO Data Governance & Quality Intelligence — read-only diagnostics."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from ai_project_control.access_control import require_access
from enterprise_intelligence.actions import list_actions
from enterprise_intelligence.data_quality import assess_register_quality
from enterprise_intelligence.finance import list_financial_records
from enterprise_intelligence.store import get_database_path, list_records
from enterprise_intelligence.strategy import list_initiatives, list_kpis

st.set_page_config(page_title="COO Data Governance & Quality", page_icon="🧭", layout="wide")
require_access()
st.title("COO Data Governance & Quality Intelligence")
st.caption("Read-only assessment of completeness, validity and possible duplicates across COO management registers.")
st.info("This page diagnoses data quality only. It does not edit, clean, delete, reconcile or certify source records.")

operations = list_records()
finance = list_financial_records()
actions = list_actions()
kpis = list_kpis()
initiatives = list_initiatives()
projects = sorted({str(row.get("project_id") or "").strip()
                   for row in operations + finance + actions if str(row.get("project_id") or "").strip()})
scope = st.selectbox("Project scope", ["ALL"] + projects)
if scope != "ALL":
    operations = [row for row in operations if row.get("project_id") == scope]
    finance = [row for row in finance if row.get("project_id") == scope]
    actions = [row for row in actions if row.get("project_id") == scope]

report = assess_register_quality({
    "operations": operations,
    "finance": finance,
    "strategy_kpi": kpis,
    "initiative": initiatives,
    "action": actions,
})
a, b, c, d = st.columns(4)
a.metric("Records assessed", report["total_records"])
b.metric("Issues detected", report["total_issues"])
c.metric("Registers with data", report["registers_with_data"])
d.metric("Overall quality score", "Not assessed" if report["overall_quality_score_pct"] is None
         else f'{report["overall_quality_score_pct"]:.1f}%')

st.subheader("Register quality scorecard")
scorecard = pd.DataFrame(report["registers"])
st.dataframe(scorecard, use_container_width=True, hide_index=True)
st.download_button("Export quality scorecard", scorecard.to_csv(index=False).encode("utf-8-sig"),
                   "coo_data_quality_scorecard.csv", "text/csv")

st.subheader("Data quality findings")
if report["issues"]:
    findings = pd.DataFrame(report["issues"])
    severity = st.multiselect("Severity", ["HIGH", "MEDIUM", "LOW"], default=["HIGH", "MEDIUM", "LOW"])
    filtered = findings[findings["severity"].isin(severity)]
    st.dataframe(filtered, use_container_width=True, hide_index=True)
    st.download_button("Export findings", filtered.to_csv(index=False).encode("utf-8-sig"),
                       "coo_data_quality_findings.csv", "text/csv")
else:
    st.success("No quality issues detected in the available records.")
st.subheader("Governance interpretation")
st.markdown("""
- **Missing required fields** reduce completeness; they do not prove that an operational event did not occur.
- **Invalid dates or numeric values** require source-owner verification before reporting.
- **Possible duplicates** are candidates for review, not automatic duplicate deletion.
- **NO DATA** means no records were available in that register and scope; it is not a zero score or compliance pass.
- Scores are screening indicators, not an audit opinion, assurance statement or statutory compliance certification.
- The assessment uses existing Enterprise Intelligence registers only. It does not access the legacy Project Control database.
""")
st.caption(f"Read-only diagnostics · Enterprise Intelligence database: {get_database_path()}")
