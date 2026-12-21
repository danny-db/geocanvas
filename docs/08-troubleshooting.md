# 8. Troubleshooting

[← Save, write tables and export SQL](07-save-write-export.md) · [User guide](README.md) · Next: [GeoCanvas and Lakeflow Designer →](09-lakeflow-designer.md)

Every problem GeoCanvas finds is shown in three places: a red badge on the transformer (such as **1 issue**), a message under the setting it belongs to, and the inspector's **Log** tab. Most messages come with a fix.

## Messages on a transformer

| You see | What it means | What to do |
|---|---|---|
| **1 issue** on a new transformer | A required setting, marked **\***, is still empty. | Open the transformer and fill it in. |
| *inputs 'candidate' (SRID 4326) and 'clipper' (SRID 7855) use different coordinate systems* | The two layers aren't in the same coordinate system. | Add the [Reproject](transformers/reproject.md) the fix names, between the layer and the transformer. See [Coordinate systems and units](05-coordinate-systems.md). |
| *unknown attribute 'sevrity'* | A condition or formula uses a name the input doesn't have, often a typo. | Use the suggested name, or check the input's **Table** tab. |
| *function X is not available in expressions* | The formula calls a function GeoCanvas doesn't allow. | Use one from [Functions you can use](11-functions.md), or a transformer. |
| *the expression is empty* | A condition or formula box is empty. | Fill it in, or remove the row. |
| *… is GEOMETRY(ANY), so its coordinate system is unknown* | The table's geometry column doesn't record its coordinate system. | In [Read Table](transformers/read_table.md), set the SRID under **Geometry**. |

## Problems with results

**A table isn't in the search list.**
The list shows the tables you can read. Ask your administrator for `SELECT` on the table, and `USE CATALOG` and `USE SCHEMA` on where it lives. Your administrator also decides which catalogs GeoCanvas searches.

**The map shows nothing, or features appear in the ocean off Africa.**
The geometry's coordinate system label is wrong, usually metres labelled as `4326`. Use [Set Coordinate System](transformers/set_crs.md) with the right code. If a layer has no geometry at all, check the **Rejected** output of its Read Table.

**Rows land in Rejected.**
[Read Table](transformers/read_table.md) couldn't build their geometry: an empty column, WKT text it couldn't read, or longitude and latitude outside the valid ranges. Click **Rejected** to see which rows they are.

**A count is much lower than expected.**
Follow the counts along the connections to find the step where features disappear. Common causes: a condition on text that doesn't match exactly (capitals count), empty values sending features to **Failed**, or two layers that don't overlap because one is in the wrong place.

**Run is slow.**
The time in the inspector's header shows which port is expensive. Add a **Filter** to the Read Table, lower **Max distance** in [Nearest Neighbour](transformers/nearest_neighbour.md), or [Simplify](transformers/simplify.md) very detailed shapes. The first query of the day can also wait a few seconds while the SQL warehouse starts.

**Writing a table fails.**
You need permission to create tables in the GeoCanvas output schema. Ask your administrator.

## Saving
*Someone saved this workflow since you opened it. Open it again, or rename to save a copy.*
Another person saved the same workflow while you had it open, and GeoCanvas doesn't overwrite their work. Open it again to get their version, or rename yours to keep it as a new workflow.

## The agent
**It stops early, or says it can't help.** Try a more specific question that names the data, such as *the crashes in vic_road_crashes*. Press **Stop** at any time, and **Undo agent turn** to put the canvas back.

**It shows a model error.** The model behind the agent is unavailable or out of budget. Your administrator can check it (see [For administrators](10-for-administrators.md)). Everything else in GeoCanvas keeps working.

## Still stuck?
Open the inspector's **Log** tab, which lists every current error with the transformer it belongs to. Clicking an entry selects that transformer. Your administrator can also see the app's own logs in Databricks.
