# Keep Attributes

[← All transformers](README.md) · Attributes

Keeps only the attributes you list, in the order you list them, and drops the rest. The geometry always stays.

![Keep Attributes slimming the crash table to three columns](../images/transformers/keep_attributes.webp)
*The crash table cut down to the date, the severity and the road name.*

## When to use it
- Slim a wide table down to the columns a workflow needs.
- Put the columns in a sensible order before writing a table.

## Ports
| Port | Holds |
|---|---|
| **Features** (in) | Any features. |
| **Kept** (out) | The same features with only the listed attributes. |

## Settings
| Setting | What it does |
|---|---|
| **Attributes** | The attributes to keep, in the order you want them. Pick them from the list. |

## Try it
1. Add **Read Table** with `vic_road_crashes` and the filter `lga_name = 'MELBOURNE'`.
2. Add **Keep Attributes** and pick `accident_date`, `severity` and `road_name`.
3. Click **Kept** and open the **Table** tab.

## Good to know
- To drop just one or two columns from a wide table, [Remove Attributes](remove_attributes.md) is quicker.
- Keeping fewer columns makes every later step a little faster.
