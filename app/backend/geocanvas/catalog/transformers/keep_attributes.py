from __future__ import annotations

from pydantic import Field

from geocanvas.catalog.params import AttrRef, Params
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.compiler import FromRel, NodeCtx, Proj, Select


class KeepAttributesParams(Params):
    attributes: list[AttrRef] = Field(min_length=1, description="Attributes to keep, in the order you want them. The geometry is always kept.")


def compile_keep_attributes(c: NodeCtx[KeepAttributesParams]) -> dict[str, Select]:
    src = c.input("in")
    names = dict.fromkeys(n for n in c.attrs(c.params.attributes, on="in", param="attributes") if n.lower() != "geom")
    projs = tuple(Proj(n, src.col(n)) for n in names)
    if src.schema.geom is not None:
        projs += (Proj("geom", src.geom, src.schema.geom),)
    return {"out": Select(projs, FromRel(src))}


TRANSFORMER = Transformer(
    kind="keep_attributes",
    label="Keep Attributes",
    role=Role.TRANSFORMER,
    category=Category.ATTRIBUTES,
    summary="Keep only the attributes you list, in that order, and drop the rest.",
    docs=(
        "A quick way to slim a wide table down to the columns a workflow needs. The attributes come out in the order "
        "you list them, so this also reorders. The geometry always stays."
    ),
    inputs=(InPort("in", "Features"),),
    outputs=StaticPorts((OutPort("out", "Kept", "The input with only the listed attributes.", primary=True),)),
    params=KeepAttributesParams,
    compile=compile_keep_attributes,
    describe=lambda p: "Keep " + ", ".join(p.attributes),
    keywords=("select", "columns", "subset", "drop others", "reorder", "fields"),
    examples=(
        Example(
            title="Keep two of three attributes, listed in a new order",
            params={"attributes": ["C", "a"]},
            inputs={"in": Fixture.wkt("POINT(144.9631 -37.8136)", "POINT(144.9671 -37.8183)", a=[1, 2], b=["x", "y"], c=[10, 20])},
            expect={"out": Expect(count=2, columns=("c", "a"), holds="ST_SRID(geom) = 4326", rows=({"c": 10, "a": 1}, {"c": 20, "a": 2}))},
        ),
    ),
)
