# Hull

[← All transformers](README.md) · Geometry

Draws an outline around features: a convex hull, a concave hull that follows the shape inward, or a bounding box.

![Hull drawing concave outlines around Yarra's crashes, one per severity](../images/transformers/hull.webp)
*Concave hulls around the City of Yarra's crashes, one per severity. A severity with a single crash stays a point.*

## When to use it
- The extent of a cluster, such as where crashes happen.
- A service area around a set of depots or stops.
- The footprint of a set of parcels.

## Ports
| Port | Holds |
|---|---|
| **Features** (in) | Features with geometry. |
| **Hulls** (out) | One outline per feature, or one per group. |

## Settings
| Setting | What it does |
|---|---|
| **Method** | **Convex** (the default): the smallest shape with no dents that holds everything, like a rubber band. **Concave**: follows the shape inward, like shrink-wrap. **Bbox**: the bounding rectangle. |
| **Length ratio** | For **Concave** only. `1` gives the convex hull; smaller values, down to `0`, follow the shape more tightly (default `0.3`). |
| **Group by** | Build one outline around all the features that share these values. |
| **Group all** | Build one outline around every feature. |

## Try it
1. Add **Read Table** with `vic_road_crashes` and the filter `lga_name = 'YARRA'`.
2. Add **Hull**: **Method** **Concave**, **Length ratio** `0.3`, **Group by** `severity`.
3. Click **Hulls**.

## Good to know
- Without grouping, each feature gets its own outline, so a single point stays a point.
- When you group, only the **Group by** attributes are kept.
