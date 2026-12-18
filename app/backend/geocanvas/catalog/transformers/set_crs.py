from __future__ import annotations

from pydantic import Field

from geocanvas.catalog.params import Params, SridParam
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.compiler import NodeCtx, Select, lit, st


class SetCrsParams(Params):
    srid: SridParam = Field(description="The coordinate system the coordinates are really in.")


def compile_set_crs(c: NodeCtx[SetCrsParams]) -> dict[str, Select]:
    src = c.input("in")
    return {"out": Select.over(src).replace_geom(st.setsrid(src.geom, lit(c.params.srid)), c.params.srid)}


TRANSFORMER = Transformer(
    kind="set_crs",
    label="Set Coordinate System",
    role=Role.TRANSFORMER,
    category=Category.GEOMETRY,
    summary="Relabel the geometry's coordinate system without moving any coordinates.",
    docs=(
        "Use this when the data is labelled with the wrong SRID, such as MGA metres that arrived tagged as 4326. "
        "The numbers in every coordinate stay exactly as they are; only the label changes. To actually convert "
        "coordinates into another system, use **Reproject** instead."
    ),
    inputs=(InPort("in", "Features", requires_geometry=True),),
    outputs=StaticPorts((OutPort("out", "Relabelled", "The same coordinates with the new SRID.", primary=True),)),
    params=SetCrsParams,
    compile=compile_set_crs,
    describe=lambda p: f"Label as SRID {p.srid}",
    keywords=("coordinate system setter", "assign", "define", "crs", "srid", "epsg", "tag", "label"),
    examples=(
        Example(
            title="MGA zone 55 metres that were mislabelled as 4326",
            params={"srid": 7855},
            inputs={"in": Fixture.wkt("POINT(320704.45 5812911.7)", name=["Flinders St"])},
            expect={"out": Expect(count=1, columns=("name",),
                                  holds="ST_SRID(geom) = 7855 AND ST_X(geom) = 320704.45 AND ST_Y(geom) = 5812911.7")},
        ),
    ),
)
