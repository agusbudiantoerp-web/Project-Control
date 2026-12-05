# COO Fleet, Equipment & Asset Reliability Intelligence

## Scope
- Asset register by project and business unit.
- Cumulative meter readings, operating and downtime hours, fuel and cost evidence.
- Preventive, corrective, inspection and overhaul work orders with priority, owner and lifecycle.
- Executive backlog, overdue orders, recorded availability and currency-separated costs.

## Governance
- Additive tables in the isolated Enterprise Intelligence database only.
- No changes to the legacy Project Control database, existing pages, baselines or operational records.
- Meter readings are monotonic per asset; operating hours cannot exceed cumulative meter hours.
- Completed work orders require completion dates; currency totals are never combined.
- Availability is explicitly calculated from recorded operating and downtime hours, not calendar availability or mechanical reliability.
- Decision support only: no automatic dispatch, maintenance closure or spending approval.

## Validation
Run the dedicated pytest module and compile the engine and Streamlit page.
