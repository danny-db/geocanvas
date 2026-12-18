from __future__ import annotations

from pydantic import Field

from geocanvas.catalog.params import AttrRef, Params, Row
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.catalog.relational import AttrName, check_new_name
from geocanvas.compiler import DiagCode, FromRel, NodeCtx, Proj, Select


class Rename(Row):
    attribute: AttrRef = Field(description="The attribute to rename.")
    new_name: AttrName = Field(description="Its new name.")


class RenameAttributesParams(Params):
    renames: list[Rename] = Field(min_length=1, description="All renames apply at once, so two attributes can swap names.")


def compile_rename_attributes(c: NodeCtx[RenameAttributesParams]) -> dict[str, Select]:
    src = c.input("in")
    mapping: dict[str, str] = {}
    for r in c.params.renames:
        old = c.attr(r.attribute, on="in", param="renames")
        if old.lower() == "geom":
            c.fail("renames: geom is the geometry and keeps its name", code=DiagCode.BAD_PARAMS, param="renames",
                   fix="take geom out of the renames")
        if old.lower() in mapping:
            c.fail(f"renames: {old} is renamed twice", code=DiagCode.BAD_PARAMS, param="renames", fix=f"keep one row for {old}")
        check_new_name(c, r.new_name, param="renames")
        mapping[old.lower()] = r.new_name
    projs: list[Proj] = []
    owner: dict[str, str] = {}
    for col in src.schema.columns:
        new = mapping.get(col.name.lower(), col.name)
        if (other := owner.get(new.lower())) is not None:
            renamed, kept = (col.name, other) if col.name.lower() in mapping else (other, col.name)
            c.fail(f"renames: renaming {renamed} to {new} clashes with the attribute {kept}", code=DiagCode.BAD_PARAMS,
                   param="renames", fix=f"choose another new name, rename {kept} as well, or remove {kept} first with remove_attributes")
        owner[new.lower()] = col.name
        projs.append(Proj(new, src.col(col.name), col.geometry))
    return {"out": Select(tuple(projs), FromRel(src))}


TRANSFORMER = Transformer(
    kind="rename_attributes",
    label="Rename Attributes",
    role=Role.TRANSFORMER,
    category=Category.ATTRIBUTES,
    summary="Give attributes new names, keeping their values and order.",
    docs=(
        "Each row maps an existing attribute to a new name. The renames happen together, so swapping two names works. "
        "A new name that matches another attribute is an error rather than a silent overwrite."
    ),
    inputs=(InPort("in", "Features"),),
    outputs=StaticPorts((OutPort("out", "Renamed", "The input with the new attribute names.", primary=True),)),
    params=RenameAttributesParams,
    compile=compile_rename_attributes,
    describe=lambda p: "Rename " + ", ".join(f"{r.attribute} to {r.new_name}" for r in p.renames),
    keywords=("alias", "relabel", "column name", "field name", "schema mapping"),
    examples=(
        Example(
            title="Rename one attribute and swap two others",
            params={"renames": [{"attribute": "n", "new_name": "name"}, {"attribute": "x", "new_name": "y"}, {"attribute": "y", "new_name": "x"}]},
            inputs={"in": Fixture.wkt("POINT(144.9631 -37.8136)", n=["Flinders St"], x=[1], y=[2])},
            expect={"out": Expect(count=1, columns=("name", "y", "x"), rows=({"name": "Flinders St", "x": 2, "y": 1},))},
        ),
    ),
)
