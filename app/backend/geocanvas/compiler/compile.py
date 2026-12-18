"""compile_workflow: a pure function from a workflow document to named SQL relations.

No I/O, no clock, no randomness: the same input gives the same SQL text. Each output port
becomes the CTE `<node>__<port>`, so the SQL reads like the canvas. Graph problems,
bad parameters and spatial mismatches become diagnostics on the node, and the node's
descendants are marked blocked, so one mistake shows up once.
"""
from __future__ import annotations

import difflib
import enum
import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Generic, Iterable, Mapping, NoReturn, TypeVar

from pydantic import ValidationError

from ..domain import Doc, PortRef, Workflow
from .expr import ExpressionError, TypedExpr, validate_expression
from .sql import Column, FromRel, FromUnion, Ident, Proj, Rel, Schema, Select, SqlExpr, Stage, WriteSpec

P = TypeVar("P")
Emit = Mapping[str, Select] | WriteSpec
SourceSchemas = Callable[[str], Schema | None]


class Severity(enum.StrEnum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class DiagCode(enum.StrEnum):
    UNKNOWN_KIND = "unknown_kind"
    BAD_PARAMS = "bad_params"
    UNKNOWN_PARAM = "unknown_param"
    UNKNOWN_PORT = "unknown_port"
    DANGLING_EDGE = "dangling_edge"
    CYCLE = "cycle"
    MISSING_INPUT = "missing_input"
    NO_GEOMETRY = "no_geometry"
    SRID_MISMATCH = "srid_mismatch"
    UNION_MISMATCH = "union_mismatch"
    UNKNOWN_ATTRIBUTE = "unknown_attribute"
    BAD_EXPRESSION = "bad_expression"
    FORBIDDEN_EXPRESSION = "forbidden_expression"
    SOURCE_NOT_FOUND = "source_not_found"
    SOURCE_NO_SRID = "source_no_srid"
    WRITE_OUTSIDE_SCHEMA = "write_outside_schema"
    BLOCKED = "blocked"
    INTERNAL = "internal"


class Diagnostic(Doc):
    severity: Severity
    code: DiagCode
    message: str
    node: str | None = None
    param: str | None = None
    port: str | None = None
    fix: str | None = None
    """A concrete next step, written for the agent and the human alike."""


class PortColumn(Doc):
    name: str
    srid: int | None = None
    type: str | None = None
    """Warehouse type_text. Null until the port is described."""


class CompileResult(Doc):
    catalog_version: str
    node_ports: dict[str, tuple[str, ...]]
    outputs: dict[str, tuple[PortColumn, ...]]
    """Keyed by "node.port". Names and SRIDs are exact by construction."""
    inputs: dict[str, tuple[PortColumn, ...]]
    """Keyed by the "node.port" of an input port. Attribute pickers read these."""
    summaries: dict[str, str]
    diagnostics: tuple[Diagnostic, ...]
    sql: str | None = None


@dataclass(frozen=True)
class CompilePolicy:
    write_schema: tuple[str, str]
    """(catalog, schema) that writers are confined to (GEOCANVAS_WRITE_SCHEMA)."""
    reserved_tables: frozenset[str] = frozenset()
    """Lower-cased full names writers may never target, such as the workflows table."""
    preview_limit_max: int = 2000
    display_tolerance_deg: float = 0.00005


class CompileError(Exception):
    def __init__(self, diagnostic: Diagnostic) -> None:
        super().__init__(diagnostic.message)
        self.diagnostic = diagnostic


class NodeCtx(Generic[P]):
    """Everything a transformer's compile function may touch. Every method that accepts
    user text validates it and returns a safe value, or raises CompileError."""

    def __init__(self, node: str, params: P, policy: CompilePolicy, inputs: Mapping[str, Rel],
                 upstream: Mapping[str, tuple[PortRef, ...]], sources: SourceSchemas,
                 register: Callable[[str, str, Select], Rel], warnings: list[Diagnostic]) -> None:
        self.node = node
        self.params = params
        self.policy = policy
        self._inputs = dict(inputs)
        self._upstream = upstream
        self._sources = sources
        self._register = register
        self._warnings = warnings

    def input(self, port: str) -> Rel:
        rel = self._inputs.get(port)
        if rel is None:
            self.fail(f"input {port!r} is not connected", code=DiagCode.MISSING_INPUT)
        return rel

    def has_input(self, port: str) -> bool:
        return port in self._inputs

    def attr(self, name: str, *, on: str, param: str) -> str:
        schema = self.input(on).schema
        col = schema.find(name)
        if col is None:
            options = schema.suggest(name)
            self.fail(f"{param}: no attribute {name!r} on input {on!r}", code=DiagCode.UNKNOWN_ATTRIBUTE, param=param,
                      fix=f"did you mean {', '.join(options)}?" if options else f"available: {', '.join(schema.names[:12])}")
        return col.name

    def attrs(self, names: Iterable[str], *, on: str, param: str) -> tuple[str, ...]:
        return tuple(self.attr(n, on=on, param=param) for n in names)

    def expr(self, text: str, *, on: str, param: str) -> TypedExpr:
        try:
            return validate_expression(text, self.input(on))
        except ExpressionError as e:
            fix = f"did you mean {', '.join(e.suggestions)}?" if e.suggestions else None
            self.fail(f"{param}: {e}", code=DiagCode(e.code), param=param, fix=fix)

    def source(self, table: str, *, param: str) -> Schema:
        schema = self._sources(table)
        if schema is None:
            self.fail(f"table {table} was not found or you cannot read it", code=DiagCode.SOURCE_NOT_FOUND, param=param,
                      fix="use search_tables to find a table you can read")
        return schema

    def stage(self, label: str, select: Select) -> Rel:
        """A node-private intermediate CTE named `<node>__<label>`."""
        return self._register(f"{self.node}__{label}", self.node, select)

    def write_target(self, name: str, *, param: str) -> tuple[Ident, str]:
        catalog, schema = self.policy.write_schema
        full = f"{catalog}.{schema}.{name}"
        if full.lower() in self.policy.reserved_tables:
            self.fail(f"{full} is reserved for GeoCanvas itself", code=DiagCode.WRITE_OUTSIDE_SCHEMA, param=param,
                      fix="choose another table name")
        return Ident.table(full), full

    def same_srid(self, a_port: str, b_port: str) -> int:
        """Both inputs' geometries must share an SRID; otherwise a fix names the reproject."""
        a, b = self.input(a_port), self.input(b_port)
        if a.srid != b.srid:
            feeder = ", ".join(str(p) for p in self._upstream.get(b_port, ())) or b_port
            self.fail(f"inputs {a_port!r} (SRID {a.srid}) and {b_port!r} (SRID {b.srid}) use different coordinate systems",
                      code=DiagCode.SRID_MISMATCH,
                      fix=f"insert a reproject node with srid {a.srid} between {feeder} and {self.node}.{b_port}")
        return a.srid

    def fail(self, message: str, *, code: DiagCode, param: str | None = None, fix: str | None = None) -> NoReturn:
        raise CompileError(Diagnostic(severity=Severity.ERROR, code=code, message=message, node=self.node, param=param, fix=fix))

    def warn(self, message: str, *, param: str | None = None) -> None:
        self._warnings.append(Diagnostic(severity=Severity.WARNING, code=DiagCode.BAD_PARAMS, message=message, node=self.node, param=param))


_STAGE_REF = re.compile(r"`([a-z][a-z0-9_]*__[a-z0-9_]+)`")


@dataclass
class CompiledWorkflow:
    workflow: Workflow
    stages: dict[str, Stage]
    """Registration order is a valid topological order."""
    outputs: dict[PortRef, Rel]
    inputs: dict[PortRef, Schema]
    node_ports: dict[str, tuple[str, ...]]
    writes: dict[str, WriteSpec]
    summaries: dict[str, str]
    diagnostics: list[Diagnostic]
    kinds: dict[str, str] = field(default_factory=dict)

    def closure(self, roots: Iterable[str]) -> list[Stage]:
        """The stages the given stage names depend on, in dependency order."""
        needed: set[str] = set()
        stack = [r for r in roots if r in self.stages]
        while stack:
            name = stack.pop()
            if name in needed:
                continue
            needed.add(name)
            stack.extend(self.stages[name].deps)
        return [s for n, s in self.stages.items() if n in needed]

    def errored_nodes(self) -> set[str]:
        return {d.node for d in self.diagnostics if d.severity is Severity.ERROR and d.node}

    def blocker(self, node: str) -> Diagnostic | None:
        """The first error on this node or its upstream nodes."""
        bad = self.errored_nodes()
        seen, stack = set(), [node]
        while stack:
            n = stack.pop()
            if n in seen:
                continue
            seen.add(n)
            if n in bad:
                return next(d for d in self.diagnostics if d.node == n and d.severity is Severity.ERROR)
            stack.extend(PortRef.parse(e.from_).node for e in self.workflow.edges if PortRef.parse(e.to).node == n)
        return None

    def to_wire(self, catalog_version: str, *, sql: str | None = None) -> CompileResult:
        def cols(schema: Schema) -> tuple[PortColumn, ...]:
            return tuple(PortColumn(name=c.name, srid=c.geometry.srid if c.geometry else None, type=c.type) for c in schema.columns)
        return CompileResult(
            catalog_version=catalog_version,
            node_ports=self.node_ports,
            outputs={str(p): cols(r.schema) for p, r in self.outputs.items()},
            inputs={str(p): cols(s) for p, s in self.inputs.items()},
            summaries=self.summaries,
            diagnostics=tuple(self.diagnostics),
            sql=sql,
        )


def _union(name: str, node: str, rels: list[Rel]) -> tuple[Select, str | None]:
    """Align several feeds into one input by column name (first-seen order)."""
    order: list[str] = []
    geom = None
    for r in rels:
        for c in r.schema.columns:
            if c.name.lower() not in {o.lower() for o in order}:
                order.append(c.name)
        g = r.schema.geom
        if g is not None:
            if geom is not None and g.srid != geom.srid:
                return Select((), FromRel(rels[0])), f"feeds into {name} have SRIDs {geom.srid} and {g.srid}"
            geom = geom or g
    parts = []
    for r in rels:
        projs = []
        for n in order:
            c = r.schema.find(n)
            if c is not None:
                projs.append(Proj(n, r.col(c.name), c.geometry))
            else:
                projs.append(Proj(n, SqlExpr("NULL"), geom if n.lower() == "geom" else None))
        parts.append(Select(tuple(projs), FromRel(r)))
    outer = tuple(Proj(n, SqlExpr(f"t.{Ident.of(n)}"), geom if n.lower() == "geom" else None) for n in order)
    return Select(outer, FromUnion(tuple(parts))), None


def compile_workflow(workflow: Workflow, sources: SourceSchemas, *, catalog: Any, policy: CompilePolicy) -> CompiledWorkflow:
    from ..catalog.spec import resolve_ports

    diags: list[Diagnostic] = []
    stages: dict[str, Stage] = {}
    cw = CompiledWorkflow(workflow, stages, {}, {}, {}, {}, {}, diags)
    errored: set[str] = set()

    def error(node: str | None, code: DiagCode, message: str, **kw: Any) -> None:
        diags.append(Diagnostic(severity=Severity.ERROR, code=code, message=message, node=node, **kw))
        if node:
            errored.add(node)

    def register(name: str, node: str, select: Select) -> Rel:
        if name in stages:
            raise CompileError(Diagnostic(severity=Severity.ERROR, code=DiagCode.BAD_PARAMS, node=node,
                                          message=f"two parts of {node} would both be named {name}; rename the output port"))
        text = select.render()
        deps = frozenset(m for m in _STAGE_REF.findall(text) if m in stages)
        stages[name] = Stage(name, node, select, deps)
        return Rel(Ident.of(name), select.schema())

    specs = {}
    for nid, node in workflow.nodes.items():
        cw.kinds[nid] = node.kind
        t = catalog.get(node.kind)
        if t is None:
            error(nid, DiagCode.UNKNOWN_KIND, f"unknown transformer kind {node.kind!r}",
                  fix=f"use one of: {', '.join(difflib.get_close_matches(node.kind, list(catalog.kinds), n=3, cutoff=0.4)) or ', '.join(list(catalog.kinds)[:8])}")
            cw.node_ports[nid] = ()
            continue
        specs[nid] = t
        cw.node_ports[nid] = resolve_ports(t.outputs, node.params)

    edges: list[tuple[PortRef, PortRef]] = []
    for e in workflow.edges:
        f, to = PortRef.parse(e.from_), PortRef.parse(e.to)
        if f.node not in workflow.nodes or to.node not in workflow.nodes:
            missing = f.node if f.node not in workflow.nodes else to.node
            error(to.node if to.node in workflow.nodes else None, DiagCode.DANGLING_EDGE, f"edge {e.from_} -> {e.to} refers to missing node {missing!r}", port=e.to)
        elif f.node in specs and f.port not in cw.node_ports[f.node]:
            error(f.node, DiagCode.UNKNOWN_PORT, f"{f.node} has no output {f.port!r}", port=e.from_,
                  fix=f"outputs are: {', '.join(cw.node_ports[f.node])}")
        elif to.node in specs and to.port not in {p.name for p in specs[to.node].inputs}:
            error(to.node, DiagCode.UNKNOWN_PORT, f"{to.node} has no input {to.port!r}", port=e.to,
                  fix=f"inputs are: {', '.join(p.name for p in specs[to.node].inputs)}")
        elif f.node == to.node:
            error(to.node, DiagCode.CYCLE, f"{to.node} is wired to itself", port=e.to)
        else:
            edges.append((f, to))

    indeg = {n: 0 for n in workflow.nodes}
    succ: dict[str, list[str]] = defaultdict(list)
    for f, to in edges:
        succ[f.node].append(to.node)
        indeg[to.node] += 1
    ready = sorted(n for n, d in indeg.items() if d == 0)
    order: list[str] = []
    while ready:
        n = ready.pop(0)
        order.append(n)
        for m in succ[n]:
            indeg[m] -= 1
            if indeg[m] == 0:
                ready.append(m)
    for n in workflow.nodes:
        if n not in order:
            error(n, DiagCode.CYCLE, f"{n} is part of a cycle", fix="remove one of the edges that loops back")

    blocked: set[str] = set()
    for nid in order:
        t = specs.get(nid)
        node = workflow.nodes[nid]
        if t is None or nid in errored:
            continue
        upstream_nodes = {f.node for f, to in edges if to.node == nid}
        if upstream_nodes & (errored | blocked):
            blocked.add(nid)
            diags.append(Diagnostic(severity=Severity.INFO, code=DiagCode.BLOCKED, message="waiting on an upstream error", node=nid))
            continue
        try:
            params = t.params.model_validate(node.params)
        except ValidationError as ve:
            for err in ve.errors():
                param = str(err["loc"][0]) if err["loc"] else None
                if err["type"] == "extra_forbidden" and len(err["loc"]) == 1:
                    close = difflib.get_close_matches(param or "", list(t.params.model_fields), n=2)
                    error(nid, DiagCode.UNKNOWN_PARAM, f"{t.kind} has no parameter {param!r}", param=param,
                          fix=f"did you mean {', '.join(close)}?" if close else f"parameters are: {', '.join(t.params.model_fields)}")
                elif err["type"] == "extra_forbidden":
                    where = ".".join(str(x) for x in err["loc"])
                    error(nid, DiagCode.UNKNOWN_PARAM, f"{where}: unknown field {err['loc'][-1]!r}", param=param,
                          fix="check the field names of this parameter's rows in the catalog")
                else:
                    where = ".".join(str(x) for x in err["loc"])
                    error(nid, DiagCode.BAD_PARAMS, f"{where}: {err['msg']}", param=param)
            # The parameter editor suggests attributes from cw.inputs, and needs them most while a required parameter
            # is still empty (a new Test Condition). Record each single-feed input before skipping the node.
            for port in t.inputs:
                feeding = [f for f, to in edges if to.node == nid and to.port == port.name]
                if len(feeding) == 1 and feeding[0] in cw.outputs:
                    cw.inputs[PortRef(nid, port.name)] = cw.outputs[feeding[0]].schema
            continue

        in_rels: dict[str, Rel] = {}
        upstream: dict[str, tuple[PortRef, ...]] = {}
        ok = True
        for port in t.inputs:
            feeding = [f for f, to in edges if to.node == nid and to.port == port.name]
            upstream[port.name] = tuple(feeding)
            if not feeding:
                if not port.optional:
                    error(nid, DiagCode.MISSING_INPUT, f"input {port.name!r} ({port.label}) is not connected", port=f"{nid}.{port.name}")
                    ok = False
                continue
            rels = [cw.outputs[f] for f in feeding]
            if len(rels) == 1:
                rel = rels[0]
            else:
                union_sel, problem = _union(f"{nid}.{port.name}", nid, rels)
                if problem:
                    error(nid, DiagCode.UNION_MISMATCH, problem, port=f"{nid}.{port.name}", fix="reproject the feeds to one SRID first")
                    ok = False
                    continue
                rel = register(f"{nid}__in_{port.name}", nid, union_sel)
            if port.requires_geometry and rel.schema.geom is None:
                error(nid, DiagCode.NO_GEOMETRY, f"input {port.name!r} has no geometry", port=f"{nid}.{port.name}")
                ok = False
            in_rels[port.name] = rel
            cw.inputs[PortRef(nid, port.name)] = rel.schema
        if not ok:
            continue

        warnings: list[Diagnostic] = []
        ctx = NodeCtx(nid, params, policy, in_rels, upstream, sources, register, warnings)
        try:
            emit = t.compile(ctx)
        except CompileError as ce:
            diags.append(ce.diagnostic)
            errored.add(nid)
            continue
        except Exception as ex:  # a bug in a transformer must not take the whole compile down
            error(nid, DiagCode.INTERNAL, f"{t.kind} failed to compile: {type(ex).__name__}: {ex}")
            continue
        diags.extend(warnings)
        if isinstance(emit, WriteSpec):
            cw.writes[nid] = emit
        else:
            for port in cw.node_ports[nid]:
                sel = emit.get(port)
                if sel is None:
                    error(nid, DiagCode.INTERNAL, f"{t.kind} returned nothing for output {port!r}")
                    break
                try:
                    cw.outputs[PortRef(nid, port)] = register(f"{nid}__{port}", nid, sel)
                except CompileError as ce:
                    diags.append(ce.diagnostic)
                    errored.add(nid)
                    break
        try:
            cw.summaries[nid] = t.describe(params)
        except Exception:
            cw.summaries[nid] = t.label
    return cw
