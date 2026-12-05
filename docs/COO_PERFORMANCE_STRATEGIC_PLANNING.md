# COO Performance & Strategic Planning Engine

## Purpose
Maintain a structured corporate strategy register linking strategic objectives, weighted KPI measurements and delivery initiatives.

## Capabilities
- Strategic objectives by business unit and pillar, with accountable owner, period and lifecycle status.
- KPI measurements with target, actual, unit, direction, weight, reporting period and evidence reference.
- Initiative register linked to objectives with owner, due date, progress, status and optional explicitly denominated budget.
- Direction-aware KPI attainment and weighted scorecard; higher-is-better and lower-is-better are treated separately.
- KPI status bands: ON_TRACK at 100% or above, AT_RISK from 80% to below 100%, OFF_TRACK below 80%. Attainment is capped at 200% for portfolio scoring.
- Overdue and blocked initiative visibility, plus CSV exports in the Streamlit page.

## Data governance
All tables are additive in the isolated Enterprise Intelligence database (or ENTERPRISE_INTELLIGENCE_DB). The engine does not write to the legacy Project Control database, alter the five domain source records, or update the COO action register. KPI weights and status thresholds are management policy inputs and must be approved by the organization. Currency values are never aggregated across currencies. Budget figures are optional and require an explicit currency.

## Limitations
This is a management scorecard and planning register, not an ERP, budgeting, consolidation, strategy-execution approval or statutory reporting system. Records require human validation and periodic governance review. Local SQLite persistence limitations on Streamlit Community Cloud continue to apply.
