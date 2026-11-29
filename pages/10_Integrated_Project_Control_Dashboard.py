"""Integrated project control dashboard for the primary SQLite workspace."""
from __future__ import annotations

import json
import pandas as pd
import streamlit as st

from ai_project_control.integrated_project_dashboard import build_integrated_project_dashboard
from ai_project_control.project_store import ProjectStore
from ai_project_control.dated_cashflow_forecast import build_dated_cashflow_forecast
from ai_project_control.ui_theme import apply_project_control_theme
from ai_project_control.workspace_config import get_workspace_database_path

st.set_page_config(page_title="Integrated Project Control Dashboard", page_icon="🛰️", layout="wide")
apply_project_control_theme(
    "Integrated Project Control Dashboard",
    "One project view • Performance, schedule, cost, risk and resource intelligence",
    "PROJECT COMMAND / INTEGRATED CONTROL",
)
database_path = get_workspace_database_path()
with ProjectStore(database_path) as store:
    project_ids = store.list_project_ids()

if not project_ids:
    st.info("Belum ada proyek tersimpan. Mulai dengan mengimpor Project Master melalui Project Workspace.")
    st.caption("Gunakan navigasi sidebar untuk membuka Project Workspace dan menyimpan Project Master.")
    st.stop()

with st.form("integrated_project_dashboard_filters"):
    selected_project = st.selectbox("Project", project_ids)
    as_of_period = st.text_input("Cut-off period (optional)", placeholder="YYYY-MM")
    as_of_date = st.date_input("Schedule status date")
    submitted = st.form_submit_button("Generate integrated project view", type="primary")

if submitted:
    try:
        result = build_integrated_project_dashboard(
            database_path,
            selected_project,
            as_of_period=as_of_period.strip() or None,
            as_of_date=as_of_date,
        )
        st.session_state["integrated_project_dashboard_result"] = result
    except (TypeError, ValueError, OSError) as exc:
        st.error("Integrated dashboard could not be generated: " + str(exc))
        st.stop()

result = st.session_state.get("integrated_project_dashboard_result")
if result and result.get("project_id") == selected_project:
    project = result["project"]
    evm = result["evm"]
    cost = result["cost_forecast"]
    cpm = result["cpm"]
    risk = result["risk_cost"]
    schedule = result["schedule_early_warning"]
    currency = result["currency"] or "Currency not set"

    st.markdown(
        f'<div class="pc-status-strip"><span><i></i> PROJECT: {result["project_name"]}</span>'
        f'<span>DATA QUALITY: {result["validation"]["status"]}</span>'
        f'<span>AS OF: {schedule.get("as_of_date", "not set")}</span></div>',
        unsafe_allow_html=True,
    )
    st.subheader("Executive performance snapshot")
    kpis = st.columns(5)
    def metric_value(value, suffix=""):
        return "Not assessed" if value is None else f"{value:,.2f}{suffix}"
    kpis[0].metric("SPI", metric_value(evm.get("SPI")))
    kpis[1].metric("CPI", metric_value(evm.get("CPI")))
    kpis[2].metric("EAC", metric_value(evm.get("EAC")), help=currency)
    kpis[3].metric("VAC", metric_value(evm.get("VAC")), help=currency)
    kpis[4].metric("BAC", metric_value(evm.get("BAC")), help=currency)
    if evm.get("data_gaps"):
        st.warning("EVM data gaps: " + ", ".join(evm["data_gaps"]))
    if result["validation"].get("issues"):
        st.caption("Workspace validation: " + str(len(result["validation"]["issues"])) + " issue(s) require review.")

    tabs = st.tabs([
        "Performance & S-Curve", "Schedule Intelligence", "Cost & Risk",
        "BOQ & Resources", "Cash Flow", "Data & Methodology",
    ])
    with tabs[0]:
        st.subheader("Cumulative PV / EV / AC")
        curve = pd.DataFrame(result["s_curve"])
        if not curve.empty:
            chart_columns = [name for name in ("planned_value", "earned_value", "actual_cost") if name in curve and curve[name].notna().any()]
            if chart_columns:
                st.line_chart(curve.set_index("period")[chart_columns], use_container_width=True)
            st.dataframe(curve, use_container_width=True, hide_index=True)
        else:
            st.info("Belum ada data progress dan actual cost per periode untuk membentuk S-curve.")
        st.caption("PV/EV berasal dari progress; AC berasal dari actual cost. S-curve mengikuti record mode proyek dan tidak mengisi data yang hilang dengan nol.")
        st.subheader("Earned Value detail")
        st.dataframe([{"Metric": key, "Value": value, "Currency": currency if key in {"PV","EV","AC","BAC","EAC","ETC","VAC"} else ""} for key, value in evm.items() if key in {"PV","EV","AC","BAC","SV","CV","SPI","CPI","EAC","ETC","VAC","TCPI"}], use_container_width=True, hide_index=True)

    with tabs[1]:
        st.subheader("CPM network and critical path")
        s1, s2, s3 = st.columns(3)
        s1.metric("Activities", cpm.get("activity_count", 0))
        s2.metric("Network duration", metric_value(cpm.get("project_duration_days")), help="CPM duration units")
        s3.metric("Critical activities", len(cpm.get("critical_path", [])))
        if cpm.get("status") == "ASSESSED":
            cpm_frame = pd.DataFrame(cpm.get("activities", []))
            if not cpm_frame.empty:
                columns = [name for name in ("activity_id","activity_name","duration_days","early_start","early_finish","late_start","late_finish","total_float","is_critical") if name in cpm_frame]
                st.dataframe(cpm_frame[columns], use_container_width=True, hide_index=True)
                st.caption("Gantt offsets are relative CPM units, not calendar dates.")
                try:
                    import plotly.express as px
                    fig = px.bar(
                        cpm_frame,
                        x="duration_days",
                        y="activity_id",
                        orientation="h",
                        base="early_start",
                        color="is_critical",
                        hover_data=["early_start", "early_finish", "total_float"],
                        labels={
                            "duration_days": "Duration (CPM units)",
                            "activity_id": "Activity",
                            "is_critical": "Critical path",
                        },
                        title="Schedule network — early start / finish",
                    )
                    fig.update_layout(
                        paper_bgcolor="rgba(0,0,0,0)",
                        plot_bgcolor="rgba(0,0,0,0)",
                        font_color="#f7f0ff",
                        legend_title_text="Critical",
                        xaxis_title="Relative CPM time",
                        yaxis_title="Activity",
                    )
                    st.plotly_chart(fig, use_container_width=True)
                except ImportError:
                    st.info("Plotly belum tersedia; gunakan tabel CPM di atas untuk melihat early/late dates dan float.")
        else:
            st.warning("CPM status: " + str(cpm.get("status")))
            for issue in cpm.get("issues", []):
                st.write("- " + issue)
        st.subheader("Schedule early warning")
        a1, a2, a3 = st.columns(3)
        a1.metric("Status", schedule.get("status", "UNASSESSED"))
        a2.metric("Delayed / behind", len(schedule.get("delayed_activity_ids", [])))
        a3.metric("Unassessed", len(schedule.get("unassessed_activity_ids", [])))
        if schedule.get("activities"):
            st.dataframe(pd.DataFrame(schedule["activities"]), use_container_width=True, hide_index=True)
        if schedule.get("unassessed_activity_ids"):
            st.info("Tanggal baseline/forecast atau bukti progress belum lengkap untuk seluruh aktivitas. Sistem tidak mengarang tanggal forecast.")

    with tabs[2]:
        st.subheader("EAC scenarios")
        st.caption("All amounts in " + currency)
        if cost.get("scenarios"):
            st.dataframe(pd.DataFrame(cost["scenarios"]), use_container_width=True, hide_index=True)
        else:
            st.info("Cost forecast belum dapat dihitung: " + ", ".join(cost.get("data_gaps", [])))
        st.subheader("Monte Carlo cost risk")
        r1, r2, r3, r4 = st.columns(4)
        r1.metric("Risk status", risk.get("status", "UNASSESSED"))
        r2.metric("Risks", risk.get("risk_count", 0))
        r3.metric("P80 cost", metric_value(risk.get("p80_cost")), help=currency)
        r4.metric("P80 contingency", metric_value(risk.get("p80_contingency")), help=currency)
        if risk.get("risk_register"):
            st.dataframe(pd.DataFrame(risk["risk_register"]), use_container_width=True, hide_index=True)
        if risk.get("reason") or risk.get("message"):
            st.info(risk.get("reason") or risk.get("message"))
        if risk.get("limitations"):
            st.caption("Risk model: " + " ".join(risk["limitations"]))

    with tabs[3]:
        st.subheader("BOQ ↔ Activity integration")
        integration = result["boq_schedule_resource"]
        b1, b2, b3 = st.columns(3)
        b1.metric("BOQ integration", integration.get("status", "UNASSESSED"))
        b2.metric("Unlinked BOQ", len(integration.get("unlinked_boq", [])))
        b3.metric("Unlinked resources", len(integration.get("unlinked_resources", [])))
        if integration.get("rows"):
            st.dataframe(pd.DataFrame(integration["rows"]), use_container_width=True, hide_index=True)
        else:
            st.info("Belum ada BOQ/activity/resource crosswalk yang dapat ditampilkan.")
        if integration.get("unlinked_boq"):
            st.warning("BOQ items without a valid Activity ID: " + ", ".join(integration["unlinked_boq"]))
        if integration.get("unlinked_resources"):
            st.warning("Resource rows without a valid Activity ID: " + ", ".join(integration["unlinked_resources"]))
        st.subheader("Resource capacity")
        resource = result["resource_loading"]
        rc1, rc2, rc3 = st.columns(3)
        rc1.metric("Resource status", resource.get("status", "NO_DATA"))
        rc2.metric("Overloaded periods", resource.get("overloaded_count", 0))
        rc3.metric("Unassessed periods", resource.get("unassessed_count", 0))
        if not resource["rows"].empty:
            st.dataframe(resource["rows"], use_container_width=True, hide_index=True)

    with tabs[4]:
        st.subheader("Project cash-flow scenario")
        st.caption("Masukkan saldo awal yang sudah direkonsiliasi dan transaksi bertanggal. Ini adalah skenario terpisah dari AC/EVM; data belum disimpan sebagai transaksi aktual di SQLite.")
        opening_text = st.text_input(
            f"Reconciled opening cash ({currency})",
            value="",
            placeholder="Enter confirmed opening cash balance",
            key=f"integrated_cash_opening_{selected_project}",
        )
        cash_columns = ["transaction_id", "date", "direction", "amount", "status", "description"]
        cash_defaults = pd.DataFrame(columns=cash_columns)
        cash_editor = st.data_editor(
            cash_defaults,
            num_rows="dynamic",
            use_container_width=True,
            key=f"integrated_cash_editor_{selected_project}",
            column_config={
                "date": st.column_config.DateColumn("Date", format="YYYY-MM-DD"),
                "direction": st.column_config.SelectboxColumn("Flow", options=["INFLOW", "OUTFLOW"]),
                "amount": st.column_config.NumberColumn("Amount", min_value=0.01),
                "status": st.column_config.SelectboxColumn("Record type", options=["ACTUAL", "FORECAST"]),
            },
        )
        if st.button("Build project cash-flow scenario", key=f"integrated_cash_build_{selected_project}"):
            try:
                if not currency or currency == "Currency not set":
                    raise ValueError("Project currency is required.")
                if not opening_text.strip():
                    raise ValueError("Enter a reconciled opening cash balance before forecasting.")
                opening_balance = float(opening_text.replace(",", "").strip())
                cash_rows = []
                for row in cash_editor.where(pd.notna(cash_editor), None).to_dict(orient="records"):
                    if not row.get("transaction_id"):
                        continue
                    raw_date = row.get("date")
                    cash_rows.append({
                        "transaction_id": str(row["transaction_id"]).strip(),
                        "date": raw_date.isoformat() if hasattr(raw_date, "isoformat") else str(raw_date),
                        "project_id": selected_project,
                        "currency": currency,
                        "direction": row.get("direction"),
                        "amount": row.get("amount"),
                        "status": row.get("status"),
                        "description": row.get("description") or "",
                    })
                cash_result = build_dated_cashflow_forecast(cash_rows, {currency: opening_balance})
                view = cash_result["by_currency"][currency]
                cash_kpis = st.columns(3)
                cash_kpis[0].metric("Transactions", cash_result["transaction_count"])
                cash_kpis[1].metric("Projected closing", f"{view['closing_balance']:,.2f} {currency}")
                cash_kpis[2].metric("Minimum balance", f"{view['minimum_projected_balance']:,.2f} {currency}")
                if view["negative_balance_dates"]:
                    st.error("Projected negative cash dates: " + ", ".join(view["negative_balance_dates"]))
                daily = pd.DataFrame(view["daily_timeline"])
                if not daily.empty:
                    st.line_chart(daily.set_index("date")[["closing_balance"]], use_container_width=True)
                    st.dataframe(daily, use_container_width=True, hide_index=True)
                st.dataframe(view["monthly_summary"], use_container_width=True, hide_index=True)
                st.download_button(
                    "Download cash-flow scenario JSON",
                    data=json.dumps(cash_result, indent=2, ensure_ascii=False, default=str),
                    file_name=f"{selected_project}_cashflow_scenario.json",
                    mime="application/json",
                )
            except (TypeError, ValueError, KeyError) as exc:
                st.error("Cash-flow scenario could not be calculated: " + str(exc))

    with tabs[5]:
        st.subheader("Data lineage")
        st.json({
            "project_id": result["project_id"],
            "currency": result["currency"],
            "as_of_period": result["as_of_period"],
            "record_modes": {
                "progress": project.get("progress_record_mode", "period_delta"),
                "actual_cost": project.get("actual_cost_record_mode", "period_delta"),
            },
            "source_counts": result["source_counts"],
            "validation": result["validation"],
        })
        st.subheader("Methodology and limitations")
        for note in result["limitations"]:
            st.write("- " + note)
        st.download_button(
            "Download integrated project snapshot (JSON)",
            data=json.dumps(result, indent=2, ensure_ascii=False, default=str),
            file_name=f"{result['project_id']}_integrated_control.json",
            mime="application/json",
        )

st.divider()
st.subheader("Connected operational modules")
links = st.columns(4)
links[0].page_link("pages/01_Project_Workspace.py", label="Project Workspace", icon="🏗️")
links[1].page_link("pages/02_Dated_Cash_Flow.py", label="Dated Cash Flow", icon="💧")
links[2].page_link("pages/08_Primavera_XER_Drawing_BOQ_Intake.py", label="P6 / Drawing-to-BOQ", icon="📐")
links[3].page_link("pages/06_Saved_Portfolio_COO_Cockpit.py", label="COO Portfolio Cockpit", icon="🛰️")
