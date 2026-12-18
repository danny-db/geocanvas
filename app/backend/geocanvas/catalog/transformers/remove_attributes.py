from __future__ import annotations

from pydantic import Field

from geocanvas.catalog.params import AttrRef, Params
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.compiler import DiagCode, NodeCtx, Select


class RemoveAttributesParams(Params):
    attributes: list[AttrRef] = Field(min_length=1, description="Attributes to drop. Everything else, and the geometry, passes through.")


def compile_remove_attributes(c: NodeCtx[RemoveAttributesParams]) -> dict[str, Select]:
    names = c.attrs(c.params.attributes, on="in", param="attributes")
    if any(n.lower() == "geom" for n in names):
        c.fail("attributes: geom is the geometry, and this node only removes attributes", code=DiagCode.BAD_PARAMS,
               param="attributes", fix="take geom out of the list")
    return {"out": Select.over(c.input("in")).without(names)}


TRANSFORMER = Transformer(
    kind="remove_attributes",
    label="Remove Attributes",
    role=Role.TRANSFORMER,
    category=Category.ATTRIBUTES,
    summary="Drop the attributes you list and pass everything else through.",
    docs="Use it to remove helper or sensitive columns before a join or a write. The geometry is never removed.",
    inputs=(InPort("in", "Features"),),
    outputs=StaticPorts((OutPort("out", "Remaining", "The input without the listed attributes.", primary=True),)),
    params=RemoveAttributesParams,
    compile=compile_remove_attributes,
    describe=lambda p: "Remove " + ", ".join(p.attributes),
    keywords=("drop", "delete", "columns", "exclude", "fields", "clean up"),
    examples=(
        Example(
            title="Drop one attribute of three",
            params={"attributes": ["b"]},
            inputs={"in": Fixture.wkt("POINT(144.9631 -37.8136)", "POINT(144.9671 -37.8183)", a=[1, 2], b=["x", "y"], c=[10, 20])},
            expect={"out": Expect(count=2, columns=("a", "c"), holds="ST_GeometryType(geom) = 'ST_Point'", rows=({"a": 1, "c": 10},))},
        ),
    ),
)
