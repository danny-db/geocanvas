from __future__ import annotations

from typing import Any, Literal, Sequence

from pydantic import Field

from geocanvas.catalog.params import AttrRef, Params, Row
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.catalog.relational import AttrName, check_new_name
from geocanvas.compiler import DiagCode, NodeCtx, Rel, Select, SqlExpr, fn, sql, st
from geocanvas.catalog.relational import OrderKey, row_number, describe_order


class NumberRowsParams(Params):
    attribute: AttrName = Field("row_number", description="Attribute that receives the number. An existing attribute is overwritten.")
    order_by: list[OrderKey] = Field(min_length=1, description="The order to number in. Number 1 goes to the first row in this order.")
    group_by: list[AttrRef] = Field(default_factory=list, description="Restart at 1 for each combination of these values. Empty numbers the whole input.")


def compile_number_rows(c: NodeCtx[NumberRowsParams]) -> dict[str, Select]:
    p = c.params
    src = c.input("in")
    check_new_name(c, p.attribute, param="attribute")
    return {"out": Select.over(src).with_column(p.attribute, row_number(c, src, p.order_by, p.group_by))}


TRANSFORMER = Transformer(
    kind="number_rows",
    label="Number Rows",
    role=Role.TRANSFORMER,
    category=Category.ATTRIBUTES,
    summary="Number the features 1, 2, 3 in a chosen order, optionally restarting per group.",
    docs=(
        "Tables have no built-in order, so you pick the attributes to number by. Rows that tie on every order attribute "
        "are numbered in a fixed but arbitrary order, the same on every run. Add group attributes to count within each group, "
        "for example the crashes in each LGA by date."
    ),
    inputs=(InPort("in", "Features"),),
    outputs=StaticPorts((OutPort("out", "Numbered", "The input with the row number attribute.", primary=True),)),
    params=NumberRowsParams,
    compile=compile_number_rows,
    describe=lambda p: f"{p.attribute} by {describe_order(p.order_by)}" + (f" per {', '.join(p.group_by)}" if p.group_by else ""),
    keywords=("counter", "rank", "sequence", "index", "id", "row number", "position"),
    examples=(
        Example(
            title="Number by speed, fastest first",
            params={"order_by": [{"attribute": "speed", "direction": "desc"}]},
            inputs={"in": Fixture.wkt("POINT(144.96 -37.81)", "POINT(144.97 -37.82)", "POINT(144.98 -37.83)", name=["a", "b", "c"], speed=[60, 100, 80])},
            expect={"out": Expect(count=3, columns=("name", "speed", "row_number"),
                                  rows=({"name": "b", "row_number": 1}, {"name": "c", "row_number": 2}, {"name": "a", "row_number": 3}))},
        ),
        Example(
            title="Number within each LGA, restarting at 1",
            params={"attribute": "seq", "order_by": [{"attribute": "day"}], "group_by": ["lga"]},
            inputs={"in": Fixture.wkt("POINT(144.96 -37.81)", "POINT(144.97 -37.82)", "POINT(144.98 -37.83)", "POINT(144.99 -37.84)",
                                      lga=["Melbourne", "Yarra", "Melbourne", "Yarra"], day=[3, 2, 1, 5])},
            expect={"out": Expect(count=4, columns=("lga", "day", "seq"), holds="seq IN (1, 2)",
                                  rows=({"lga": "Melbourne", "day": 1, "seq": 1}, {"lga": "Melbourne", "day": 3, "seq": 2},
                                        {"lga": "Yarra", "day": 2, "seq": 1}, {"lga": "Yarra", "day": 5, "seq": 2}))},
        ),
    ),
)
