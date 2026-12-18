"""Statement builders: turn a compiled workflow plus one run target into SQL text.

Each target is its own statement over only the closure of its port, so
previewing a port is a partial run ("run to this"), and one failing port never blanks
the counts of the others.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from ..domain import PortRef
from . import geo
from .compile import CompiledWorkflow
from .sql import Ident, Select, Stage

StatementKind = Literal["describe", "preview", "count", "write"]


@dataclass(frozen=True)
class Statement:
    kind: StatementKind
    text: str
    subject: str
    """"node.port" for describe, preview and count; the writer's node id for write."""


def _with(cw: CompiledWorkflow, stages: list[Stage]) -> str:
    parts, seen = [], set()
    for s in stages:
        header = ""
        if s.node not in seen:
            seen.add(s.node)
            summary = cw.summaries.get(s.node, "")
            header = f"  -- {s.node} ({cw.kinds.get(s.node, '?')}){': ' + summary if summary else ''}\n"
        parts.append(f"{header}  {Ident.of(s.name)} AS (\n    {s.select.render()}\n  )")
    return "WITH\n" + ",\n".join(parts)


def _port_stage(cw: CompiledWorkflow, port: PortRef) -> str:
    rel = cw.outputs.get(port)
    if rel is None:
        raise KeyError(f"{port} has no compiled relation")
    return str(rel.cte).strip("`")


def describe(cw: CompiledWorkflow, port: PortRef) -> Statement:
    name = _port_stage(cw, port)
    return Statement("describe", f"DESCRIBE QUERY {_with(cw, cw.closure([name]))}\nSELECT * FROM {Ident.of(name)}", str(port))


def preview(cw: CompiledWorkflow, port: PortRef, limit: int) -> Statement:
    """Attributes plus, when the port has geometry, its type and map GeoJSON in 4326.
    LIMIT limit + 1 tells the browser whether more rows exist."""
    name = _port_stage(cw, port)
    rel = cw.outputs[port]
    cols = [f"t.{Ident.of(c.name)}" for c in rel.schema.attributes]
    if rel.schema.geom is not None:
        g = rel.geom
        cols.append(f"ST_GeometryType({g}) AS `_gc_type`")
        cols.append(f"{geo.display_geojson(g, rel.srid, 0.00005)} AS `_gc_geojson`")
    select = ",\n       ".join(cols) or "1 AS `_gc_empty`"
    text = f"{_with(cw, cw.closure([name]))}\nSELECT {select}\nFROM {Ident.of(name)} t\nLIMIT {int(limit) + 1}"
    return Statement("preview", text, str(port))


def count(cw: CompiledWorkflow, port: PortRef) -> Statement:
    name = _port_stage(cw, port)
    return Statement("count", f"{_with(cw, cw.closure([name]))}\nSELECT COUNT(*) AS n FROM {Ident.of(name)}", str(port))


def write(cw: CompiledWorkflow, node: str) -> Statement:
    spec = cw.writes[node]
    deps = [s for s in cw.stages if f"`{s}`" in spec.select.render()]
    body = f"{_with(cw, cw.closure(deps))}\n{spec.select.render(indent='')}"
    if spec.mode == "append":
        text = f"INSERT INTO {spec.table}\n{body}"
    else:
        verb = "CREATE TABLE" if spec.mode == "create" else "CREATE OR REPLACE TABLE"
        text = f"{verb} {spec.table} AS\n{body}"
    return Statement("write", text, node)


def export_script(cw: CompiledWorkflow) -> str:
    """Every writer's statement, the SQL a customer can schedule without GeoCanvas."""
    name = cw.workflow.name.replace("\n", " ")
    lines = [f"-- GeoCanvas workflow: {name}", "-- Each statement below is one writer node.", ""]
    for node in cw.writes:
        lines += [f"-- writer {node}: {cw.summaries.get(node, '')}", write(cw, node).text + ";", ""]
    if not cw.writes:
        lines.append("-- This workflow has no writer yet. Add a Write Table node to export runnable SQL.")
    return "\n".join(lines)


def port_sql(cw: CompiledWorkflow, port: PortRef) -> str:
    """Readable SQL for one port, for the SQL view."""
    name = _port_stage(cw, port)
    return f"{_with(cw, cw.closure([name]))}\nSELECT * FROM {Ident.of(name)}"


def violations(cw: CompiledWorkflow, port: PortRef, predicate: str) -> Statement:
    """Test helper: rows of a port that break a maintainer-written predicate. NULL counts as broken."""
    name = _port_stage(cw, port)
    text = f"{_with(cw, cw.closure([name]))}\nSELECT COUNT(*) AS n FROM {Ident.of(name)} WHERE NOT COALESCE(({predicate}), FALSE)"
    return Statement("count", text, str(port))
