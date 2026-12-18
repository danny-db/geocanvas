from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from geocanvas.catalog.params import Params
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.compiler import DiagCode, NodeCtx, Select, geo

AttributeName = Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,63}$")]
_UNITS = {"area": ("m2", "km2", "ha", "native"), "length": ("m", "km", "native"), "perimeter": ("m", "km", "native")}


class MeasureParams(Params):
    what: Literal["area", "length", "perimeter"] = Field("area", description="area of polygons, length of lines, or perimeter of polygons.")
    unit: Literal["m", "km", "m2", "km2", "ha", "native"] | None = Field(
        None, description="m2, km2 or ha for area; m or km for length and perimeter; native for the data's own units. Defaults to m2 or m.")
    name: AttributeName | None = Field(None, description="Output attribute. Defaults to the measure and unit, such as area_km2.")


def _unit(p: MeasureParams) -> str:
    return p.unit or ("m2" if p.what == "area" else "m")


def _name(p: MeasureParams) -> str:
    return p.name or (p.what if _unit(p) == "native" else f"{p.what}_{_unit(p)}")


def compile_measure(c: NodeCtx[MeasureParams]) -> dict[str, Select]:
    src = c.input("in")
    p = c.params
    unit = _unit(p)
    if unit not in _UNITS[p.what]:
        c.fail(f"unit {unit} does not fit {p.what}", code=DiagCode.BAD_PARAMS, param="unit", fix=f"use one of {', '.join(_UNITS[p.what])}")
    name = _name(p)
    if name.lower() == "geom" or name.lower().startswith("_gc_"):
        c.fail(f"name {name!r} is reserved", code=DiagCode.BAD_PARAMS, param="name", fix="choose another attribute name")
    return {"out": Select.over(src).with_column(name, geo.measure(src.geom, src.srid, p.what, unit))}


# The 0.01 degree square below spans 37.81 S to 37.82 S. On the WGS84 spheroid its area is
# b^2 * dlon * (q(37.81) - q(37.82)) / 2 with q(phi) = sin(phi) / (1 - e^2 sin^2(phi)) + atanh(e sin(phi)) / e,
# which is 977,322.58 m2. Its sides are 880.586 m (north), 880.467 m (south) and 1,109.930 m (each meridian),
# so the perimeter is 3,980.91 m.
_SQUARE = "POLYGON((144.96 -37.82, 144.97 -37.82, 144.97 -37.81, 144.96 -37.81, 144.96 -37.82))"

TRANSFORMER = Transformer(
    kind="measure",
    label="Measure",
    role=Role.TRANSFORMER,
    category=Category.MEASURE,
    summary="Add the area, length or perimeter of each geometry as an attribute, in metres, kilometres or hectares.",
    docs=(
        "Writes one number per feature. On longitude and latitude data the measurement is made on the WGS84 spheroid, so "
        "square metres and kilometres are true ground values anywhere. On projected data in metres, such as MGA, it uses the "
        "planar coordinates. A native unit reports the data's own units, which for 4326 means degrees.\n\n"
        "Area and perimeter apply to polygons, and length to lines; a geometry of the other kind measures 0. If an attribute "
        "with the output name already exists, it is overwritten."
    ),
    inputs=(InPort("in", "Features", requires_geometry=True),),
    outputs=StaticPorts((OutPort("out", "Measured", "The features with the measurement attribute.", primary=True),)),
    params=MeasureParams,
    compile=compile_measure,
    describe=lambda p: f"{p.what.capitalize()} in {_unit(p)} as {_name(p)}",
    keywords=("area calculator", "length calculator", "area", "length", "perimeter", "size", "hectares", "square metres"),
    examples=(
        Example(
            title="A 0.01 degree square near Melbourne is about 0.977 km2",
            params={"what": "area", "unit": "km2"},
            inputs={"in": Fixture.wkt(_SQUARE, name=["block"])},
            expect={"out": Expect(count=1, columns=("name", "area_km2"), holds="abs(area_km2 - 0.9773226) < 0.00001 AND ST_SRID(geom) = 4326")},
        ),
        Example(
            title="Perimeter of the same square in metres, and a line measures 0",
            params={"what": "perimeter", "name": "edge_m"},
            inputs={"in": Fixture.wkt(_SQUARE, "LINESTRING(144.96 -37.82, 144.97 -37.82)", name=["block", "line"])},
            expect={"out": Expect(count=2, columns=("name", "edge_m"),
                                  holds="CASE name WHEN 'block' THEN abs(edge_m - 3980.91) < 0.05 ELSE edge_m = 0 END")},
        ),
        Example(
            title="Length of a 0.01 degree east-west line at 37.82 S in km",
            params={"what": "length", "unit": "km"},
            inputs={"in": Fixture.wkt("LINESTRING(144.96 -37.82, 144.97 -37.82)", name=["line"])},
            expect={"out": Expect(count=1, columns=("name", "length_km"), holds="abs(length_km - 0.880467) < 0.000005")},
        ),
        Example(
            title="A 100 m square in MGA zone 55 is one hectare",
            params={"what": "area", "unit": "ha"},
            inputs={"in": Fixture.wkt("POLYGON((320000 5812000, 320100 5812000, 320100 5812100, 320000 5812100, 320000 5812000))", srid=7855)},
            expect={"out": Expect(count=1, columns=("area_ha",), rows=({"area_ha": 1.0},))},
        ),
    ),
)
