from __future__ import annotations

from typing import Callable, Literal

from pydantic import Field

from geocanvas.catalog.params import AttrRef, Params, Row
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.catalog.relational import AttrName, check_new_name
from geocanvas.compiler import DiagCode, FromRel, NodeCtx, Proj, Select, SqlExpr, fn, geo, sql

Statistic = Literal["count", "count_distinct", "sum", "avg", "min", "max", "stddev", "median"]

_AGGREGATE: dict[str, Callable[[SqlExpr], SqlExpr]] = {
    "count": fn.count,
    "count_distinct": lambda x: sql("count(DISTINCT {x})", x=x),
    "sum": fn.sum,
    "avg": fn.avg,
    "min": fn.min,
    "max": fn.max,
    "stddev": fn.stddev,
    "median": fn.median,
}


class Stat(Row):
    attribute: AttrRef | None = Field(None, description="The attribute to summarise. Leave empty with count to count features.")
    statistic: Statistic = Field("count", description="count and count_distinct ignore nulls; stddev is the sample standard deviation.")
    output: AttrName | None = Field(None, description="Name of the result. Defaults to the statistic and attribute, such as avg_speed.")


class SummaryStatisticsParams(Params):
    group_by: list[AttrRef] = Field(default_factory=list, description="One output row per combination of these values. Empty summarises the whole input.")
    statistics: list[Stat] = Field(min_length=1, description="One row per result attribute.")
    geometry: Literal["none", "union", "collect"] = Field("none", description="Drop the geometry, merge each group's geometries into one, or keep them as a collection.")


def compile_summary_statistics(c: NodeCtx[SummaryStatisticsParams]) -> dict[str, Select]:
    p = c.params
    src = c.input("in")
    keys = c.attrs(p.group_by, on="in", param="group_by")
    if any(k.lower() == "geom" for k in keys):
        c.fail("group_by: features cannot be grouped by geometry", code=DiagCode.BAD_PARAMS, param="group_by",
               fix="group by an attribute, or use remove_duplicates with the geom key to find identical geometries")
    taken = {k.lower(): k for k in keys}
    aggs: list[Proj] = []
    for s in p.statistics:
        if s.attribute is None:
            if s.statistic != "count":
                c.fail(f"statistics: {s.statistic} needs an attribute", code=DiagCode.BAD_PARAMS, param="statistics",
                       fix="pick an attribute, or use count to count features")
            expr, default = sql("count(*)"), "count"
        else:
            name = c.attr(s.attribute, on="in", param="statistics")
            if name.lower() == "geom":
                c.fail("statistics: summarise attributes, not the geometry", code=DiagCode.BAD_PARAMS, param="statistics",
                       fix="leave the attribute empty with count to count features, or set geometry to union or collect")
            expr, default = _AGGREGATE[s.statistic](src.col(name)), f"{s.statistic}_{name}"
        out = s.output or default
        check_new_name(c, out, param="statistics")
        if out.lower() in taken:
            c.fail(f"statistics: two results are named {out}", code=DiagCode.BAD_PARAMS, param="statistics",
                   fix=f"set a different output name for one of them, since {taken[out.lower()]} is already taken")
        taken[out.lower()] = out
        aggs.append(Proj(out, expr))
    if p.geometry == "none":
        projs = tuple(Proj(k, src.col(k)) for k in keys) + tuple(aggs)
        return {"out": Select(projs, FromRel(src), group_by=tuple(src.col(k) for k in keys))}
    if src.schema.geom is None:
        c.fail(f"geometry: the input has no geometry to {p.geometry}", code=DiagCode.NO_GEOMETRY, param="geometry", fix="set geometry to none")
    return {"out": geo.dissolve(src, keys, p.geometry, aggs)}


def _describe(p: SummaryStatisticsParams) -> str:
    parts = [s.statistic if s.attribute is None else f"{s.statistic} {s.attribute}" for s in p.statistics]
    text = ", ".join(parts) + (f" per {', '.join(p.group_by)}" if p.group_by else "")
    return text + (f", {p.geometry} geometry" if p.geometry != "none" else "")


TRANSFORMER = Transformer(
    kind="summary_statistics",
    label="Summary Statistics",
    role=Role.TRANSFORMER,
    category=Category.AGGREGATE,
    summary="Count, total, average and more, per group or for the whole input.",
    docs=(
        "Each row computes one statistic of one attribute, such as the average speed or the number of distinct LGAs. "
        "With group attributes you get one row per group, otherwise one row in total. The result has no geometry "
        "unless you ask to union or collect each group's geometries."
    ),
    inputs=(InPort("in", "Features"),),
    outputs=StaticPorts((OutPort("out", "Summary", "One row per group with the statistics.", primary=True),)),
    params=SummaryStatisticsParams,
    compile=compile_summary_statistics,
    describe=_describe,
    keywords=("aggregate", "group by", "count", "sum", "average", "mean", "median", "statistics", "totals", "pivot"),
    examples=(
        Example(
            title="Crash statistics per LGA, ignoring a null speed",
            params={"group_by": ["lga"], "statistics": [
                {"statistic": "count", "output": "crashes"},
                {"attribute": "speed", "statistic": "count"},
                {"attribute": "speed", "statistic": "avg"},
                {"attribute": "speed", "statistic": "median"},
                {"attribute": "speed", "statistic": "min"},
                {"attribute": "speed", "statistic": "max"},
                {"attribute": "speed", "statistic": "sum", "output": "total_speed"},
                {"attribute": "speed", "statistic": "stddev"},
                {"attribute": "severity", "statistic": "count_distinct", "output": "severities"},
            ]},
            inputs={"in": Fixture.wkt("POINT(144.96 -37.81)", "POINT(144.97 -37.82)", "POINT(144.98 -37.83)", "POINT(144.99 -37.84)",
                                      "POINT(145.00 -37.85)", lga=["Melbourne", "Melbourne", "Yarra", "Yarra", "Yarra"],
                                      speed=[40, 60, 80, 100, None], severity=["minor", "minor", "serious", "fatal", "minor"])},
            expect={"out": Expect(count=2, columns=("lga", "crashes", "count_speed", "avg_speed", "median_speed", "min_speed", "max_speed",
                                                    "total_speed", "stddev_speed", "severities"),
                                  rows=({"lga": "Melbourne", "crashes": 2, "count_speed": 2, "avg_speed": 50.0, "median_speed": 50.0, "min_speed": 40,
                                         "max_speed": 60, "total_speed": 100, "stddev_speed": 14.142135623730951, "severities": 1},
                                        {"lga": "Yarra", "crashes": 3, "count_speed": 2, "avg_speed": 90.0, "median_speed": 90.0, "min_speed": 80,
                                         "max_speed": 100, "total_speed": 180, "stddev_speed": 14.142135623730951, "severities": 3}))},
        ),
        Example(
            title="Two overlapping squares merged into one polygon with a total",
            params={"statistics": [{"attribute": "pop", "statistic": "sum", "output": "pop"}], "geometry": "union"},
            inputs={"in": Fixture.wkt("POLYGON((0 0, 2 0, 2 2, 0 2, 0 0))", "POLYGON((1 1, 3 1, 3 3, 1 3, 1 1))", pop=[100, 250])},
            expect={"out": Expect(count=1, columns=("pop",), holds="ST_GeometryType(geom) = 'ST_Polygon' AND abs(ST_Area(geom) - 7) < 1e-9",
                                  rows=({"pop": 350},))},
        ),
        Example(
            title="Points collected per group, keeping every part",
            params={"group_by": ["grp"], "statistics": [{"statistic": "count", "output": "n"}], "geometry": "collect"},
            inputs={"in": Fixture.wkt("POINT(144.96 -37.81)", "POINT(144.97 -37.82)", "POINT(144.98 -37.83)", grp=["a", "a", "b"])},
            expect={"out": Expect(count=2, columns=("grp", "n"), holds="ST_NumGeometries(geom) = n AND ST_SRID(geom) = 4326",
                                  rows=({"grp": "a", "n": 2}, {"grp": "b", "n": 1}))},
        ),
    ),
)
