# All transformers

[← User guide](../README.md)

A transformer is one step in a workflow. GeoCanvas has 31 of them, in the same nine groups as the palette. Each page below explains what the transformer does, what goes in and out, what every setting means, and how to try it on the demo data.

Searching the palette finds transformers by name and by keywords, so typing *buffer*, *catchment* or *within* all lead somewhere useful.

## Sources
Every workflow starts with one.

| Transformer | What it does |
|---|---|
| [Create Features](create_features.md) | Type in a few features by hand, as WKT or GeoJSON, such as a study area or a test point. |
| [Read Table](read_table.md) | Read a Unity Catalog table as features. It finds the geometry for you. |

## Attributes
Change the columns without touching the geometry.

| Transformer | What it does |
|---|---|
| [Calculate](calculate.md) | Add or overwrite attributes with a formula. |
| [Keep Attributes](keep_attributes.md) | Keep only the attributes you list, in your order. |
| [Number Rows](number_rows.md) | Number features 1, 2, 3 in an order, optionally per group. |
| [Remove Attributes](remove_attributes.md) | Drop the attributes you list. |
| [Rename Attributes](rename_attributes.md) | Give attributes new names. |

## Filters and routing
Send features down different paths.

| Transformer | What it does |
|---|---|
| [Filter by Location](filter_by_location.md) | Pass or fail features by where they are against another layer. |
| [Remove Duplicates](remove_duplicates.md) | Keep the first feature for each key value. |
| [Route by Conditions](route_by_conditions.md) | Send each feature to the first of several named outputs whose condition is true. |
| [Sample Rows](sample_rows.md) | Take the first N features, or N at random. |
| [Split by Geometry Type](split_by_geometry_type.md) | Separate points, lines and polygons. |
| [Split by Value](split_by_value.md) | One output for each value of an attribute. |
| [Test Condition](test_condition.md) | Pass or fail each feature on one condition. |

## Aggregate

| Transformer | What it does |
|---|---|
| [Summary Statistics](summary_statistics.md) | Counts, totals, averages and more, per group or for everything. |

## Joins
Bring two inputs together.

| Transformer | What it does |
|---|---|
| [Join](join.md) | Join two inputs where key attributes are equal. |
| [Nearest Neighbour](nearest_neighbour.md) | Attach the closest features from another layer, with the distance in metres. |
| [Spatial Join](spatial_join.md) | Join two layers by where they are, or count the matches. |

## Geometry
Change the shapes themselves.

| Transformer | What it does |
|---|---|
| [Buffer](buffer.md) | Grow or shrink each geometry by a distance. |
| [Centre Point](centre_point.md) | Replace each geometry with a point at its centre. |
| [Clip](clip.md) | Cut features into the parts inside and outside some areas. |
| [Dissolve](dissolve.md) | Merge features that share attribute values. |
| [Explode Parts](explode_parts.md) | Split multi-part geometries into one feature per part. |
| [Hull](hull.md) | Draw an outline around features: convex, concave or a bounding box. |
| [Reproject](reproject.md) | Convert coordinates into another coordinate system. |
| [Set Coordinate System](set_crs.md) | Fix a wrong coordinate system label without moving anything. |
| [Simplify](simplify.md) | Drop vertices that barely change the shape. |
| [Validate Geometry](validate_geometry.md) | Find invalid geometry and get a repaired copy. |

## Measure

| Transformer | What it does |
|---|---|
| [Measure](measure.md) | Add each feature's area, length or perimeter in metres, kilometres or hectares. |

## Grids

| Transformer | What it does |
|---|---|
| [H3 Cells](h3_cells.md) | Index features on the H3 hexagon grid. |

## Outputs

| Transformer | What it does |
|---|---|
| [Write Table](write_table.md) | Write the results to a Unity Catalog table. |

## How every page is laid out
- **The screenshot** shows the transformer's settings on the right and its result in the inspector below, on the demo data.
- **Ports** lists what goes in (left side of the box) and what comes out (right side).
- **Settings** uses the labels you see in the settings panel.
- **Try it** rebuilds the screenshot's workflow step by step, so you can follow along.
