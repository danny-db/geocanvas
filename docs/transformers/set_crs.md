# Set Coordinate System

[← All transformers](README.md) · Geometry

Fixes the coordinate system label on geometry that arrived with the wrong one. The coordinates stay exactly as they are; only the label changes.

![Set Coordinate System relabelling MGA metres that arrived as 4326](../images/transformers/set_crs.webp)
*A point typed in MGA zone 55 metres but labelled 4326, relabelled as 7855: it now appears at Flinders Street Station.*

## When to use it
- Data in metres, such as MGA, that came in labelled as longitude and latitude (`4326`).
- Data with no coordinate system at all.
- Any time the map shows your features in the wrong place, or not at all, because the label is wrong.

## Ports
| Port | Holds |
|---|---|
| **Features** (in) | Features with geometry. |
| **Relabelled** (out) | The same coordinates with the new label. |

## Settings
| Setting | What it does |
|---|---|
| **Srid** | The coordinate system the coordinates are really in, as an EPSG code, such as `7855` for GDA2020 / MGA zone 55. |

## Try it
1. Add **Create Features** with **Srid** `4326` and the point `POINT(321068 5812398)`. These are MGA zone 55 metres, so the label is wrong.
2. Add **Set Coordinate System**, connect it, and set **Srid** to `7855`.
3. Click **Relabelled**: the point appears at Flinders Street Station.

## Good to know
- **Set Coordinate System or Reproject?** Use Set Coordinate System when the numbers are right but the label is wrong. Use [Reproject](reproject.md) when the label is right and you want the numbers in another system.
- More background is in [Coordinate systems and units](../05-coordinate-systems.md).
