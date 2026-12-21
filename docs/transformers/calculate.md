# Calculate

[← All transformers](README.md) · Attributes

Adds new attributes, or overwrites existing ones, with a formula. Each row sets one attribute.

![Calculate adding people_hurt and after_dark to Melbourne's crashes](../images/transformers/calculate.webp)
*Two new attributes on every crash: `people_hurt` adds two counts together, and `after_dark` is true when the light wasn't daylight.*

## When to use it
- Add two counts together, or work out a rate or a percentage.
- Turn values into categories, such as *single* and *multi-person* crashes.
- Pull the longitude and latitude out of point geometry.

## Ports
| Port | Holds |
|---|---|
| **Features** (in) | Any features. |
| **Calculated** (out) | The same features with the new or updated attributes. |

## Settings
| Setting | What it does |
|---|---|
| **Attributes** | One row per attribute: a **Name** and the formula that sets it. Rows run from top to bottom, so a later row can use a value an earlier row has just set. Using an existing name replaces that attribute's value and keeps its place. |

## Try it
1. Add **Read Table** with `vic_road_crashes` and the filter `lga_name = 'MELBOURNE'`.
2. Optional: add **Keep Attributes** to keep `accident_date`, `fatalities`, `serious_injuries` and `light_condition`, so the table is easy to read.
3. Add **Calculate** and two rows:
   - **Name** `people_hurt`, formula `fatalities + serious_injuries`
   - **Name** `after_dark`, formula `light_condition <> 'Day'`
4. Click **Calculated** and open the **Table** tab.

## Formulas you'll use often
| You want | Write |
|---|---|
| Add numbers | `fatalities + serious_injuries` |
| A percentage | `round(100.0 * fatalities / total_persons, 1)` |
| Join text | `concat(road_name, ' (', lga_name, ')')` |
| The year of a date | `year(accident_date)` |
| A category | `CASE WHEN total_persons >= 3 THEN 'multi-person' ELSE 'single' END` |
| Longitude of a point | `round(ST_X(geom), 4)` |

More patterns, and the full list of functions, are in [Settings and expressions](../04-settings-and-expressions.md).

## Good to know
- The geometry is called `geom` inside formulas.
- As you type, GeoCanvas suggests the input's attribute names.
- A formula that uses a function GeoCanvas doesn't allow shows an error under the setting, naming the function.
