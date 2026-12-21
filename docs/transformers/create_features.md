# Create Features

[← All transformers](README.md) · Sources

Type in a few features by hand: a study area, a test point, or a small lookup layer. Each feature is one geometry, written as WKT or GeoJSON, plus any attributes you like.

![Create Features with a CBD study area and two landmarks on the map](../images/transformers/create_features.webp)
*A study area polygon around Melbourne's CBD and two named points, typed straight into the settings panel.*

## When to use it
- Draw a study area to clip or filter other layers to.
- Drop a test point somewhere to check what a workflow does with it.
- Add a handful of named places, such as depots or sites, without loading a table.

## Ports
| Port | Holds |
|---|---|
| **Features** (out) | The features you typed in. |

## Settings
| Setting | What it does |
|---|---|
| **Features** | One row per feature: its geometry as WKT (such as `POINT(144.9631 -37.8136)`) or GeoJSON, and its attributes. Every row needs exactly one geometry. |
| **Srid** | The coordinate system of WKT coordinates, as an EPSG code. The default `4326` is longitude and latitude. GeoJSON is always 4326. |

## Try it
1. Drag **Create Features** onto the canvas.
2. Add three rows:
   - `POLYGON((144.9533 -37.8075, 144.9733 -37.8075, 144.9733 -37.8205, 144.9533 -37.8205, 144.9533 -37.8075))`, named *CBD study area*
   - `POINT(144.9671 -37.8183)`, named *Federation Square*
   - `POINT(144.9631 -37.8136)`, named *Flinders Street Station*
3. Click **Features** on the box to see them on the map.

## Good to know
- WKT writes longitude first, then latitude: `POINT(144.96 -37.81)`, not the other way round.
- A polygon's ring must end where it starts, as in the example above.
- Typed coordinates in metres, such as GDA2020 / MGA zone 55? Set **Srid** to `7855`. See [Coordinate systems and units](../05-coordinate-systems.md).
- Clicking **Features** queries that port straight away, so you can check your shapes before pressing **Run**.
