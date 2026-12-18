# Recipe: adding a GeoCanvas transformer

Read this whole file before writing a transformer. It is the contract for every catalog entry.

## What a transformer is

One file, `app/backend/geocanvas/catalog/transformers/<kind>.py`, exporting `TRANSFORMER`. The file name must equal `kind`. `Catalog.discover()` imports it, and nothing else needs editing. The palette, the form, the agent's catalog reference, the compiler and the warehouse test all derive from that object.

Copy the shape of these four:
- `buffer.py` is a one-input transformer with a `Length` parameter and an optional dissolve stage.
- `read_table.py` is a reader with two outputs (`out`, `rejected`) and a filter expression.
- `create_features.py` builds literal rows.
- `write_table.py` is a writer.

## Conventions you must keep

- Every feature stream has zero or one geometry column, always named `geom`, always GEOMETRY with a known SRID (`Rel.srid`). Never emit GEOGRAPHY into a stream. GEOGRAPHY is only an intermediate for metre measurements (`geo.measure`).
- A single-output transformer names its port `out`. Multi-output ports use plain names (`passed`, `failed`, `inside`, `outside`, `joined`, `unjoined_left` and so on). Exactly one static output is `primary=True`, the one a user most wants to see.
- Build SQL only through `Select`, `Proj`, `Rel.col()`, `sql()`, `lit()` and the `st`, `h3` and `fn` namespaces from `geocanvas.compiler`. `st.<name>` exists only for functions verified on the warehouse. If a name is missing, the function is not verified, so do not emit it as raw text.
- User-typed attribute names go through `ctx.attr(...)` or `ctx.attrs(...)`. User-typed expressions go through `ctx.expr(...)`. Never interpolate a user string into SQL.
- Two-input spatial transformers call `ctx.same_srid("a", "b")` first, so an SRID mismatch becomes a compile diagnostic with a fix, not a warehouse error.
- Metres on geographic data: unary operations use `geo.in_metres(g, srid, op)` (each feature in its own UTM zone). Binary operations, such as within a distance or nearest, use `frame = geo.metric_frame(left_rel, srid)`, then `frame.place(g, srid)` on both sides, inside stage CTEs (`ctx.stage(...)`). Measurements use `geo.measure(...)`.
- Order-dependent behaviour (first N, keep first duplicate, numbering) requires an explicit `order_by` parameter. SQL relations have no order.
- Never `GROUP BY` a geometry column. It is unprobed and may fail. When matches must group back to a row, give the left side `_gc_rid = ROW_NUMBER() OVER (ORDER BY <rel.row_hash()>)` in a stage and group by `_gc_rid` (see `RID` in `catalog/spatial.py`).
- Correlated subqueries on geometry columns are not supported by the warehouse. Use joins, `EXISTS` with a join predicate, or a one-row stage.
- Attribute names starting `_gc_` are reserved for GeoCanvas. Drop them from user-facing outputs unless the doc says otherwise.
- Use our own generic names, never FME's transformer names or doc text.
- Keep each file small and readable. Comments only for a non-obvious why.

## Examples are the tests

Every transformer needs at least one `Example`, and a multi-output transformer needs one that checks each output. An example is the warehouse test (P2), the docs example and the agent's example at once.

- Inputs come from `Fixture.wkt("POINT(...)", ..., attr=[...])` in SRID 4326 by default. They go through the real `create_features` path.
- `Expect(count=..., columns=(...), holds="<SQL predicate over the port's columns>", rows=({...},))` asserts behaviour. Derive the expected values from what the transformer must do, not from running your code and copying the output. A test that would still pass after you broke the transformer is worthless.
- `columns` lists the output attribute names in order, without `geom`.
- The runner also checks that your static column names and SRID equal what `DESCRIBE QUERY` reports. Keep the `Proj` names and geometries exact.

## Verify

From the repository root, with `GEOCANVAS_WAREHOUSE_ID` and `GEOCANVAS_WRITE_SCHEMA` exported (and `DATABRICKS_CONFIG_PROFILE` if you don't use your default profile):

```
.venv/bin/python scripts/test_compiler.py <kind> [<kind> ...]
.venv/bin/python scripts/test_compiler.py --show-sql <kind>   # print the SQL
.venv/bin/python scripts/test_compiler.py                     # the whole catalog, at the end
```

It runs on the warehouse in `GEOCANVAS_WAREHOUSE_ID`. Every example of yours must PASS. Then run the whole catalog once, because an import error in your file breaks discovery for everyone. You may also run ad-hoc SQL with `.venv/bin/python scripts/sql.py "<statement>"` to probe a function before relying on it. The demo tables are in your write schema (`setup/01_demo_data.sql`): `vic_road_crashes` (points), `vic_sa2` (polygons), `melbourne_roads` (lines) and `melbourne_localities` (polygons).

## Fences

- A new transformer is one new file. Avoid editing `spec.py`, `params.py`, `shared.py`, `compiler/` or the test runner along the way.
- If you need a change in a shared module (a new helper, a bug fix), make it a separate change with its reason. Put small helpers inside your own file when you can.
- Examples only read the demo tables and run SELECT probes. Writers write to the write schema only.
