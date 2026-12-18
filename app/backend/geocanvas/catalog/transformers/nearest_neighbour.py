from __future__ import annotations

from dataclasses import replace

from pydantic import Field

from geocanvas.catalog.params import Params
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.catalog.spatial import RID, match
from geocanvas.compiler import DiagCode, Length, NodeCtx, Select, lit, sql, st


class NearestNeighbourParams(Params):
    max_distance: Length = Field(description="Only candidates this close are considered, such as 200 m. A tight limit keeps the search fast.")
    k: int = Field(1, ge=1, le=100, description="How many of the nearest candidates to attach to each base feature.")


def compile_nearest_neighbour(c: NodeCtx[NearestNeighbourParams]) -> dict[str, Select]:
    p = c.params
    if p.max_distance.unit == "native":
        c.fail("max_distance must be in m or km, because distance_m is always metres", code=DiagCode.BAD_PARAMS, param="max_distance",
               fix="write the distance in metres, such as 200 m")
    m = match(c, "base", "candidate", "within_distance", p.max_distance)
    distance = st.distance(m.a, m.b)
    # The candidate's row hash breaks distance ties, so the same input always picks the same neighbours.
    rank = sql("ROW_NUMBER() OVER (PARTITION BY {rid} ORDER BY {d}, {h})", rid=m.left.col(RID), d=distance, h=c.input("candidate").aliased("r").row_hash())
    matched = m.attached("candidate_", "distance_m").with_column("distance_m", distance)
    return {
        "matched": replace(matched, qualify=sql("{rank} <= {k}", rank=rank, k=lit(p.k))),
        "unmatched": m.left_rows(m.pairs(c), matched=False),
    }


_BASE = Fixture.wkt("POINT(144.9631 -37.8136)", "POINT(144.99 -37.85)", name=["origin", "lonely"])
# About 52.8 m, 132.1 m and 499.5 m from origin (ST_DistanceSpheroid). lonely is over 4 km from all three.
_CANDIDATES = Fixture.wkt("POINT(144.9637 -37.8136)", "POINT(144.9646 -37.8136)", "POINT(144.9631 -37.8091)", name=["near", "mid", "far"])

TRANSFORMER = Transformer(
    kind="nearest_neighbour",
    label="Nearest Neighbour",
    role=Role.TRANSFORMER,
    category=Category.JOINS,
    summary="Attach the closest candidate features, and the distance to them in metres, to each base feature.",
    docs=(
        "For every base feature, finds the **k** closest candidates no further than **max_distance**, and adds their "
        "attributes and `distance_m`, the distance between the two geometries in metres. A candidate attribute whose name "
        "is already used gets a `candidate_` prefix. With k above 1, a base feature appears once per neighbour, nearest first "
        "by distance_m. Equal distances are broken the same way on every run.\n\n"
        "Base features with no candidate within max_distance go to **unmatched**. On longitude and latitude data both "
        "sides are measured in one UTM zone chosen from the centre of the base features, so distances are accurate to a "
        "fraction of a percent within a few hundred kilometres of that centre."
    ),
    inputs=(InPort("base", "Base features", requires_geometry=True), InPort("candidate", "Candidates", requires_geometry=True)),
    outputs=StaticPorts((
        OutPort("matched", "Matched", "Base features with their nearest candidates and distance_m.", primary=True),
        OutPort("unmatched", "Unmatched", "Base features with no candidate within max_distance."),
    )),
    params=NearestNeighbourParams,
    compile=compile_nearest_neighbour,
    describe=lambda p: f"Nearest {'' if p.k == 1 else f'{p.k} '}within {p.max_distance}",
    keywords=("closest", "nearest", "proximity", "distance", "snap", "knn", "neighbour", "neighbor"),
    examples=(
        Example(
            title="The nearest point within 200 m",
            params={"max_distance": "200 m"},
            inputs={"base": _BASE, "candidate": _CANDIDATES},
            expect={
                "matched": Expect(count=1, columns=("name", "candidate_name", "distance_m"),
                                  holds="name = 'origin' AND candidate_name = 'near' AND abs(distance_m - 52.83) < 0.05 AND ST_GeometryType(geom) = 'ST_Point'"),
                "unmatched": Expect(count=1, columns=("name",), rows=({"name": "lonely"},)),
            },
        ),
        Example(
            title="The two nearest points within 200 m",
            params={"max_distance": "200 m", "k": 2},
            inputs={"base": _BASE, "candidate": _CANDIDATES},
            expect={
                "matched": Expect(count=2, holds="(candidate_name = 'near' AND abs(distance_m - 52.83) < 0.05) OR (candidate_name = 'mid' AND abs(distance_m - 132.08) < 0.05)"),
                "unmatched": Expect(count=1, rows=({"name": "lonely"},)),
            },
        ),
        Example(
            title="Real crashes from vic_road_crashes snapped to real melbourne_roads segments within 20 m",
            params={"max_distance": "20 m"},
            inputs={
                "base": Fixture.wkt("POINT(144.98357 -37.798885)", "POINT(144.99171 -37.80752)", "POINT(144.99301 -37.79971)", "POINT(144.97134 -37.79258)",
                                    accident_no=["T20120000992", "T20120000263", "T20120001967", "T20120000139"],
                                    road_name=["JOHNSTON", "HODDLE", "HODDLE", "PRINCES"]),
                "candidate": Fixture.wkt(
                    "LINESTRING(144.9830810819962 -37.79881770099898,144.98427722399921 -37.79894576300265)",
                    "LINESTRING(144.9928749389963 -37.80053253900435,144.99294857300566 -37.80009618500146,144.99299313200035 -37.79983222799909)",
                    "LINESTRING(144.99304983399648 -37.807662658999966,144.99171999100034 -37.80750956499972)",
                    "LINESTRING(144.99171999100034 -37.80750956499972,144.99161399899938 -37.80815477799928)",
                    "LINESTRING(144.9930640990011 -37.79937577099751,144.99299313200035 -37.79983222799909)",
                    "LINESTRING(144.98282723300477 -37.80029916000386,144.9830810819962 -37.79881770099898)",
                    ufi=[1378205, 1379211, 1383346, 1383605, 15537641, 57916551],
                    road_name=["JOHNSTON STREET", "HODDLE STREET", "BLOOMBURG STREET", "HODDLE STREET", "HODDLE STREET", "GORE STREET"]),
            },
            expect={
                # Expected nearest segments and distances from ST_Distance in GDA2020 / MGA zone 55 on the source tables.
                "matched": Expect(count=3, columns=("accident_no", "road_name", "ufi", "candidate_road_name", "distance_m"),
                                  holds="(accident_no = 'T20120000992' AND ufi = 1378205 AND abs(distance_m - 1.64) < 0.05)"
                                        " OR (accident_no = 'T20120000263' AND ufi = 1383605 AND abs(distance_m - 0.72) < 0.05)"
                                        " OR (accident_no = 'T20120001967' AND ufi = 15537641 AND abs(distance_m - 0.19) < 0.05)"),
                "unmatched": Expect(count=1, rows=({"accident_no": "T20120000139"},)),
            },
        ),
    ),
)
