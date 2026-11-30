# UAT Coverage Audit — AI Project Control

**Audit baseline:** `ai-project-control-release-candidate` at `d226c308c021b02fb4318a1bac7076a04c3b9368`  
**Audit type:** Repository and automated-test inventory. This is not final user acceptance or production certification.

## 1. GitHub Actions evidence

The following three workflow runs for the audit baseline completed successfully:

| Workflow | Run ID | Result |
|---|---:|---|
| AI Project Control automated tests | 46261852139 | SUCCESS |
| Project Control focused tests | 46261852047 | SUCCESS |
| AI Project Control CI | 46261852099 | SUCCESS |

The focused workflow includes a full repository `pytest -q` run. Earlier release-readiness evidence records 803 passed tests on code commit `e5f78840eead9ee997fda52846d04bfd8ef8585e`; do not attribute that exact count to the later documentation-only baseline unless the latest run log is inspected.

## 1A. Follow-up automated integration evidence — 30 November 2026

A dedicated draft UAT pull request was created against `ai-project-control-release-candidate` (PR #5). The change is test-only and adds a full risk-register path regression.

| Workflow | Run ID | Commit | Result |
|---|---:|---|---|
| Risk Register Integration UAT | 46353869674 | `3c9c9c66e7c5ba74e495d075ac088d4359b07945` | SUCCESS |
| AI Project Control automated tests | 46353843272 | `86af9c263edf9522390b2d46bec794f61e4b16dc` | SUCCESS — 201 passed |
| Project Control focused tests | 46353843301 | `86af9c263edf9522390b2d46bec794f61e4b16dc` | SUCCESS — focused 563 passed; full repository 805 passed |
| AI Project Control CI | 46353843266 | `86af9c263edf9522390b2d46bec794f61e4b16dc` | SUCCESS — 201 passed |

The dedicated risk integration job compiled application/test modules and passed the combined five-file regression suite: **48 passed**. It verifies valid CSV mapping/import, SQLite persistence/read-back, workspace inventory and validation, then the Monte Carlo cost assessment; a separate negative case confirms invalid probability on a replace upload is rejected without deleting the previously stored risk record.

These runs are automated tests on GitHub-hosted Linux/Python 3.11. They do not establish Windows-local UI acceptance, live Gemini/Groq requests, live Telegram delivery, or production deployment readiness.

## 1B. Additional end-to-end UAT evidence — 30 November 2026

A second draft UAT pull request (#6) adds five real Streamlit/service journeys. Its current head commit `dc95b581d3937e262e4a30c800bbdaaea0d62638` passed its dedicated workflow:

- [Additional End-to-End UAT run 46355043425](https://github.com/agusbudiantoerp-web/Project-Control/actions/runs/46355043425): **SUCCESS**.
- New journey tests: **3 passed** — dated cash-flow form submission and actual/forecast metrics; backup page preparation and SQLite signature verification; Primavera XER fixture parsing, SQLite activity persistence/read-back, and CPM critical-path/duration check.
- Existing regression tests in the same workflow: **35 passed** — dated cash-flow calculation, backup/restore service, P6 relationship semantics and XER duplicate-link behavior.

The initial draft run failed because the new test assertions expected Streamlit download buttons to appear as ordinary AppTest buttons and the synthetic XER fixture used over-escaped delimiters. The test harness was corrected; the current PR head now passes. No production application code was changed.

The new journeys are still a subset of UI acceptance: they do not test live AI providers, Telegram delivery, a destructive restore against the real user workspace, or Windows-specific behavior.

## 1C. Extended drawing, AI advisor and dashboard UAT — 30 November 2026

Pull request #6 was extended with three additional deterministic journeys on the current test branch head `6111710288d35ba40c565ae3f6846b4972c66143`:

- [Additional End-to-End UAT run 46358628090](https://github.com/agusbudiantoerp-web/Project-Control/actions/runs/46358628090): **SUCCESS**.
- New end-to-end file: **8 passed**. In addition to the earlier five journeys, it now tests (a) mocked Groq Vision drawing response -> normalized pending takeoff -> non-priced BOQ draft -> QS-reviewed WBS-linked SQLite persistence; (b) AI Project Advisor Streamlit page using saved workspace evidence and a mocked Groq response after explicit consent; (c) Integrated Project Control Dashboard Streamlit page using a seeded workspace and verifying EVM, CPM, cost risk and P80 contingency.
- Existing cash-flow, backup/restore, P6 relationship and XER duplicate-link regression stage: **35 passed**.

A first run found the synthetic PNG fixture used escaped text instead of the PNG signature bytes. The fixture was corrected to use explicit byte values; the latest run on the current head passes. This is a test-fixture correction, not an application-code change.

AI provider calls are mocked in CI. This does not validate a real Groq/Gemini account, network availability, model access, image interpretation quality, Telegram delivery, Windows-local behavior, or production restore/deployment.

## 1D. Full-suite CI gate on extended UAT head — 30 November 2026

The dedicated UAT workflow was expanded to run both complete Python test suites after the focused end-to-end and regression checks. On PR #6 current head `b0ceaa55db3ccaf064282eb5a99dffb5261abe48`:

- [GitHub Actions run 46358793962](https://github.com/agusbudiantoerp-web/Project-Control/actions/runs/46358793962): **SUCCESS**.
- End-to-end journeys: **8 passed**.
- Focused cash-flow, backup/restore, P6 and XER regression set: **35 passed**.
- Complete root Project Control suite: **610 passed**.
- Complete AI Project Control engine suite: **201 passed**.
- Total across the two complete suites: **811 passed** (separate working directories/suites).

This is the strongest automated evidence on the current UAT PR branch. The test changes and workflow remain isolated from the release branch; PR #6 is Draft and not merged. The evidence is GitHub-hosted Linux/Python 3.11 and includes mocked provider calls. It does not establish live Gemini/Groq availability or drawing accuracy, real Telegram delivery, Windows-local acceptance, production security, or live database restore acceptance.

## 1E. Consolidated UAT includes risk register and full suites — 30 November 2026

The current PR #6 head `b833c71d4127cdd05a72b26e4ff3385c62e19dd4` also includes the two risk-register integration tests previously developed on the separate UAT branch. The consolidated workflow now runs them alongside the end-to-end suite and complete test suites:

- [Consolidated UAT run 46358991474](https://github.com/agusbudiantoerp-web/Project-Control/actions/runs/46358991474): **SUCCESS**.
- Focused end-to-end plus risk-register import-to-simulation tests: **10 passed** (8 end-to-end + 2 risk-register).
- Focused cash-flow, backup/restore, P6 and XER regression tests: **35 passed**.
- Complete root Project Control suite: **612 passed**.
- Complete AI Project Control engine suite: **201 passed**.
- Total across the two full suites: **813 passed**.

The test-only additions on PR #6 now consolidate drawing takeoff draft handling, AI advisor evidence flow, dashboard integration, risk register persistence and simulation, Telegram report composition, dated cash flow, backup preparation, XER/CPM and resource/BOQ integration. PR #6 remains Draft and is not merged into the release branch. Live API, Telegram delivery, Windows local execution and production data restore remain outstanding external acceptance tests.

## 2. Application page inventory

The repository contains 10 operational Streamlit pages:

1. Project Workspace
2. Dated Cash Flow
3. EVM Cost Control
4. Telegram Executive Report
5. Saved Project Financial Control
6. Saved Portfolio COO Cockpit
7. Workspace Backup Audit
8. Primavera XER Drawing BOQ Intake
9. AI Project Advisor
10. Integrated Project Control Dashboard

## 3. Existing UI smoke-test coverage

`tests/test_primary_app_smoke.py` contains AppTest coverage for the root app and all 10 operational pages. The smoke checks verify that pages start without uncaught Streamlit exceptions. Additional interactions currently exercised include:

- Generate integrated project view with a seeded saved project.
- Load saved portfolio in the COO cockpit.

**Limitation:** a page-start smoke test is not a full user journey. It does not prove every form, upload, validation branch, persistence action, export, external integration, or calculation is correct.

## 4. Existing engine and integration test coverage

| Area | Existing evidence in repository | Remaining acceptance check |
|---|---|---|
| Project Workspace / imports / persistence | Import mapping, upload reader, project store, workspace service, page smoke tests | Complete CSV/XLSX import-to-save-to-reload journey using controlled records |
| EVM / cost | EVM engine and cost forecast tests; previously verified sample PV/EV/AC and SPI/CPI/EAC/VAC | Verify page-level inputs, period semantics, edge cases and saved-data reconciliation |
| CPM / Primavera XER | Schedule engine, P6 relationship, lag/lead, duplicate-link, XER import tests | Verify imported XER records flow correctly into workspace, CPM, critical path and dashboard |
| Schedule Monte Carlo | Schedule risk simulation tests; previous manual deterministic and linked-risk tests | Verify page-level risk input, assumptions, and displayed percentile dates |
| Risk / Monte Carlo Cost | Risk cost simulation tests cover reproducibility, empty risk register, currency mismatch, invalid probabilities and impacts | Verify risk CSV import, persistence, project linkage and cost percentile/contingency display end-to-end |
| Dated Cash Flow | Dated cash-flow tests cover actual/forecast separation, running balance, negative balance, currencies and validation | Verify UI transaction entry/import, save/reload, and reconciliation to source records |
| Drawing-to-BOQ | Advanced import tests cover Gemini/Groq response normalization, retries, provider errors, bounded responses and conservative quantity evidence | Live provider request requires user-configured credentials; verify PDF upload, page analysis, draft review and QS approval workflow |
| Resources / commitments | Resource optimization, loading, manpower/equipment, BOQ-resource integration and EVM/cashflow/resource reconciliation tests | Verify realistic capacity and commitment records through UI and integrated dashboard |
| AI Advisor / recovery | AI narrative, recovery, action register, risk governance and decision tests | Verify page workflow against saved project evidence; external AI calls require configured provider |
| Telegram reports | Message formatting, chunking, credential validation and token redaction tests | Live private/group delivery, permissions, rate limits and retries require configured Telegram credentials |
| Saved financial / COO portfolio | Financial workspace, portfolio workspace, risk, resource, cashflow and decision brief tests | Verify save/reload and multi-project/currency scenarios in UI |
| Backup / restore | Backup tests cover valid snapshot, source immutability, restore, safety copy and invalid restore | Verify UI export/import and post-restore reconciliation in a controlled disposable workspace |
| Integrated dashboard | Engine integration tests and AppTest interaction with a seeded project | Verify all source modules are reflected consistently, including missing-data states and multiple projects |

## 5. Important findings and boundaries

- The automated test suite is substantial and covers many calculation engines and data services.
- The AppTest suite launches every operational page, but only a small number of UI interactions are exercised.
- Gemini/Groq and Telegram tests largely use mocked HTTP responses or validation paths; successful live delivery is not established by CI.
- The documented release-readiness gates still include Windows startup, realistic end-to-end journeys, backup/restore drill, secrets review, access-control and deployment review.
- Do not claim the product is production-ready based on CI success alone.
- No production data, live Telegram messages, or live AI provider requests should be triggered as part of unattended CI.

## 6. Recommended next UAT sequence

1. Risk Register import → persistence → Monte Carlo Cost Risk → integrated dashboard.
2. Dated Cash Flow input → save/reload → currency and balance reconciliation.
3. Primavera XER import → activities/relationships → CPM/critical path → dashboard.
4. Drawing PDF → Gemini or Groq analysis → draft BOQ → human QS review.
5. Resource and commitment records → capacity/reconciliation → COO cockpit.
6. AI Project Advisor → evidence-based recommendations and recovery scenario.
7. Executive report generation and Telegram live delivery (only with explicit user approval).
8. Backup → restore into a disposable workspace → record-count and financial reconciliation.
9. Saved Project Financial Control and multi-project COO cockpit.
10. Integrated dashboard final cross-module reconciliation.

## 7. Acceptance status

**Automated CI:** PASS for the three recorded workflow runs on the audit baseline.  
**Page startup smoke coverage:** Present for all 10 pages.  
**Full end-to-end UAT:** NOT YET COMPLETE.  
**Production readiness:** NOT ESTABLISHED.

Record each manual acceptance result with test data identifier, expected result, actual result, status, and evidence. Keep the release PR in Draft until the owner approves the completed acceptance evidence.


## 1F. Final consolidated UAT rerun — 30 November 2026

After adding the release-readiness evidence and ensuring the workflow triggers for that document, the consolidated UAT was rerun on PR #6 current head `ea12ced56e7b3d29e5cc45c0191b7bfd6b5e3c7a`:

- [GitHub Actions run 46359204915](https://github.com/agusbudiantoerp-web/Project-Control/actions/runs/46359204915): **SUCCESS**.
- 10 focused end-to-end and risk-register tests passed.
- 35 focused cash-flow, backup/restore, XER and CPM regression tests passed.
- 612 root Project Control tests passed.
- 201 AI Project Control engine tests passed.
- **813 tests passed across the two complete suites**.

The current PR head is Draft PR #6, mergeable, and not merged. This rerun verifies the current candidate test/documentation branch on GitHub-hosted Linux/Python 3.11; all external-provider calls remain mocked and local Windows acceptance remains outstanding.

