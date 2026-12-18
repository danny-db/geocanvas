from __future__ import annotations

from typing import Literal

from pydantic import Field

from geocanvas.catalog.params import Params
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.compiler import NodeCtx, Select, st


class CentrePointParams(Params):
    method: Literal["centroid", "point_on_surface", "bbox_centre"] = Field(
        "centroid", description="centroid is the centre of mass; point_on_surface is always inside the shape; bbox_centre is the middle of the bounding box.")


def compile_centre_point(c: NodeCtx[CentrePointParams]) -> dict[str, Select]:
    src = c.input("in")
    g = src.geom
    point = {
        "centroid": st.centroid(g),
        "point_on_surface": st.pointonsurface(g),
        "bbox_centre": st.centroid(st.envelope(g)),
    }[c.params.method]
    return {"out": Select.over(src).replace_geom(point)}


_TRIANGLE = "POLYGON((0 0, 3 0, 0 3, 0 0))"

TRANSFORMER = Transformer(
    kind="centre_point",
    label="Centre Point",
    role=Role.TRANSFORMER,
    category=Category.GEOMETRY,
    summary="Replace each geometry with a single point at its centre, keeping the attributes.",
    docs=(
        "Turns areas and lines into points, for labelling, point-in-polygon joins or H3 indexing.\n\n"
        "- **centroid**: the centre of mass. For a C or U shape it can fall outside the shape.\n"
        "- **point_on_surface**: a point guaranteed to lie on the geometry, best for labels and joins.\n"
        "- **bbox_centre**: the middle of the bounding box.\n\n"
        "The centre is computed in the data's own coordinates, which is what you want at city and state scale."
    ),
    inputs=(InPort("in", "Features", requires_geometry=True),),
    outputs=StaticPorts((OutPort("out", "Points", "One point per feature.", primary=True),)),
    params=CentrePointParams,
    compile=compile_centre_point,
    describe=lambda p: {"centroid": "Centroid", "point_on_surface": "Point on surface", "bbox_centre": "Bounding box centre"}[p.method],
    keywords=("center point replacer", "centroid", "centre", "center", "label point", "inside point", "point on surface"),
    examples=(
        Example(
            title="Centroid of a right triangle is a third of the way along each leg",
            params={"method": "centroid"},
            inputs={"in": Fixture.wkt(_TRIANGLE, name=["tri"])},
            expect={"out": Expect(count=1, columns=("name",), rows=({"name": "tri"},),
                                  holds="ST_GeometryType(geom) = 'ST_Point' AND abs(ST_X(geom) - 1) < 1e-12 AND abs(ST_Y(geom) - 1) < 1e-12")},
        ),
        Example(
            title="Bounding box centre of the same triangle",
            params={"method": "bbox_centre"},
            inputs={"in": Fixture.wkt(_TRIANGLE, name=["tri"])},
            expect={"out": Expect(count=1, columns=("name",), holds="ST_X(geom) = 1.5 AND ST_Y(geom) = 1.5")},
        ),
        Example(
            title="A point on the surface of a U shape, whose centroid is outside it",
            params={"method": "point_on_surface"},
            inputs={"in": Fixture.wkt("POLYGON((0 0, 3 0, 3 3, 2 3, 2 1, 1 1, 1 3, 0 3, 0 0))", name=["u"])},
            expect={"out": Expect(count=1, columns=("name",),
                                  holds="ST_GeometryType(geom) = 'ST_Point' AND ST_Intersects(geom, ST_GeomFromWKT('POLYGON((0 0, 3 0, 3 3, 2 3, 2 1, 1 1, 1 3, 0 3, 0 0))', 4326))")},
        ),
    ),
)
