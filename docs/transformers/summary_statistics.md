# Summary Statistics

[← All transformers](README.md) · Aggregate

Works out counts, totals, averages and more, either per group or for the whole input. You get one row per group.

![Summary Statistics counting crashes and deaths per council](../images/transformers/summary_statistics.webp)
*Every crash in Victoria summarised per council: the number of crashes and the total deaths.*

## When to use it
- Totals per area, such as crashes per council or population per region.
- One-line summaries of a whole layer, such as the total length of a network.
- Hotspot counts: after [H3 Cells](h3_cells.md), count the features in each cell.

## Ports
| Port | Holds |
|---|---|
| **Features** (in) | Any features. |
| **Summary** (out) | One row per group, with the statistics. |

## Settings
| Setting | What it does |
|---|---|
| **Group by** | One output row per combination of these values. Leave empty to summarise everything into one row. |
| **Statistics** | One row per result: the attribute, the statistic (count, count distinct, sum, average, minimum, maximum, standard deviation or median) and an optional output name. A count with no attribute counts the features. |
| **Geometry** | What happens to the shapes. **None** (the default) drops them, so you get a plain table. **Union** merges each group's shapes into one. **Collect** keeps them all as one multi-part shape. |

## Try it
1. Add **Read Table** with `vic_road_crashes`.
2. Add **Summary Statistics** with **Group by** `lga_name` and two statistics:
   - **Count**, output `crashes`
   - `fatalities`, **Sum**, output `deaths`
3. Click **Summary** and open the **Table** tab.

## Good to know
- Empty values are left out of averages and counts of an attribute, as in any SQL tool.
- To merge shapes and also keep a few statistics, [Dissolve](dissolve.md) does both in one step.
