# Clip

[← All transformers](README.md) · Geometry

Cuts features into the part inside some clipping areas and the part outside them. Both pieces keep the feature's attributes.

![Clip keeping the stretches of road inside Fitzroy and Collingwood](../images/transformers/clip.webp)
*Melbourne's roads clipped to Fitzroy and Collingwood: the stretches inside leave by **Inside**.*

## When to use it
- Cut a layer to a study area, such as roads inside a council.
- Split features at a boundary, keeping both sides.
- Work out how much of each feature falls inside an area, by clipping and then using [Measure](measure.md).

## Ports
| Port | Holds |
|---|---|
| **Candidates** (in) | The features to cut. |
| **Clipping areas** (in) | The areas to cut them with. |
| **Inside** (out) | The parts of the candidates within the clipping areas. A line crossing an area keeps only the stretch inside. |
| **Outside** (out) | What is left over. |

## Settings
None. Connect both inputs and run.

## Try it
1. Add **Read Table** with `melbourne_roads`.
2. Add **Read Table** with `melbourne_localities` and the filter `locality IN ('FITZROY', 'COLLINGWOOD')`.
3. Add **Clip**. Connect the roads to **Candidates** and the suburbs to **Clipping areas**.
4. Press **Run** and click **Inside**.

## Good to know
- The clipping areas are merged into one first, so overlapping areas never cut a feature twice.
- A feature entirely on one side appears only on that side.
- Slivers are dropped. For example, a polygon that only touches the clipping area doesn't leave behind the shared edge as a line.
- Both inputs must use the same coordinate system. GeoCanvas tells you before running if they don't, and where to add a [Reproject](reproject.md).
