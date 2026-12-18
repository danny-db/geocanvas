from __future__ import annotations

from pydantic import Field

from geocanvas.catalog.params import Expr, Params, SourceTable
from geocanvas.catalog.shared import GeometrySource, detect_geometry
from geocanvas.catalog.spec import Category, Example, Expect, OutPort, Role, StaticPorts, Transformer
from geocanvas.compiler import DiagCode, FromRel, FromTable, Geometry, Ident, NodeCtx, Proj, Rel, Schema, Select, SqlExpr, lit, st
from geocanvas.compiler.expr import ExpressionError, validate_expression


class ReadTableParams(Params):
    table: SourceTable = Field(description="Unity Catalog table to read, as catalog.schema.table.")
    geometry: GeometrySource = Field(GeometrySource(), description="How to build the geometry. Auto detects a GEOMETRY column, then longitude and latitude, then WKT text.")
    columns: list[str] = Field(default_factory=list, description="Attributes to keep. Empty keeps them all.")
    filter: str | None = Field(None, description="Optional SQL condition on the table's own columns, applied while reading.")


def compile_read_table(c: NodeCtx[ReadTableParams]) -> dict[str, Select]:
    p = c.params
    schema = c.source(p.table, param="table")
    src = p.geometry if p.geometry.mode != "auto" else detect_geometry(schema)
    table_rel = Rel(Ident.table(p.table), schema)

    def column(name: str | None, what: str) -> str:
        if not name:
            c.fail(f"geometry.{what} is required for mode {src.mode}", code=DiagCode.BAD_PARAMS, param="geometry")
        col = schema.find(name)
        if col is None:
            c.fail(f"{p.table} has no column {name!r}", code=DiagCode.UNKNOWN_ATTRIBUTE, param="geometry",
                   fix=f"columns are: {', '.join(schema.names[:15])}")
        return col.name

    consumed: set[str] = set()
    geom_expr: SqlExpr | None = None
    srid: int | None = None
    if src.mode == "geometry":
        name = column(src.column, "column")
        col = schema.find(name)
        consumed.add(name.lower())
        kind = (col.type or "").lower()
        if kind.startswith("geography"):
            srid, geom_expr = 4326, st.geomfromwkb(st.asbinary(table_rel.col(name)), lit(4326))
        elif col.geometry is not None:
            srid, geom_expr = col.geometry.srid, table_rel.col(name)
        else:
            if src.srid is None:
                c.fail(f"{name} is GEOMETRY(ANY), so its coordinate system is unknown", code=DiagCode.SOURCE_NO_SRID, param="geometry",
                       fix="set geometry.srid to the column's SRID")
            srid, geom_expr = src.srid, st.setsrid(table_rel.col(name), lit(src.srid))
    elif src.mode == "lonlat":
        lon, lat = column(src.lon, "lon"), column(src.lat, "lat")
        srid = src.srid or 4326
        geom_expr = st.point(table_rel.col(lon), table_rel.col(lat), lit(srid))
    elif src.mode == "wkt":
        name = column(src.column, "column")
        consumed.add(name.lower())
        srid = src.srid or 4326
        geom_expr = st.setsrid(SqlExpr(f"try_to_geometry({table_rel.col(name)})"), lit(srid))

    keep = [schema.find(n) for n in p.columns] if p.columns else list(schema.columns)
    missing = [n for n, col in zip(p.columns, keep) if col is None]
    if missing:
        c.fail(f"{p.table} has no column {missing[0]!r}", code=DiagCode.UNKNOWN_ATTRIBUTE, param="columns",
               fix=f"columns are: {', '.join(schema.names[:15])}")
    projs = []
    for col in keep:
        is_geo = col.geometry is not None or (col.type or "").lower().startswith(("geometry", "geography"))
        if col.name.lower() in consumed or is_geo:
            continue  # the active geometry is `geom`; other geometry columns would make the stream ambiguous
        projs.append(Proj("geom_src" if col.name.lower() == "geom" else col.name, table_rel.col(col.name)))
    if geom_expr is not None:
        projs.append(Proj("geom", geom_expr, Geometry(srid)))

    where = None
    if p.filter:
        try:
            where = validate_expression(p.filter, table_rel).sql
        except ExpressionError as e:
            c.fail(f"filter: {e}", code=DiagCode(e.code), param="filter",
                   fix=f"did you mean {', '.join(e.suggestions)}?" if e.suggestions else None)
    read = c.stage("src", Select(tuple(projs), FromTable(Ident.table(p.table)), where=where))
    if geom_expr is None:
        return {"out": Select.over(read), "rejected": Select.over(read).filter(SqlExpr("FALSE"))}
    return {
        "out": Select.over(read).filter(SqlExpr(f"{read.geom} IS NOT NULL")),
        "rejected": Select.over(read).filter(SqlExpr(f"{read.geom} IS NULL")),
    }


TRANSFORMER = Transformer(
    kind="read_table",
    label="Read Table",
    role=Role.READER,
    category=Category.SOURCES,
    summary="Read a Unity Catalog table as features, building the geometry from a GEOMETRY, coordinate or WKT column.",
    docs=(
        "Reads any table you can query. The geometry comes from a native GEOMETRY column, a longitude and latitude pair, "
        "or WKT text, and always carries its SRID. Rows whose geometry cannot be built go to **rejected** instead of failing the run."
    ),
    inputs=(),
    outputs=StaticPorts((
        OutPort("out", "Features", "Rows with a geometry.", primary=True),
        OutPort("rejected", "Rejected", "Rows whose geometry was null or could not be parsed."),
    )),
    params=ReadTableParams,
    compile=compile_read_table,
    describe=lambda p: p.table.split(".")[-1] + (f" where {p.filter}" if p.filter else ""),
    sources=lambda p: (p.table,),
    keywords=("reader", "source", "table", "input", "load"),
    examples=(
        Example(
            title="Melbourne localities (native GEOMETRY column)",
            params={"table": "danny_catalog.geocanvas.melbourne_localities"},
            expect={"out": Expect(count=22, columns=("locality",), holds="ST_GeometryType(geom) = 'ST_Polygon' AND ST_SRID(geom) = 4326"),
                    "rejected": Expect(count=0)},
        ),
        Example(
            title="Localities from WKT text",
            params={"table": "danny_catalog.geocanvas.melbourne_localities_wkt", "geometry": {"mode": "wkt", "column": "wkt", "srid": 4326}},
            expect={"out": Expect(count=22, columns=("locality",), holds="ST_SRID(geom) = 4326"), "rejected": Expect(count=0)},
        ),
        Example(
            title="Crashes in the City of Melbourne from longitude and latitude",
            params={"table": "danny_catalog.geocanvas.melbourne_crashes_lonlat", "geometry": {"mode": "lonlat", "lon": "LONGITUDE", "lat": "LATITUDE"},
                    "columns": ["ACCIDENT_NO", "SEVERITY"], "filter": "LGA_NAME = 'MELBOURNE'"},
            expect={"out": Expect(count=9822, columns=("ACCIDENT_NO", "SEVERITY"), holds="ST_GeometryType(geom) = 'ST_Point' AND ST_SRID(geom) = 4326")},
        ),
    ),
)
