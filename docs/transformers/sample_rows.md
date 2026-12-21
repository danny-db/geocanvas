# Sample Rows

[← All transformers](README.md) · Filters and routing

Takes the first N features in an order, or N at random, and passes the rest to a second output.

![Sample Rows drawing 200 random crashes](../images/transformers/sample_rows.webp)
*200 crashes drawn at random from the City of Melbourne.*

## When to use it
- Try a slow workflow on a small sample first.
- Spot-check a random selection of features.
- Keep the top N, such as the ten largest areas.

## Ports
| Port | Holds |
|---|---|
| **Features** (in) | Any features. |
| **Sampled** (out) | The sampled features. |
| **Not sampled** (out) | Every other feature. |

## Settings
| Setting | What it does |
|---|---|
| **Count** | How many features to take (default 10). |
| **Mode** | **First**: the first features in **Order by**. **Random**: a random set. |
| **Order by** | For **First**: the order that decides which features come first. |
| **Seed** | For **Random**: the same seed draws the same sample on every run. Change it for a different sample. |

## Try it
1. Add **Read Table** with `vic_road_crashes` and the filter `lga_name = 'MELBOURNE'`.
2. Add **Sample Rows**: **Count** `200`, **Mode** **Random**, **Seed** `1`.
3. Click **Sampled**.

## Good to know
- Tables have no built-in order, so **First** needs **Order by**.
- Asking for more features than there are simply returns them all.
