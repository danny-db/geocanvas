# Join

[← All transformers](README.md) · Joins

Joins two inputs where key attributes are equal, like a table join, and sends the rows that found no partner to their own outputs.

![Join attaching each road's crash total to every crash on it](../images/transformers/join.webp)
*Each crash joined to its road's total, which Summary Statistics worked out from the same crashes.*

## When to use it
- Attach attributes from a lookup table, such as council names by code.
- Bring a summary back onto the features it summarises, as in the screenshot.
- Find records with no match on the other side.

## Ports
| Port | Holds |
|---|---|
| **Left** (in) | The main features. |
| **Right** (in) | The features or table to join to them. |
| **Joined** (out) | One row per matching pair: the left attributes, then the right ones. |
| **Unjoined left** (out) | Left rows that matched nothing, unchanged. |
| **Unjoined right** (out) | Right rows that matched nothing, unchanged. |

## Settings
| Setting | What it does |
|---|---|
| **Keys** | Pairs of attributes that must be equal, one left and one right. When you add several pairs, all of them must match. |
| **How** | **Inner** (the default) keeps only rows that found a match. **Left** also keeps unmatched left rows, with empty right attributes. |
| **Right geometry** | **Drop** (the default) keeps the left geometry. **Keep** gives each joined row the right row's geometry instead, which is what you want when the left side is a plain table. |

## Try it
1. Add **Read Table** with `vic_road_crashes`, the filter `lga_name = 'MELBOURNE'`, and **Columns** `accident_no`, `road_name` and `severity`.
2. Add **Summary Statistics**, connect the crashes, set **Group by** `road_name` and one statistic: **Count**, output `crashes_on_road`.
3. Add **Join**. Connect the crashes to **Left** and the summary to **Right**.
4. Set **Keys** to `road_name` and `road_name`, then click **Joined** and open the **Table** tab.

## Good to know
- A left row with two partners appears twice.
- Empty key values never match, so they leave by the unjoined outputs.
- A right attribute whose name is already taken gets a `right_` prefix.
- To join by location instead of by a key, use [Spatial Join](spatial_join.md).
