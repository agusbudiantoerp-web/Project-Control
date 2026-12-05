"""Five-engine COO extension; all records use a separate SQLite database."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from ai_project_control.access_control import require_access
from enterprise_intelligence.store import list_records, save_record, get_database_path

st.set_page_config(page_title="Enterprise Operations Intelligence", page_icon="🏢", layout="wide")
require_access()

st.title("Enterprise Operations Intelligence")
st.caption("Five integrated management engines for mining, construction, supply chain, HSE, commercial and corporate performance.")
st.info(
    "Modul ini menggunakan database terpisah dari Project Control lama. "
    "Data tidak otomatis disinkronkan dengan Project Workspace; masukkan atau impor data yang telah diverifikasi. "
    "Semua catatan bersifat append-only agar koreksi tidak menghapus jejak sebelumnya."
)

DOMAIN_CONFIG = {
    "Mining & Construction Operations": {
        "key": "operations", "icon": "⛏️",
        "categories": {
            "Production": ("Actual production", "Production target", "Equipment operating hours", "Manpower hours", "qty / hours"),
            "Equipment": ("Operating hours", "Available hours", "Downtime hours", "Fuel consumption", "hours / liters"),
            "Manpower": ("Actual headcount", "Planned headcount", "Productive hours", "Overtime hours", "people / hours"),
            "Productivity": ("Actual output", "Operating hours", "Target productivity", "Actual productivity", "qty / hours"),
        },
    },
    "Procurement & Supply Chain": {
        "key": "procurement", "icon": "📦",
        "categories": {
            "Procurement": ("Requested quantity", "Ordered quantity", "Received quantity", "Unit price", "qty / currency"),
            "Inventory": ("On-hand quantity", "Reorder point", "Reserved quantity", "Lead time", "qty / days"),
            "Vendor Performance": ("On-time deliveries", "Total deliveries", "Accepted quantity", "Rejected quantity", "count / qty"),
        },
    },
    "HSE & Compliance": {
        "key": "hse", "icon": "🦺",
        "categories": {
            "Safety Incident": ("Incident count", "Lost-time cases", "Near misses", "Unsafe conditions", "count"),
            "Inspection": ("Findings raised", "Critical findings", "Findings closed", "Total findings", "count"),
            "Environment": ("Non-compliance events", "Spills / releases", "Corrective actions closed", "Actions required", "count"),
        },
    },
    "Commercial & Contract": {
        "key": "commercial", "icon": "📑",
        "categories": {
            "Contract": ("Original contract value", "Approved VO value", "Claim exposure", "Forecast cost", "currency amount"),
            "Variation Order": ("Submitted VO value", "Approved VO value", "Rejected VO value", "Pending VO value", "currency amount"),
            "Claim": ("Claim submitted", "Claim certified", "Claim disputed", "Claim outstanding", "currency amount"),
            "Revenue": ("Recognized revenue", "Cost of revenue", "Receivables", "Overdue receivables", "currency amount"),
        },
    },
    "Corporate Performance": {
        "key": "corporate", "icon": "🎯",
        "categories": {
            "Strategic KPI": ("Target", "Actual", "Weight (%)", "Previous period actual", "KPI unit"),
            "Department KPI": ("Target", "Actual", "Weight (%)", "Previous period actual", "KPI unit"),
            "Workforce": ("Actual headcount", "Approved headcount", "Training hours", "Open vacancies", "people / hours"),
        },
    },
}

def records_frame(domain: str) -> pd.DataFrame:
    rows = list_records(domain=domain)
    if not rows:
        return pd.DataFrame()
    frame = pd.DataFrame(rows)
    columns = ["record_date", "project_id", "category", "item", "metric_1", "metric_2",
               "metric_3", "metric_4", "unit", "currency", "status", "direction", "owner", "due_date", "notes"]
    return frame[[column for column in columns if column in frame.columns]]

def metric_ratio(numerator: float, denominator: float) -> str:
    if denominator <= 0:
        return "Unassessed"
    return f"{numerator / denominator * 100:,.1f}%"

def category_ratio(frame: pd.DataFrame, category: str, numerator: str, denominator: str) -> str:
    subset = frame[frame["category"] == category]
    if subset.empty:
        return "Unassessed"
    units = {str(value).strip() for value in subset["unit"].dropna().tolist() if str(value).strip()}
    if len(units) > 1:
        return "Mixed units"
    return metric_ratio(float(subset[numerator].sum()), float(subset[denominator].sum()))

def show_summary(domain: str, frame: pd.DataFrame) -> None:
    if frame.empty:
        st.info("Belum ada catatan untuk engine ini. Mulai dengan memasukkan data yang sudah diverifikasi.")
        return
    st.metric("Records", len(frame))
    if domain == "operations":
        prod = frame[frame["category"] == "Production"]
        equip = frame[frame["category"] == "Equipment"]
        manpower = frame[frame["category"] == "Manpower"]
        cols = st.columns(3)
        cols[0].metric("Production attainment", category_ratio(frame, "Production", "metric_1", "metric_2"))
        cols[1].metric("Equipment utilization", category_ratio(frame, "Equipment", "metric_1", "metric_2"))
        cols[2].metric("Manpower coverage", category_ratio(frame, "Manpower", "metric_1", "metric_2"))
    elif domain == "procurement":
        proc = frame[frame["category"] == "Procurement"]
        inv = frame[frame["category"] == "Inventory"]
        vendor = frame[frame["category"] == "Vendor Performance"]
        cols = st.columns(3)
        requested = float(proc["metric_1"].sum()) if not proc.empty else 0
        received = float(proc["metric_3"].sum()) if not proc.empty else 0
        cols[0].metric("Procurement fulfillment", metric_ratio(received, requested))
        low_stock = int((inv["metric_1"] < inv["metric_2"]).sum()) if not inv.empty else 0
        cols[1].metric("Inventory records below reorder point", low_stock)
        deliveries = float(vendor["metric_2"].sum()) if not vendor.empty else 0
        on_time = float(vendor["metric_1"].sum()) if not vendor.empty else 0
        cols[2].metric("Vendor on-time delivery", metric_ratio(on_time, deliveries))
    elif domain == "hse":
        incident = frame[frame["category"] == "Safety Incident"]
        inspection = frame[frame["category"] == "Inspection"]
        environment = frame[frame["category"] == "Environment"]
        cols = st.columns(3)
        cols[0].metric("Recorded safety incidents", f"{incident['metric_1'].sum():,.0f}" if not incident.empty else "Unassessed")
        cols[1].metric("Inspection closure", metric_ratio(float(inspection["metric_3"].sum()), float(inspection["metric_4"].sum())) if not inspection.empty else "Unassessed")
        cols[2].metric("Environmental non-compliance", f"{environment['metric_1'].sum():,.0f}" if not environment.empty else "Unassessed")
    elif domain == "commercial":
        contract = frame[frame["category"] == "Contract"]
        revenue = frame[frame["category"] == "Revenue"]
        claims = frame[frame["category"] == "Claim"]
        cols = st.columns(3)
        currency_rows = []
        for currency, group in frame.groupby("currency", dropna=False):
            currency_label = str(currency) if str(currency).strip() else "UNSPECIFIED"
            contract_rows = group[group["category"] == "Contract"]
            claim_rows = group[group["category"] == "Claim"]
            revenue_rows = group[group["category"] == "Revenue"]
            currency_rows.append({
                "Currency": currency_label,
                "Original contract value": float(contract_rows["metric_1"].sum()),
                "Approved variation orders": float(group[group["category"] == "Variation Order"]["metric_2"].sum()),
                "Claim outstanding": float(claim_rows["metric_4"].sum()),
                "Revenue less cost": float(revenue_rows["metric_1"].sum() - revenue_rows["metric_2"].sum()),
            })
        st.dataframe(pd.DataFrame(currency_rows), use_container_width=True, hide_index=True)
        st.caption("Financial totals are grouped by currency. UNSPECIFIED means the source record did not declare a currency; no FX conversion or cross-currency aggregation is performed.")
    else:
        kpi = frame[frame["category"].isin(["Strategic KPI", "Department KPI"])]
        if not kpi.empty:
            achieved = []
            for row in kpi.to_dict("records"):
                target, actual, weight = float(row["metric_1"]), float(row["metric_2"]), float(row["metric_3"])
                if target > 0 and weight > 0:
                    ratio = actual / target if row["direction"] == "HIGHER_IS_BETTER" else target / actual if actual > 0 else 0
                    achieved.append((min(ratio, 2.0), weight))
            if achieved and sum(weight for _, weight in achieved) > 0:
                score = sum(ratio * weight for ratio, weight in achieved) / sum(weight for _, weight in achieved) * 100
                st.metric("Weighted KPI achievement (capped at 200%)", f"{score:,.1f}%")
            else:
                st.metric("Weighted KPI achievement", "Unassessed")
        else:
            st.metric("Weighted KPI achievement", "Unassessed")
        workforce = frame[frame["category"] == "Workforce"]
        if not workforce.empty:
            w1, w2, w3 = st.columns(3)
            w1.metric("Workforce coverage", metric_ratio(float(workforce["metric_1"].sum()), float(workforce["metric_2"].sum())))
            w2.metric("Training hours recorded", f"{workforce['metric_3'].sum():,.1f}")
            w3.metric("Open vacancies recorded", f"{workforce['metric_4'].sum():,.0f}")

def render_engine(title: str, config: dict) -> None:
    domain = config["key"]
    categories = config["categories"]
    st.subheader(f"{config['icon']} {title}")
    frame = records_frame(domain)
    show_summary(domain, frame)
    with st.expander("Add a new verified record", expanded=frame.empty):
        with st.form(f"form_{domain}", clear_on_submit=True):
            c1, c2 = st.columns(2)
            project_id = c1.text_input("Project / business unit ID", placeholder="e.g. MINE-001")
            record_date = c2.date_input("Reporting date")
            category = st.selectbox("Record category", list(categories.keys()), key=f"category_{domain}")
            labels = categories[category]
            item = st.text_input("Item / work area / KPI name")
            st.caption("Enter the four measures in the order shown. Use zero only when the measure is genuinely zero; missing evidence should be left out of the record.")
            m1, m2 = st.columns(2)
            metric_1 = m1.number_input(labels[0], min_value=0.0, value=0.0, key=f"m1_{domain}")
            metric_2 = m2.number_input(labels[1], min_value=0.0, value=0.0, key=f"m2_{domain}")
            m3, m4 = st.columns(2)
            metric_3 = m3.number_input(labels[2], min_value=0.0, value=0.0, key=f"m3_{domain}")
            metric_4 = m4.number_input(labels[3], min_value=0.0, value=0.0, key=f"m4_{domain}")
            c3, c4 = st.columns(2)
            unit = c3.text_input("Unit", value=labels[4])
            currency = c4.selectbox("Currency (if monetary)", ["", "IDR", "USD", "AUD", "SGD", "EUR"])
            c5, c6 = st.columns(2)
            status = c5.selectbox("Status", ["OPEN", "ON_TRACK", "AT_RISK", "OVERDUE", "CLOSED"])
            direction = "HIGHER_IS_BETTER"
            if domain == "corporate" and category in {"Strategic KPI", "Department KPI"}:
                direction = c6.selectbox("KPI direction", ["HIGHER_IS_BETTER", "LOWER_IS_BETTER"])
            else:
                c6.text_input("KPI direction", value="Not applicable", disabled=True)
            owner = st.text_input("Responsible owner")
            due_date = st.text_input("Due date (optional, YYYY-MM-DD)")
            notes = st.text_area("Evidence / notes / source reference")
            submitted = st.form_submit_button("Save record", type="primary")
        if submitted:
            try:
                record_id = save_record(
                    domain=domain, project_id=project_id, record_date=record_date.isoformat(),
                    category=category, item=item, metric_1=metric_1, metric_2=metric_2,
                    metric_3=metric_3, metric_4=metric_4, unit=unit, currency=currency,
                    status=status, direction=direction, owner=owner,
                    due_date=due_date.strip(), notes=notes,
                )
                st.success(f"Record #{record_id} saved to the isolated Enterprise Intelligence database.")
                st.rerun()
            except (ValueError, OSError) as exc:
                st.error(str(exc))
    st.markdown("**Saved records**")
    if frame.empty:
        st.caption("No saved records yet.")
    else:
        st.dataframe(frame, use_container_width=True, hide_index=True)
        raw = frame.to_csv(index=False).encode("utf-8-sig")
        st.download_button(f"Export {title} CSV", data=raw, file_name=f"{domain}_records.csv", mime="text/csv", key=f"export_{domain}")

st.caption(f"Dedicated data store: {get_database_path()}")
tabs = st.tabs(list(DOMAIN_CONFIG.keys()))
for tab, (title, config) in zip(tabs, DOMAIN_CONFIG.items()):
    with tab:
        render_engine(title, config)

st.divider()
st.caption(
    "Governance: this is an operational data-capture and decision-support layer, not an ERP replacement. "
    "Validate source records, measurement units, cut-off dates, contract terms and HSE classifications. "
    "It does not dispatch equipment, approve purchasing, certify claims or replace statutory HSE reporting."
)
