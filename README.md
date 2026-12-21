# GeoCanvas

GeoCanvas is a Databricks App for building geospatial data transformations on a canvas. You drag readers, transformers and writers from a palette, wire their ports, and press **Run**. Every edge then shows its feature count, and any port opens on a map and in a table. An agent works on the same canvas. Describe the question in plain English and it builds the workflow, runs it on your SQL warehouse, checks the results and shades the map.

The workflow model follows the one FME users know: readers, transformers with named input and output ports, passed and failed outputs, live link counts and per-port inspection. It is built from FME's public documentation and uses none of its names, marks or assets. Every workflow compiles to plain Databricks spatial SQL, one CTE per port, which you can read, copy and schedule without GeoCanvas.

[![Walkthrough video: GeoCanvas, by hand and with the agent (3 min 8 s)](docs/walkthrough-thumbnail.jpg)](https://youtu.be/hj0xfLBPFTc)

The [3-minute walkthrough](https://youtu.be/hj0xfLBPFTc) builds a workflow by hand, inspects it, lets the agent extend it and shade the map, undoes the agent's turn, then adds a writer and exports the SQL.

**User guide: [danny-db.github.io/geocanvas](https://danny-db.github.io/geocanvas/).** A plain-language guide for GIS analysts, with a page and a screenshot for every transformer.

## How it works

![Architecture](docs/architecture.png)

- The browser owns the workflow. Human edits and agent edits both go through one reducer. A lease decides who may write, so the two never conflict. **Stop** takes the canvas back, and **Undo agent turn** reverts a whole turn in one click.
- The server compiles the workflow with a pure Python compiler and runs one statement per inspected port. Every request finishes far below the 120 s Apps limit, and long statements are polled.
- Every query runs as the signed-in user through on-behalf-of auth, so Unity Catalog grants, row filters and audit apply per person. The app's service principal only calls the model endpoint.
- User-typed expressions are parsed by sqlglot, checked against an allowlist of verified functions, and re-rendered before they reach the warehouse.
- The agent makes one model call per request (`databricks-claude-opus-5-5`, with `databricks-claude-sonnet-5-5` as fallback). The browser runs its tools. A verification gate keeps the agent from finishing until every result port has been checked since its last change.

## The catalog

There are 31 transformers in nine groups, as in the palette. The [user guide](https://danny-db.github.io/geocanvas/transformers/) has a page for each:
- **Sources.** Create Features, Read Table.
- **Attributes.** Calculate, Keep, Remove and Rename Attributes, Number Rows.
- **Filters and routing.** Filter by Location, Remove Duplicates, Route by Conditions, Sample Rows, Split by Geometry Type, Split by Value, Test Condition.
- **Aggregate.** Summary Statistics.
- **Joins.** Join, Nearest Neighbour, Spatial Join.
- **Geometry.** Buffer, Centre Point, Clip, Dissolve, Explode Parts, Hull, Reproject, Set Coordinate System, Simplify, Validate Geometry.
- **Measure.** Measure.
- **Grids.** H3 Cells.
- **Outputs.** Write Table.

Distances in metres work on any coordinate system. On longitude and latitude data, each feature is buffered in its own UTM zone and returned in its original SRID.

Each transformer is one file in `app/backend/geocanvas/catalog/transformers/`. To add one, copy the shape of `buffer.py` and follow `design/TRANSFORMER_RECIPE.md`. The palette, parameter form, agent reference and warehouse test all derive from that one file.

## GeoCanvas and Lakeflow Designer

[Lakeflow Designer](https://docs.databricks.com/aws/en/designer/what-is-lakeflow-designer) is the visual canvas for data preparation on Databricks, and the place to start for most visual pipelines. Its Geospatial operator covers common location tasks such as spatial joins, nearest features and H3 grids. GeoCanvas is narrower. It is aimed at GIS specialists, often coming from FME, whose work is mostly geometry. Buffers, clipping, reprojection, simplification and geometry repair are named transformers, coordinate systems are tracked through the workflow, and every port opens on a map. Both read and write Unity Catalog tables with Databricks spatial SQL, so the two work side by side. GeoCanvas is a sample app, not a supported Databricks product.

## Run it locally

```
uv venv --python 3.11 .venv && VIRTUAL_ENV=.venv uv pip install -r app/requirements.txt
(cd app/frontend && npm install && npm run build)
export DATABRICKS_WAREHOUSE_ID=<warehouse id> GEOCANVAS_WRITE_SCHEMA=<catalog>.geocanvas GEOCANVAS_LOCAL_PROFILE=<cli profile>
(cd app/backend && ../../.venv/bin/uvicorn geocanvas.main:app --port 8791)
```

Open http://localhost:8791. Locally, the CLI profile in `GEOCANVAS_LOCAL_PROFILE` stands in for the signed-in user (unset: your default profile). The demo layers come from `setup/01_demo_data.sql` (see [DEPLOY.md](DEPLOY.md)).

## Deploy and verify

Follow [DEPLOY.md](DEPLOY.md). Every workspace value is a bundle variable in `databricks.yml`, so moving to another workspace takes `--var` flags and no code change.

| Check | Script | What it proves |
|---|---|---|
| P1 | `scripts/verify_deployed.sh` | The app runs, and the UI and API work through the Apps proxy as the user |
| P2, P5 | `scripts/test_compiler.py` | Every catalog example runs on the warehouse, and a writer creates a GEOMETRY table |
| P3 | `scripts/e2e.mjs` | Drag, wire and run in a browser show counts on every edge and features on the map |
| P4 | `scripts/agent_eval.mts` | The agent turns five prompts into workflows that compile, run and return rows |
| | `scripts/agent_ui_check.mjs` | The agent works through the chat panel and shades the map |

## Where things are

- `app/backend/geocanvas/` is the FastAPI app: the compiler, catalog, warehouse client, agent turn and routes.
- `app/frontend/src/` is the React app: the store, canvas, inspector, parameter panel and agent loop.
- `design/TRANSFORMER_RECIPE.md` is the contract for adding a transformer.
- `setup/01_demo_data.sql` loads the Victorian demo layers: road crashes, SA2 boundaries, Melbourne roads and localities.

## Data and credits

- Demo data: Victoria Road Crash Data and Vicmap (DataVic, State of Victoria) and SA2 boundaries (Australian Bureau of Statistics, ASGS Edition 3), all under CC BY 4.0.
- Basemap: OpenFreeMap, with © OpenMapTiles and © OpenStreetMap contributors.
- FME is a trademark of Safe Software Inc. GeoCanvas is an independent project, not affiliated with or endorsed by Safe Software.
