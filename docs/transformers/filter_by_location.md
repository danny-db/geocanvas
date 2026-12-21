# Filter by Location

[← All transformers](README.md) · Filters and routing

Splits features by where they are compared with a second layer: inside it, touching it, within a distance of it, and so on. Features that pass go one way and the rest go the other.

![Filter by Location keeping the Yarra crashes that fall within Fitzroy](../images/transformers/filter_by_location.webp)
*Crashes in the City of Yarra tested against the Fitzroy boundary: the ones within Fitzroy leave by **Passed**.*

## When to use it
- Select by location: the assets inside a flood zone, or the crashes within a suburb.
- Find what's near something: the schools within 500 m of a main road.
- Find what's clear of something: the sites that touch no protected area (use **Disjoint**).

## Ports
| Port | Holds |
|---|---|
| **Candidates** (in) | The features to test. |
| **Filter features** (in) | The layer to test them against. |
| **Passed** (out) | Candidates that pass the test against at least one filter feature. |
| **Failed** (out) | Candidates that pass it against none. |

**Passed** and **Failed** always add up to the number of candidates. A candidate passes once, however many filter features it matches, and keeps its own attributes and geometry.

## Settings
| Setting | What it does |
|---|---|
| **Predicate** | The spatial test, read as *candidate predicate filter feature*. **Within**: the candidate sits inside a filter feature. **Contains**: the candidate encloses one. **Intersects** (the default): they share any space. **Touches**, **Crosses**, **Overlaps**, **Covers** and **Equals** work as in other GIS tools. **Disjoint**: the candidate touches no filter feature at all. **Within distance**: they are no further apart than **Distance**. |
| **Distance** | For **Within distance** only: how far apart features may be, such as `100 m` or `2 km`. |

## Try it
1. Add **Read Table** with `vic_road_crashes` and the filter `lga_name = 'YARRA'`.
2. Add a second **Read Table** with `melbourne_localities` and the filter `locality = 'FITZROY'`.
3. Add **Filter by Location**. Connect the crashes to **Candidates** and Fitzroy to **Filter features**.
4. Set **Predicate** to **Within**, press **Run**, and click **Passed**.

## Good to know
- Distances in metres work on any coordinate system. See [Coordinate systems and units](../05-coordinate-systems.md).
- Both inputs must use the same coordinate system. If they don't, GeoCanvas says so before running and tells you where to add a [Reproject](reproject.md).
- To bring the filter layer's attributes across, use [Spatial Join](spatial_join.md) instead.
