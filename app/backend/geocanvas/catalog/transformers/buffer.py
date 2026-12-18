from __future__ import annotations

from typing import Annotated

from pydantic import Field

from geocanvas.catalog.params import AttrRef, Params, Widget
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.compiler import Length, NodeCtx, Select, geo


class BufferParams(Params):
    distance: Length = Field(Length(value=50), description="How far to grow each geometry, such as 50 m or 2 km. Negative shrinks polygons.")
    dissolve_by: Annotated[list[AttrRef], Widget(from_input="in")] = Field(default_factory=list, description="Merge overlapping buffers that share these values. Leave empty to keep one buffer per feature.")
    dissolve_all: bool = Field(False, description="Merge every buffer into one feature.")


def compile_buffer(c: NodeCtx[BufferParams]) -> dict[str, Select]:
    src = c.input("in")
    grown = Select.over(src).replace_geom(geo.buffer(src.geom, src.srid, c.params.distance))
    if not c.params.dissolve_by and not c.params.dissolve_all:
        return {"out": grown}
    keys = c.attrs(c.params.dissolve_by, on="in", param="dissolve_by")
    return {"out": geo.dissolve(c.stage("grown", grown), keys)}


TRANSFORMER = Transformer(
    kind="buffer",
    label="Buffer",
    role=Role.TRANSFORMER,
    category=Category.GEOMETRY,
    summary="Grow or shrink each geometry by a distance in metres, optionally merging the results.",
    docs=(
        "Distances in metres work on any coordinate system: on longitude and latitude data each feature is buffered "
        "in its own UTM zone and returned in the original SRID. Use a native distance to buffer in the data's own units."
    ),
    inputs=(InPort("in", "Features", requires_geometry=True),),
    outputs=StaticPorts((OutPort("out", "Buffered", "One polygon per feature, or per group when dissolving.", primary=True),)),
    params=BufferParams,
    compile=compile_buffer,
    describe=lambda p: f"Buffer {p.distance}" + (f", dissolve by {', '.join(p.dissolve_by)}" if p.dissolve_by else ", dissolve all" if p.dissolve_all else ""),
    keywords=("radius", "zone", "offset", "distance", "catchment"),
    examples=(
        Example(
            title="50 m around a point in Melbourne",
            params={"distance": "50 m"},
            inputs={"in": Fixture.wkt("POINT(144.9631 -37.8136)", name=["Flinders St"])},
            expect={"out": Expect(count=1, columns=("name",),
                                  holds="ST_GeometryType(geom) = 'ST_Polygon' AND ST_SRID(geom) = 4326 AND abs(ST_Area(ST_GeogFromWKB(ST_AsBinary(geom))) - 7854) < 160")},
        ),
        Example(
            title="Two overlapping 1 km buffers merged into one",
            params={"distance": "1 km", "dissolve_all": True},
            inputs={"in": Fixture.wkt("POINT(144.9631 -37.8136)", "POINT(144.9671 -37.8183)", name=["a", "b"])},
            expect={"out": Expect(count=1, columns=(), holds="ST_GeometryType(geom) = 'ST_Polygon'")},
        ),
    ),
)
