from __future__ import annotations

import re
from typing import Annotated, Any

from pydantic import AfterValidator, Field

from geocanvas.catalog.params import Expr, Params, Row
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.compiler import DiagCode, NodeCtx, Rel, Select
from geocanvas.compiler.expr import ExpressionError, TypedExpr, validate_expression
from geocanvas.catalog.relational import AttrName, check_new_name


"""A new attribute name. Starting with a letter keeps names out of the reserved _gc_ prefix."""


class Assignment(Row):
    name: AttrName = Field(description="Attribute to add, or an existing attribute to overwrite.")
    expression: Expr = Field(description="SQL expression over the attributes, such as speed * 1.6 or ST_X(geom).")


class CalculateParams(Params):
    attributes: list[Assignment] = Field(min_length=1, description="Evaluated top to bottom. A row may use attributes set by the rows above it.")


def _expr(c: NodeCtx[CalculateParams], text: str, rel: Rel, *, row: int) -> TypedExpr:
    try:
        return validate_expression(text, rel)
    except ExpressionError as e:
        c.fail(f"attributes row {row}: {e}", code=DiagCode(e.code), param="attributes",
               fix=f"did you mean {', '.join(e.suggestions)}?" if e.suggestions else None)


def compile_calculate(c: NodeCtx[CalculateParams]) -> dict[str, Select]:
    base = c.input("in")
    select, written = Select.over(base), set[str]()
    for i, a in enumerate(c.params.attributes, 1):
        check_new_name(c, a.name, param="attributes")
        e = _expr(c, a.expression, Rel(base.cte, select.schema()), row=i)
        # A row that reads a value set in this SELECT must see it from a stage, not the same list.
        if written & {r.lower() for r in e.refs}:
            base = c.stage(f"step_{i}", select)
            select, written = Select.over(base), set()
        select = select.with_column(a.name, e.sql)
        written.add(a.name.lower())
    return {"out": select}


def _describe(p: CalculateParams) -> str:
    if len(p.attributes) == 1:
        a = p.attributes[0]
        text = f"{a.name} = {a.expression}"
        return text if len(text) <= 60 else text[:57] + "..."
    return "Set " + ", ".join(dict.fromkeys(a.name for a in p.attributes))


TRANSFORMER = Transformer(
    kind="calculate",
    label="Calculate",
    role=Role.TRANSFORMER,
    category=Category.ATTRIBUTES,
    summary="Add or overwrite attributes with SQL expressions, one row per attribute.",
    docs=(
        "Each row sets one attribute from an expression over the feature's attributes and geometry. "
        "Rows run in order, so a later row can use a value an earlier row just set. "
        "Naming an existing attribute replaces its value and keeps its place."
    ),
    inputs=(InPort("in", "Features"),),
    outputs=StaticPorts((OutPort("out", "Calculated", "The input with the new or updated attributes.", primary=True),)),
    params=CalculateParams,
    compile=compile_calculate,
    describe=_describe,
    keywords=("expression", "formula", "compute", "derive", "set value", "new attribute", "field"),
    examples=(
        Example(
            title="Double a speed, then label each feature with the new value",
            params={"attributes": [{"name": "speed", "expression": "speed * 2"},
                                   {"name": "label", "expression": "concat(name, ':', speed)"}]},
            inputs={"in": Fixture.wkt("POINT(144.9631 -37.8136)", "POINT(144.9671 -37.8183)", name=["a", "b"], speed=[50, 100])},
            expect={"out": Expect(count=2, columns=("name", "speed", "label"),
                                  rows=({"name": "a", "speed": 100, "label": "a:100"}, {"name": "b", "speed": 200, "label": "b:200"}))},
        ),
        Example(
            title="Longitude and latitude from the geometry",
            params={"attributes": [{"name": "lon", "expression": "round(ST_X(geom), 4)"}, {"name": "lat", "expression": "round(ST_Y(geom), 4)"}]},
            inputs={"in": Fixture.wkt("POINT(144.9631 -37.8136)", name=["Flinders St"])},
            expect={"out": Expect(count=1, columns=("name", "lon", "lat"), rows=({"lon": 144.9631, "lat": -37.8136},))},
        ),
    ),
)
