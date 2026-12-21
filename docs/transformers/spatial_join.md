# Spatial Join

[← All transformers](README.md) · Joins

Joins two layers by where their features are, rather than by a key. It can attach the attributes of every match, or count the matches.

![Spatial Join counting the crashes inside each suburb, shaded on the map](../images/transformers/spatial_join.webp)
*Every crash in Victoria counted against 22 inner-Melbourne suburbs, and the suburbs shaded by their count.*

## When to use it
- Point in polygon: which suburb, zone or catchment each feature falls in.
- Counts per area: crashes per suburb, trees per park.
- Overlaps: the parcels that intersect a flood zone, with the zone's attributes.

## Ports
| Port | Holds |
|---|---|
| **Left** (in) | The features you want a result for, such as the suburbs. |
| **Right** (in) | The features to match against them, such as the crashes. |
| **Joined** (out) | With **Attach**: one row per matching pair. With **Count**: every left feature once, with `match_count`. |
| **Unjoined** (out) | Left features that matched nothing. |

## Settings
| Setting | What it does |
|---|---|
| **Predicate** | The spatial test, read as *left predicate right*. With **Contains**, a suburb on the left contains a crash on the right. **Intersects** (the default) means they share any space. **Within distance** means no further apart than **Distance**. **Within**, **Covers**, **Touches**, **Crosses**, **Overlaps**, **Equals** and **Disjoint** are also available. |
| **Distance** | For **Within distance** only, such as `100 m` or `2 km`. |
| **Mode** | **Attach** (the default) gives one row per matching pair: the left attributes, then the right ones. **Count** gives each left feature once, with `match_count`, including those with none. |

## Try it
1. Add **Read Table** with `melbourne_localities`.
2. Add **Read Table** with `vic_road_crashes`.
3. Add **Spatial Join**. Connect the suburbs to **Left** and the crashes to **Right**.
4. Set **Predicate** to **Contains** and **Mode** to **Count**, then press **Run**.
5. Click **Joined**, and under **Colour by** pick `match_count`.

## Good to know
- Point in polygon on all 187,921 crashes takes a few seconds on the SQL warehouse.
- **Attach** keeps the left geometry. A right attribute whose name is already taken gets a `right_` prefix.
- To filter one layer by another without bringing attributes across, use [Filter by Location](filter_by_location.md).
- Both inputs must use the same coordinate system. See [Coordinate systems and units](../05-coordinate-systems.md).
