# Measure

[← All transformers](README.md) · Measure

Adds each feature's area, length or perimeter as an attribute, in square metres, square kilometres, hectares, metres or kilometres.

![Measure adding each suburb's area in hectares, shaded on the map](../images/transformers/measure.webp)
*The area of each suburb in hectares. A Calculate step rounds it to one decimal place, and the map is shaded by it.*

## When to use it
- Areas of parcels, zones or suburbs.
- Lengths of roads, pipes or rivers.
- Perimeters of sites, such as fencing lengths.

## Ports
| Port | Holds |
|---|---|
| **Features** (in) | Features with geometry. |
| **Measured** (out) | The same features with the measurement attribute. |

## Settings
| Setting | What it does |
|---|---|
| **What** | **Area** (the default) of polygons, **Length** of lines, or **Perimeter** of polygons. |
| **Unit** | `M2`, `Km2` or `Ha` for area; `M` or `Km` for length and perimeter; `Native` for the data's own units. Leave empty for square metres or metres. |
| **Name** | The output attribute. Leave empty for a name built from the measure and unit, such as `area_km2`. |

## Try it
1. Add **Read Table** with `melbourne_localities`.
2. Add **Measure**: **What** **Area**, **Unit** **Ha**, **Name** `area_ha`.
3. Optional: add **Calculate** to round it: `area_ha` is `round(area_ha, 1)`.
4. Click the last output, and under **Colour by** pick `area_ha`.

## Good to know
- **True ground values.** On longitude and latitude data, GeoCanvas measures on the WGS84 spheroid, so square metres and kilometres are real ground values anywhere. On projected data in metres, such as MGA, it uses the flat coordinates.
- **Native** reports the data's own units, which for longitude and latitude means degrees. You rarely want that.
- Area and perimeter apply to polygons and length to lines; a geometry of the other kind measures 0.
- An attribute with the output name is overwritten.
