from __future__ import annotations

from geocanvas.catalog.params import Params
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.compiler import FromRel, Geometry, NodeCtx, Proj, Select, sql, st


class ExplodePartsParams(Params):
    pass


def compile_explode_parts(c: NodeCtx[ExplodePartsParams]) -> dict[str, Select]:
    src = c.input("in")
    # Proj names one column, so the part number rides with the part in a struct instead of posexplode's two columns.
    part = sql("explode(transform({parts}, (g, i) -> named_struct('part_index', i + 1, 'geom', g)))", parts=st.dump(src.geom))
    parts = c.stage("parts", Select(src.attribute_projs(drop=("part_index",)) + (Proj("_gc_part", part),), FromRel(src)))
    p = parts.col("_gc_part")
    return {"out": Select(
        parts.attribute_projs(drop=("_gc_part",)) + (
            Proj("part_index", sql("{p}.part_index", p=p)),
            Proj("geom", sql("{p}.geom", p=p), Geometry(src.srid)),
        ),
        FromRel(parts),
    )}


TRANSFORMER = Transformer(
    kind="explode_parts",
    label="Explode Parts",
    role=Role.TRANSFORMER,
    category=Category.GEOMETRY,
    summary="Split multi-part geometries into one feature per part, numbering the parts from 1.",
    docs=(
        "A multi-polygon of islands becomes one feature per island, and a multi-point becomes single points. Each output "
        "feature keeps all the attributes of its source and gains **part_index**, its position in the original geometry "
        "starting at 1. Nested collections are flattened all the way down.\n\n"
        "Single-part geometries pass through as one feature with part_index 1. A feature with no geometry, or an empty "
        "one, has no parts and produces no output."
    ),
    inputs=(InPort("in", "Features", requires_geometry=True),),
    outputs=StaticPorts((OutPort("out", "Parts", "One feature per part.", primary=True),)),
    params=ExplodePartsParams,
    compile=compile_explode_parts,
    describe=lambda p: "One feature per part",
    keywords=("deaggregator", "explode", "split", "multipart", "single part", "dump", "ungroup"),
    examples=(
        Example(
            title="A two-part multi-polygon gives two features; a single polygon gives one",
            params={},
            inputs={"in": Fixture.wkt(
                "MULTIPOLYGON(((0 0, 1 0, 1 1, 0 1, 0 0)), ((5 5, 7 5, 7 7, 5 7, 5 5)))",
                "POLYGON((10 10, 11 10, 11 11, 10 10))",
                name=["islands", "single"],
            )},
            expect={"out": Expect(
                count=3, columns=("name", "part_index"),
                rows=({"name": "islands", "part_index": 1}, {"name": "islands", "part_index": 2}, {"name": "single", "part_index": 1}),
                holds="ST_GeometryType(geom) = 'ST_Polygon' AND ST_SRID(geom) = 4326 AND ST_Area(geom) = CASE "
                      "WHEN name = 'single' THEN 0.5 WHEN part_index = 1 THEN 1 ELSE 4 END",
            )},
        ),
        Example(
            title="Points nested in a collection are flattened",
            params={},
            inputs={"in": Fixture.wkt("GEOMETRYCOLLECTION(POINT(1 1), MULTIPOINT((2 2), (3 3)))", name=["mixed"])},
            expect={"out": Expect(count=3, columns=("name", "part_index"),
                                  holds="ST_GeometryType(geom) = 'ST_Point' AND ST_X(geom) = part_index")},
        ),
    ),
)
