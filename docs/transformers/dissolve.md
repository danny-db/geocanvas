# Dissolve

[← All transformers](README.md) · Geometry

Merges features that share attribute values into one feature each, and can carry counts, sums and averages across.

![Dissolve merging Victoria's SA2s into SA4 regions](../images/transformers/dissolve.webp)
*Victoria's 522 SA2s merged into 17 SA4 regions, each with the number of SA2s it holds and its total area.*

## When to use it
- Build larger areas from smaller ones: SA2s into SA4s, parcels into blocks.
- Merge overlapping or touching shapes into one outline.
- Remove internal boundaries before mapping.

## Ports
| Port | Holds |
|---|---|
| **Features** (in) | Features with geometry. |
| **Dissolved** (out) | One feature per group. |

## Settings
| Setting | What it does |
|---|---|
| **Group by** | Merge features that share these values. Leave empty to merge everything into one feature. |
| **How** | **Union** (the default) melts shared edges and overlaps away, so two neighbouring parcels become one outline. **Collect** keeps every part untouched inside one multi-part shape, which is faster and keeps overlaps. |
| **Statistics** | Summaries to carry onto each merged feature: the attribute, the statistic (count, sum, average, minimum or maximum) and a name. A count with no attribute counts the merged features. |

## Try it
1. Add **Read Table** with `vic_sa2`.
2. Add **Dissolve** with **Group by** `sa4_name` and two statistics:
   - **Count**, named `sa2s`
   - `area_km2`, **Sum**, named `area_km2`
3. Click **Dissolved**, and under **Colour by** pick `sa2s`.

## Good to know
- Only the **Group by** attributes and your statistics survive. Everything else is dropped, because a merged feature has no single value for it.
- For statistics without merging shapes, use [Summary Statistics](summary_statistics.md).
