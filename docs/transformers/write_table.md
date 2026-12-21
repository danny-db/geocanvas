# Write Table

[← All transformers](README.md) · Outputs

Writes the features to a Delta table in Unity Catalog, with a native GEOMETRY column, so other tools and people can use the result.

![Write Table saving the fatal crashes as a table, with the Write tables button in the header](../images/transformers/write_table.webp)
*A workflow ending in Write Table. The **Write tables** button appears in the header as soon as a workflow has one.*

## When to use it
- Save a result for a dashboard, a report or another team.
- Keep the output of an expensive workflow so it doesn't need re-running.
- Hand data to a scheduled job or a Lakeflow pipeline.

## Ports
| Port | Holds |
|---|---|
| **Features** (in) | The features to write. |

Write Table has no outputs: it is the end of a branch.

## Settings
| Setting | What it does |
|---|---|
| **Table** | The table name, such as `fatal_crashes`. It is created in the GeoCanvas output schema, which your administrator chose. |
| **Mode** | **Replace** (the default) replaces the table, so running twice gives the same table. **Create** creates it only if it doesn't exist. **Append** adds the rows every time it runs. |

## Try it
1. Build any workflow, such as **Read Table** (`vic_road_crashes`) and **Test Condition** (`severity = 'Fatal accident'`).
2. Add **Write Table**, connect **Passed** to it, and set **Table** to `fatal_crashes`.
3. Press **Write tables** in the header.

## Good to know
- **Nothing is written by accident.** **Run** never writes. Tables are written only when you press **Write tables**, or when you approve a write the agent asks for.
- You need permission to create tables in the output schema. Ask your administrator if writing fails.
- To run the same workflow every night, export it as SQL and schedule it. See [Save, write tables and export SQL](../07-save-write-export.md).
