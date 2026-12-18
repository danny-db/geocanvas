from __future__ import annotations

from geocanvas.catalog.params import Params
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.compiler import NodeCtx, Select, SqlExpr, lit, sql, st

_FAMILIES = {
    "points": ("ST_Point", "ST_MultiPoint"),
    "lines": ("ST_LineString", "ST_MultiLineString"),
    "polygons": ("ST_Polygon", "ST_MultiPolygon"),
}


class SplitByGeometryTypeParams(Params):
    pass


def _types(names: tuple[str, ...]) -> SqlExpr:
    return SqlExpr(", ".join(str(lit(n)) for n in names))


def compile_split_by_geometry_type(c: NodeCtx[SplitByGeometryTypeParams]) -> dict[str, Select]:
    src = c.input("in")
    kind, has_shape = st.geometrytype(src.geom), sql("NOT {e}", e=st.isempty(src.geom))
    out = {port: Select.over(src).filter(sql("{s} AND {k} IN ({ts})", s=has_shape, k=kind, ts=_types(ts))) for port, ts in _FAMILIES.items()}
    every = tuple(t for ts in _FAMILIES.values() for t in ts)
    out["collections"] = Select.over(src).filter(sql("{s} AND {k} NOT IN ({ts})", s=has_shape, k=kind, ts=_types(every)))
    out["empty"] = Select.over(src).filter(sql("{g} IS NULL OR {e}", g=src.geom, e=st.isempty(src.geom)))
    return out


TRANSFORMER = Transformer(
    kind="split_by_geometry_type",
    label="Split by Geometry Type",
    role=Role.TRANSFORMER,
    category=Category.FILTERS,
    summary="Send points, lines, polygons, collections and empty geometries to separate outputs.",
    docs=(
        "Mixed layers often need different handling per shape, such as buffering points but measuring polygons. "
        "Multi-part geometries go with their single-part kind, and mixed geometry collections go to **collections**. "
        "Null and empty geometries go to **empty**, so every feature leaves by exactly one port."
    ),
    inputs=(InPort("in", "Features", requires_geometry=True),),
    outputs=StaticPorts((
        OutPort("points", "Points", "Points and multi-points.", primary=True),
        OutPort("lines", "Lines", "Lines and multi-lines."),
        OutPort("polygons", "Polygons", "Polygons and multi-polygons."),
        OutPort("collections", "Collections", "Geometry collections."),
        OutPort("empty", "Empty", "Null or empty geometries."),
    )),
    params=SplitByGeometryTypeParams,
    compile=compile_split_by_geometry_type,
    describe=lambda p: "Points, lines, polygons, collections, empty",
    keywords=("geometry type", "shape type", "points", "lines", "polygons", "mixed", "multipart", "empty"),
    examples=(
        Example(
            title="One of each kind, with multi-parts joining their single kind",
            params={},
            inputs={"in": Fixture.wkt(
                "POINT(144.96 -37.81)", "MULTIPOINT((144.96 -37.81), (144.97 -37.82))",
                "LINESTRING(144.96 -37.81, 144.97 -37.82)", "MULTILINESTRING((144.96 -37.81, 144.97 -37.82), (144.98 -37.83, 144.99 -37.84))",
                "POLYGON((144.95 -37.82, 144.98 -37.82, 144.98 -37.80, 144.95 -37.82))",
                "MULTIPOLYGON(((144.95 -37.82, 144.98 -37.82, 144.98 -37.80, 144.95 -37.82)))",
                "GEOMETRYCOLLECTION(POINT(144.96 -37.81), LINESTRING(144.96 -37.81, 144.97 -37.82))",
                "POINT EMPTY", "not a geometry",
                id=[1, 2, 3, 4, 5, 6, 7, 8, 9])},
            expect={"points": Expect(count=2, columns=("id",), holds="id IN (1, 2)"),
                    "lines": Expect(count=2, holds="id IN (3, 4) AND ST_Dimension(geom) = 1"),
                    "polygons": Expect(count=2, holds="id IN (5, 6) AND ST_Dimension(geom) = 2"),
                    "collections": Expect(count=1, holds="id = 7"),
                    "empty": Expect(count=2, holds="id IN (8, 9)")},
        ),
    ),
)
