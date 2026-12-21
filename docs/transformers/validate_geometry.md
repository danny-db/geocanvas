# Validate Geometry

[← All transformers](README.md) · Geometry

Checks each geometry against the standard rules for valid shapes, splits valid from invalid, and offers a repaired copy of the invalid ones.

![Validate Geometry repairing a bow-tie polygon into two triangles](../images/transformers/validate_geometry.webp)
*A square passes. A bow tie, whose outline crosses itself, fails and is repaired into two triangles.*

## When to use it
- Before overlays, dissolves or area calculations, which give unreliable results on invalid shapes.
- After [Simplify](simplify.md) with a large tolerance.
- To check data quality on a layer you've received.

## Ports
| Port | Holds |
|---|---|
| **Features** (in) | Features with geometry. |
| **Valid** (out) | Features whose geometry is valid. |
| **Invalid** (out) | Features whose geometry is invalid or missing, unchanged, so you can inspect them. |
| **Repaired** (out) | The invalid features again, with their geometry rebuilt to be valid. |

Every input feature reaches either **Valid** or **Invalid**, never both.

## Settings
None. Connect it and run.

## Try it
1. Add **Create Features** with two polygons: a square, and a bow tie whose outline crosses itself.
2. Add **Validate Geometry** and connect it.
3. Press **Run** and click **Repaired**.

## Good to know
- The rules are the OGC simple-feature rules: rings must close and must not cross themselves, holes must sit inside their outer ring, and so on.
- A self-crossing polygon is repaired into a multi-polygon of its pieces.
