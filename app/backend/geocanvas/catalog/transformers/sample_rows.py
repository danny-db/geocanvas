from __future__ import annotations

from typing import Literal

from pydantic import Field

from geocanvas.catalog.params import Params
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.catalog.relational import OrderKey, describe_order, row_number
from geocanvas.compiler import DiagCode, FromRel, NodeCtx, Select, fn, lit, sql


class SampleRowsParams(Params):
    count: int = Field(10, ge=0, description="How many features to sample.")
    mode: Literal["first", "random"] = Field("first", description="The first features in an order, or a random set.")
    order_by: list[OrderKey] = Field(default_factory=list, description="Required for first: the order that decides which features come first.")
    seed: int = Field(0, description="Random only. The same seed draws the same sample on every run; change it for another.")


def compile_sample_rows(c: NodeCtx[SampleRowsParams]) -> dict[str, Select]:
    p = c.params
    src = c.input("in")
    if p.mode == "first":
        if not p.order_by:
            c.fail("order_by: first needs an order, because tables have none", code=DiagCode.BAD_PARAMS, param="order_by",
                   fix="add an order_by attribute, or set mode to random")
        rn = row_number(c, src, p.order_by)
    else:
        # A seeded hash rather than rand(): each port is its own statement, and both must draw the same sample.
        rn = sql("{rn} OVER (ORDER BY {h})", rn=fn.row_number(), h=fn.xxhash64(lit(p.seed), src.row_hash()))
    return {
        "sampled": Select(src.passthrough(), FromRel(src), qualify=sql("{rn} <= {n}", rn=rn, n=lit(p.count))),
        "not_sampled": Select(src.passthrough(), FromRel(src), qualify=sql("{rn} > {n}", rn=rn, n=lit(p.count))),
    }


TRANSFORMER = Transformer(
    kind="sample_rows",
    label="Sample Rows",
    role=Role.TRANSFORMER,
    category=Category.FILTERS,
    summary="Take the first N features in an order, or N at random, and pass the rest to not_sampled.",
    docs=(
        "Handy for test runs and spot checks. First needs an order, because tables have none. Random draws a repeatable "
        "sample from a seed, so a re-run gives the same features until you change the seed. The two outputs add up to the input."
    ),
    inputs=(InPort("in", "Features"),),
    outputs=StaticPorts((
        OutPort("sampled", "Sampled", "The sampled features.", primary=True),
        OutPort("not_sampled", "Not sampled", "Every other feature."),
    )),
    params=SampleRowsParams,
    compile=compile_sample_rows,
    describe=lambda p: f"First {p.count} by {describe_order(p.order_by)}" if p.mode == "first" else f"Random {p.count}, seed {p.seed}",
    keywords=("limit", "top", "head", "first n", "random", "subset", "sample", "preview"),
    examples=(
        Example(
            title="The two smallest values",
            params={"count": 2, "order_by": [{"attribute": "v"}]},
            inputs={"in": Fixture.wkt("POINT(144.96 -37.81)", "POINT(144.97 -37.82)", "POINT(144.98 -37.83)", "POINT(144.99 -37.84)",
                                      "POINT(145.00 -37.85)", v=[5, 3, 9, 1, 7])},
            expect={"sampled": Expect(count=2, columns=("v",), holds="v IN (1, 3)"), "not_sampled": Expect(count=3, holds="v IN (5, 7, 9)")},
        ),
        Example(
            title="Three at random",
            params={"count": 3, "mode": "random", "seed": 7},
            inputs={"in": Fixture.wkt("POINT(144.96 -37.81)", "POINT(144.97 -37.82)", "POINT(144.98 -37.83)", "POINT(144.99 -37.84)",
                                      "POINT(145.00 -37.85)", v=[5, 3, 9, 1, 7])},
            expect={"sampled": Expect(count=3, columns=("v",)), "not_sampled": Expect(count=2, columns=("v",))},
        ),
        Example(
            title="Asking for more than there are",
            params={"count": 10, "mode": "random"},
            inputs={"in": Fixture.wkt("POINT(144.96 -37.81)", "POINT(144.97 -37.82)", v=[1, 2])},
            expect={"sampled": Expect(count=2), "not_sampled": Expect(count=0)},
        ),
    ),
)
