# 3. Run and inspect results

[← Build your first workflow](02-first-workflow.md) · [User guide](README.md) · Next: [Settings and expressions →](04-settings-and-expressions.md)

## Run
**Run** sends the whole workflow to your SQL warehouse and counts the features at every output port. The counts appear on the ports and on the connections, so you can follow the features through the workflow and spot the step where they disappear.

- **Counts are exact.** They are worked out on all the data, not a sample.
- **Counts go grey when they're out of date**, for example after you change a setting. Press **Run** again to refresh them.
- **Run never writes.** Writing tables is a separate step: see [Save, write tables and export SQL](07-save-write-export.md).

## Inspect a port
Click any output port to see its data in the inspector, below the canvas. Clicking a transformer's title opens its main output. GeoCanvas queries just that port, so you can inspect it before pressing **Run**.

The inspector's header shows the port's name (such as `fatal.passed`), how many features it holds, and how long the query took. It has four tabs.

### Map
![The inspector's Map tab showing Victoria's fatal crashes](images/guide/inspect-map.webp)

- Shows up to the first 1,000 features over a basemap.
- **Colour by** shades the features by a number attribute, with a legend. Try it on a count or an area.
- Pan and zoom as on any web map.

### Table
![The inspector's Table tab with each attribute and its type](images/guide/inspect-table.webp)

- Shows up to the first 1,000 rows, with each attribute's name and type.
- The header line says how many features there are in total and how many attributes they have.

### SQL
![The inspector's SQL tab with the Databricks SQL for one port](images/guide/inspect-sql.webp)

- **This port** shows the Databricks SQL that produces the port, step by step. **Copy** puts it on your clipboard, to use in a notebook or the SQL editor.
- **Export script** shows the whole workflow as SQL you can schedule. See [Save, write tables and export SQL](07-save-write-export.md).

You never have to read the SQL. It's there so that your workflow is never locked inside GeoCanvas, and so that colleagues who work in SQL can see exactly what it does.

### Log
Every error and warning in one list: problems GeoCanvas found in the workflow before running it, and errors the warehouse returned during a run. Each entry names its transformer and, where it can, the fix. Click an entry to jump to that transformer. A number on the tab counts the current errors and warnings.

## Good to know
- **The map shows a sample, the counts don't.** A port with 188,000 crashes draws the first 1,000 on the map, but its count covers them all.
- **Slow step?** The time in the inspector's header tells you which port is expensive. A **Filter** on a [Read Table](transformers/read_table.md), or a tighter distance on [Nearest Neighbour](transformers/nearest_neighbour.md), usually helps most.
