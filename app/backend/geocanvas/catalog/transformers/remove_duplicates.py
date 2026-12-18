from __future__ import annotations

from pydantic import Field

from geocanvas.catalog.params import AttrRef, Params
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.catalog.relational import OrderKey, describe_order, row_number
from geocanvas.compiler import FromRel, NodeCtx, Select, sql


class RemoveDuplicatesParams(Params):
    keys: list[AttrRef] = Field(min_length=1, description="Features with equal values in all of these are duplicates. Pick geom to compare geometries.")
    order_by: list[OrderKey] = Field(min_length=1, description="Decides which feature in each group of duplicates is first, and so is kept.")


def compile_remove_duplicates(c: NodeCtx[RemoveDuplicatesParams]) -> dict[str, Select]:
    src = c.input("in")
    rn = row_number(c, src, c.params.order_by, c.params.keys, partition_param="keys")
    return {
        "unique": Select(src.passthrough(), FromRel(src), qualify=sql("{rn} = 1", rn=rn)),
        "duplicate": Select(src.passthrough(), FromRel(src), qualify=sql("{rn} > 1", rn=rn)),
    }


TRANSFORMER = Transformer(
    kind="remove_duplicates",
    label="Remove Duplicates",
    role=Role.TRANSFORMER,
    category=Category.FILTERS,
    summary="Keep the first feature for each key and send the rest to duplicate.",
    docs=(
        "Features that share every key value form a group. The first in your chosen order goes to **unique** and the others "
        "go to **duplicate**, so the two outputs add up to the input. Null keys count as equal to each other. "
        "Use geom as a key to find features with identical geometry."
    ),
    inputs=(InPort("in", "Features"),),
    outputs=StaticPorts((
        OutPort("unique", "Unique", "The first feature for each key.", primary=True),
        OutPort("duplicate", "Duplicate", "Every later feature with a key already seen."),
    )),
    params=RemoveDuplicatesParams,
    compile=compile_remove_duplicates,
    describe=lambda p: f"Unique by {', '.join(p.keys)}, first by {describe_order(p.order_by)}",
    keywords=("dedupe", "deduplicate", "distinct", "unique", "duplicates", "first per key"),
    examples=(
        Example(
            title="Keep the earliest report per name",
            params={"keys": ["name"], "order_by": [{"attribute": "id"}]},
            inputs={"in": Fixture.wkt("POINT(144.96 -37.81)", "POINT(144.97 -37.82)", "POINT(144.98 -37.83)", "POINT(144.99 -37.84)",
                                      id=[1, 2, 3, 4], name=["a", "a", "b", "a"])},
            expect={"unique": Expect(count=2, columns=("id", "name"), holds="id IN (1, 3)", rows=({"id": 1, "name": "a"}, {"id": 3, "name": "b"})),
                    "duplicate": Expect(count=2, columns=("id", "name"), holds="name = 'a' AND id IN (2, 4)")},
        ),
        Example(
            title="Identical geometries, keeping the latest",
            params={"keys": ["geom"], "order_by": [{"attribute": "id", "direction": "desc"}]},
            inputs={"in": Fixture.wkt("POINT(144.96 -37.81)", "POINT(144.96 -37.81)", "POINT(144.98 -37.83)", id=[1, 2, 3])},
            expect={"unique": Expect(count=2, holds="id IN (2, 3)"), "duplicate": Expect(count=1, holds="id = 1")},
        ),
    ),
)
