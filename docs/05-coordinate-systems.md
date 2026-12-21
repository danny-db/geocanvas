# 5. Coordinate systems and units

[← Settings and expressions](04-settings-and-expressions.md) · [User guide](README.md) · Next: [Work with the agent →](06-agent.md)

Every geometry in GeoCanvas knows which coordinate system its numbers are in. GeoCanvas uses that to give you distances in metres anywhere, and to stop a workflow that mixes coordinate systems before it gives wrong answers.

## The coordinate systems you'll meet
A coordinate system is identified by its EPSG code, which GeoCanvas calls the **Srid**.

| Srid | Name | Coordinates are |
|---|---|---|
| `4326` | WGS 84 | Longitude and latitude in degrees, as on most web maps and GPS. The demo data uses it. |
| `7844` | GDA2020 | Longitude and latitude in degrees, on Australia's current datum. |
| `7855` | GDA2020 / MGA zone 55 | Eastings and northings in metres, for central and eastern Victoria. |
| `7854` | GDA2020 / MGA zone 54 | The same, for western Victoria. |
| `28355` | GDA94 / MGA zone 55 | Metres, on the older Australian datum. |
| `3111` | GDA94 / Vicgrid | Metres, one grid for the whole of Victoria. |
| `3577` | GDA94 / Australian Albers | Metres, for maps and areas of all of Australia. |
| `3857` | Web Mercator | Metres, as web maps draw. For display, not measurement. |

These are the ones listed in every **Srid** setting. For any other, choose **Other SRID…** and type its EPSG code.

[Read Table](transformers/read_table.md) brings each table's coordinate system with its geometry. Longitude and latitude columns, and WKT text, are taken as `4326` unless you say otherwise under **Geometry**.

## Distances are in metres, whatever the data
Wherever a transformer takes a distance (Buffer, Simplify, Nearest Neighbour, and the *within distance* tests), you can give it in metres or kilometres, and it works on any coordinate system:
- **Data in metres**, such as MGA, is measured as it is.
- **Data in longitude and latitude** is measured in a local UTM zone, then returned in its original coordinate system. Distances are accurate to a fraction of a percent at city and state scale.

The same goes for [Measure](transformers/measure.md): areas and lengths on longitude and latitude data are true ground values, in square metres, hectares or kilometres.

Choose **native units** only when you mean the data's own units. For `4326`, that's degrees, so a buffer of 0.01 native units is about 1 km north to south but less east to west.

## Two layers in different coordinate systems
[Spatial Join](transformers/spatial_join.md), [Filter by Location](transformers/filter_by_location.md), [Nearest Neighbour](transformers/nearest_neighbour.md) and [Clip](transformers/clip.md) compare two layers, which only makes sense when both are in the same coordinate system. If they aren't, GeoCanvas stops before running, marks the transformer with an issue, and says which [Reproject](transformers/reproject.md) to add, and where.

![Clip refusing two inputs in different coordinate systems and naming the Reproject that fixes it](images/guide/crs-mismatch.webp)
*Roads in `4326` clipped by a study area typed in MGA metres (`7855`). The fix in red names the Reproject step to add between the study area and the Clip.*

## Reproject or Set Coordinate System?
They sound alike and do opposite things.

| | [Reproject](transformers/reproject.md) | [Set Coordinate System](transformers/set_crs.md) |
|---|---|---|
| Use it when | The label is right and you want the numbers in another system | The numbers are right but the label is wrong |
| The coordinates | Are recalculated | Stay exactly as they are |
| On the map | Nothing moves | Features jump to where they really are |
| Typical case | Longitude and latitude to MGA metres for a grid | MGA metres that arrived labelled as `4326` |

**A quick test:** MGA coordinates are six- and seven-digit numbers, such as `321068 5812398`. Longitude and latitude in Victoria are about `145` and `-37`. If a layer labelled `4326` has six-digit coordinates, the label is wrong: use Set Coordinate System, not Reproject.

## Good to know
- **H3** always works in longitude and latitude. [H3 Cells](transformers/h3_cells.md) converts other coordinate systems first.
- **The map** shows everything over a web basemap, whatever its coordinate system, so a reprojected layer looks the same as before.
- **In formulas,** spatial functions such as `ST_Distance` and `ST_Area` work in the units of the coordinate system: degrees for `4326`. For metres, use the transformers above, or `ST_DistanceSpheroid` for the distance between two longitude and latitude points.
