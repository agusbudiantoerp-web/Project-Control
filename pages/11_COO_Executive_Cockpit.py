"""Read-only portfolio cockpit across the five Enterprise Intelligence engines."""
from __future__ import annotations

import pandas as pd
import streamlit as st
from datetime import date

from ai_project_control.access_control import require_access
from enterprise_intelligence.cockpit import DOMAIN_LABELS, build_cockpit_snapshot, filter_records_by_period
from enterprise_intelligence.store import list_records, get_database_path

st.set_page_config(page_title="COO Executive Cockpit", page_icon="🎛️", layout="wide")
require_access()

st.title("COO Executive Cockpit")
st.caption("Portfolio-level operational visibility across mining, procurement, HSE, commercial and corporate performance.")
st.info(
    "Dashboard ini hanya membaca database Enterprise Operations Intelligence. "
    "Tidak mengubah catatan, baseline, biaya, jadwal, atau database Project Control utama."
)

records = list_records()
if not records:
    st.warning("Belum ada data Enterprise Intelligence. Isi data melalui halaman Enterprise Operations Intelligence terlebih dahulu.")
    st.caption(f"Data store: {get_database_path()}")
    st.stop()

project_ids = sorted({str(row.get("project_id") or "").strip() for row in records if str(row.get("project_id") or "").strip()})
selected_project = st.selectbox("Project / business unit", ["ALL"] + project_ids)
project_records = records if selected_project == "ALL" else [r for r in records if r.get("project_id") == selected_project]

valid_dates = []
for record in project_records:
    try:
        valid_dates.append(date.fromisoformat(str(record.get("record_date", ""))))
    except ValueError:
        continue
if not valid_dates:
    st.warning("Tidak ada tanggal pelaporan valid untuk proyek yang dipilih.")
    st.stop()

min_date, max_date = min(valid_dates), max(valid_dates)
period_cols = st.columns(2)
period_start = period_cols[0].date_input(
    "Reporting period — start", value=min_date, min_value=min_date, max_value=max_date
)
period_end = period_cols[1].date_input(
    "Reporting period — end", value=max_date, min_value=min_date, max_value=max_date
)
if period_start > period_end:
    st.error("Tanggal mulai tidak boleh melewati tanggal akhir.")
    st.stop()

filtered = filter_records_by_period(project_records, period_start, period_end)
snapshot = build_cockpit_snapshot(filtered, as_of=period_end)

st.caption(
    f"Reporting period: {period_start.isoformat()} to {period_end.isoformat()} · "
    f"Scope: {selected_project} · Source records: {snapshot['total_records']}"
)
a, b, c, d = st.columns(4)
a.metric("Total records", snapshot["total_records"])
b.metric("Open / active records", sum(v for k, v in snapshot["status_counts"].items() if k != "CLOSED"))
c.metric("Past-due records", snapshot["overdue_count"])
d.metric("Exception flags", snapshot["risk_count"])

def show_pct(label: str, value: float | None):
    return "Unassessed" if value is None else f"{value:,.1f}%"

st.subheader("Cross-functional operating KPIs")
k1, k2, k3, k4 = st.columns(4)
k1.metric("Production attainment", show_pct("Production", snapshot["production_attainment_pct"]))
k2.metric("Equipment utilization", show_pct("Equipment", snapshot["equipment_utilization_pct"]))
k3.metric("Procurement fulfillment", show_pct("Procurement", snapshot["procurement_fulfillment_pct"]))
k4.metric("Vendor on-time delivery", show_pct("Vendor", snapshot["vendor_on_time_pct"]))
k5, k6, k7, k8 = st.columns(4)
k5.metric("Safety incidents", f"{snapshot['safety_incidents']:,.0f}")
k6.metric("Inspection closure", show_pct("Inspection", snapshot["inspection_closure_pct"]))
k7.metric("Environmental non-compliance", f"{snapshot['environmental_non_compliance']:,.0f}")
k8.metric("Weighted corporate KPI", show_pct("Corporate", snapshot["weighted_kpi_achievement_pct"]))

st.subheader("Engine coverage")
coverage = pd.DataFrame([
    {"Engine": DOMAIN_LABELS[key], "Records": count}
    for key, count in snapshot["domain_counts"].items()
])
st.dataframe(coverage, use_container_width=True, hide_index=True)

st.subheader("Commercial contribution by currency")
currency = pd.DataFrame(snapshot["gross_contribution_by_currency"])
if currency.empty:
    st.caption("No commercial financial records.")
else:
    st.dataframe(currency, use_container_width=True, hide_index=True)
    st.caption("Currencies remain separate. No foreign-exchange conversion or cross-currency total is calculated.")

st.subheader("Management exception register")
risk_rows = snapshot["risks"]
if risk_rows:
    risk_frame = pd.DataFrame([{
        "Reason": r["risk_reason"],
        "Engine": DOMAIN_LABELS.get(r.get("domain", ""), r.get("domain", "")),
        "Project": r.get("project_id", ""),
        "Category": r.get("category", ""),
        "Item": r.get("item", ""),
        "Status": r.get("status", ""),
        "Owner": r.get("owner", ""),
        "Due date": r.get("due_date", ""),
        "Notes / evidence": r.get("notes", ""),
    } for r in risk_rows])
    st.dataframe(risk_frame, use_container_width=True, hide_index=True)
    st.download_button(
        "Export management exception register",
        risk_frame.to_csv(index=False).encode("utf-8-sig"),
        file_name="coo_management_exceptions.csv",
        mime="text/csv",
    )
else:
    st.success("No exception flags were found in the selected records. This does not replace management verification.")

st.subheader("Underlying source records")
source = pd.DataFrame(filtered)
if not source.empty:
    st.dataframe(source, use_container_width=True, hide_index=True)
    st.download_button(
        "Export filtered source records",
        source.to_csv(index=False).encode("utf-8-sig"),
        file_name="coo_cockpit_source_records.csv",
        mime="text/csv",
    )
st.caption(f"Read-only source: {get_database_path()} · Refresh the page after entering new records.")
