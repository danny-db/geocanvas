# GeoCanvas User Guide

GeoCanvas is a canvas for geospatial workflows on Databricks. Read a table, filter it, buffer it, join it to another layer, and check every step on a map, without writing code. Your data stays in your Databricks workspace, every query runs as you, and an agent can build the same workflows from a question in plain English.

![The GeoCanvas screen: suburbs and crashes joined by location, with the result shaded on the map](images/guide/overview.webp)
*Crashes counted per suburb: two Read Table steps and a Spatial Join, with the suburbs shaded by their count.*

▶️ **[Watch the 3-minute walkthrough](https://youtu.be/hj0xfLBPFTc)**: building a workflow by hand, letting the agent extend it, and exporting the SQL.

## Who this guide is for
GIS analysts and spatial data specialists. If you have built workflows in FME, ArcGIS ModelBuilder or the QGIS graphical modeler, the ideas will be familiar: readers, transformers with input and output ports, and results you can inspect at every step. You don't need to know Databricks or write code. A few settings take a short condition such as `severity = 'Fatal accident'`, and [Settings and expressions](04-settings-and-expressions.md) shows the patterns you need.

## Start here

| Step | Guide | You'll learn |
|---|---|---|
| 1 | [Find your way around](01-find-your-way-around.md) | The palette, the canvas, the settings panel, the inspector and the agent |
| 2 | [Build your first workflow](02-first-workflow.md) | Read a table, filter it and connect the steps |
| 3 | [Run and inspect results](03-run-and-inspect.md) | Feature counts, the map, the table and the SQL |

## Working with workflows

| Guide | Use it to |
|---|---|
| [Settings and expressions](04-settings-and-expressions.md) | Fill in settings, write conditions and formulas, and enter distances |
| [Coordinate systems and units](05-coordinate-systems.md) | Understand coordinate systems, reprojection and why distances are always in metres |
| [Work with the agent](06-agent.md) | Ask for a workflow in plain English, then check it, stop it or undo it |
| [Save, write tables and export SQL](07-save-write-export.md) | Keep your workflow, write results to tables, and take the SQL with you |

## Transformers
31 transformers in nine groups. [Each one has its own page](transformers/README.md), with a screenshot, every setting explained, and an example on the demo data.

| Group | Transformers |
|---|---|
| Sources | [Create Features](transformers/create_features.md), [Read Table](transformers/read_table.md) |
| Attributes | [Calculate](transformers/calculate.md), [Keep Attributes](transformers/keep_attributes.md), [Number Rows](transformers/number_rows.md), [Remove Attributes](transformers/remove_attributes.md), [Rename Attributes](transformers/rename_attributes.md) |
| Filters and routing | [Filter by Location](transformers/filter_by_location.md), [Remove Duplicates](transformers/remove_duplicates.md), [Route by Conditions](transformers/route_by_conditions.md), [Sample Rows](transformers/sample_rows.md), [Split by Geometry Type](transformers/split_by_geometry_type.md), [Split by Value](transformers/split_by_value.md), [Test Condition](transformers/test_condition.md) |
| Aggregate | [Summary Statistics](transformers/summary_statistics.md) |
| Joins | [Join](transformers/join.md), [Nearest Neighbour](transformers/nearest_neighbour.md), [Spatial Join](transformers/spatial_join.md) |
| Geometry | [Buffer](transformers/buffer.md), [Centre Point](transformers/centre_point.md), [Clip](transformers/clip.md), [Dissolve](transformers/dissolve.md), [Explode Parts](transformers/explode_parts.md), [Hull](transformers/hull.md), [Reproject](transformers/reproject.md), [Set Coordinate System](transformers/set_crs.md), [Simplify](transformers/simplify.md), [Validate Geometry](transformers/validate_geometry.md) |
| Measure | [Measure](transformers/measure.md) |
| Grids | [H3 Cells](transformers/h3_cells.md) |
| Outputs | [Write Table](transformers/write_table.md) |

## Help and reference

| Guide | Covers |
|---|---|
| [Troubleshooting](08-troubleshooting.md) | The messages you might see, what they mean and what to do |
| [GeoCanvas and Lakeflow Designer](09-lakeflow-designer.md) | Which tool to use for what |
| [Functions you can use](11-functions.md) | Every function a formula or condition can call |
| [For administrators](10-for-administrators.md) | Setting GeoCanvas up, permissions and costs |

## What you need
- GeoCanvas running in your Databricks workspace. Your administrator sets it up and gives you the link: see [For administrators](10-for-administrators.md).
- Permission to read the tables you want to use, in Unity Catalog.
- For the examples in this guide, the demo layers: Victorian road crashes, SA2 boundaries, and inner-Melbourne roads and suburbs (`setup/01_demo_data.sql`).

## Data and credits
The demo data is Victoria Road Crash Data and Vicmap (DataVic, State of Victoria) and SA2 boundaries (Australian Bureau of Statistics, ASGS Edition 3), all under CC BY 4.0. The basemap is OpenFreeMap, with © OpenMapTiles and © OpenStreetMap contributors. FME is a trademark of Safe Software Inc. GeoCanvas is an independent project, not affiliated with or endorsed by Safe Software, and it is not an official Databricks product.
