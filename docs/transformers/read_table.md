# Read Table

[← All transformers](README.md) · Sources

Reads a table from Unity Catalog as features. GeoCanvas builds each feature's geometry for you, from a GEOMETRY column, from longitude and latitude columns, or from WKT text.

![Read Table settings and Melbourne's road crashes on the map](../images/transformers/read_table.webp)
*Road crashes in the City of Melbourne: the table, its geometry found automatically, and a filter applied while reading.*

## When to use it
Almost every workflow starts here. Use it for any table you can query in Databricks: your own layers, shared reference data, or the output of another workflow.

## Ports
| Port | Holds |
|---|---|
| **Features** (out) | Every row that has a geometry. |
| **Rejected** (out) | Rows whose geometry was empty or couldn't be read, so one bad row never stops the run. |

## Settings
| Setting | What it does |
|---|---|
| **Table** | The table to read, as `catalog.schema.table`. Start typing to search: the list shows every table you can read and how it stores its geometry (GEOMETRY, lon / lat, WKT or none). |
| **Geometry** | Where the geometry comes from. **Auto** looks for a GEOMETRY column, then longitude and latitude columns, then WKT text. You can also pick the column yourself and say which coordinate system it's in, or choose **None** to read a plain table with no geometry, such as a lookup table for a [Join](join.md). |
| **Columns** | The attributes to keep. Leave empty to keep them all. |
| **Filter** | An optional condition applied while reading, such as `lga_name = 'MELBOURNE'`. It keeps big tables fast. |

## Try it
1. Drag **Read Table** onto the canvas.
2. In **Table**, type `crashes` and pick `vic_road_crashes`.
3. In **Filter**, type `lga_name = 'MELBOURNE'`.
4. Click **Features** to see the crashes on the map.

## Good to know
- **Every geometry carries its coordinate system.** A GEOMETRY column brings its own SRID. Longitude and latitude columns, and WKT text, default to 4326; change it under **Geometry** if your data is in metres. See [Coordinate systems and units](../05-coordinate-systems.md).
- **GEOMETRY(ANY) columns** have no fixed coordinate system, so GeoCanvas asks you to set the SRID under **Geometry**.
- **Big tables:** use **Filter** so the workflow reads only what it needs. Filters use the same patterns as conditions: see [Settings and expressions](../04-settings-and-expressions.md).
- **Permissions apply.** You only see the tables, rows and columns Unity Catalog lets you read, because every query runs as you.
