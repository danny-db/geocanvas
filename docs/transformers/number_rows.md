# Number Rows

[← All transformers](README.md) · Attributes

Numbers the features 1, 2, 3 in an order you choose, and can start again at 1 for each group.

![Number Rows counting crashes along each road by date](../images/transformers/number_rows.webp)
*Crashes on five CBD streets, numbered by date within each street: the first crash on Bourke Street gets 1, the next 2, and so on.*

## When to use it
- Rank features: the largest parcels, or the busiest roads.
- Number events in time order within each group, such as the crashes on each road.
- Give every feature a simple ID.

## Ports
| Port | Holds |
|---|---|
| **Features** (in) | Any features. |
| **Numbered** (out) | The same features with the number attribute. |

## Settings
| Setting | What it does |
|---|---|
| **Attribute** | The name of the new number attribute (default `row_number`). An existing attribute with that name is overwritten. |
| **Order by** | The order to number in: number 1 goes to the first feature in this order. Pick one or more attributes, each ascending or descending. |
| **Group by** | Start again at 1 for each combination of these values. Leave empty to number the whole input. |

## Try it
1. Add **Read Table** with `vic_road_crashes` and the filter `road_name IN ('COLLINS', 'BOURKE', 'SWANSTON', 'ELIZABETH', 'KING') AND lga_name = 'MELBOURNE'`.
2. Optional: add **Keep Attributes** to keep `road_name`, `accident_date` and `severity`.
3. Add **Number Rows**: **Attribute** `nth_on_road`, **Order by** `accident_date`, **Group by** `road_name`.
4. Click **Numbered** and open the **Table** tab.

## Good to know
- Tables have no built-in order, so **Order by** is required.
- Features that tie on every **Order by** attribute are numbered in a fixed order, the same on every run.
