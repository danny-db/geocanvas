from __future__ import annotations

import json

from pydantic import Field

from geocanvas.catalog.params import Params, SridParam
from geocanvas.catalog.shared import FeatureRow
from geocanvas.catalog.spec import Category, Example, Expect, OutPort, Role, StaticPorts, Transformer
from geocanvas.compiler import DiagCode, FromValues, Geometry, NodeCtx, Proj, Select, SqlExpr, lit, st


class CreateFeaturesParams(Params):
    features: list[FeatureRow] = Field(min_length=1, max_length=500, description="Features as WKT or GeoJSON geometry plus attributes.")
    srid: SridParam = Field(4326, description="SRID of WKT coordinates. GeoJSON is always 4326.")


def compile_create_features(c: NodeCtx[CreateFeaturesParams]) -> dict[str, Select]:
    p = c.params
    uses_geojson = any(f.geojson is not None for f in p.features)
    if uses_geojson and p.srid != 4326:
        c.fail("GeoJSON coordinates are always 4326", code=DiagCode.BAD_PARAMS, param="srid", fix="set srid to 4326 or use WKT")
    attr_names: list[str] = []
    for f in p.features:
        for k in f.attributes:
            if k.lower() not in {a.lower() for a in attr_names} and k.lower() != "geom":
                attr_names.append(k)
    rows = []
    for f in p.features:
        geo = f.wkt if f.wkt is not None else (f.geojson if isinstance(f.geojson, str) else json.dumps(f.geojson))
        rows.append(tuple(f.attributes.get(a) for a in attr_names) + (geo,))
    columns = tuple(attr_names) + ("_gc_geo",)
    raw = SqlExpr("t.`_gc_geo`")
    geom = st.geomfromgeojson(raw) if uses_geojson else st.setsrid(SqlExpr(f"try_to_geometry({raw})"), lit(p.srid))
    projs = tuple(Proj(a, SqlExpr(f"t.`{a}`")) for a in attr_names) + (Proj("geom", geom, Geometry(p.srid)),)
    return {"out": Select(projs, FromValues(columns, tuple(rows)))}


TRANSFORMER = Transformer(
    kind="create_features",
    label="Create Features",
    role=Role.READER,
    category=Category.SOURCES,
    summary="Type in a few features by hand, as WKT or GeoJSON with attributes.",
    docs="Useful for a study area, a test point, or a small lookup layer. Every row needs exactly one geometry.",
    inputs=(),
    outputs=StaticPorts((OutPort("out", "Features", "The typed-in features.", primary=True),)),
    params=CreateFeaturesParams,
    compile=compile_create_features,
    describe=lambda p: f"{len(p.features)} feature{'s' if len(p.features) != 1 else ''}",
    keywords=("manual", "wkt", "geojson", "point", "literal"),
    examples=(
        Example(
            title="Two points in Melbourne with names",
            params={"features": [{"wkt": "POINT(144.9631 -37.8136)", "attributes": {"name": "Flinders St"}},
                                 {"wkt": "POINT(144.9671 -37.8183)", "attributes": {"name": "Federation Sq"}}]},
            expect={"out": Expect(count=2, columns=("name",), holds="ST_SRID(geom) = 4326 AND ST_GeometryType(geom) = 'ST_Point'")},
        ),
        Example(
            title="A GeoJSON polygon",
            params={"features": [{"geojson": {"type": "Polygon", "coordinates": [[[144.95, -37.82], [144.98, -37.82], [144.98, -37.80], [144.95, -37.80], [144.95, -37.82]]]},
                                  "attributes": {"zone": "CBD"}}]},
            expect={"out": Expect(count=1, columns=("zone",), holds="ST_GeometryType(geom) = 'ST_Polygon'")},
        ),
    ),
)
