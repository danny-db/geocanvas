"""P2 and P5: run every catalog example on the real warehouse.

    .venv/bin/python scripts/test_compiler.py              # every transformer
    .venv/bin/python scripts/test_compiler.py buffer join  # only these kinds
    .venv/bin/python scripts/test_compiler.py --show-sql buffer

Each example becomes a small workflow: one create_features node per input fixture, wired
into the transformer. The runner compiles it, then checks on the warehouse that every
expected port has the expected count, that every row satisfies `holds`, that the static
attribute names equal what DESCRIBE QUERY reports, and, for writers, that the written
table has a geometry(<srid>) column. Exit code 1 if anything fails.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "backend"))

from databricks.sdk import WorkspaceClient  # noqa: E402

from geocanvas.catalog.spec import Catalog, Role  # noqa: E402
from geocanvas.compiler import CompilePolicy, Ident, compile_workflow  # noqa: E402
from geocanvas.compiler import statements as S  # noqa: E402
from geocanvas.domain import PortRef, Workflow  # noqa: E402
from geocanvas.warehouse import Done, SchemaResolver, Warehouse  # noqa: E402

PROFILE = os.getenv("DATABRICKS_CONFIG_PROFILE")  # unset: the SDK's default auth
WAREHOUSE_ID = os.getenv("GEOCANVAS_WAREHOUSE_ID") or sys.exit("export GEOCANVAS_WAREHOUSE_ID (the SQL warehouse id) first")
WRITE_SCHEMA = tuple((os.getenv("GEOCANVAS_WRITE_SCHEMA") or sys.exit("export GEOCANVAS_WRITE_SCHEMA (catalog.schema) first")).split("."))
# The read_table examples name the demo schema the published walkthrough used; run them against yours.
DEMO_SCHEMA = "danny_catalog.geocanvas"
POLICY = CompilePolicy(write_schema=WRITE_SCHEMA, reserved_tables=frozenset({f"{'.'.join(WRITE_SCHEMA)}.workflows"}))


def example_workflow(t, example) -> Workflow:
    params = json.loads(json.dumps(example.params).replace(f"{DEMO_SCHEMA}.", f"{'.'.join(WRITE_SCHEMA)}."))
    nodes = {"subject": {"kind": t.kind, "params": params}}
    edges = []
    for port, fixture in example.inputs.items():
        nid = f"in_{port}"
        nodes[nid] = {"kind": "create_features", "params": {"features": list(fixture.features), "srid": fixture.srid}}
        edges.append({"from": f"{nid}.out", "to": f"subject.{port}"})
    return Workflow.model_validate({"id": str(uuid.uuid4()), "name": f"test {t.kind}", "nodes": nodes, "edges": edges})


def scalar(wh: Warehouse, stmt) -> int:
    ticket = wh.run([(stmt, 1, None, {})])[0]
    while ticket.state == "pending":
        time.sleep(1)
        from geocanvas.warehouse import PollItem
        ticket = wh.poll([PollItem(statement_id=ticket.statement_id, resume=ticket.resume)])[0]
    if ticket.state == "failed":
        raise RuntimeError(f"{ticket.error.code}: {ticket.error.message}")
    return ticket.result.count


def run_example(wh, resolver, catalog, t, example, show_sql: bool) -> list[str]:
    problems: list[str] = []
    wf = example_workflow(t, example)
    tables = []
    for node in wf.nodes.values():
        spec = catalog.get(node.kind)
        try:
            tables += list(spec.sources(spec.params.model_validate(node.params)))
        except Exception:
            pass
    schemas = resolver.resolve(wh, "test", tables)
    cw = compile_workflow(wf, lambda name: schemas.get(name), catalog=catalog, policy=POLICY)
    errors = [d for d in cw.diagnostics if d.severity == "error"]
    if errors:
        return [f"compile: {d.code} {d.message}" + (f" (fix: {d.fix})" if d.fix else "") for d in errors]

    if t.role is Role.WRITER:
        stmt = S.write(cw, "subject")
        if show_sql:
            print(stmt.text)
        ticket = wh.run([(stmt, 1, None, {"table": cw.writes["subject"].table_name, "mode": cw.writes["subject"].mode})])[0]
        while ticket.state == "pending":
            time.sleep(1)
            from geocanvas.warehouse import PollItem
            ticket = wh.poll([PollItem(statement_id=ticket.statement_id, resume=ticket.resume)])[0]
        if ticket.state == "failed":
            return [f"write: {ticket.error.code}: {ticket.error.message}"]
        full = cw.writes["subject"].table_name
        rows = wh.rows(f"DESCRIBE TABLE {Ident.table(full)}")
        geom_type = next((r["data_type"] for r in rows if r["col_name"] == "geom"), None)
        if example.writes_geometry_srid is not None and geom_type != f"geometry({example.writes_geometry_srid})":
            problems.append(f"P5: {full}.geom is {geom_type}, expected geometry({example.writes_geometry_srid})")
        written = int(wh.rows(f"SELECT COUNT(*) AS n FROM {Ident.table(full)}")[0]["n"])
        expected = sum(len(f.features) for f in example.inputs.values())
        if written != expected:
            problems.append(f"write: {written} rows written, expected {expected}")
        return problems

    for port_name, expect in example.expect.items():
        port = PortRef("subject", port_name)
        if port not in cw.outputs:
            problems.append(f"{port_name}: no such output")
            continue
        if show_sql:
            print(S.port_sql(cw, port))
        try:
            n = scalar(wh, S.count(cw, port))
            if expect.count is not None and n != expect.count:
                problems.append(f"{port_name}: count {n}, expected {expect.count}")
            if expect.holds:
                bad = scalar(wh, S.violations(cw, port, expect.holds))
                if bad:
                    problems.append(f"{port_name}: {bad} of {n} rows break: {expect.holds}")
                if n == 0 and expect.count is None:
                    problems.append(f"{port_name}: no rows, so 'holds' proved nothing")
            ticket = wh.run([(S.describe(cw, port), 1, None, {})])[0]
            if not isinstance(ticket, Done):
                problems.append(f"{port_name}: describe {getattr(ticket, 'error', ticket)}")
                continue
            described = [c.name for c in ticket.result.columns]
            static = list(cw.outputs[port].schema.names)
            if [d.lower() for d in described] != [s.lower() for s in static]:
                problems.append(f"{port_name}: static columns {static} differ from DESCRIBE QUERY {described}")
            geo_col = next((c for c in ticket.result.columns if c.name == "geom"), None)
            static_geom = cw.outputs[port].schema.geom
            if static_geom and (geo_col is None or geo_col.srid != static_geom.srid):
                problems.append(f"{port_name}: static geom SRID {static_geom.srid} but warehouse says {geo_col.type if geo_col else 'no geom'}")
            if expect.columns is not None:
                attrs = [c for c in static if c.lower() != "geom"]
                if attrs != list(expect.columns):
                    problems.append(f"{port_name}: attributes {attrs}, expected {list(expect.columns)}")
            if expect.rows is not None:
                prev = wh.run([(S.preview(cw, port, 1000), 1000, static_geom.srid if static_geom else None, {})])[0]
                if not isinstance(prev, Done):
                    problems.append(f"{port_name}: preview {getattr(prev, 'error', prev)}")
                else:
                    names = [c.name for c in prev.result.columns]
                    got = [dict(zip(names, r)) for r in prev.result.rows]
                    for want in expect.rows:
                        if not any(all(_close(g.get(k), v) for k, v in want.items()) for g in got):
                            problems.append(f"{port_name}: no row matches {dict(want)}")
        except RuntimeError as e:
            problems.append(f"{port_name}: {e}")
    return problems


def _close(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(float(a) - float(b)) <= 1e-6 * max(1.0, abs(float(b)))
    return a == b


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("kinds", nargs="*")
    ap.add_argument("--show-sql", action="store_true")
    args = ap.parse_args()
    catalog = Catalog.discover()
    wh = Warehouse(WorkspaceClient(profile=PROFILE), WAREHOUSE_ID)
    resolver = SchemaResolver()
    total = failed = 0
    started = time.time()
    for t in catalog:
        if args.kinds and t.kind not in args.kinds:
            continue
        for ex in t.examples:
            total += 1
            t0 = time.time()
            try:
                problems = run_example(wh, resolver, catalog, t, ex, args.show_sql)
            except Exception as e:
                problems = [f"crashed: {type(e).__name__}: {e}"]
            status = "PASS" if not problems else "FAIL"
            failed += bool(problems)
            print(f"{status} {time.time() - t0:5.1f}s  {t.kind:<24} {ex.title}")
            for p in problems:
                print(f"       - {p}")
    print(f"\n{total - failed}/{total} examples passed across {len({t.kind for t in catalog if not args.kinds or t.kind in args.kinds})} transformers in {time.time() - started:.0f}s")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
