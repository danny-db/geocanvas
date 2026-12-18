from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from geocanvas.catalog.params import AttrRef, Params, Row, Widget
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.compiler import DiagCode, NodeCtx, Proj, Select, fn, geo, sql

AttributeName = Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,63}$")]


class Statistic(Row):
    attribute: AttrRef | None = Field(None, description="Attribute to summarise. Leave empty with count to count the merged features.")
    statistic: Literal["count", "sum", "avg", "min", "max"] = Field("count", description="How to combine the values in each group.")
    name: AttributeName | None = Field(None, description="Output attribute name. Defaults to <statistic>_<attribute>, or feature_count.")


class DissolveParams(Params):
    group_by: Annotated[list[AttrRef], Widget(from_input="in")] = Field(default_factory=list, description="Merge features that share these values. Leave empty to merge everything into one feature.")
    how: Literal["union", "collect"] = Field("union", description="union merges overlapping and touching shapes into one; collect keeps every part as a multi-part geometry.")
    statistics: list[Statistic] = Field(default_factory=list, description="Attribute summaries to carry onto each merged feature.")


def compile_dissolve(c: NodeCtx[DissolveParams]) -> dict[str, Select]:
    src = c.input("in")
    keys = c.attrs(c.params.group_by, on="in", param="group_by")
    if any(k.lower() == "geom" for k in keys):
        c.fail("group_by: cannot group by the geometry", code=DiagCode.BAD_PARAMS, param="group_by", fix="group by an attribute")
    aggregates = []
    for i, s in enumerate(c.params.statistics, start=1):
        if s.attribute is None:
            if s.statistic != "count":
                c.fail(f"statistics row {i}: {s.statistic} needs an attribute", code=DiagCode.BAD_PARAMS, param="statistics")
            aggregates.append(Proj(s.name or "feature_count", sql("count(*)")))
            continue
        attr = c.attr(s.attribute, on="in", param="statistics")
        if attr.lower() == "geom":
            c.fail(f"statistics row {i}: pick an attribute, not the geometry", code=DiagCode.BAD_PARAMS, param="statistics")
        aggregates.append(Proj(s.name or f"{s.statistic}_{attr}", getattr(fn, s.statistic)(src.col(attr))))
    names = [n.lower() for n in (*keys, *(a.name for a in aggregates))]
    clash = next((n for n in names if names.count(n) > 1 or n == "geom" or n.startswith("_gc_")), None)
    if clash:
        c.fail(f"statistics: output name {clash!r} is used twice or reserved", code=DiagCode.BAD_PARAMS, param="statistics",
               fix="give each statistic a unique name that is not a group_by attribute")
    return {"out": geo.dissolve(src, keys, c.params.how, aggregates)}


def _describe(p: DissolveParams) -> str:
    text = f"Dissolve by {', '.join(p.group_by)}" if p.group_by else "Dissolve all"
    if p.how == "collect":
        text += " (keep parts)"
    if p.statistics:
        text += f", {len(p.statistics)} statistic{'s' if len(p.statistics) != 1 else ''}"
    return text


_UNIT_SQUARES = (
    "POLYGON((0 0, 1 0, 1 1, 0 1, 0 0))",
    "POLYGON((1 0, 2 0, 2 1, 1 1, 1 0))",
    "POLYGON((5 5, 6 5, 6 6, 5 6, 5 5))",
)

TRANSFORMER = Transformer(
    kind="dissolve",
    label="Dissolve",
    role=Role.TRANSFORMER,
    category=Category.GEOMETRY,
    summary="Merge features that share attribute values into one feature each, with optional counts, sums and averages.",
    docs=(
        "Groups the features by the **group by** attributes and merges each group's geometry. **union** melts shared edges "
        "and overlaps away, so two neighbouring parcels become one outline. **collect** keeps every part untouched inside a "
        "multi-part geometry, which is faster and keeps overlaps. With no group by attributes the whole input becomes one feature.\n\n"
        "Only the group by attributes and the statistics you add survive. A count with no attribute counts the merged features; "
        "a count of an attribute counts its non-empty values."
    ),
    inputs=(InPort("in", "Features", requires_geometry=True),),
    outputs=StaticPorts((OutPort("out", "Dissolved", "One feature per group.", primary=True),)),
    params=DissolveParams,
    compile=compile_dissolve,
    describe=_describe,
    keywords=("dissolver", "merge", "union", "aggregate", "group", "combine", "melt"),
    examples=(
        Example(
            title="Merge neighbouring squares by zone, counting them and summing population",
            params={"group_by": ["zone"], "statistics": [{"statistic": "count"}, {"attribute": "pop", "statistic": "sum", "name": "total_pop"}]},
            inputs={"in": Fixture.wkt(*_UNIT_SQUARES, zone=["A", "A", "B"], pop=[10, 20, 5])},
            expect={"out": Expect(
                count=2, columns=("zone", "feature_count", "total_pop"),
                rows=({"zone": "A", "feature_count": 2, "total_pop": 30}, {"zone": "B", "feature_count": 1, "total_pop": 5}),
                holds="ST_GeometryType(geom) = 'ST_Polygon' AND ST_SRID(geom) = 4326 AND ST_Area(geom) = CASE zone WHEN 'A' THEN 2 ELSE 1 END",
            )},
        ),
        Example(
            title="Collect every point into one multi-point with an average",
            params={"how": "collect", "statistics": [{"attribute": "v", "statistic": "avg"}, {"attribute": "v", "statistic": "max"}]},
            inputs={"in": Fixture.wkt("POINT(144.96 -37.81)", "POINT(144.97 -37.82)", "POINT(144.96 -37.81)", v=[1, 2, 6])},
            expect={"out": Expect(count=1, columns=("avg_v", "max_v"), rows=({"avg_v": 3.0, "max_v": 6},),
                                  holds="ST_GeometryType(geom) = 'ST_MultiPoint' AND ST_NumGeometries(geom) = 3")},
        ),
    ),
)
