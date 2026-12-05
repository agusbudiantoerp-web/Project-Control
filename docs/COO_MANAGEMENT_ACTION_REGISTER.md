# COO Management Action Register

## Purpose
A dedicated accountability workflow to turn management exceptions into assigned, due-dated actions with tracked status and closure evidence.

## Capabilities
- Create an action for a project/business unit, optionally linking an Enterprise Intelligence source record ID.
- Set priority (Critical/High/Medium/Low), accountable owner, due date and expected outcome.
- Track Open, In Progress, Blocked and Closed statuses.
- Require closure evidence before an action can be marked Closed.
- Filter by project and status; review overdue and critical actions; export CSV.

## Data isolation
Actions are stored in the `coo_management_actions` table in the isolated Enterprise Intelligence SQLite database. The optional source record ID is a reference only; there is no write-back to source records and no dependency on the legacy Project Control database. Existing pages, tables and records are not altered.

## Governance notes
The register does not assign work automatically, approve procurement, certify HSE compliance, or verify evidence authenticity. Owners and managers remain responsible for updates and evidence quality. Streamlit Cloud local SQLite persistence limitations still apply; durable hosted persistence should be addressed separately with backup and migration planning.
