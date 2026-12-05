# COO Financial & Business Performance Intelligence

## Purpose
Provide a structured management view of project and business-unit financial performance using traceable, explicitly denominated records.

## Capabilities
- Revenue and cost budget, actual and forecast records.
- Gross contribution / margin calculations by currency and project or business unit.
- Cost budget variance and budget utilization.
- Cash-in and cash-out reporting with actual and forecast net cash.
- Contract base value and variation order visibility, kept separate from recognized revenue.
- Source reference and accountable owner capture.
- CSV exports from the Streamlit page.

## Data model and safety
Records are additive in the isolated Enterprise Intelligence SQLite database (or the ENTERPRISE_INTELLIGENCE_DB override). This module does not read or write the legacy project_control.sqlite3, change operational project records, update contract registers, or modify prior COO pages. It does not silently convert or combine currencies.

## Financial definitions
- Gross margin in this management view = recorded revenue actual less recorded cost actual. Confirm accounting classification before treating it as statutory gross profit.
- Cost variance = actual cost less budgeted cost; positive values indicate over-budget actual cost.
- Cash flow uses only records explicitly classified as CASH_IN and CASH_OUT. Revenue is not assumed to be cash collected.
- Contract base values and variation orders are reported separately and are not assumed to be earned or recognized revenue.
- Forecast amounts are manually entered scenarios, not automated predictions.

## Limitations and controls
No live ERP, accounting, treasury, bank, contract-management or FX integration is implemented. Inputs must be reconciled to authoritative systems and reviewed by Finance/Commercial owners. The engine does not approve budgets, certify claims, authorize payments, or produce statutory consolidated statements. Streamlit Community Cloud local SQLite persistence is not guaranteed; use an approved durable database and backups before operational multi-user use.
