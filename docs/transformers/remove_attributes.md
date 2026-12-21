# Remove Attributes

[← All transformers](README.md) · Attributes

Drops the attributes you list and passes everything else through. The geometry is never removed.

![Remove Attributes dropping the road-user counts from the crash table](../images/transformers/remove_attributes.webp)
*Five columns dropped from the crash table; everything else passes through.*

## When to use it
- Remove helper columns you created along the way.
- Remove sensitive columns before you write a table or share results.
- Avoid name clashes before a join.

## Ports
| Port | Holds |
|---|---|
| **Features** (in) | Any features. |
| **Remaining** (out) | The same features without the listed attributes. |

## Settings
| Setting | What it does |
|---|---|
| **Attributes** | The attributes to drop. Pick them from the list. |

## Try it
1. Add **Read Table** with `vic_road_crashes` and the filter `lga_name = 'MELBOURNE'`.
2. Add **Remove Attributes** and pick `pedestrians`, `bicyclists`, `motorcyclists`, `dtp_region` and `accident_type`.
3. Click **Remaining** and open the **Table** tab.

## Good to know
- To keep only a few columns of a wide table, [Keep Attributes](keep_attributes.md) is quicker.
