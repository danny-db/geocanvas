# Split by Geometry Type

[← All transformers](README.md) · Filters and routing

Sends points, lines, polygons, mixed collections and empty geometries to separate outputs.

![Split by Geometry Type separating a polygon, a line and a point](../images/transformers/split_by_geometry_type.webp)
*Three typed-in features, split by kind. The map shows the **Lines** output: the Swanston Street walk.*

## When to use it
- Handle each kind of shape differently, such as buffering points but measuring polygons.
- Check what a mixed layer really contains.

## Ports
| Port | Holds |
|---|---|
| **Features** (in) | Features with geometry. |
| **Points** (out) | Points and multi-points. |
| **Lines** (out) | Lines and multi-lines. |
| **Polygons** (out) | Polygons and multi-polygons. |
| **Collections** (out) | Mixed geometry collections. |
| **Empty** (out) | Features with no geometry, or an empty one. |

Every feature leaves by exactly one output.

## Settings
None. Connect it and run.

## Try it
1. Add **Create Features** with a polygon, a line and a point (see [Create Features](create_features.md) for the WKT).
2. Add **Split by Geometry Type** and connect it.
3. Click **Lines**.
