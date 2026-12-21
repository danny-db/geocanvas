# Route by Conditions

[← All transformers](README.md) · Filters and routing

Sends each feature to the first of several named outputs whose condition is true. Each row you add creates an output.

![Route by Conditions sending fatal and serious crashes to their own outputs](../images/transformers/route_by_conditions.webp)
*Crashes routed by severity: **fatal**, **serious**, and everything else to **Unfiltered**. The map shows the serious ones.*

## When to use it
- Sort features into classes in one step, such as speed bands or risk levels.
- Treat different kinds of features differently further down the workflow.

## Ports
| Port | Holds |
|---|---|
| **Features** (in) | Any features. |
| One output per route | The features whose first true condition is that route's. |
| **Unfiltered** (out) | Features no condition was true for, including those where every condition is unknown because of empty values. |

## Settings
| Setting | What it does |
|---|---|
| **Routes** | One row per route: an output name and a condition, such as `severity = 'Fatal accident'`. Conditions are tried from top to bottom and the first true one wins, so every feature leaves by exactly one output. |

## Try it
1. Add **Read Table** with `vic_road_crashes` and the filter `lga_name = 'MELBOURNE'`.
2. Add **Route by Conditions** with two routes:
   - `fatal`: `severity = 'Fatal accident'`
   - `serious`: `severity = 'Serious injury accident'`
3. Press **Run** and click **serious**.

## Good to know
- Order matters. Put the narrowest condition first: with `total_persons > 2` above `total_persons > 5`, nothing ever reaches the second route.
- Give two rows the same output name to send either case to one output.
- For one condition, [Test Condition](test_condition.md) is simpler. To route on the values of one attribute, [Split by Value](split_by_value.md) needs no conditions at all.
