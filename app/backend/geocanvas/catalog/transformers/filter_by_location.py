from __future__ import annotations

from pydantic import Field

from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.catalog.spatial import LocationTest, Predicate, match
from geocanvas.compiler import NodeCtx, Select


class FilterByLocationParams(LocationTest):
    predicate: Predicate = Field("intersects", description="The test a candidate must pass against at least one filter feature, read as candidate <predicate> filter. Disjoint passes candidates that touch no filter feature.")


def compile_filter_by_location(c: NodeCtx[FilterByLocationParams]) -> dict[str, Select]:
    p = c.params
    # "Disjoint from the filter" means touching none of its features, not missing at least one of them.
    disjoint = p.predicate == "disjoint"
    m = match(c, "candidate", "filter", "intersects" if disjoint else p.predicate, p.distance)
    hits = m.pairs(c)
    return {"passed": m.left_rows(hits, matched=not disjoint), "failed": m.left_rows(hits, matched=disjoint)}


_OVERLAPPING = Fixture.wkt("POLYGON((144.95 -37.82, 144.97 -37.82, 144.97 -37.80, 144.95 -37.80, 144.95 -37.82))",
                           "POLYGON((144.96 -37.82, 144.98 -37.82, 144.98 -37.80, 144.96 -37.80, 144.96 -37.82))", zone=["west", "east"])
_POINTS = Fixture.wkt("POINT(144.965 -37.81)", "POINT(144.952 -37.81)", "POINT(144.99 -37.81)", name=["both", "west_only", "outside"])
_FITZROY = "POLYGON((144.97574574099838 -37.792900176995694,144.98515186999703 -37.7938852359969,144.98255889199942 -37.80890849500199,144.97319408499803 -37.80790968400437,144.97574574099838 -37.792900176995694))"

TRANSFORMER = Transformer(
    kind="filter_by_location",
    label="Filter by Location",
    role=Role.TRANSFORMER,
    category=Category.FILTERS,
    summary="Split features by a spatial test against a second layer, such as inside, touching or within 100 m of it.",
    docs=(
        "Each candidate goes to **passed** when the test holds against at least one filter feature, and to **failed** "
        "otherwise, so the two counts always add up to the input. A candidate passes once however many filter features it "
        "matches, and it keeps its own attributes and geometry.\n\n"
        "Read the test as *candidate predicate filter*: **within** keeps candidates that sit inside a filter feature, "
        "**contains** keeps candidates that enclose one. **disjoint** keeps candidates that touch no filter feature at all. "
        "**within_distance** measures in metres on any coordinate system, or in the data's own units when the distance is native."
    ),
    inputs=(InPort("candidate", "Candidates", requires_geometry=True), InPort("filter", "Filter features", requires_geometry=True)),
    outputs=StaticPorts((
        OutPort("passed", "Passed", "Candidates that pass the test against at least one filter feature.", primary=True),
        OutPort("failed", "Failed", "Candidates that pass it against none."),
    )),
    params=FilterByLocationParams,
    compile=compile_filter_by_location,
    describe=lambda p: f"Pass when candidate {p.phrase()} filter",
    keywords=("spatial filter", "select by location", "inside", "intersect", "within", "near", "clip to area", "study area", "exists"),
    examples=(
        Example(
            title="Points in either of two overlapping zones pass once",
            params={"predicate": "intersects"},
            inputs={"candidate": _POINTS, "filter": _OVERLAPPING},
            expect={"passed": Expect(count=2, columns=("name",), rows=({"name": "both"}, {"name": "west_only"})),
                    "failed": Expect(count=1, columns=("name",), rows=({"name": "outside"},))},
        ),
        Example(
            title="Disjoint keeps only the point clear of every zone",
            params={"predicate": "disjoint"},
            inputs={"candidate": _POINTS, "filter": _OVERLAPPING},
            expect={"passed": Expect(count=1, rows=({"name": "outside"},)), "failed": Expect(count=2, holds="name <> 'outside'")},
        ),
        Example(
            title="Within keeps the small square inside the zone, not the big one around it",
            params={"predicate": "within"},
            inputs={
                "candidate": Fixture.wkt("POLYGON((144.955 -37.815, 144.96 -37.815, 144.96 -37.81, 144.955 -37.81, 144.955 -37.815))",
                                         "POLYGON((144.94 -37.83, 144.98 -37.83, 144.98 -37.79, 144.94 -37.79, 144.94 -37.83))",
                                         "POLYGON((145.0 -37.83, 145.01 -37.83, 145.01 -37.82, 145.0 -37.82, 145.0 -37.83))",
                                         name=["small", "big", "far"]),
                "filter": Fixture.wkt("POLYGON((144.95 -37.82, 144.97 -37.82, 144.97 -37.80, 144.95 -37.80, 144.95 -37.82))", zone=["west"]),
            },
            expect={"passed": Expect(count=1, columns=("name",), holds="ST_GeometryType(geom) = 'ST_Polygon'", rows=({"name": "small"},)),
                    "failed": Expect(count=2, holds="name IN ('big', 'far')")},
        ),
        Example(
            title="Within 100 m in metres on longitude and latitude",
            params={"predicate": "within_distance", "distance": "100 m"},
            inputs={
                # About 52.8 m, 132.1 m and 499.5 m from the filter point.
                "candidate": Fixture.wkt("POINT(144.9637 -37.8136)", "POINT(144.9646 -37.8136)", "POINT(144.9631 -37.8091)", name=["near", "mid", "far"]),
                "filter": Fixture.wkt("POINT(144.9631 -37.8136)", name=["origin"]),
            },
            expect={"passed": Expect(count=1, rows=({"name": "near"},)), "failed": Expect(count=2, holds="name IN ('mid', 'far')")},
        ),
        Example(
            title="Real crashes from vic_road_crashes inside the real Fitzroy boundary",
            params={"predicate": "within"},
            inputs={
                "candidate": Fixture.wkt("POINT(144.98357 -37.798885)", "POINT(144.97787 -37.798275)", "POINT(144.98323 -37.804977)",
                                         "POINT(144.98897 -37.799442)", "POINT(144.97134 -37.79258)", "POINT(144.99603 -37.810093)",
                                         accident_no=["T20120000992", "T20120001057", "T20120001089", "T20120000258", "T20120000139", "T20120000245"],
                                         severity=["Other injury accident", "Other injury accident", "Other injury accident",
                                                   "Serious injury accident", "Other injury accident", "Serious injury accident"]),
                "filter": Fixture.wkt(_FITZROY, locality=["FITZROY"]),
            },
            expect={"passed": Expect(count=3, columns=("accident_no", "severity"), holds="accident_no IN ('T20120000992', 'T20120001057', 'T20120001089')"),
                    "failed": Expect(count=3, columns=("accident_no", "severity"))},
        ),
    ),
)
