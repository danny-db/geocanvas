from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from geocanvas.catalog.params import AttrRef, Params, Widget
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.compiler import DiagCode, NodeCtx, Select, SqlExpr, geo, lit, st


class HullParams(Params):
    method: Literal["convex", "concave", "bbox"] = Field("convex", description="convex wraps the shape like a rubber band; concave shrink-wraps it; bbox is the bounding rectangle.")
    length_ratio: float = Field(0.3, ge=0, le=1, description="Concave only. 1 gives the convex hull; smaller values follow the shape more tightly.")
    group_by: Annotated[list[AttrRef], Widget(from_input="in")] = Field(default_factory=list, description="Build one hull around all features sharing these values.")
    group_all: bool = Field(False, description="Build one hull around every feature.")


def _hull(g: SqlExpr, p: HullParams) -> SqlExpr:
    if p.method == "concave":
        return st.concavehull(g, lit(p.length_ratio))
    return st.convexhull(g) if p.method == "convex" else st.envelope(g)


def compile_hull(c: NodeCtx[HullParams]) -> dict[str, Select]:
    src = c.input("in")
    if not c.params.group_by and not c.params.group_all:
        return {"out": Select.over(src).replace_geom(_hull(src.geom, c.params))}
    keys = c.attrs(c.params.group_by, on="in", param="group_by")
    if any(k.lower() == "geom" for k in keys):
        c.fail("group_by: cannot group by the geometry", code=DiagCode.BAD_PARAMS, param="group_by", fix="group by an attribute")
    grouped = c.stage("grouped", geo.dissolve(src, keys, "collect"))
    return {"out": Select.over(grouped).replace_geom(_hull(grouped.geom, c.params))}


def _describe(p: HullParams) -> str:
    text = {"convex": "Convex hull", "concave": f"Concave hull ({p.length_ratio:g})", "bbox": "Bounding box"}[p.method]
    if p.group_by:
        return f"{text} by {', '.join(p.group_by)}"
    return text + (" of all" if p.group_all else "")


_CORNERS = ("POINT(0 0)", "POINT(10 0)", "POINT(10 10)", "POINT(0 10)", "POINT(5 1)")

TRANSFORMER = Transformer(
    kind="hull",
    label="Hull",
    role=Role.TRANSFORMER,
    category=Category.GEOMETRY,
    summary="Wrap each feature, or each group of features, in a convex hull, concave hull or bounding box.",
    docs=(
        "Draws an outline around geometry: the extent of a crash cluster, a service area around depots, or the footprint "
        "of a set of parcels.\n\n"
        "- **convex**: the smallest shape with no dents that holds everything.\n"
        "- **concave**: follows the shape inward. The length ratio runs from 1 (the convex hull) down to 0 (tightest).\n"
        "- **bbox**: the bounding rectangle in the data's own coordinates.\n\n"
        "Without grouping each feature gets its own hull, so a single point stays a point. Group by attributes, or turn on "
        "group all, to hull many features together; then only the group by attributes are kept."
    ),
    inputs=(InPort("in", "Features", requires_geometry=True),),
    outputs=StaticPorts((OutPort("out", "Hulls", "One hull per feature, or per group.", primary=True),)),
    params=HullParams,
    compile=compile_hull,
    describe=_describe,
    keywords=("hull replacer", "convex hull", "concave hull", "bounding box", "envelope", "extent", "outline", "footprint"),
    examples=(
        Example(
            title="Convex hull of one multi-point feature is the 10 by 10 square",
            params={"method": "convex"},
            inputs={"in": Fixture.wkt("MULTIPOINT((0 0), (10 0), (10 10), (0 10), (5 1))", name=["pts"])},
            expect={"out": Expect(count=1, columns=("name",), holds="ST_GeometryType(geom) = 'ST_Polygon' AND ST_Area(geom) = 100")},
        ),
        Example(
            title="Concave hull per group dents inward to reach the inner point",
            params={"method": "concave", "length_ratio": 0, "group_by": ["grp"]},
            inputs={"in": Fixture.wkt(*_CORNERS, "POINT(20 0)", "POINT(21 0)", "POINT(20 1)", grp=["a"] * 5 + ["b"] * 3)},
            expect={"out": Expect(
                count=2, columns=("grp",),
                holds="ST_GeometryType(geom) = 'ST_Polygon' AND ST_SRID(geom) = 4326 AND CASE grp "
                      "WHEN 'a' THEN ST_Area(geom) < 100 AND ST_Covers(geom, ST_GeomFromWKT('MULTIPOINT((0 0), (10 0), (10 10), (0 10), (5 1))', 4326)) "
                      "ELSE ST_Area(geom) = 0.5 END",
            )},
        ),
        Example(
            title="Bounding box around every point",
            params={"method": "bbox", "group_all": True},
            inputs={"in": Fixture.wkt("POINT(1 1)", "POINT(4 2)", "POINT(2 5)", name=["a", "b", "c"])},
            expect={"out": Expect(count=1, columns=(),
                                  holds="ST_Area(geom) = 12 AND ST_XMin(geom) = 1 AND ST_XMax(geom) = 4 AND ST_YMin(geom) = 1 AND ST_YMax(geom) = 5")},
        ),
    ),
)
