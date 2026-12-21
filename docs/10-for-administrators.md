# 10. For administrators

[← GeoCanvas and Lakeflow Designer](09-lakeflow-designer.md) · [User guide](README.md) · Next: [Functions you can use →](11-functions.md)

GeoCanvas is a Databricks App. This page covers what you need to set it up and what your users need. The step-by-step deployment, with every command, is in [DEPLOY.md](https://github.com/danny-db/geocanvas/blob/main/DEPLOY.md).

![How GeoCanvas works: the browser holds the workflow, the app compiles it to SQL, and the SQL warehouse runs it as the signed-in user](architecture.png)

## How it works
- **The browser holds the workflow.** The app compiles it to Databricks SQL and sends one query for each port someone inspects or counts.
- **Every query runs as the signed-in user,** through on-behalf-of authentication. Unity Catalog grants, row filters, column masks and audit apply to each person.
- **The app's own identity (its service principal) only calls the model** behind the agent.
- **Users can't run arbitrary SQL.** Formulas and conditions are parsed and checked against a fixed list of functions before they reach the warehouse, and writes go only to one output schema.

## What you set up
| Item | Why |
|---|---|
| A SQL warehouse (serverless recommended) | Runs every query. |
| A write schema, such as `<catalog>.geocanvas` | Holds the saved workflows table and the tables users write. |
| The catalogs to search | Limits which tables the table search lists. |
| Two model serving endpoints | The agent's model and its fallback. |

All four are bundle variables in `databricks.yml`, so moving GeoCanvas to another workspace needs no code change.

## What users need
| Permission | On | For |
|---|---|---|
| `CAN USE` | The app | Opening GeoCanvas. Grant it to a group in the Apps UI. |
| `CAN USE` | The SQL warehouse | Running queries. |
| `USE CATALOG`, `USE SCHEMA`, `SELECT` | The tables they work with | Reading data. |
| `SELECT`, `MODIFY` | `<write schema>.workflows` | Saving workflows. |
| `CREATE TABLE` | The write schema | Writing tables with Write Table. |

The first time someone opens GeoCanvas, Databricks asks them to allow it to run SQL as them. That consent is what makes on-behalf-of queries possible.

## Things to know
- **Saved workflows are shared.** They live in one table, and every user can list and open everyone's workflows. The data a workflow reads stays protected by each person's own grants.
- **The agent's model calls are paid for by the app,** across all users. For a shared deployment, set AI Gateway rate limits on the serving endpoints.
- **Costs** come from three places: the app's compute while it runs, the SQL warehouse, and the model endpoints the agent uses.
- **The demo data** in this guide is loaded by `setup/01_demo_data.sql`, from four open datasets listed in its header.
- **Support:** GeoCanvas is an open-source sample app, not a supported Databricks product.

## Regenerating this guide
The guide is in the repository's `docs/` folder and is published by GitHub Pages on every push to `main`. The screenshots come from a running GeoCanvas over the demo data, and the function list from the app itself:

```
node scripts/docs_screenshots.mjs <app url> --token-profile <profile>
.venv/bin/python scripts/docs_functions.py
```
