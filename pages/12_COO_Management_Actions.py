"""COO action register with accountability and audit history."""
from __future__ import annotations

from datetime import date
import pandas as pd
import streamlit as st

from ai_project_control.access_control import require_access
from enterprise_intelligence.actions import (
    PRIORITIES, STATUSES, create_action, list_action_history, list_actions,
    summarize_actions, update_action,
)
from enterprise_intelligence.store import list_records, get_database_path

st.set_page_config(page_title="COO Management Actions", page_icon="🧭", layout="wide")
require_access()

st.title("COO Management Action Register")
st.caption("Convert management exceptions into owned, time-bound actions with auditable history.")
st.info(
    "Riwayat audit disimpan sebagai event terpisah. Perubahan tindakan tidak menulis balik "
    "ke catatan sumber Project Control atau Enterprise Intelligence."
)

source_records = list_records()
project_ids = sorted({str(r.get("project_id", "")).strip() for r in source_records if str(r.get("project_id", "")).strip()})
if not project_ids:
    st.warning("Belum ada proyek. Tambahkan data melalui Enterprise Operations Intelligence terlebih dahulu.")
    st.stop()

scope = st.selectbox("Project / business unit", ["ALL"] + project_ids)
actions = list_actions(project_id=scope)
summary = summarize_actions(actions)
cols = st.columns(5)
cols[0].metric("Total actions", summary["total"])
cols[1].metric("Open", summary["open"])
cols[2].metric("In progress", summary["in_progress"])
cols[3].metric("Overdue", summary["overdue"])
cols[4].metric("Critical", summary["critical"])

tab_create, tab_update, tab_register, tab_history = st.tabs(
    ["Create action", "Update action", "Action register", "Audit history"]
)

with tab_create:
    st.subheader("Create management action")
    with st.form("create_coo_action", clear_on_submit=True):
        project = st.selectbox("Project", project_ids, key="create_project")
        source_options = [None] + [
            int(r["id"]) for r in source_records if r.get("project_id") == project
        ]
        source_id = st.selectbox(
            "Linked source record (optional)", source_options,
            format_func=lambda value: "Not linked" if value is None else f"Record #{value}",
        )
        title = st.text_input("Action title")
        description = st.text_area("Required outcome / action description")
        c1, c2, c3 = st.columns(3)
        owner = c1.text_input("Accountable owner")
        priority = c2.selectbox("Priority", ["CRITICAL", "HIGH", "MEDIUM", "LOW"], index=2)
        due = c3.date_input("Due date", value=date.today())
        actor = st.text_input("Created by / role", placeholder="e.g. COO / Project Manager")
        submitted = st.form_submit_button("Create action", type="primary")
        if submitted:
            try:
                create_action(
                    project_id=project, title=title, owner=owner, due_date=due.isoformat(),
                    priority=priority, description=description,
                    source_record_id=source_id, actor=actor,
                )
                st.success("Management action created and recorded in audit history.")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))

with tab_update:
    st.subheader("Update action status and evidence")
    if not actions:
        st.caption("No actions in the selected project scope.")
    else:
        selected_id = st.selectbox(
            "Action", [int(a["id"]) for a in actions],
            format_func=lambda value: next(
                f"#{a['id']} · {a['title']}" for a in actions if int(a["id"]) == value
            ),
            key="update_action_id",
        )
        selected = next(a for a in actions if int(a["id"]) == selected_id)
        with st.form("update_coo_action"):
            c1, c2 = st.columns(2)
            new_status = c1.selectbox("Status", sorted(STATUSES), index=sorted(STATUSES).index(selected["status"]))
            new_priority = c2.selectbox("Priority", ["CRITICAL", "HIGH", "MEDIUM", "LOW"],
                                        index=["CRITICAL", "HIGH", "MEDIUM", "LOW"].index(selected["priority"]))
            new_owner = st.text_input("Accountable owner", value=selected["owner"])
            new_due = st.date_input("Due date", value=date.fromisoformat(selected["due_date"]))
            new_description = st.text_area("Action description", value=selected["description"])
            evidence = st.text_area("Closure evidence / reference", value=selected["closure_evidence"])
            actor = st.text_input("Updated by / role", placeholder="e.g. Operations Manager")
            saved = st.form_submit_button("Save action update")
            if saved:
                try:
                    update_action(
                        selected_id, status=new_status, priority=new_priority,
                        owner=new_owner, due_date=new_due.isoformat(),
                        description=new_description, closure_evidence=evidence,
                        actor=actor,
                    )
                    st.success("Action updated and audit event recorded.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

with tab_register:
    st.subheader("Management action register")
    status_filter = st.selectbox("Status filter", ["ALL"] + sorted(STATUSES))
    visible = list_actions(project_id=scope, status=status_filter)
    today = date.today()
    frame = pd.DataFrame([{
        "ID": a["id"], "Project": a["project_id"], "Source record": a["source_record_id"],
        "Action": a["title"], "Priority": a["priority"], "Owner": a["owner"],
        "Due date": a["due_date"], "Status": a["status"],
        "Overdue": a["status"] != "CLOSED" and date.fromisoformat(a["due_date"]) < today,
        "Closure evidence": a["closure_evidence"],
    } for a in visible])
    if frame.empty:
        st.caption("No management actions match this filter.")
    else:
        st.dataframe(frame, use_container_width=True, hide_index=True)
        st.download_button(
            "Export action register CSV", frame.to_csv(index=False).encode("utf-8-sig"),
            file_name="coo_management_action_register.csv", mime="text/csv",
        )

with tab_history:
    st.subheader("Action audit history")
    if not actions:
        st.caption("No actions available in the selected scope.")
    else:
        history_action_id = st.selectbox(
            "Select action", [int(a["id"]) for a in actions],
            format_func=lambda value: next(
                f"#{a['id']} · {a['title']}" for a in actions if int(a["id"]) == value
            ),
            key="history_action_id",
        )
        history = list_action_history(history_action_id)
        if history:
            history_frame = pd.DataFrame([{
                "Event ID": event["id"],
                "Event": event["event_type"],
                "Actor": event["actor"],
                "Timestamp (UTC)": event["changed_at"],
                "Before": event["before"],
                "After": event["after"],
            } for event in history])
            st.dataframe(history_frame, use_container_width=True, hide_index=True)
            st.download_button(
                "Export selected action history CSV",
                history_frame.to_csv(index=False).encode("utf-8-sig"),
                file_name=f"coo_action_{history_action_id}_audit_history.csv",
                mime="text/csv",
            )
        else:
            st.caption("No audit events found for this action.")

st.caption(f"Isolated action store: {get_database_path()} · Audit history is append-only through application functions.")
