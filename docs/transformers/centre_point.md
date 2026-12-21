# Centre Point

[← All transformers](README.md) · Geometry

Replaces each geometry with a single point at its centre, keeping the attributes.

![Centre Point placing a label point inside each suburb](../images/transformers/centre_point.webp)
*A point inside each of the 22 suburbs, using **Point on surface** so every point falls inside its suburb.*

## When to use it
- Label points for areas.
- Turn areas or lines into points for a point-in-polygon test or an [H3 grid](h3_cells.md).
- Represent each parcel or building by one point.

## Ports
| Port | Holds |
|---|---|
| **Features** (in) | Points, lines or polygons. |
| **Points** (out) | One point per feature. |

## Settings
| Setting | What it does |
|---|---|
| **Method** | **Centroid** (the default): the centre of mass. For a C or U shape it can fall outside the shape. **Point on surface**: always on the shape, best for labels and joins. **Bbox centre**: the middle of the bounding box. |

## Try it
1. Add **Read Table** with `melbourne_localities`.
2. Add **Centre Point**, connect it, and set **Method** to **Point on surface**.
3. Click **Points**.

## Good to know
- The centre is worked out in the data's own coordinates. That's what you want at city and state scale.
