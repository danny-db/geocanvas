# 7. Save, write tables and export SQL

[← Work with the agent](06-agent.md) · [User guide](README.md) · Next: [Troubleshooting →](08-troubleshooting.md)

There are three ways to keep your work, and they do different things.

| | Save | Write tables | Export script |
|---|---|---|---|
| Keeps | The workflow itself | The results, as tables | The workflow, as SQL |
| Where | A table in your Databricks workspace | Unity Catalog, in the GeoCanvas output schema | Your clipboard, to paste anywhere |
| Use it to | Come back to it, or share it with a colleague | Use the results in other tools | Run it every night as a scheduled job |

## Save a workflow
Press **Save** in the header (or ++ctrl+s++ / ++cmd+s++). To open it again, press **Open**: your saved workflows are listed under the samples.

- **Every save is a new revision.** Nothing is overwritten.
- **Two people can't overwrite each other.** If someone saved the same workflow after you opened it, your save is refused with *Someone saved this workflow since you opened it. Open it again, or rename to save a copy.*
- **Saved workflows are shared.** They live in one table in your workspace, so everyone who uses GeoCanvas there can open them. The data they read is still protected: opening a workflow doesn't give anyone access to tables they can't already read.
- Name the workflow before saving: click its name at the top left.

## Write results to tables
Add a [Write Table](transformers/write_table.md) at the end of a branch and give it a table name. A **Write tables** button appears in the header. Press it to write.

- **Run never writes**, so you can run and inspect as often as you like.
- **Replace** (the default) makes writing repeatable: writing twice gives the same table.
- Tables go to the GeoCanvas output schema your administrator chose, with a native GEOMETRY column that other Databricks tools, and QGIS through the Databricks connector, can read.

## Export the workflow as SQL
1. Click any port, then open the inspector's **SQL** tab.
2. Choose **Export script**. It holds one runnable SQL statement for each Write Table in the workflow.
3. Press **Copy**.

![The Export script: the whole workflow as one CREATE OR REPLACE TABLE statement](images/guide/export-script.webp)

The script is plain Databricks SQL, with no GeoCanvas involved. You can:
- paste it into the Databricks SQL editor to run it once,
- put it in a SQL task of a Lakeflow Job to run it on a schedule,
- hand it to a data engineer to fold into a pipeline.

**This port**, the other choice on the SQL tab, shows the SQL for just the port you clicked, for reading or reuse.

## Good to know
- The export script needs at least one Write Table: without one, there is nothing to write, and the script says so.
- A scheduled job runs as whoever owns it, not as you. Check with your administrator which identity should own scheduled work.
