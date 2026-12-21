# Buffer

[← All transformers](README.md) · Geometry

Grows each geometry outwards by a distance, or shrinks a polygon inwards. Use it for zones, setbacks and catchments around roads, sites or assets.

![Buffer turning Swanston Street into a 100 m corridor](../images/transformers/buffer.webp)
*Swanston Street's 59 road segments, buffered by 100 m and merged into one corridor polygon.*

## When to use it
- A zone around features: 100 m either side of a road, 500 m around a school.
- A catchment before a spatial test: buffer the sites, then use [Filter by Location](filter_by_location.md) to find what falls inside.
- Shrink a polygon with a negative distance, for example to stay 10 m inside a boundary.

## Ports
| Port | Holds |
|---|---|
| **Features** (in) | Points, lines or polygons. |
| **Buffered** (out) | One polygon per feature, or one per group when you merge. |

## Settings
| Setting | What it does |
|---|---|
| **Distance** | How far to grow each geometry, with a unit: metres, kilometres or native units (default `50 m`). A negative value shrinks polygons. |
| **Dissolve by** | Merge overlapping buffers that share these attribute values. Leave empty to keep one buffer per feature. |
| **Dissolve all** | Merge every buffer into one feature. |

## Try it
1. Add **Read Table** with `melbourne_roads` and the filter `road_name = 'SWANSTON STREET'`.
2. Add **Buffer** and connect it.
3. Set **Distance** to `100` metres and turn on **Dissolve all**.
4. Press **Run** and click **Buffered**.

## Good to know
- Metres work on any coordinate system. On longitude and latitude data, each feature is buffered in its own UTM zone and returned in its original coordinate system. See [Coordinate systems and units](../05-coordinate-systems.md).
- **Native units** buffer in the data's own units. For longitude and latitude that means degrees, which you rarely want.
