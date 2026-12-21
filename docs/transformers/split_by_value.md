# Split by Value

[← All transformers](README.md) · Filters and routing

Sends features to a named output for each value of one attribute.

![Split by Value sending crashes to day and night outputs by light condition](../images/transformers/split_by_value.webp)
*Crashes split by light condition. The two dark conditions share the **night** output, which the map shows.*

## When to use it
- Separate features by a category, such as road type, land use or zone.
- Group several values into one output: all the night-time conditions together.

## Ports
| Port | Holds |
|---|---|
| **Features** (in) | Any features. |
| One output per listed value | Features with that value. |
| **Unfiltered** (out) | Features with any other value, or none. |

## Settings
| Setting | What it does |
|---|---|
| **Attribute** | The attribute whose value picks the output. |
| **Values** | One row per value, with the output it goes to. Several values can share an output. |

## Try it
1. Add **Read Table** with `vic_road_crashes` and the filter `lga_name = 'MELBOURNE'`.
2. Add **Split by Value** with **Attribute** `light_condition` and three rows:
   - `Day` to `day`
   - `Dark Street lights on` to `night`
   - `Dark No street lights` to `night`
3. Press **Run** and click **night**.

## Good to know
- Text matches exactly, capitals included: `Day` is not `day`.
- To split on conditions instead of exact values, use [Route by Conditions](route_by_conditions.md).
