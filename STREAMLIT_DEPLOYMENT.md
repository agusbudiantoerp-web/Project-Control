# Streamlit Community Cloud deployment map

Repository: `agusbudiantoerp-web/Project-Control`
Branch: `ai-project-control-integration`

Deploy each entrypoint as a separate Streamlit Community Cloud app using the same repository and branch.

| Application | Main file path | Dependencies |
|---|---|---|
| AI Project Control — primary multipage app | `app.py` | `requirements.txt` |
| EVM Performance Dashboard | `EVM_Project-main/streamlit_app.py` | `EVM_Project-main/requirements.txt` |
| Project Controls Dashboard | `project-controls-dashboard-main/streamlit_app.py` | `project-controls-dashboard-main/requirements.txt` |
| PM Controls Workbench | `pmcontrols-main/streamlit_app.py` | `pmcontrols-main/requirements.txt` |

## Deployment steps

1. Sign in at https://share.streamlit.io/ using the GitHub account with access to this repository.
2. Select **Create app** and choose the GitHub deployment option.
3. Select repository `agusbudiantoerp-web/Project-Control`.
4. Select branch `ai-project-control-integration`.
5. Enter the exact main file path from the table above and deploy.
6. Repeat for each entrypoint to create separate app URLs.

## Operating boundaries

- The primary AI Project Control workspace currently uses local SQLite. Streamlit Community Cloud's local filesystem is not durable shared storage. Do not use it for confidential or business-critical records until persistent/shared database storage, authentication and backups are configured.
- Optional Groq/Gemini features require keys in Streamlit **Settings → Secrets**. Never commit API keys to GitHub.
- EVM accepts Excel uploads and provides an output workbook. CPI/SPI are unavailable when denominators are zero.
- Project Controls Dashboard currently runs checked-in demonstration data; custom CSV uploads are not yet supported in this initial UI.
- PM Controls Workbench supports editable/uploaded activity data for CPM and PERT. EVM requires a PMB JSON.
- `ai_project_control/app.py` is explicitly historical V1. Deploy repository-root `app.py` as the primary AI Project Control application.
- `tppsci-project-controls-suite-master` is a Vite/TypeScript web application, not a Streamlit app; publish it on a static web host.
- Engine folders and test folders are not standalone web apps.

## Validation boundary

GitHub Actions tests validate the underlying engines. They do not create Streamlit Cloud apps, configure account secrets, or perform browser acceptance tests. After deployment, test each app URL using non-confidential sample data.
