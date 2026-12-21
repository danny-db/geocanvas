# Reproject

[← All transformers](README.md) · Geometry

Converts coordinates into another coordinate system, so the same places are described in new numbers, such as from longitude and latitude to MGA metres.

![Reproject moving Melbourne's suburbs into GDA2020 / MGA zone 55](../images/transformers/reproject.webp)
*Melbourne's suburbs reprojected to GDA2020 / MGA zone 55. A Calculate step after it shows each suburb's easting and northing in metres.*

## When to use it
- Before combining two layers stored in different coordinate systems. GeoCanvas tells you when you need it.
- To get coordinates in metres, for a map grid or for another system that expects them.
- To deliver data in the coordinate system someone else uses.

## Ports
| Port | Holds |
|---|---|
| **Features** (in) | Features with geometry. |
| **Reprojected** (out) | The same features in the target coordinate system. |

## Settings
| Setting | What it does |
|---|---|
| **Srid** | The coordinate system to convert into, as an EPSG code, such as `7855` for GDA2020 / MGA zone 55 or `4326` for longitude and latitude. Pick it from the list, or choose **Other SRID…** to type any code. |

## Try it
1. Add **Read Table** with `melbourne_localities`.
2. Add **Reproject**, connect it, and set **Srid** to `7855`.
3. To see the new coordinates, add **Calculate** after it with two rows: `easting` is `round(ST_X(ST_PointOnSurface(geom)))` and `northing` is `round(ST_Y(ST_PointOnSurface(geom)))`.
4. Click **Calculated** and open the **Table** tab.

## Good to know
- The map always looks the same after reprojecting: the places haven't moved, only the numbers describing them.
- Reprojecting relies on the input's coordinate system being right. If data in metres arrived labelled as `4326`, fix the label first with [Set Coordinate System](set_crs.md). Reprojecting it as it stands gives nonsense.
- More background is in [Coordinate systems and units](../05-coordinate-systems.md).
