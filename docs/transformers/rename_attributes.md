# Rename Attributes

[← All transformers](README.md) · Attributes

Gives attributes new names, keeping their values and their order.

![Rename Attributes turning accident_no into crash_id and lga_name into council](../images/transformers/rename_attributes.webp)
*`accident_no` becomes `crash_id` and `lga_name` becomes `council`.*

## When to use it
- Give columns names your audience understands before writing a table.
- Line up names before a [Join](join.md) or a union with another layer.

## Ports
| Port | Holds |
|---|---|
| **Features** (in) | Any features. |
| **Renamed** (out) | The same features with the new names. |

## Settings
| Setting | What it does |
|---|---|
| **Renames** | One row per attribute: the attribute and its new name. All the renames happen at once, so two attributes can swap names. |

## Try it
1. Add **Read Table** with `vic_road_crashes` and the filter `lga_name = 'MELBOURNE'`.
2. Optional: add **Keep Attributes** to keep `accident_no`, `lga_name` and `severity`.
3. Add **Rename Attributes** with two rows: `accident_no` to `crash_id`, and `lga_name` to `council`.
4. Click **Renamed** and open the **Table** tab.

## Good to know
- A new name that matches another attribute is an error, rather than a silent overwrite.
