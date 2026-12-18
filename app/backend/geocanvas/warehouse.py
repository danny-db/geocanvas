"""Statement Execution as the signed-in user, plus the run wire types.

Every request is short: targets are submitted concurrently with a 10 s wait, and anything
slower comes back Pending with an opaque resume token that the browser polls with. The
warehouse holds running statements, not this process, so an app restart loses nothing.
"""
from __future__ import annotations

import base64
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Annotated, Any, Literal, Mapping, Sequence, Union

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import Disposition, ExecuteStatementRequestOnWaitTimeout, Format, StatementState
from pydantic import Field, JsonValue

from .compiler import Column, Geometry, PortColumn, Schema, parse_type_text
from .compiler.statements import Statement
from .domain import Doc, NodeId, PortKey

WAIT_SECONDS = 10
MAX_TARGETS = 8


# ---- Wire types


class DescribeTarget(Doc):
    kind: Literal["describe"] = "describe"
    port: PortKey


class PreviewTarget(Doc):
    kind: Literal["preview"] = "preview"
    port: PortKey
    limit: int = Field(500, ge=1, le=5000)


class CountTarget(Doc):
    kind: Literal["count"] = "count"
    port: PortKey


class WriteTarget(Doc):
    kind: Literal["write"] = "write"
    node: NodeId


Target = Annotated[Union[DescribeTarget, PreviewTarget, CountTarget, WriteTarget], Field(discriminator="kind")]


class GeometrySummary(Doc):
    types: dict[str, int]
    srid: int | None
    bbox: tuple[float, float, float, float] | None
    """In EPSG:4326, from the preview's GeoJSON."""
    null_or_empty: int


class DescribeResult(Doc):
    kind: Literal["describe"] = "describe"
    port: PortKey
    columns: tuple[PortColumn, ...]


class PreviewResult(Doc):
    kind: Literal["preview"] = "preview"
    port: PortKey
    columns: tuple[PortColumn, ...]
    rows: list[list[JsonValue]]
    features: dict[str, Any]
    """GeoJSON FeatureCollection in EPSG:4326. Feature id is the row index."""
    more: bool
    geometry: GeometrySummary | None
    elapsed_ms: int


class CountResult(Doc):
    kind: Literal["count"] = "count"
    port: PortKey
    count: int
    elapsed_ms: int


class WriteResult(Doc):
    kind: Literal["write"] = "write"
    node: NodeId
    table: str
    mode: str
    elapsed_ms: int


ExecResult = Annotated[Union[DescribeResult, PreviewResult, CountResult, WriteResult], Field(discriminator="kind")]


class ExecError(Doc):
    code: str | None = None
    """Warehouse error class such as ST_DIFFERENT_SRID_VALUES, or a diagnostic code."""
    message: str
    node: str | None = None
    port: str | None = None
    hint: str | None = None


class Done(Doc):
    state: Literal["done"] = "done"
    result: ExecResult


class Pending(Doc):
    state: Literal["pending"] = "pending"
    statement_id: str
    resume: str
    """Opaque continuation the browser echoes back to poll. The server keeps nothing."""


class Failed(Doc):
    state: Literal["failed"] = "failed"
    error: ExecError


Ticket = Annotated[Union[Done, Pending, Failed], Field(discriminator="state")]


class PollItem(Doc):
    statement_id: str
    resume: str


# ---- Errors


ERROR_HINTS: Mapping[str, str] = {
    "ST_DIFFERENT_SRID_VALUES": "the two geometries use different SRIDs; insert a reproject node so both sides share one SRID",
    "ST_INVALID_CRS_TRANSFORMATION_ERROR": "the geometry has SRID 0 (unknown); add a set_crs node before reprojecting",
    "ST_INVALID_SRID_VALUE": "that SRID is not supported; use an EPSG code such as 4326, 7855 or 3111",
    "DATATYPE_MISMATCH": "a function got the wrong type; GEOGRAPHY values only work with area, length and perimeter",
    "UNRESOLVED_COLUMN": "an attribute name is wrong; check the input's attribute list",
    "H3_UNDEFINED_GRID_DISTANCE": "H3 cells at different resolutions have no grid distance; use one resolution",
    "WKT_PARSE_ERROR": "a WKT value could not be parsed; read WKT with geometry mode wkt so bad rows go to rejected",
    "TABLE_OR_VIEW_NOT_FOUND": "the table does not exist or you cannot read it",
    "TABLE_OR_VIEW_ALREADY_EXISTS": "the table already exists; use mode replace or append",
    "PERMISSION_DENIED": "your Unity Catalog grants do not allow this",
    "INSUFFICIENT_PERMISSIONS": "your Unity Catalog grants do not allow this",
    "DIVIDE_BY_ZERO": "an expression divided by zero; guard it with NULLIF(x, 0)",
    "CAST_INVALID_INPUT": "a value could not be cast; use try_cast",
}
_ERROR_CLASS = re.compile(r"\[([A-Z0-9_]+)(?:\.[A-Z0-9_]+)?\]")


def explain_error(message: str, subject: str | None = None) -> ExecError:
    m = _ERROR_CLASS.search(message or "")
    code = m.group(1) if m else None
    port = subject if subject and "." in subject else None
    node = subject.split(".")[0] if subject else None
    first = (message or "statement failed").strip().splitlines()[0][:600]
    return ExecError(code=code, message=first, node=node, port=port, hint=ERROR_HINTS.get(code or ""))


# ---- Decoding


def _decode(value: str | None, type_name: str) -> JsonValue:
    if value is None:
        return None
    t = type_name.upper()
    try:
        if t in ("INT", "LONG", "SHORT", "BYTE", "BIGINT", "SMALLINT", "TINYINT"):
            n = int(value)
            return n if abs(n) < 2**53 else value  # keep big ids (H3 cells) exact as strings
        if t in ("DOUBLE", "FLOAT", "DECIMAL"):
            return float(value)
        if t == "BOOLEAN":
            return value.lower() == "true"
    except ValueError:
        return value
    return value


def _walk_coords(coords: Any, acc: list[float]) -> None:
    if isinstance(coords, (list, tuple)):
        if coords and isinstance(coords[0], (int, float)):
            acc.extend(coords[:2])
        else:
            for c in coords:
                _walk_coords(c, acc)


def _bbox(geoms: Sequence[dict]) -> tuple[float, float, float, float] | None:
    xs: list[float] = []
    ys: list[float] = []
    for g in geoms:
        flat: list[float] = []
        stack = [g]
        while stack:
            cur = stack.pop()
            if cur.get("type") == "GeometryCollection":
                stack.extend(cur.get("geometries", []))
            else:
                _walk_coords(cur.get("coordinates"), flat)
        xs.extend(flat[0::2])
        ys.extend(flat[1::2])
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


@dataclass(frozen=True)
class _Ctx:
    kind: str
    subject: str
    limit: int = 0
    table: str = ""
    mode: str = ""
    started: float = 0.0

    def token(self) -> str:
        return base64.urlsafe_b64encode(json.dumps(self.__dict__).encode()).decode()

    @staticmethod
    def parse(token: str) -> _Ctx:
        return _Ctx(**json.loads(base64.urlsafe_b64decode(token.encode())))


def decode_result(ctx: _Ctx, columns: Sequence[tuple[str, str, str]], data: Sequence[Sequence[str | None]], geom_srid: int | None) -> ExecResult:
    """columns are (name, type_name, type_text) from the manifest. JSON_ARRAY cells are all strings."""
    elapsed = int((time.time() - ctx.started) * 1000) if ctx.started else 0
    if ctx.kind == "count":
        return CountResult(port=ctx.subject, count=int(data[0][0]) if data else 0, elapsed_ms=elapsed)
    if ctx.kind == "write":
        return WriteResult(node=ctx.subject, table=ctx.table, mode=ctx.mode, elapsed_ms=elapsed)
    if ctx.kind == "describe":
        cols = []
        for row in data:
            name, type_text = row[0], (row[1] or "")
            if not name or name.startswith("#"):
                break
            g = parse_type_text(type_text)
            cols.append(PortColumn(name=name, srid=g.srid if isinstance(g, Geometry) else None, type=type_text))
        return DescribeResult(port=ctx.subject, columns=tuple(cols))

    names = [c[0] for c in columns]
    attr_idx = [i for i, n in enumerate(names) if not n.startswith("_gc_")]
    gtype_i = names.index("_gc_type") if "_gc_type" in names else None
    geo_i = names.index("_gc_geojson") if "_gc_geojson" in names else None
    rows_out: list[list[JsonValue]] = []
    features, geoms, types = [], [], {}
    null_or_empty = 0
    kept = data[: ctx.limit]
    for i, row in enumerate(kept):
        values = [_decode(row[j], columns[j][1]) for j in attr_idx]
        rows_out.append(values)
        if geo_i is not None:
            gt = row[gtype_i] if gtype_i is not None else None
            if gt:
                types[gt] = types.get(gt, 0) + 1
            raw = row[geo_i]
            geom = json.loads(raw) if raw else None
            if not geom or not geom.get("coordinates", geom.get("geometries")):
                null_or_empty += 1
            if geom:
                geoms.append(geom)
                features.append({"type": "Feature", "id": i, "geometry": geom,
                                 "properties": {names[j]: v for j, v in zip(attr_idx, values)}})
    summary = GeometrySummary(types=types, srid=geom_srid, bbox=_bbox(geoms), null_or_empty=null_or_empty) if geo_i is not None else None
    return PreviewResult(
        port=ctx.subject,
        columns=tuple(PortColumn(name=columns[j][0], type=columns[j][2] or columns[j][1].lower()) for j in attr_idx),
        rows=rows_out, features={"type": "FeatureCollection", "features": features},
        more=len(data) > ctx.limit, geometry=summary, elapsed_ms=elapsed,
    )


# ---- Client


class Warehouse:
    """One user's view of the SQL warehouse. Statements run with that user's token."""

    def __init__(self, client: WorkspaceClient, warehouse_id: str) -> None:
        self._w = client
        self._wid = warehouse_id

    def _execute(self, text: str, wait_s: int) -> Any:
        return self._w.statement_execution.execute_statement(
            statement=text, warehouse_id=self._wid, wait_timeout=f"{wait_s}s",
            on_wait_timeout=ExecuteStatementRequestOnWaitTimeout.CONTINUE,
            disposition=Disposition.INLINE, format=Format.JSON_ARRAY)

    def _settle(self, resp: Any, ctx: _Ctx, geom_srid: int | None) -> Ticket:
        state = resp.status.state if resp.status else None
        if state in (StatementState.PENDING, StatementState.RUNNING):
            return Pending(statement_id=resp.statement_id, resume=_Ctx(**{**ctx.__dict__}).token() + ":" + str(geom_srid or ""))
        if state != StatementState.SUCCEEDED:
            msg = resp.status.error.message if resp.status and resp.status.error else f"statement {state}"
            return Failed(error=explain_error(msg, ctx.subject))
        cols = [(c.name, (c.type_name.value if hasattr(c.type_name, "value") else str(c.type_name)), c.type_text or "")
                for c in (resp.manifest.schema.columns or [])] if resp.manifest and resp.manifest.schema else []
        data = list(resp.result.data_array or []) if resp.result else []
        chunk = resp.result.next_chunk_index if resp.result else None
        while chunk is not None:
            part = self._w.statement_execution.get_statement_result_chunk_n(resp.statement_id, chunk)
            data.extend(part.data_array or [])
            chunk = part.next_chunk_index
        try:
            return Done(result=decode_result(ctx, cols, data, geom_srid))
        except Exception as ex:  # a decode bug should surface as a readable failure
            return Failed(error=ExecError(code="DECODE", message=f"{type(ex).__name__}: {ex}", node=ctx.subject.split(".")[0]))

    def run(self, statements: Sequence[tuple[Statement, int, int | None, Mapping[str, str]]]) -> list[Ticket]:
        """(statement, preview limit, geometry srid, extra) per target, run concurrently."""
        def one(item: tuple[Statement, int, int | None, Mapping[str, str]]) -> Ticket:
            stmt, limit, srid, extra = item
            ctx = _Ctx(stmt.kind, stmt.subject, limit, extra.get("table", ""), extra.get("mode", ""), time.time())
            try:
                return self._settle(self._execute(stmt.text, 0 if stmt.kind == "write" else WAIT_SECONDS), ctx, srid)
            except Exception as ex:
                return Failed(error=explain_error(str(ex), stmt.subject))
        with ThreadPoolExecutor(max_workers=MAX_TARGETS) as pool:
            return list(pool.map(one, statements))

    def poll(self, items: Sequence[PollItem]) -> list[Ticket]:
        def one(item: PollItem) -> Ticket:
            token, _, srid = item.resume.rpartition(":")
            ctx = _Ctx.parse(token)
            try:
                return self._settle(self._w.statement_execution.get_statement(item.statement_id), ctx, int(srid) if srid else None)
            except Exception as ex:
                return Failed(error=explain_error(str(ex), ctx.subject))
        with ThreadPoolExecutor(max_workers=MAX_TARGETS) as pool:
            return list(pool.map(one, items))

    def cancel(self, statement_ids: Sequence[str]) -> None:
        for sid in statement_ids:
            try:
                self._w.statement_execution.cancel_execution(sid)
            except Exception:
                pass

    def rows(self, text: str, wait_s: int = 30, params: Mapping[str, str] | None = None) -> list[dict[str, JsonValue]]:
        """Small metadata queries (schemas, table search, saves), with named :parameters
        bound by the warehouse rather than spliced into the text. Raises on failure."""
        from databricks.sdk.service.sql import StatementParameterListItem
        resp = self._w.statement_execution.execute_statement(
            statement=text, warehouse_id=self._wid, wait_timeout=f"{wait_s}s",
            on_wait_timeout=ExecuteStatementRequestOnWaitTimeout.CONTINUE,
            disposition=Disposition.INLINE, format=Format.JSON_ARRAY,
            parameters=[StatementParameterListItem(name=k, value=v) for k, v in (params or {}).items()] or None)
        while resp.status.state in (StatementState.PENDING, StatementState.RUNNING):
            time.sleep(0.5)
            resp = self._w.statement_execution.get_statement(resp.statement_id)
        if resp.status.state != StatementState.SUCCEEDED:
            raise RuntimeError(resp.status.error.message if resp.status.error else str(resp.status.state))
        cols = [c.name for c in (resp.manifest.schema.columns or [])] if resp.manifest and resp.manifest.schema else []
        return [dict(zip(cols, r)) for r in (resp.result.data_array or [])] if resp.result else []


class SchemaResolver:
    """Source table schemas, cached for two minutes per (user, table)."""

    TTL = 120.0

    def __init__(self) -> None:
        self._cache: dict[tuple[str, str], tuple[float, Schema | None]] = {}

    def resolve(self, wh: Warehouse, user_key: str, tables: Sequence[str]) -> dict[str, Schema | None]:
        out: dict[str, Schema | None] = {}
        for table in dict.fromkeys(tables):
            key = (user_key, table.lower())
            hit = self._cache.get(key)
            if hit and time.time() - hit[0] < self.TTL:
                out[table] = hit[1]
                continue
            schema = self._describe(wh, table)
            self._cache[key] = (time.time(), schema)
            out[table] = schema
        return out

    @staticmethod
    def _describe(wh: Warehouse, table: str) -> Schema | None:
        from .compiler import Ident
        try:
            rows = wh.rows(f"DESCRIBE TABLE {Ident.table(table)}")
        except Exception:
            return None
        cols = []
        for r in rows:
            name, type_text = r.get("col_name"), (r.get("data_type") or "")
            if not name or name.startswith("#"):
                break
            g = parse_type_text(type_text)
            cols.append(Column(name, g if isinstance(g, Geometry) else None, type_text))
        try:
            return Schema(tuple(cols), stream=False)
        except ValueError:
            return None
