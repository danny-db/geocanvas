from __future__ import annotations

from pydantic import Field

from geocanvas.catalog.params import Params, SridParam
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.compiler import NodeCtx, Select, lit, st


class ReprojectParams(Params):
    srid: SridParam = Field(description="The coordinate system to move the coordinates into, such as 7855 for GDA2020 / MGA zone 55.")


def compile_reproject(c: NodeCtx[ReprojectParams]) -> dict[str, Select]:
    src = c.input("in")
    if src.srid == c.params.srid:
        return {"out": Select.over(src)}
    return {"out": Select.over(src).replace_geom(st.transform(src.geom, lit(c.params.srid)), c.params.srid)}


TRANSFORMER = Transformer(
    kind="reproject",
    label="Reproject",
    role=Role.TRANSFORMER,
    category=Category.GEOMETRY,
    summary="Convert coordinates into another coordinate system, such as from longitude and latitude to MGA metres.",
    docs=(
        "Recalculates every coordinate so the same places are described in the target system. Use it before joining two "
        "layers stored in different systems, or to get metre coordinates for a map grid.\n\n"
        "The source system is always known, because every reader gives its geometry an SRID. If that SRID is wrong (for "
        "example MGA metres labelled as 4326), reprojecting gives nonsense: fix the label first with **Set Coordinate System**, "
        "which changes the tag without moving anything."
    ),
    inputs=(InPort("in", "Features", requires_geometry=True),),
    outputs=StaticPorts((OutPort("out", "Reprojected", "The same features in the target coordinate system.", primary=True),)),
    params=ReprojectParams,
    compile=compile_reproject,
    describe=lambda p: f"To SRID {p.srid}",
    keywords=("reprojector", "transform", "crs", "srid", "epsg", "projection", "coordinate system", "mga", "gda2020"),
    examples=(
        # On MGA zone 55's central meridian (147 E) the easting is the false easting, 500,000 m, and the northing is
        # 10,000,000 m minus 0.9996 times the meridian arc to 37.8 S on GRS80 (integrated numerically: 5,816,375.018 m).
        Example(
            title="A point on the zone 55 central meridian into GDA2020 / MGA zone 55",
            params={"srid": 7855},
            inputs={"in": Fixture.wkt("POINT(147 -37.8)", name=["meridian"])},
            expect={"out": Expect(count=1, columns=("name",),
                                  holds="ST_SRID(geom) = 7855 AND abs(ST_X(geom) - 500000) < 0.001 AND abs(ST_Y(geom) - 5816375.018) < 0.01")},
        ),
        Example(
            title="MGA zone 55 metres back to longitude and latitude",
            params={"srid": 4326},
            inputs={"in": Fixture.wkt("POINT(500000 5816375.0177)", srid=7855, name=["meridian"])},
            expect={"out": Expect(count=1, columns=("name",),
                                  holds="ST_SRID(geom) = 4326 AND abs(ST_X(geom) - 147) < 1e-7 AND abs(ST_Y(geom) + 37.8) < 1e-7")},
        ),
    ),
)
