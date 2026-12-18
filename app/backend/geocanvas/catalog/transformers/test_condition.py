from __future__ import annotations

from typing import Annotated

from pydantic import Field

from geocanvas.catalog.params import Expr, Params, Widget
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.compiler import NodeCtx, Select, sql


class ConditionParams(Params):
    condition: Annotated[Expr, Widget(returns="boolean")] = Field(description="A true or false SQL condition, such as speed_zone >= 80 AND severity = 'Fatal'.")


def compile_test_condition(c: NodeCtx[ConditionParams]) -> dict[str, Select]:
    src = c.input("in")
    cond = c.expr(c.params.condition, on="in", param="condition").sql
    return {
        "passed": Select.over(src).filter(sql("{c} IS TRUE", c=cond)),
        "failed": Select.over(src).filter(sql("{c} IS NOT TRUE", c=cond)),
    }


TRANSFORMER = Transformer(
    kind="test_condition",
    label="Test Condition",
    role=Role.TRANSFORMER,
    category=Category.FILTERS,
    summary="Split features into passed and failed by one true or false condition.",
    docs=(
        "Features where the condition is true go to **passed**. Everything else goes to **failed**, including features "
        "where the condition is unknown because a value is null. Passed plus failed always equals the input."
    ),
    inputs=(InPort("in", "Features"),),
    outputs=StaticPorts((
        OutPort("passed", "Passed", "Features where the condition is true.", primary=True),
        OutPort("failed", "Failed", "Features where it is false or null."),
    )),
    params=ConditionParams,
    compile=compile_test_condition,
    describe=lambda p: p.condition if len(p.condition) <= 60 else p.condition[:57] + "...",
    keywords=("filter", "where", "if", "condition", "boolean", "test", "check", "query"),
    examples=(
        Example(
            title="Speeds over 60, where a null speed fails",
            params={"condition": "speed > 60"},
            inputs={"in": Fixture.wkt("POINT(144.96 -37.81)", "POINT(144.97 -37.82)", "POINT(144.98 -37.83)", name=["a", "b", "c"], speed=[40, 80, None])},
            expect={"passed": Expect(count=1, columns=("name", "speed"), rows=({"name": "b", "speed": 80},)),
                    "failed": Expect(count=2, columns=("name", "speed"), holds="speed IS NULL OR speed <= 60",
                                     rows=({"name": "a"}, {"name": "c"}))},
        ),
    ),
)
