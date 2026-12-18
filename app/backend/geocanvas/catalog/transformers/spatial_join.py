from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Optional

from pydantic import Field, ValidationInfo, field_validator

from geocanvas.catalog.params import Params
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.catalog.spatial import exists, right_attributes
from geocanvas.compiler import FromRel, Geometry, JoinOf, Length, NodeCtx, Proj, Rel, Select, SqlExpr, fn, geo, lit, sql, st
from geocanvas.catalog.spatial import RID, MG, INTERNAL, Predicate, LocationTest, Match, match


"""Each name but within_distance is the ST_ function of the same name, read as `left <predicate> right`."""


class SpatialJoinParams(LocationTest):
    mode: Literal["attach", "count"] = Field("attach", description="Attach gives one row per matching pair with the right attributes. Count gives every left row once, with match_count.")


def compile_spatial_join(c: NodeCtx[SpatialJoinParams]) -> dict[str, Select]:
    p = c.params
    m = match(c, "left", "right", p.predicate, p.distance)
    if p.mode == "attach":
        return {"joined": m.attached("right_"), "unjoined": m.left_rows(m.pairs(c), matched=False)}
    counts = m.pairs(c, Proj("match_count", sql("COUNT(*)")))
    joined = Select(m.left.passthrough(drop=INTERNAL), JoinOf(m.left, counts, "left", m.same_row(counts)))
    return {"joined": joined.with_column("match_count", fn.coalesce(counts.col("match_count"), lit(0))),
            "unjoined": m.left_rows(counts, matched=False)}


def describe_spatial_join(p: SpatialJoinParams) -> str:
    return f"{'Count' if p.mode == 'count' else 'Attach'} where left {p.phrase()} right"


_SQUARES = Fixture.wkt(
    "POLYGON((144.95 -37.82, 144.96 -37.82, 144.96 -37.81, 144.95 -37.81, 144.95 -37.82))",
    "POLYGON((144.95 -37.82, 144.96 -37.82, 144.96 -37.81, 144.95 -37.81, 144.95 -37.82))",
    "POLYGON((144.97 -37.82, 144.98 -37.82, 144.98 -37.81, 144.97 -37.81, 144.97 -37.82))",
    "POLYGON((144.99 -37.82, 145.00 -37.82, 145.00 -37.81, 144.99 -37.81, 144.99 -37.82))",
    name=["A", "A", "B", "C"],
)
_POINTS = Fixture.wkt("POINT(144.952 -37.815)", "POINT(144.958 -37.812)", "POINT(144.975 -37.815)", "POINT(144.985 -37.815)",
                      name=["p1", "p2", "p3", "p4"], kind=["cafe", "bar", "cafe", "bar"])
_ORIGIN = Fixture.wkt("POINT(144.9631 -37.8136)", name=["origin"])
# 0.0006 and 0.0015 degrees of longitude here are about 52.8 m and 131.9 m; 0.0045 degrees of latitude is about 499 m.
_AROUND = Fixture.wkt("POINT(144.9637 -37.8136)", "POINT(144.9646 -37.8136)", "POINT(144.9631 -37.8091)", name=["near", "mid", "far"])
_FITZROY = "POLYGON((144.97574574099838 -37.792900176995694,144.98515186999703 -37.7938852359969,144.98255889199942 -37.80890849500199,144.97319408499803 -37.80790968400437,144.97574574099838 -37.792900176995694))"
_COLLINGWOOD = ("POLYGON((144.98515186999703 -37.7938852359969,144.99006504499485 -37.79438522800216,144.99199262199497 -37.79508391199901,"
                "144.9937579039965 -37.79528626699814,144.99133655200245 -37.809843818996974,144.98255889199942 -37.80890849500199,144.98515186999703 -37.7938852359969))")

TRANSFORMER = Transformer(
    kind="spatial_join",
    label="Spatial Join",
    role=Role.TRANSFORMER,
    category=Category.JOINS,
    summary="Attach the attributes of right features that pass a spatial test, or count them, for every left feature.",
    docs=(
        "Pairs left and right features by where they are rather than by a key. Read the test as *left predicate right*: "
        "with **contains**, a suburb on the left contains a crash on the right. **within_distance** measures in metres on any "
        "coordinate system, or in the data's own units when the distance is native.\n\n"
        "- **attach** gives one row per matching pair: the left attributes, then the right ones, with a `right_` prefix on any "
        "name already used. The left geometry is kept.\n"
        "- **count** gives every left feature exactly once with `match_count`, including those with none.\n\n"
        "**unjoined** holds the left features that matched nothing. Point-in-polygon on 187,921 crashes and 522 SA2s takes a few seconds."
    ),
    inputs=(InPort("left", "Left", requires_geometry=True), InPort("right", "Right", requires_geometry=True)),
    outputs=StaticPorts((
        OutPort("joined", "Joined", "Matching pairs (attach), or every left feature with match_count (count).", primary=True),
        OutPort("unjoined", "Unjoined", "Left features that matched no right feature."),
    )),
    params=SpatialJoinParams,
    compile=compile_spatial_join,
    describe=describe_spatial_join,
    keywords=("point in polygon", "overlay", "intersect", "contains", "count points", "relate", "within distance", "tag", "enrich"),
    examples=(
        Example(
            title="Attach the points inside each square",
            params={"predicate": "contains"},
            inputs={"left": _SQUARES, "right": _POINTS},
            expect={
                "joined": Expect(count=5, columns=("name", "right_name", "kind"), holds="ST_GeometryType(geom) = 'ST_Polygon'",
                                 rows=({"name": "A", "right_name": "p1", "kind": "cafe"}, {"name": "A", "right_name": "p2"},
                                       {"name": "B", "right_name": "p3"})),
                "unjoined": Expect(count=1, columns=("name",), rows=({"name": "C"},)),
            },
        ),
        Example(
            title="Count the points in each square, with a repeated square kept apart",
            params={"predicate": "intersects", "mode": "count"},
            inputs={"left": _SQUARES, "right": _POINTS},
            expect={
                "joined": Expect(count=4, columns=("name", "match_count"),
                                 holds="(name = 'A' AND match_count = 2) OR (name = 'B' AND match_count = 1) OR (name = 'C' AND match_count = 0)"),
                "unjoined": Expect(count=1, rows=({"name": "C"},)),
            },
        ),
        Example(
            title="Count points within 100 m, measured in metres on longitude and latitude",
            params={"predicate": "within_distance", "distance": "100 m", "mode": "count"},
            inputs={"left": _ORIGIN, "right": _AROUND},
            expect={"joined": Expect(count=1, columns=("name", "match_count"), rows=({"name": "origin", "match_count": 1},)),
                    "unjoined": Expect(count=0)},
        ),
        Example(
            title="Real Fitzroy and Collingwood boundaries counting real crashes from vic_road_crashes",
            params={"predicate": "contains", "mode": "count"},
            inputs={
                "left": Fixture.wkt(_FITZROY, _COLLINGWOOD, locality=["FITZROY", "COLLINGWOOD"]),
                "right": Fixture.wkt("POINT(144.98357 -37.798885)", "POINT(144.97787 -37.798275)", "POINT(144.98323 -37.804977)",
                                     "POINT(144.98897 -37.799442)", "POINT(144.99171 -37.80752)", "POINT(144.97134 -37.79258)",
                                     accident_no=["T20120000992", "T20120001057", "T20120001089", "T20120000258", "T20120000263", "T20120000139"]),
            },
            expect={
                "joined": Expect(count=2, columns=("locality", "match_count"),
                                 rows=({"locality": "FITZROY", "match_count": 3}, {"locality": "COLLINGWOOD", "match_count": 2})),
                "unjoined": Expect(count=0),
            },
        ),
    ),
)
