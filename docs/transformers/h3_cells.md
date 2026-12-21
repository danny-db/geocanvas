# H3 Cells

[← All transformers](README.md) · Grids

Indexes features on the H3 hexagon grid, so they can be counted, joined and mapped on regular cells.

![H3 Cells putting each crash in a hexagon, and the counts per hexagon shaded on the map](../images/transformers/h3_cells.webp)
*Each City of Melbourne crash placed in its resolution 9 hexagon, then counted per hexagon with Summary Statistics: a hotspot map.*

## When to use it
- Hotspot maps: count features per hexagon.
- Compare layers on the same grid, such as crashes and population.
- Join layers by cell instead of by shape, which is fast at any scale.

## Ports
| Port | Holds |
|---|---|
| **Features** (in) | Features with geometry. |
| **Cells** (out) | The features with their H3 cell in `h3_cell`. With **Cover** and **Polyfill** there is one row per cell. |

## Settings
| Setting | What it does |
|---|---|
| **Mode** | **Point** (the default): one cell per feature, at the point itself or at the centre of a line or area. **Cover**: every cell the geometry touches, so the cells cover it completely. **Polyfill**: the cells whose centres are inside a polygon. |
| **Resolution** | The H3 resolution, from 0 (continent-sized) to 15 (about 1 m²). The default 9 is about 0.1 km² per cell. |
| **Geometry** | **Keep** (the default) keeps the original geometry. **Cell** replaces it with the hexagon, ready to map. |

## Try it
1. Add **Read Table** with `vic_road_crashes` and the filter `lga_name = 'MELBOURNE'`.
2. Add **H3 Cells**: **Mode** **Point**, **Resolution** `9`, **Geometry** **Cell**.
3. Add **Summary Statistics**: **Group by** `h3_cell`, one statistic (**Count**, output `crashes`), and **Geometry** **Union**.
4. Press **Run**, click **Summary**, and under **Colour by** pick `crashes`.

## Good to know
- H3 works in longitude and latitude, so data in other coordinate systems is converted first. With **Cell**, the hexagons come out in 4326.
- With **Polyfill**, small polygons can get no cells at a coarse resolution, and points and lines get none.
- Each step up in resolution makes cells about seven times smaller.
