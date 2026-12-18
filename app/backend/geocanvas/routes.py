"""Every /api route. Each handler resolves the caller, calls one domain function and
returns a domain model. Handlers are plain `def` because the SDK is synchronous; FastAPI
runs them in its thread pool."""
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field

from .catalog import get_catalog
from .catalog.shared import detect_geometry
from .catalog.spec import CatalogManifest
from .compiler import CompilePolicy, CompileResult, CompiledWorkflow, Ident, PortColumn, compile_workflow
from .compiler import statements as S
from .domain import Command, Doc, PortKey, PortRef, Workflow, WorkflowId
from .identity import UserContext, app_client, user_context
from .settings import load_settings
from .warehouse import MAX_TARGETS, ExecError, Failed, PollItem, SchemaResolver, Target, Ticket, Warehouse
from .workflows import SavedRevision, SaveConflict, SaveRequest, WorkflowStore

api = APIRouter(prefix="/api")
_resolver = SchemaResolver()


def _policy() -> CompilePolicy:
    s = load_settings()
    return CompilePolicy(write_schema=s.write_schema, reserved_tables=frozenset({s.workflows_table.lower()}),
                         preview_limit_max=s.preview_limit_max)


def _warehouse(user: UserContext) -> Warehouse:
    return Warehouse(user.client, load_settings().warehouse_id)


def compile_for(workflow: Workflow, user: UserContext, wh: Warehouse | None = None) -> CompiledWorkflow:
    """Resolve reader schemas as the user, then compile (pure)."""
    catalog = get_catalog()
    tables: list[str] = []
    for node in workflow.nodes.values():
        spec = catalog.get(node.kind)
        if spec is None:
            continue
        try:
            tables += list(spec.sources(spec.params.model_validate(node.params)))
        except Exception:
            pass
    schemas = _resolver.resolve(wh or _warehouse(user), user.key, tables) if tables else {}
    return compile_workflow(workflow, lambda name: schemas.get(name), catalog=catalog, policy=_policy())


# ---- Session and catalog


class Me(Doc):
    email: str | None
    sql_user: str | None
    """current_user() as the warehouse sees it, through the forwarded user token. Proves OBO."""
    warehouse_id: str
    write_schema: str
    workflows_table: str
    model: str
    queries_run_as: Literal["user"] = "user"


@api.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@api.get("/me")
def me(user: UserContext = Depends(user_context)) -> Me:
    s = load_settings()
    try:
        sql_user = str(_warehouse(user).rows("SELECT current_user() AS u")[0]["u"])
    except Exception:
        sql_user = None
    return Me(email=user.email, sql_user=sql_user, warehouse_id=s.warehouse_id, write_schema=".".join(s.write_schema),
              workflows_table=s.workflows_table, model=s.serving_endpoint)


@api.get("/catalog")
def catalog_manifest() -> CatalogManifest:
    return get_catalog().manifest()


# ---- Edit vocabulary


class CommandBatch(Doc):
    commands: tuple[Command, ...]


@api.post("/commands/validate")
def validate_commands(batch: CommandBatch) -> CommandBatch:
    """Parses a command batch. It also puts the edit vocabulary into OpenAPI, so the
    browser reducer's command types are generated from domain.py."""
    return batch


# ---- Compile


class CompileRequest(Doc):
    workflow: Workflow
    sql: Literal["none", "script"] | PortKey = "none"
    """"script" returns the export script; a port key returns that port's SQL."""


@api.post("/compile")
def compile_route(req: CompileRequest, user: UserContext = Depends(user_context)) -> CompileResult:
    cw = compile_for(req.workflow, user)
    text = None
    if req.sql == "script":
        text = S.export_script(cw)
    elif req.sql != "none":
        port = PortRef.parse(req.sql)
        text = S.port_sql(cw, port) if port in cw.outputs else None
    return cw.to_wire(get_catalog().manifest().version, sql=text)


# ---- Runs


class RunsRequest(Doc):
    workflow: Workflow
    targets: tuple[Target, ...] = Field(min_length=1, max_length=MAX_TARGETS)


class RunsResponse(Doc):
    tickets: tuple[Ticket, ...]


class PollRequest(Doc):
    items: tuple[PollItem, ...] = Field(min_length=1, max_length=MAX_TARGETS)


class CancelRequest(Doc):
    statement_ids: tuple[str, ...]


def _blocked(cw: CompiledWorkflow, node: str, port: str | None) -> Failed | None:
    d = cw.blocker(node)
    if d is None:
        return None
    return Failed(error=ExecError(code=d.code.value, message=d.message, node=d.node, port=port, hint=d.fix))


@api.post("/runs")
def runs(req: RunsRequest, user: UserContext = Depends(user_context)) -> RunsResponse:
    wh = _warehouse(user)
    cw = compile_for(req.workflow, user, wh)
    limit_max = load_settings().preview_limit_max
    tickets: list[Ticket | None] = [None] * len(req.targets)
    jobs: list[tuple[int, Any]] = []
    for i, t in enumerate(req.targets):
        if t.kind == "write":
            blocked = _blocked(cw, t.node, None)
            if blocked:
                tickets[i] = blocked
            elif t.node not in cw.writes:
                tickets[i] = Failed(error=ExecError(code="not_a_writer", message=f"{t.node} is not a writer node", node=t.node))
            else:
                spec = cw.writes[t.node]
                jobs.append((i, (S.write(cw, t.node), 0, None, {"table": spec.table_name, "mode": spec.mode})))
            continue
        port = PortRef.parse(t.port)
        blocked = _blocked(cw, port.node, t.port)
        if blocked:
            tickets[i] = blocked
            continue
        if port not in cw.outputs:
            tickets[i] = Failed(error=ExecError(code="unknown_port", message=f"{t.port} is not an output port", node=port.node, port=t.port))
            continue
        geom = cw.outputs[port].schema.geom
        srid = geom.srid if geom else None
        if t.kind == "preview":
            limit = min(t.limit, limit_max)
            jobs.append((i, (S.preview(cw, port, limit), limit, srid, {})))
        elif t.kind == "count":
            jobs.append((i, (S.count(cw, port), 0, srid, {})))
        else:
            jobs.append((i, (S.describe(cw, port), 0, srid, {})))
    for (i, _), ticket in zip(jobs, wh.run([job for _, job in jobs])):
        tickets[i] = ticket
    return RunsResponse(tickets=tuple(tickets))  # type: ignore[arg-type]


@api.post("/runs/poll")
def poll(req: PollRequest, user: UserContext = Depends(user_context)) -> RunsResponse:
    return RunsResponse(tickets=tuple(_warehouse(user).poll(req.items)))


@api.post("/runs/cancel")
def cancel(req: CancelRequest, user: UserContext = Depends(user_context)) -> dict[str, int]:
    _warehouse(user).cancel(req.statement_ids)
    return {"cancelled": len(req.statement_ids)}


# ---- Tables


class TableHit(Doc):
    table: str
    comment: str | None = None
    geometry: Literal["geometry", "lonlat", "wkt", "none"]
    """How read_table's auto mode would build geometry for it."""
    columns: tuple[PortColumn, ...]


class TableDetail(Doc):
    table: str
    geometry: Literal["geometry", "lonlat", "wkt", "none"]
    columns: tuple[PortColumn, ...]
    sample: tuple[dict[str, Any], ...]


@api.get("/tables/search")
def search_tables(q: str = Query("", max_length=100), user: UserContext = Depends(user_context)) -> list[TableHit]:
    from .compiler import Column, Geometry, Schema, parse_type_text
    s = load_settings()
    wh = _warehouse(user)
    catalogs = ", ".join(str(Ident.of(c)).replace("`", "'") for c in s.search_catalogs)
    rows = wh.rows(
        "SELECT c.table_catalog || '.' || c.table_schema || '.' || c.table_name AS full_name, "
        "max(t.comment) AS comment, collect_list(named_struct('n', c.column_name, 't', c.full_data_type, 'o', c.ordinal_position)) AS cols "
        "FROM system.information_schema.columns c JOIN system.information_schema.tables t "
        "ON c.table_catalog = t.table_catalog AND c.table_schema = t.table_schema AND c.table_name = t.table_name "
        f"WHERE c.table_catalog IN ({catalogs}) AND c.table_schema <> 'information_schema' "
        "AND (lower(c.table_name) LIKE :q OR lower(c.table_schema) LIKE :q OR lower(coalesce(t.comment, '')) LIKE :q) "
        "GROUP BY 1 ORDER BY (full_name LIKE '%.geocanvas.%') DESC, full_name LIMIT 25",
        params={"q": f"%{q.lower().strip()}%"},
    )
    import json
    hits = []
    for r in rows:
        cols = sorted(json.loads(r["cols"]), key=lambda c: int(c["o"]))
        columns = []
        for c in cols:
            g = parse_type_text(c["t"] or "")
            columns.append(Column(c["n"], g if isinstance(g, Geometry) else None, c["t"]))
        try:
            mode = detect_geometry(Schema(tuple(columns), stream=False)).mode
        except ValueError:
            mode = "none"
        hits.append(TableHit(table=r["full_name"], comment=r["comment"], geometry=mode if mode != "auto" else "none",
                             columns=tuple(PortColumn(name=c.name, srid=c.geometry.srid if c.geometry else None, type=c.type) for c in columns)))
    return hits


@api.get("/tables/detail")
def table_detail(table: str = Query(pattern=r"^[A-Za-z0-9_]+\.[A-Za-z0-9_]+\.[A-Za-z0-9_]+$"), user: UserContext = Depends(user_context)) -> TableDetail:
    wh = _warehouse(user)
    schema = _resolver.resolve(wh, user.key, [table]).get(table)
    if schema is None:
        raise HTTPException(404, f"{table} was not found or you cannot read it")
    rows = wh.rows(f"SELECT * FROM {Ident.table(table)} LIMIT 5")
    sample = tuple({k: (v[:120] + "..." if isinstance(v, str) and len(v) > 120 else v) for k, v in r.items()} for r in rows)
    mode = detect_geometry(schema).mode
    return TableDetail(table=table, geometry=mode if mode != "auto" else "none", sample=sample,
                       columns=tuple(PortColumn(name=c.name, srid=c.geometry.srid if c.geometry else None, type=c.type) for c in schema.columns))


# ---- Saved workflows


def _store(user: UserContext) -> WorkflowStore:
    return WorkflowStore(_warehouse(user), load_settings().workflows_table)


class LoadedWorkflow(Doc):
    workflow: Workflow
    rev: int


@api.get("/workflows")
def list_workflows(user: UserContext = Depends(user_context)) -> list[SavedRevision]:
    return _store(user).list()


@api.get("/workflows/{wf_id}")
def get_workflow(wf_id: WorkflowId, rev: int | None = None, user: UserContext = Depends(user_context)) -> LoadedWorkflow:
    found = _store(user).load(wf_id, rev)
    if found is None:
        raise HTTPException(404, "workflow not found")
    return LoadedWorkflow(workflow=found[0], rev=found[1])


@api.post("/workflows/{wf_id}/revisions")
def save_workflow(wf_id: WorkflowId, req: SaveRequest, user: UserContext = Depends(user_context)) -> SavedRevision:
    if req.workflow.id != wf_id:
        raise HTTPException(400, "workflow id does not match the URL")
    try:
        return _store(user).save(req, user.email)
    except SaveConflict as c:
        raise HTTPException(409, {"message": str(c), "head": c.head.model_dump()})
