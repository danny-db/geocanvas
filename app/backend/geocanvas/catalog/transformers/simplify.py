from __future__ import annotations

from pydantic import Field

from geocanvas.catalog.params import Params
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.compiler import Length, NodeCtx, Select, geo


class SimplifyParams(Params):
    tolerance: Length = Field(Length(value=10), description="Remove vertices that sit closer than this to the simplified line, such as 10 m.")


def compile_simplify(c: NodeCtx[SimplifyParams]) -> dict[str, Select]:
    src = c.input("in")
    return {"out": Select.over(src).replace_geom(geo.simplify(src.geom, src.srid, c.params.tolerance))}


# A 0.01 degree east-west line at 37.81 S (about 880 m) whose middle vertex sits 0.00001 degrees (about 1.1 m) north.
_KINKED = "LINESTRING(144.96 -37.81, 144.965 -37.80999, 144.97 -37.81)"

TRANSFORMER = Transformer(
    kind="simplify",
    label="Simplify",
    role=Role.TRANSFORMER,
    category=Category.GEOMETRY,
    summary="Drop vertices that barely change the shape, to make lines and areas lighter.",
    docs=(
        "Removes every vertex that lies within the tolerance of a straighter line through its neighbours (the "
        "Douglas-Peucker method). Use it to shrink detailed boundaries before mapping or to speed up later joins.\n\n"
        "A tolerance in metres works on any coordinate system: on longitude and latitude data each feature is simplified "
        "in its own UTM zone and returned in the original SRID. A native tolerance uses the data's own units. A large "
        "tolerance can collapse small areas or make outlines cross themselves; check with **Validate Geometry** if that matters."
    ),
    inputs=(InPort("in", "Features", requires_geometry=True),),
    outputs=StaticPorts((OutPort("out", "Simplified", "The same features with fewer vertices.", primary=True),)),
    params=SimplifyParams,
    compile=compile_simplify,
    describe=lambda p: f"Simplify {p.tolerance}",
    keywords=("generalizer", "generalise", "generalize", "douglas peucker", "thin", "reduce vertices", "smooth"),
    examples=(
        Example(
            title="A 5 m tolerance removes a 1 m kink",
            params={"tolerance": "5 m"},
            inputs={"in": Fixture.wkt(_KINKED, name=["road"])},
            expect={"out": Expect(count=1, columns=("name",),
                                  holds="ST_SRID(geom) = 4326 AND ST_NPoints(geom) = 2 AND abs(ST_XMin(geom) - 144.96) < 1e-6 AND abs(ST_XMax(geom) - 144.97) < 1e-6")},
        ),
        Example(
            title="A 0.5 m tolerance keeps the 1 m kink",
            params={"tolerance": "0.5 m"},
            inputs={"in": Fixture.wkt(_KINKED, name=["road"])},
            expect={"out": Expect(count=1, columns=("name",), holds="ST_NPoints(geom) = 3")},
        ),
        Example(
            title="Native units on MGA metres",
            params={"tolerance": "2 native"},
            inputs={"in": Fixture.wkt("LINESTRING(320000 5812000, 320500 5812001, 321000 5812000)", srid=7855)},
            expect={"out": Expect(count=1, columns=(), holds="ST_SRID(geom) = 7855 AND ST_NPoints(geom) = 2")},
        ),
    ),
)
