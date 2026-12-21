# Simplify

[← All transformers](README.md) · Geometry

Drops the vertices that barely change a shape, to make detailed lines and boundaries lighter.

![Simplify lightening inner-Melbourne SA2 boundaries with a 150 m tolerance](../images/transformers/simplify.webp)
*The 53 SA2s of Melbourne - Inner, simplified with a 150 m tolerance.*

## When to use it
- Lighter boundaries for a web map or a report.
- Faster joins and overlays on very detailed shapes.
- Generalise a layer for a smaller map scale.

## Ports
| Port | Holds |
|---|---|
| **Features** (in) | Lines or polygons. |
| **Simplified** (out) | The same features with fewer vertices. |

## Settings
| Setting | What it does |
|---|---|
| **Tolerance** | Remove vertices that sit closer than this to the simplified line, with a unit: metres, kilometres or native units (default `10 m`). |

## Try it
1. Add **Read Table** with `vic_sa2` and the filter `sa4_name = 'Melbourne - Inner'`.
2. Add **Simplify**, connect it, and set **Tolerance** to `150` metres.
3. Click **Simplified**.

## Good to know
- It uses the Douglas-Peucker method, the same as most GIS tools.
- A tolerance in metres works on any coordinate system: on longitude and latitude data, each feature is simplified in its own UTM zone.
- A large tolerance can collapse small areas or make outlines cross themselves. Check with [Validate Geometry](validate_geometry.md) if that matters.
