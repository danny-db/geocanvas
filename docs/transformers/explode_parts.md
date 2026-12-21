# Explode Parts

[← All transformers](README.md) · Geometry

Splits multi-part geometries into one feature per part, numbering the parts from 1.

![Explode Parts splitting one two-part feature into two parks](../images/transformers/explode_parts.webp)
*One feature holding two park polygons becomes two features, one per park.*

## When to use it
- A multi-polygon of islands that should be one feature per island.
- Multi-points that should be separate points.
- Before measuring or labelling each part on its own.

## Ports
| Port | Holds |
|---|---|
| **Features** (in) | Features with geometry. |
| **Parts** (out) | One feature per part. Each keeps all the attributes of its source and gains `part_index`, its position in the original geometry, starting at 1. |

## Settings
None. Connect it and run.

## Try it
1. Add **Create Features** with one `MULTIPOLYGON` of two squares (see [Create Features](create_features.md)).
2. Add **Explode Parts** and connect it.
3. Click **Parts**: two features, with `part_index` 1 and 2.

## Good to know
- Single-part geometries pass through as one feature with `part_index` 1.
- Collections nested inside collections are flattened all the way down.
- A feature with no geometry, or an empty one, has no parts and produces no output.
