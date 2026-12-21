# 4. Settings and expressions

[← Run and inspect results](03-run-and-inspect.md) · [User guide](README.md) · Next: [Coordinate systems and units →](05-coordinate-systems.md)

## The settings panel
Click a transformer to open its settings on the right of the canvas.

- **The top** says what the transformer does. The transformer's own page in this guide says the same at more length, with an example.
- **The label** under the title names this step, such as `crashes` or `fatal`. Name your steps so the workflow reads well.
- **Settings** follow. A red **\*** marks a required setting, and **Reset** puts a setting back to its default.
- **Problems show in red** under the setting they belong to, usually with the fix.

Changes apply as you make them. The counts go grey until you press **Run** again.

## Kinds of settings

| What you see | How to fill it in |
|---|---|
| **+ Add** with a list of attributes | Pick attributes from the input, such as `road_name`. |
| A drop-down list | Pick one option. |
| A switch | Turn it on or off. |
| A number and a unit | Type a number and pick **metres**, **kilometres** or **native units**. |
| **+ Add row** | Add a row for each item, such as each attribute in [Calculate](transformers/calculate.md) or each route in [Route by Conditions](transformers/route_by_conditions.md). The **×** at the end of a row removes it. |
| A text box for a condition or formula | Type a short expression. See below. |

## Conditions
A condition is true or false for each feature. You write them in [Test Condition](transformers/test_condition.md), [Route by Conditions](transformers/route_by_conditions.md) and the **Filter** of [Read Table](transformers/read_table.md).

| You want | Write |
|---|---|
| Equal to a text value | `severity = 'Fatal accident'` |
| Not equal | `light_condition <> 'Day'` |
| A number range | `total_persons >= 3` |
| One of several values | `lga_name IN ('MELBOURNE', 'YARRA')` |
| Both of two things | `total_persons >= 3 AND light_condition <> 'Day'` |
| Either of two things | `pedestrians > 0 OR bicyclists > 0` |
| Text that contains a word | `road_name LIKE '%STREET%'` |
| A date range | `accident_date >= DATE'2020-01-01'` |
| A missing value | `road_name IS NULL`, or `IS NOT NULL` for the opposite |
| A kind of shape | `ST_GeometryType(geom) = 'ST_Polygon'` |

**Tips**
- Text goes in single quotes, and it matches exactly, capitals included. `'Day'` is not `'day'`.
- Attribute names are the ones in the inspector's **Table** tab. As you type, GeoCanvas suggests them.
- A comparison with an empty value is neither true nor false. In Test Condition, those features go to **Failed**. To catch them on purpose, test `IS NULL`.

## Formulas
A formula works out a new value for each feature. You write them in [Calculate](transformers/calculate.md).

| You want | Write |
|---|---|
| Add numbers | `fatalities + serious_injuries` |
| A percentage | `round(100.0 * fatalities / total_persons, 1)` |
| Join text | `concat(road_name, ' (', lga_name, ')')` |
| Tidy text | `initcap(lga_name)` turns `MOUNT ALEXANDER` into `Mount Alexander` |
| The year of a date | `year(accident_date)` |
| A category | `CASE WHEN total_persons >= 3 THEN 'multi-person' ELSE 'single' END` |
| A default for empty values | `coalesce(road_name, 'unknown')` |
| The longitude of a point | `round(ST_X(geom), 5)` |

Inside a formula or condition, the geometry is called `geom`. The full list of functions you can use is on [Functions you can use](11-functions.md).

## Distances
Distances, such as a [Buffer](transformers/buffer.md) size or a [Nearest Neighbour](transformers/nearest_neighbour.md) search limit, take a number and a unit:
- **metres** and **kilometres** work on any coordinate system. GeoCanvas does the conversion for you, as [Coordinate systems and units](05-coordinate-systems.md) explains.
- **native units** are the data's own units. For longitude and latitude, those are degrees, which you rarely want.

## Good to know
- **What you can't write:** a formula can't read other tables, change data, or run statistics across rows. Those are transformers: [Join](transformers/join.md), [Write Table](transformers/write_table.md) and [Summary Statistics](transformers/summary_statistics.md).
- **Long formulas** are fine across several lines: in a formula box, ++shift+enter++ starts a new line and ++enter++ applies it.
