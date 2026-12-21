# 1. Find your way around

[← User guide](README.md) · Next: [Build your first workflow →](02-first-workflow.md)

Open GeoCanvas from the link your administrator gives you. It ends in `databricksapps.com`. Databricks signs you in with your usual account, and from then on GeoCanvas runs every query as you.

![The GeoCanvas screen with its six areas numbered](images/guide/overview.webp)

| # | Area | What it's for |
|---|---|---|
| 1 | **Palette** | Every transformer, in nine groups. Search for one, then drag it onto the canvas. |
| 2 | **Canvas** | Your workflow: transformers connected port to port. **Undo**, **Redo** and **Tidy** (which lays the boxes out neatly) are at the top, and the zoom controls are at the bottom left. |
| 3 | **Settings panel** | Opens when you click a transformer. It says what the transformer does, then lists its settings. |
| 4 | **Inspector** | The data at the port you clicked, as a **Map**, a **Table**, its **SQL**, or the run **Log**. |
| 5 | **Agent** | Ask for a workflow in plain English. See [Work with the agent](06-agent.md). |
| 6 | **Run** | Runs the workflow on the SQL warehouse and counts the features at every port. |

## The header
- **The workflow name**, at the top left. Click it to rename the workflow.
- **Open** has three ready-made samples on the demo data, and your saved workflows.
- **New** starts an empty canvas. **Save** keeps the current workflow.
- **Queries run as** shows who GeoCanvas is acting as: you.
- **Write tables** appears when the workflow has a [Write Table](transformers/write_table.md). Nothing is written until you press it.
- **Run** counts every port.

## Transformers and ports
Each box on the canvas is a transformer. Its inputs are on its left edge and its outputs on its right. You connect an output to an input by dragging from one dot to the other.

Many transformers have more than one output. [Test Condition](transformers/test_condition.md), for example, sends features to **Passed** or **Failed**, and [Read Table](transformers/read_table.md) sends rows with no usable geometry to **Rejected**, so one bad row never stops a run. After a run, every output shows how many features left through it, and every connection shows how many flowed along it.

The small grey name under a transformer's title, such as `crashes`, is its label. Name your steps so the workflow reads well: you can change the label at the top of the settings panel.

## Keyboard shortcuts

| Keys | What they do |
|---|---|
| ++ctrl+z++ or ++cmd+z++ | Undo |
| ++ctrl+shift+z++ or ++cmd+shift+z++ | Redo |
| ++ctrl+s++ or ++cmd+s++ | Save |
| ++delete++ or ++backspace++ | Remove the selected transformer or connection |
| ++enter++ in the palette search | Add the first match to the canvas |

## Start from a sample
**Open → Samples** has three ready-made workflows on the demo data:
- **Fatal crashes per SA2**: filters the serious crashes, counts them inside each Victorian SA2 and writes the result.
- **Crash hotspots on an H3 grid**: crashes counted per hexagon.
- **Crashes within 30 m of arterial roads**: a buffer and a location filter.

Open one, press **Run**, and click the outputs to see how it's built.
