from __future__ import annotations

from geocanvas.catalog.params import Params
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.compiler import NodeCtx, Select, sql, st


class ValidateGeometryParams(Params):
    pass


def compile_validate_geometry(c: NodeCtx[ValidateGeometryParams]) -> dict[str, Select]:
    src = c.input("in")
    is_valid = st.isvalid(src.geom)
    invalid = Select.over(src).filter(sql("{v} IS NOT TRUE", v=is_valid))
    return {
        "valid": Select.over(src).filter(sql("{v} IS TRUE", v=is_valid)),
        "invalid": invalid,
        "repaired": invalid.replace_geom(st.makevalid(src.geom)),
    }


_SQUARE = "POLYGON((10 0, 12 0, 12 2, 10 2, 10 0))"
_BOW_TIE = "POLYGON((0 0, 2 2, 2 0, 0 2, 0 0))"

TRANSFORMER = Transformer(
    kind="validate_geometry",
    label="Validate Geometry",
    role=Role.TRANSFORMER,
    category=Category.GEOMETRY,
    summary="Split features into valid and invalid geometry, and offer a repaired copy of the invalid ones.",
    docs=(
        "Checks each geometry against the OGC simple-feature rules: rings must close and must not cross themselves, holes "
        "must sit inside their shell, and so on. Invalid shapes make overlays and areas unreliable.\n\n"
        "- **valid**: features that pass.\n"
        "- **invalid**: features that fail, unchanged, so you can inspect them. A feature with no geometry lands here too.\n"
        "- **repaired**: the invalid features again, with the geometry rebuilt to be valid. A self-crossing polygon, such as "
        "a bow tie, becomes a multi-polygon of its pieces.\n\n"
        "Every input feature reaches either valid or invalid, never both."
    ),
    inputs=(InPort("in", "Features", requires_geometry=True),),
    outputs=StaticPorts((
        OutPort("valid", "Valid", "Features whose geometry is valid.", primary=True),
        OutPort("invalid", "Invalid", "Features whose geometry is invalid or missing, unchanged."),
        OutPort("repaired", "Repaired", "The invalid features with their geometry made valid."),
    )),
    params=ValidateGeometryParams,
    compile=compile_validate_geometry,
    describe=lambda p: "Validate and repair",
    keywords=("geometry validator", "valid", "invalid", "repair", "fix", "make valid", "self intersection", "bow tie", "quality"),
    examples=(
        Example(
            title="A square passes and a bow tie is repaired into two triangles",
            params={},
            inputs={"in": Fixture.wkt(_SQUARE, _BOW_TIE, name=["square", "bow tie"])},
            expect={
                "valid": Expect(count=1, columns=("name",), rows=({"name": "square"},), holds="ST_IsValid(geom) AND ST_Area(geom) = 4"),
                "invalid": Expect(count=1, columns=("name",), rows=({"name": "bow tie"},), holds="NOT ST_IsValid(geom) AND ST_GeometryType(geom) = 'ST_Polygon'"),
                "repaired": Expect(count=1, columns=("name",), rows=({"name": "bow tie"},),
                                   holds="ST_IsValid(geom) AND ST_SRID(geom) = 4326 AND ST_GeometryType(geom) = 'ST_MultiPolygon' AND ST_NumGeometries(geom) = 2 AND abs(ST_Area(geom) - 2) < 1e-12"),
            },
        ),
    ),
)
