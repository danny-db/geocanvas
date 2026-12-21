# 9. GeoCanvas and Lakeflow Designer

[← Troubleshooting](08-troubleshooting.md) · [User guide](README.md) · Next: [For administrators →](10-for-administrators.md)

[Lakeflow Designer](https://docs.databricks.com/aws/en/designer/what-is-lakeflow-designer) is the visual canvas for data preparation on Databricks, and the place to start for most visual pipelines. GeoCanvas is narrower: a canvas for GIS specialists whose work is mostly geometry. You can use both, on the same data.

## What each is for

| | Lakeflow Designer | GeoCanvas |
|---|---|---|
| Built for | Analysts doing data preparation, analytics and automation | GIS specialists, often coming from FME |
| Spatial work | A Geospatial operator for common location tasks, such as spatial joins, nearest features, H3 grids and point-in-polygon tests, with a map of its results | 16 geometry transformers, including buffers for any geometry, clipping, reprojection, simplification and geometry repair, with every step on a map |
| Coordinate systems | Distances in metres or miles within the Geospatial operator | Tracked through the whole workflow, with distances in metres on any coordinate system |
| Production | A supported Databricks product, with Git-backed files, schedules, bundles and data checks | A sample app that exports plain SQL you can schedule |

## Use Lakeflow Designer when
- The work is mostly data preparation, joins to business data, reporting or automation.
- The location work is the common kind: distances, nearest features, point in polygon, H3 grids.
- The workflow is going to production and needs schedules, version control and support.

## Use GeoCanvas when
- Most of the work is geometry: reprojecting, clipping, buffering lines and areas, dissolving, validating or simplifying shapes.
- You want to check every step on a map, and see how many features each step keeps.
- You think in FME's terms: readers, transformers, ports, passed and failed.

## Using both
GeoCanvas reads and writes Unity Catalog tables with Databricks spatial SQL, so the two work side by side:
1. Design and check the spatial steps in GeoCanvas, then write the results to a table with [Write Table](transformers/write_table.md).
2. Carry on in Lakeflow Designer, whose Geospatial operator reads GEOMETRY columns, for the rest of the preparation.
3. Schedule both as Lakeflow Jobs: Designer files as their own task type, and GeoCanvas's [exported SQL](07-save-write-export.md#export-the-workflow-as-sql) as a SQL task.

GeoCanvas is a sample app, not a supported Databricks product.
