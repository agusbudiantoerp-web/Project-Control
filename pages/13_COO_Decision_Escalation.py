"""COO Decision & Escalation Engine — read-only decision support."""
from __future__ import annotations

from datetime import date
import pandas as pd
import streamlit as st

from ai_project_control.access_control import require_access
from enterprise_intelligence.actions import list_actions
from enterprise_intelligence.cockpit import build_cockpit_snapshot, filter_records_by_period
from enterprise_intelligence.escalation import build_escalation_register, summarize_escalations
from enterprise_intelligence.store import get_database_path, list_records

st.set_page_config(page_title="COO Decision & Escalation", page_icon="🚦", layout="wide")
require_access()

st.title("COO Decision & Escalation Engine")
st.caption("Prioritized management decision queue across operating exceptions and corrective actions.")
st.info(
    "Engine ini bersifat decision-support dan read-only. Engine tidak mengubah data sumber, "
    "menutup tindakan, menyetujui pengadaan, atau mengeksekusi keputusan operasional."
)

records = list_records()
if not records:
    st.warning("Belum ada data Enterprise Intelligence.")
    st.stop()

projects = sorted({str(r.get("project_id") or "").strip() for r in records if str(r.get("project_id") or "").strip()})
scope = st.selectbox("Project / business unit", ["ALL"] + projects)
scoped = records if scope == "ALL" else [r for r in records if r.get("project_id") == scope]
valid_dates = []
for row in scoped:
    try:
        valid_dates.append(date.fromisoformat(str(row.get("record_date", ""))))
    except ValueError:
        continue
if not valid_dates:
    st.warning("Tidak ada tanggal pelaporan valid untuk scope ini.")
    st.stop()

minimum, maximum = min(valid_dates), max(valid_dates)
c1, c2 = st.columns(2)
period_start = c1.date_input("Reporting period start", value=minimum, min_value=minimum, max_value=maximum)
period_end = c2.date_input("Reporting period end", value=maximum, min_value=minimum, max_value=maximum)
if period_start > period_end:
    st.error("Tanggal mulai tidak boleh melewati tanggal akhir.")
    st.stop()

selected = filter_records_by_period(scoped, period_start, period_end)
snapshot = build_cockpit_snapshot(selected, as_of=period_end)
action_rows = list_actions(project_id=scope)
queue = build_escalation_register(snapshot["risks"], action_rows, as_of=period_end)
summary = summarize_escalations(queue)

st.caption(f"Scope: {scope} · Period: {period_start.isoformat()} — {period_end.isoformat()} · As-of: {period_end.isoformat()}")
metrics = st.columns(5)
metrics[0].metric("Decision items", summary["total"])
metrics[1].metric("Critical", summary["critical"])
metrics[2].metric("High", summary["high"])
metrics[3].metric("Medium", summary["medium"])
metrics[4].metric("No accountable owner", summary["unassigned"])

if summary["without_action"]:
    st.warning(f"{summary['without_action']} source exception(s) have no active linked management action.")

st.subheader("Prioritized decision queue")
if not queue:
    st.success("No escalation triggers found in the selected reporting period. Continue routine monitoring.")
else:
    frame = pd.DataFrame([{
        "Level": row["escalation_level"],
        "Type": row["item_type"],
        "Project": row["project_id"],
        "Decision item": row["title"],
        "Trigger": row["trigger"],
        "Owner": row["owner"],
        "Due date": row["due_date"],
        "Action ID": row["action_id"],
        "Action status": row["action_status"],
        "Recommended management decision": row["recommended_decision"],
    } for row in queue])
    st.dataframe(frame, use_container_width=True, hide_index=True)
    st.download_button(
        "Export COO decision queue CSV",
        frame.to_csv(index=False).encode("utf-8-sig"),
        file_name="coo_decision_escalation_queue.csv",
        mime="text/csv",
    )

st.subheader("Decision governance")
st.markdown(
    "- **Critical:** executive review of immediate exposure, containment and accountable ownership.\n"
    "- **High:** recovery plan, blocked dependency or overdue commitment requires management attention.\n"
    "- **Medium:** validate operational impact and owner commitment.\n"
    "- The recommended decision is advisory; authorized managers retain approval and execution responsibility."
)
st.caption(f"Read-only data source: {get_database_path()} · No source-record or action status updates are performed.")
