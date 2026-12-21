# Test Condition

[← All transformers](README.md) · Filters and routing

Splits features into **Passed** and **Failed** on one true-or-false condition.

![Test Condition passing Victoria's fatal crashes](../images/transformers/test_condition.webp)
*Victoria's crashes tested on `severity = 'Fatal accident'`: 3,133 pass and are shown on the map.*

## When to use it
- Keep the features that meet a rule, such as fatal crashes or roads with a speed limit of 80 or more.
- Check data quality, such as rows with a missing value, while keeping the rest.

## Ports
| Port | Holds |
|---|---|
| **Features** (in) | Any features. |
| **Passed** (out) | Features where the condition is true. |
| **Failed** (out) | Features where it is false, or unknown because a value is empty. |

**Passed** and **Failed** always add up to the input.

## Settings
| Setting | What it does |
|---|---|
| **Condition** | A true-or-false condition on the input's attributes, such as `severity = 'Fatal accident'` or `total_persons >= 3 AND light_condition <> 'Day'`. GeoCanvas suggests attribute names as you type. |

## Try it
1. Add **Read Table** with `vic_road_crashes`.
2. Add **Test Condition** and connect it.
3. In **Condition**, type `severity = 'Fatal accident'` and press Enter.
4. Press **Run** and click **Passed**.

## Good to know
- Text values go in single quotes. Condition patterns are in [Settings and expressions](../04-settings-and-expressions.md).
- An empty value makes most comparisons unknown, and unknown goes to **Failed**. To catch empty values on purpose, test `road_name IS NULL`.
- For several outputs, use [Route by Conditions](route_by_conditions.md).
