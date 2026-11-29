"""Portfolio COO cockpit reading all projects saved in the local workspace."""
import json
import pandas as pd
import streamlit as st

from ai_project_control.dated_cashflow_forecast import build_dated_cashflow_forecast

from ai_project_control.ui_theme import apply_project_control_theme

from ai_project_control.portfolio_workspace_service import build_saved_portfolio_report
from ai_project_control.executive_report_export import build_executive_report_pdf, build_executive_report_xlsx
from ai_project_control.workspace_config import get_workspace_database_path

st.set_page_config(page_title="Saved Portfolio COO Cockpit", page_icon="🏢", layout="wide")
apply_project_control_theme("Portfolio — COO Executive Cockpit", "Cross-project performance, portfolio exposure and management intervention overview.", "EXECUTIVE COMMAND / PORTFOLIO LEVEL")
database_path = get_workspace_database_path()
with st.form("portfolio_cockpit_form"):
    period = st.text_input("As-of period (optional)", placeholder="YYYY-MM")
    language = st.selectbox("Report language", ["id", "en"], format_func=lambda x: "Bahasa Indonesia" if x == "id" else "English")
    as_of_date = st.text_input("Governance as-of date (optional)", placeholder="YYYY-MM-DD")
    submitted = st.form_submit_button("Load saved portfolio")
if submitted:
    st.session_state.pop("saved_coo_portfolio_result", None)
    st.session_state.pop("coo_cashflow_scenario_result", None)
    try:
        result = build_saved_portfolio_report(database_path, as_of_period=period.strip() or None, language=language, as_of_date=as_of_date.strip() or None)
        st.session_state["saved_coo_portfolio_result"] = result
    except (TypeError, ValueError, OSError) as exc:
        st.error("Portfolio could not be loaded: " + str(exc))

result = st.session_state.get("saved_coo_portfolio_result")
if result:
        summary = result["scorecard"]["summary"]
        st.subheader("Portfolio overview")
        cols = st.columns(5)
        for col, label, value in zip(cols, ("Projects", "Assessed", "Insufficient data", "RED", "AMBER"),
                                     (summary["project_count"], summary["assessed_count"], summary["insufficient_data_count"], summary["red_count"], summary["amber_count"])):
            col.metric(label, value)
        st.subheader("Project scorecard")
        st.dataframe(result["scorecard"]["projects"], use_container_width=True, hide_index=True)
        assessed_projects = [
            row for row in result["scorecard"]["projects"]
            if row.get("performance_score") is not None
        ]
        if assessed_projects:
            try:
                import plotly.express as px
                score_frame = __import__("pandas").DataFrame(assessed_projects)
                score_fig = px.bar(
                    score_frame,
                    x="project_id",
                    y="performance_score",
                    color="status",
                    hover_data=["project_name", "schedule_state", "cost_state", "data_gaps"],
                    title="Project performance score — SPI / CPI",
                    labels={"project_id": "Project", "performance_score": "Score (0–100)"},
                )
                score_fig.update_layout(
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    font_color="#f7f0ff",
                    legend_title_text="Assessment",
                )
                st.plotly_chart(score_fig, use_container_width=True)
            except ImportError:
                st.caption("Plotly is not installed; scorecard remains available in the table above.")
        st.subheader("Budget at completion by currency")
        st.dataframe([{"Currency": k, "BAC total": v} for k, v in summary["budget_by_currency"].items()],
                     use_container_width=True, hide_index=True)
        st.subheader("Project detail")
        for project in result["projects"]:
            with st.expander(f"{project['project_name']} ({project['project_id']}) — {project['status']}"):
                if "evm" in project:
                    st.json({"EVM": project["evm"], "Source counts": project["source_counts"], "Validation": project["validation"]})
                else:
                    st.warning(project.get("error", "Data not assessed"))
        st.subheader("Integrated schedule and cost outlook")
        outlooks = result["schedule_cost_outlooks"]
        for item in outlooks:
            with st.expander(f"Outlook — {item['project_name']} ({item['project_id']}) — {item['status']}"):
                if item["status"] == "NOT_RUN":
                    st.info(item["reason"])
                else:
                    cost = item.get("cost_forecast", {})
                    schedule = item.get("schedule_forecast", {})
                    st.json({
                        "management_attention": item.get("management_attention", {}),
                        "cost_forecast": cost,
                        "schedule_summary": {
                            "status": schedule.get("status"),
                            "project_baseline_finish_date": schedule.get("project_baseline_finish_date"),
                            "project_forecast_finish_date": schedule.get("project_forecast_finish_date"),
                            "project_delay_days": schedule.get("project_delay_days"),
                            "delayed_activity_ids": schedule.get("delayed_activity_ids", []),
                            "unassessed_activity_ids": schedule.get("unassessed_activity_ids", []),
                        },
                    })
                    if schedule.get("activities"):
                        st.dataframe(schedule["activities"], use_container_width=True, hide_index=True)
                    st.caption("Cost forecasts are deterministic EVM scenarios; schedule forecasts use explicit activity dates. They are not a probabilistic joint forecast or an approved baseline.")
        st.subheader("Portfolio financial position by currency")
        finance = result["portfolio_cashflow"]
        fcols = st.columns(3)
        fcols[0].metric("Projects assessed", finance["project_count_assessed"])
        fcols[1].metric("Projects with data gaps", finance["project_count_unassessed"])
        fcols[2].metric("Projects above budget", finance["projects_over_budget"])
        if finance["projects"]:
            st.dataframe(finance["projects"], use_container_width=True, hide_index=True)
        if finance["totals_by_currency"]:
            st.dataframe(
                [{"Currency": currency, **totals}
                 for currency, totals in finance["totals_by_currency"].items()],
                use_container_width=True, hide_index=True,
            )
        if finance["unassessed_projects"]:
            st.warning("Some project financial positions cannot be assessed from saved records.")
            st.dataframe(finance["unassessed_projects"], use_container_width=True, hide_index=True)

        st.caption("Actual cost is summed from saved actual-cost records; projects without actual-cost evidence remain unassessed. Currency totals are never combined or converted.")

        st.subheader("Portfolio cash requirement scenario")
        st.caption("Masukkan saldo awal kas per mata uang yang sudah direkonsiliasi, lalu transaksi lintas proyek. Saldo awal adalah kas portfolio, bukan alokasi kas per proyek. Skenario ini tidak disimpan sebagai ledger.")
        portfolio_project_ids = [item["project_id"] for item in result["projects"]]
        opening_editor = st.data_editor(
            pd.DataFrame(columns=["currency", "opening_balance"]),
            num_rows="dynamic",
            use_container_width=True,
            key="coo_cash_openings_editor",
            column_config={
                "currency": st.column_config.TextColumn("Currency code"),
                "opening_balance": st.column_config.NumberColumn("Reconciled opening cash"),
            },
        )
        transaction_editor = st.data_editor(
            pd.DataFrame(columns=["transaction_id", "date", "project_id", "currency", "direction", "amount", "status", "description"]),
            num_rows="dynamic",
            use_container_width=True,
            key="coo_cash_transactions_editor",
            column_config={
                "date": st.column_config.DateColumn("Transaction date", format="YYYY-MM-DD"),
                "project_id": st.column_config.SelectboxColumn("Project", options=portfolio_project_ids),
                "currency": st.column_config.TextColumn("Currency code"),
                "direction": st.column_config.SelectboxColumn("Flow", options=["INFLOW", "OUTFLOW"]),
                "amount": st.column_config.NumberColumn("Amount", min_value=0.01),
                "status": st.column_config.SelectboxColumn("Record type", options=["ACTUAL", "FORECAST"]),
            },
        )
        if st.button("Calculate portfolio cash requirement", key="coo_cashflow_calculate"):
            try:
                opening_rows = opening_editor.where(pd.notna(opening_editor), None).to_dict(orient="records")
                opening_cash = {
                    str(row.get("currency", "")).strip().upper(): row.get("opening_balance")
                    for row in opening_rows
                    if str(row.get("currency", "")).strip()
                }
                if not opening_cash:
                    raise ValueError("Tambahkan minimal satu saldo awal kas per mata uang.")
                cash_rows = []
                for row in transaction_editor.where(pd.notna(transaction_editor), None).to_dict(orient="records"):
                    if not row.get("transaction_id"):
                        continue
                    raw_date = row.get("date")
                    cash_rows.append({
                        "transaction_id": str(row["transaction_id"]).strip(),
                        "date": raw_date.isoformat() if hasattr(raw_date, "isoformat") else str(raw_date),
                        "project_id": row.get("project_id"),
                        "currency": row.get("currency"),
                        "direction": row.get("direction"),
                        "amount": row.get("amount"),
                        "status": row.get("status"),
                        "description": row.get("description") or "",
                    })
                cash_result = build_dated_cashflow_forecast(cash_rows, opening_cash)
                st.session_state["coo_cashflow_scenario_result"] = cash_result
            except (TypeError, ValueError, KeyError) as exc:
                st.error("Portfolio cash requirement could not be calculated: " + str(exc))
        cash_result = st.session_state.get("coo_cashflow_scenario_result")
        if cash_result:
            for currency_code, cash_view in cash_result["by_currency"].items():
                st.markdown(f"#### {currency_code} liquidity outlook")
                cash_cols = st.columns(3)
                cash_cols[0].metric("Closing balance", f"{cash_view['closing_balance']:,.2f}")
                cash_cols[1].metric("Minimum balance", f"{cash_view['minimum_projected_balance']:,.2f}")
                cash_cols[2].metric("Transactions", cash_result["transaction_count"])
                if cash_view["negative_balance_dates"]:
                    st.error("Projected cash deficit dates: " + ", ".join(cash_view["negative_balance_dates"]))
                daily_view = pd.DataFrame(cash_view["daily_timeline"])
                if not daily_view.empty:
                    st.line_chart(daily_view.set_index("date")[["closing_balance"]], use_container_width=True)
                if cash_view["project_summary"]:
                    st.dataframe(pd.DataFrame(cash_view["project_summary"]), use_container_width=True, hide_index=True)
            st.download_button(
                "Download portfolio cash requirement JSON",
                data=json.dumps(cash_result, indent=2, ensure_ascii=False, default=str),
                file_name="portfolio_cash_requirement_scenario.json",
                mime="application/json",
            )

        st.subheader("Project resource loading and capacity")
        for item in result["resource_loading"]:
            with st.expander(f"Resource loading — {item['project_name']} ({item['project_id']})"):
                r1, r2, r3 = st.columns(3)
                r1.metric("Status", item["status"])
                r2.metric("Overloaded periods", item["overloaded_count"])
                r3.metric("Unassessed periods", item["unassessed_count"])
                if item["rows"]:
                    st.dataframe(item["rows"], use_container_width=True, hide_index=True)
                else:
                    st.info("Belum ada data resource untuk proyek ini.")
        st.caption("Utilisasi dibandingkan dengan kapasitas yang dinyatakan dalam dataset; periode dan satuan tidak digabungkan.")

        st.subheader("Cross-project shared resource intelligence")
        shared = result["portfolio_resource_intelligence"]
        rcols = st.columns(4)
        for col, label, value in zip(
            rcols, ("Projects scanned", "Shared resource periods", "Overloaded periods", "Unassessed resources"),
            (shared["project_count"], shared["shared_resource_period_count"],
             shared["shared_resource_conflict_count"], len(shared["unassessed_resources"])),
        ):
            col.metric(label, value)
        if shared["shared_resource_conflicts"]:
            st.dataframe(shared["shared_resource_conflicts"], use_container_width=True, hide_index=True)
        else:
            st.info("No confirmed cross-project resource overloads in the supplied records.")
        with st.expander("Cross-project risk exposure (currency-separated)"):
            st.dataframe(
                [{"Currency": currency, "Expected exposure": amount}
                 for currency, amount in shared["expected_exposure_by_currency"].items()],
                use_container_width=True, hide_index=True,
            )
            if shared["unassessed_risks"]:
                st.dataframe(shared["unassessed_risks"], use_container_width=True, hide_index=True)
        st.caption("Shared capacity is only assessed when resource ID, period, unit and declared capacity match exactly across projects. Risk impact must be monetary to interpret exposure by currency.")
        st.subheader("Portfolio health trends")
        trend = result["health_monitoring"]
        hcols = st.columns(4)
        for col, label, value in zip(hcols, ("Projects with snapshots", "Trend assessed", "No baseline", "Data conflicts"),
                                     (trend["summary"]["project_count"], trend["summary"]["trend_assessed_count"],
                                      trend["summary"]["no_baseline_count"], trend["summary"]["data_conflict_count"])):
            col.metric(label, value)
        st.caption(trend["method"])
        if trend["projects"]:
            st.dataframe(trend["projects"], use_container_width=True, hide_index=True)
        else:
            st.info("Belum ada snapshot kesehatan proyek. Tren tidak disimpulkan tanpa snapshot historis.")
        st.subheader("Risk governance overview")
        gov = result["risk_governance_summary"]
        gcols = st.columns(5)
        for col, label, value in zip(gcols, ("Registered risks", "Need attention", "Overdue actions", "Blocked actions", "No mitigation"), (gov["risk_count"], gov["risks_requiring_attention"], gov["overdue_action_count"], gov["blocked_action_count"], gov["risks_without_mitigation"])):
            col.metric(label, value)
        for item in result["risk_governance"]:
            with st.expander(f"Risk governance — {item['project_name']} ({item['project_id']})"):
                st.dataframe(item["rows"], use_container_width=True, hide_index=True)
                st.caption(f"Orphan linked actions: {item['orphan_action_count']} | Orphan mitigations: {item['orphan_mitigation_count']}")
        st.subheader("Risk exposure ranking")
        for item in result["risk_exposure_matrices"]:
            with st.expander(f"Risk matrix — {item['project_name']} ({item['project_id']})"):
                if item["risks"]:
                    st.dataframe(item["risks"], use_container_width=True, hide_index=True)
                else:
                    st.info("No risk records supplied.")
                st.json({"priority_summary": item["priority_summary"], "critical_activity_risk_count": item["critical_activity_risk_count"], "unlinked_activity_count": item["unlinked_activity_count"], "unlinked_wbs_count": item["unlinked_wbs_count"]})
        st.subheader("Predictive early warning and recovery decision review")
        warning = result["predictive_early_warning"]
        if warning["status"] == "REVIEW_REQUIRED":
            st.warning(warning["reason"])
        elif warning["status"] == "NO_SNAPSHOTS":
            st.info("Belum ada snapshot historis yang cukup untuk menjalankan trend forecast.")
        else:
            st.caption(warning["method"] + " Horizon: " + str(warning["horizon_days"]) + " hari; minimal tiga observasi per metrik.")
            for item in warning["projects"]:
                with st.expander(f"Trend warning — {item['project_id']} | attention metrics: {item['attention_metric_count']}"):
                    st.dataframe(item["metrics"], use_container_width=True, hide_index=True)
        for item in result["recovery_decisions"]:
            with st.expander(f"Recovery review — {item['project_name']} ({item['status']})"):
                if item["signals"]:
                    st.dataframe(item["signals"], use_container_width=True, hide_index=True)
                st.write("Rekomendasi review:")
                for recommendation in item["recommendations"]:
                    st.write("- " + recommendation)
                if item["missing_inputs"]:
                    st.warning("Input yang belum tersedia: " + ", ".join(item["missing_inputs"]))
                st.caption("Recovery brief tidak menyetujui skenario atau biaya; validasi CPM, resource, HSE, kontrak, dan kewenangan tetap diperlukan.")

        st.subheader("COO decision brief and Project Director priorities")
        decision = result["coo_decision_brief"]
        dcols = st.columns(3)
        dcols[0].metric("Projects for management review", decision["projects_requiring_review"])
        dcols[1].metric("P1 projects", result["decision_matrix"]["summary"]["p1_count"])
        dcols[2].metric("Unassessed projects", result["decision_matrix"]["summary"]["unassessed_count"])
        for item in decision["projects_for_review"]:
            with st.expander(f"{item['priority']} — {item['project_name']} ({item['project_id']})"):
                st.write("Signals: " + ", ".join(item["flags"]))
                st.write(f"SPI: {item.get('SPI')} | CPI: {item.get('CPI')} | Currency: {item.get('currency') or 'unreported'}")
                st.caption("Management review required; this priority is a screening signal, not an automated approval.")
        st.markdown("**Recommended management reviews**")
        for recommendation in decision["recommended_management_reviews"]:
            st.write("- " + recommendation)
        st.caption("Decision support only. Verify approved baseline, data cut-off, risk ownership, resource feasibility, HSE, contract and financial authority before action.")

        report = result["executive_report"]
        st.subheader("Executive report preview")
        st.markdown(report)
        c1, c2 = st.columns(2)
        c1.download_button("Download portfolio PDF", data=build_executive_report_pdf(report),
                           file_name="portfolio_executive_report.pdf", mime="application/pdf")
        c2.download_button("Download portfolio Excel", data=build_executive_report_xlsx(report),
                           file_name="portfolio_executive_report.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        st.download_button("Download portfolio JSON", data=json.dumps(result, indent=2, ensure_ascii=False, default=str),
                           file_name="portfolio_executive_report.json", mime="application/json")
        with st.expander("Methodology and limitations"):
            st.json(result["limitations"])
