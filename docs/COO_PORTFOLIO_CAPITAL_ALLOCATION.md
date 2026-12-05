# COO Portfolio & Capital Allocation Intelligence

## Purpose
A standalone management workspace to register capital opportunities, compare financial and strategic screening metrics, and create budget scenarios. It is decision support; it does not approve projects, initiate spending, or replace investment committee governance.

## Financial screening
Each opportunity stores one currency, initial capex, discount rate, and 1–30 annual net cash inflows after operating costs. The engine calculates:
- NPV using the supplied discount rate
- IRR using a bounded numerical search (blank when no valid root is found in the search interval)
- Simple payback period, including a fractional year
- Profitability index (present value of inflows divided by capex)
- A financially viable flag when NPV is positive and PI exceeds 1

Cash flows are assumed to occur at each year-end. Taxes, inflation, working capital, terminal value, financing structure, ramp-up, salvage value and mid-year conventions are not inferred; users must reflect relevant items in supplied cash flows or perform separate diligence.

## Transparent priority score
The 0–100 screening score weights strategic fit 35%, execution readiness 25%, inverse risk rating 20%, and positive NPV plus PI 20%. Inputs use 1–5 ratings. The score supports discussion and must not be treated as an automatic ranking or approval.

## Capital allocation scenarios
Scenarios have a single currency and budget. Allocations can be DRAFT, APPROVED or DEFERRED. Only APPROVED allocations consume the scenario budget. Approval writes are rejected when the approved total would exceed budget. A scenario cannot allocate an opportunity in a different currency, and the UI never sums amounts across currencies.

## Data isolation and controls
New tables are created additively in the Enterprise Intelligence database (.project_control/enterprise_intelligence.sqlite3 or ENTERPRISE_INTELLIGENCE_DB). The module does not open or modify the legacy project_control.sqlite3 workspace. There is no schema migration of existing modules. Access is protected by the existing require_access() application gate.

## Governance limitations
All inputs are manually supplied. Reconcile business cases against technical, operational, commercial, tax, treasury and HSE evidence. Validate discount rates, cash-flow timing, exchange-rate assumptions and delegated authorities before any real capital commitment. Scenario approvals recorded here are planning labels, not evidence of formal authorization.
