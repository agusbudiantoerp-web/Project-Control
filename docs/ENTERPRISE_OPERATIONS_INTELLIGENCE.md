# Enterprise Operations Intelligence — release notes

This is an additive extension to AI Project Control. It introduces one Streamlit page with five operating domains:

1. Mining & Construction Operations — production, equipment, manpower and productivity records.
2. Procurement & Supply Chain — procurement fulfillment, inventory reorder screening and vendor delivery records.
3. HSE & Compliance — safety incidents, inspections and environmental non-compliance records.
4. Commercial & Contract — contract values, variation orders, claims and revenue/cost records.
5. Corporate Performance — strategic and department KPIs with higher/lower-is-better weighted achievement.

## Data isolation and safety

- The extension writes only to `.project_control/enterprise_intelligence.sqlite3` by default.
- Override with `ENTERPRISE_INTELLIGENCE_DB` when required.
- It does not connect to, migrate, or modify the existing `project_control.sqlite3` workspace database.
- Records are append-only in the UI; corrections should be entered as new records with explanatory notes.
- No existing Project Control modules, routes, schemas, or data are replaced.
- No automatic procurement approvals, contract certification, dispatch, HSE statutory submissions or personnel decisions are performed.

## Deployment

The page is discovered by Streamlit's multipage navigation when deployed from this branch. Existing Streamlit secrets and the current authentication gate are reused. The new SQLite file is separate and, like other local SQLite files on Streamlit Community Cloud, should not be treated as durable hosted storage across restarts or redeployments. Export records and retain controlled backups until a shared durable database is deliberately configured.

## Measures and interpretation

The first release provides structured record capture, simple transparent ratios and CSV export. It does not claim live ERP integration or predictive optimization. Do not aggregate monetary amounts across currencies. Keep project IDs, units, reporting dates and source references consistent.
