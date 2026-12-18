# Deploying GeoCanvas

Follow these steps exactly. If a step fails, check Troubleshooting before trying anything new.

## Prerequisites

- Databricks CLI 1.19 or later, with a profile for your workspace.
- Node.js and npm to build the frontend, and Python 3.11 (`uv`) for the pre-deploy smoke test. The app installs its Python packages from PyPI when it deploys.
- The deploying user needs `CAN_USE` on the warehouse and `CAN_QUERY` on both model endpoints. To create the workflows table and writer outputs, they also need `USE CATALOG`, `USE SCHEMA` and `CREATE TABLE` on the write schema.
- Every app user needs `CAN_USE` on the warehouse and `SELECT` on the tables they read. Writers also need `CREATE TABLE` on the write schema. Queries run as the user (on-behalf-of auth), so Unity Catalog decides what each person can see.

## Access and governance

- Opening the app needs `CAN_USE` on the app. `databricks.yml` sets no `permissions` block, so only the deployer can open it until you grant `CAN_USE` to a group in the Apps UI or by adding a `permissions` block.
- Saved workflows live in one shared table, `<write_schema>.workflows`, created by the first user who saves. Every app user who saves needs `SELECT` and `MODIFY` on it, and every user can list everyone's workflows. That suits a team demo. For per-person privacy, add a row filter on `saved_by`.
- Writer outputs land only in the write schema and run with the writing user's grants. The agent asks in the chat before it writes. That approval is a browser control, and Unity Catalog grants are the real limit.
- The agent's model calls run as the app's service principal on both serving endpoints. Every app user's turns spend that budget. For a customer deployment, set AI Gateway rate limits on the endpoints.

## First time in a workspace

1. Create the demo data. Load the four open datasets the header of `setup/01_demo_data.sql` lists, put your table and schema names in it, then run it. It also creates the write schema:
   ```
   DATABRICKS_CONFIG_PROFILE=<profile> GEOCANVAS_WAREHOUSE_ID=<id> .venv/bin/python scripts/sql.py -f setup/01_demo_data.sql
   ```
2. Deploy with your workspace's values:
   ```
   PROFILE=<profile> scripts/deploy.sh \
     --var warehouse_id=<id> --var write_schema=<catalog.schema> --var search_catalogs=<catalog>
   ```
   To skip the flags, keep a target in a gitignored file next to `databricks.yml`, such as `mine.local.yml`. The bundle includes every `*.local.yml`, so workspace hosts and ids never reach the repository:
   ```yaml
   targets:
     mine:
       workspace:
         host: https://<your-workspace>.cloud.databricks.com
       variables:
         warehouse_id: <id>
         write_schema: <catalog>.geocanvas
         search_catalogs: <catalog>
   ```
   Then deploy with `PROFILE=<profile> TARGET=mine scripts/deploy.sh`.
3. Open the app URL in a browser and accept the `sql` permission prompt. That consent lets the app run queries as you.

## Every deploy

```
PROFILE=<profile> TARGET=<target> scripts/deploy.sh          # build, Python 3.11 smoke, bundle deploy, start
PROFILE=<profile> scripts/verify_deployed.sh                 # P1: running, UI and API served, API smoke as the user
```

Full verification, each against the deployed URL. The bearer token comes from the CLI profile. `test_compiler.py` needs `GEOCANVAS_WAREHOUSE_ID` and `GEOCANVAS_WRITE_SCHEMA` exported:

```
.venv/bin/python scripts/test_compiler.py                                  # P2 and P5, on the warehouse
node scripts/e2e.mjs <url> --token-profile <profile>                       # P3, drag, connect, run, map
(cd app/frontend && npx tsx ../../scripts/agent_eval.mts <url> --token-profile <profile>)            # P4, 5 agent prompts
(cd app/frontend && npx tsx ../../scripts/agent_attribution_check.mts <url> --token-profile <profile>)  # the agent owns its edits
node scripts/agent_ui_check.mjs <url> --token-profile <profile>            # the agent through the chat panel
```

If Playwright's own browser is missing, point `PW_CHROMIUM` at a cached headless shell under `~/Library/Caches/ms-playwright/`.

## Troubleshooting

- **`... is not set` errors from the app.** The bundle's `config.env` replaces `app.yaml` at deploy time, so every env var lives in `databricks.yml`. Do not add an `app.yaml`.
- **Blank map but a feature count in the legend.** The basemap could not load, and the map falls back to a plain background after 8 s. In a test harness, never put the bearer token in global `extraHTTPHeaders`. It also goes to the tile server, and the CORS preflight fails. The scripts add it to app-origin requests only.
- **Playwright says its browser is missing.** Set `PW_CHROMIUM` to a cached headless shell, as above. The scripts never drive your everyday browser.
- **A React update loop (minified error #185) once nodes render.** A zustand selector is returning a new array or object. Select the raw slice and derive outside the selector.
- **Model errors (HTTP 502 from `/api/agent/turn`).** Check that the app's service principal has `CAN_QUERY` on both serving endpoints (bundle resources `serving-endpoint` and `serving-endpoint-fallback`). Claude 5 endpoints reject `temperature`, and GeoCanvas never sends it.
