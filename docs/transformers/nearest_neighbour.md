# Nearest Neighbour

[← All transformers](README.md) · Joins

For each feature, finds the closest features in another layer and attaches their attributes, with the distance in metres.

![Nearest Neighbour snapping each crash to the closest road within 20 m](../images/transformers/nearest_neighbour.webp)
*Each crash gets the name and class of the nearest road segment within 20 m, and the distance to it.*

## When to use it
- Snap points to a network: the road each crash happened on.
- Find the closest facility: the nearest hospital to each address.
- Find the few closest candidates, such as the three nearest stations.

## Ports
| Port | Holds |
|---|---|
| **Base features** (in) | The features to find neighbours for. |
| **Candidates** (in) | The layer to search. |
| **Matched** (out) | Base features with their nearest candidates' attributes and `distance_m`. |
| **Unmatched** (out) | Base features with no candidate within **Max distance**. |

## Settings
| Setting | What it does |
|---|---|
| **Max distance** | Only candidates this close count, such as `200 m`. A tight limit keeps the search fast. |
| **K** | How many of the nearest candidates to attach to each base feature (default 1). |

## Try it
1. Add **Read Table** with `vic_road_crashes`, the filter `lga_name = 'MELBOURNE'`, and **Columns** `accident_no` and `severity`.
2. Add **Read Table** with `melbourne_roads` and **Columns** `road_name` and `road_class`.
3. Add **Nearest Neighbour**. Connect the crashes to **Base features** and the roads to **Candidates**.
4. Set **Max distance** to `20` metres, press **Run**, click **Matched** and open the **Table** tab.

## Good to know
- With **K** above 1, a base feature appears once per neighbour, nearest first.
- On longitude and latitude data, distances are measured in one UTM zone chosen from the centre of the base features, so they are accurate to a fraction of a percent within a few hundred kilometres of it.
- A candidate attribute whose name is already taken gets a `candidate_` prefix.
- Both inputs must use the same coordinate system. See [Coordinate systems and units](../05-coordinate-systems.md).
