# Remove Duplicates

[← All transformers](README.md) · Filters and routing

Keeps the first feature for each key value and sends the rest to a separate output.

![Remove Duplicates keeping the earliest crash on each road](../images/transformers/remove_duplicates.webp)
*One crash per road: the earliest by date leaves by **Unique**, the others by **Duplicate**.*

## When to use it
- Keep one record per site, parcel or ID when a table has repeats.
- Keep the latest report for each asset.
- Find features with identical geometry: use `geom` as the key.

## Ports
| Port | Holds |
|---|---|
| **Features** (in) | Any features. |
| **Unique** (out) | The first feature for each key. |
| **Duplicate** (out) | Every later feature with a key already seen. |

**Unique** and **Duplicate** always add up to the input.

## Settings
| Setting | What it does |
|---|---|
| **Keys** | Features with the same values in all of these are duplicates. Pick `geom` to compare geometries. |
| **Order by** | Decides which feature in each group comes first, and so is kept. Sort descending to keep the latest. |

## Try it
1. Add **Read Table** with `vic_road_crashes` and the filter `lga_name = 'MELBOURNE'`.
2. Add **Remove Duplicates**: **Keys** `road_name`, **Order by** `accident_date`.
3. Click **Unique**.

## Good to know
- Empty (null) key values count as equal to each other, so all the features with no road name form one group.
