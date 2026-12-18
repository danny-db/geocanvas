from __future__ import annotations

from pydantic import Field, field_validator

from geocanvas.catalog.params import AttrRef, Params, PortLabel, Row
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, PerRowPorts, Role, Transformer
from geocanvas.compiler import DiagCode, NodeCtx, Select, SqlExpr, lit, sql

UNFILTERED = "unfiltered"


class ValueRoute(Row):
    port: PortLabel = Field(description="Output port name. Rows may share a port.")
    value: str = Field(description="The value to match exactly. Numbers match numerically on numeric attributes.")

    @field_validator("value", mode="before")
    @classmethod
    def _as_text(cls, v: object) -> object:
        # A string literal lets the warehouse cast it to the attribute's type. A number literal
        # would cast the attribute instead, and fail on any text that is not a number.
        if isinstance(v, bool):
            return "true" if v else "false"
        return str(v) if isinstance(v, (int, float)) else v


class SplitByValueParams(Params):
    attribute: AttrRef = Field(description="The attribute whose value picks the output.")
    values: list[ValueRoute] = Field(min_length=1, description="One row per value. Values nobody listed go to unfiltered.")


def _in(col: SqlExpr, values: list[str]) -> SqlExpr:
    if len(values) == 1:
        return sql("{c} = {v}", c=col, v=lit(values[0]))
    return sql("{c} IN ({vs})", c=col, vs=SqlExpr(", ".join(str(lit(v)) for v in values)))


def compile_split_by_value(c: NodeCtx[SplitByValueParams]) -> dict[str, Select]:
    src = c.input("in")
    name = c.attr(c.params.attribute, on="in", param="attribute")
    if name.lower() == "geom":
        c.fail("attribute: pick an attribute, not the geometry", code=DiagCode.BAD_PARAMS, param="attribute",
               fix="use split_by_geometry_type to split by geometry")
    by_port: dict[str, list[str]] = {}
    for r in c.params.values:
        if r.port == UNFILTERED:
            c.fail(f"values: {UNFILTERED} is the port for values nobody listed", code=DiagCode.BAD_PARAMS, param="values",
                   fix="name the port something else")
        if any(r.value in vs for vs in by_port.values()):
            c.fail(f"values: {r.value!r} is listed twice", code=DiagCode.BAD_PARAMS, param="values", fix="keep one row for it")
        by_port.setdefault(r.port, []).append(r.value)
    col = src.col(name)
    out = {port: Select.over(src).filter(_in(col, vs)) for port, vs in by_port.items()}
    out[UNFILTERED] = Select.over(src).filter(sql("({m}) IS NOT TRUE", m=_in(col, [r.value for r in c.params.values])))
    return out


TRANSFORMER = Transformer(
    kind="split_by_value",
    label="Split by Value",
    role=Role.TRANSFORMER,
    category=Category.FILTERS,
    summary="Send features to a named output for each value of one attribute.",
    docs=(
        "Pick an attribute and list the values you care about, each with an output port. Text matches exactly, including case. "
        "Several values can share a port. Any other value, and null, goes to **unfiltered**."
    ),
    inputs=(InPort("in", "Features"),),
    outputs=PerRowPorts(
        param="values", name_field="port",
        row_port=OutPort("value", "Value", "Features whose attribute equals this row's value."),
        extra=(OutPort(UNFILTERED, "Unfiltered", "Features with any other value, or null."),),
    ),
    params=SplitByValueParams,
    compile=compile_split_by_value,
    describe=lambda p: f"By {p.attribute}: " + ", ".join(dict.fromkeys(r.port for r in p.values)),
    keywords=("category", "group", "partition", "lookup", "value", "branch", "attribute filter"),
    examples=(
        Example(
            title="Road types, with two values sharing one port",
            params={"attribute": "road_type", "values": [{"port": "freeway", "value": "freeway"}, {"port": "main", "value": "arterial"},
                                                         {"port": "main", "value": "collector"}]},
            inputs={"in": Fixture.wkt("POINT(144.96 -37.81)", "POINT(144.97 -37.82)", "POINT(144.98 -37.83)", "POINT(144.99 -37.84)",
                                      "POINT(145.00 -37.85)", "POINT(145.01 -37.86)",
                                      road_type=["freeway", "arterial", "local", "freeway", None, "collector"])},
            expect={"freeway": Expect(count=2, columns=("road_type",), holds="road_type = 'freeway'"),
                    "main": Expect(count=2, holds="road_type IN ('arterial', 'collector')"),
                    "unfiltered": Expect(count=2, holds="road_type IS NULL OR road_type = 'local'")},
        ),
        Example(
            title="A numeric attribute, matched by a number",
            params={"attribute": "lanes", "values": [{"port": "two_lane", "value": 2}]},
            inputs={"in": Fixture.wkt("POINT(144.96 -37.81)", "POINT(144.97 -37.82)", "POINT(144.98 -37.83)", "POINT(144.99 -37.84)", lanes=[1, 2, 2, 3])},
            expect={"two_lane": Expect(count=2, holds="lanes = 2"), "unfiltered": Expect(count=2, holds="lanes IN (1, 3)")},
        ),
    ),
)
