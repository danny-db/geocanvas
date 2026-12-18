from __future__ import annotations

from typing import Literal

from pydantic import Field

from geocanvas.catalog.params import Params, TargetTable
from geocanvas.catalog.spec import Category, Example, Fixture, InPort, Role, Transformer
from geocanvas.compiler import NodeCtx, Select, WriteSpec, geo


class WriteTableParams(Params):
    table: TargetTable = Field(description="Table name inside the GeoCanvas output schema, such as fatal_crashes_by_sa2.")
    mode: Literal["replace", "create", "append"] = Field("replace", description="Replace the table, create it only if new, or append rows.")


def compile_write_table(c: NodeCtx[WriteTableParams]) -> WriteSpec:
    src = c.input("in")
    ident, full = c.write_target(c.params.table, param="table")
    select = Select.over(src)
    if src.schema.geom is not None:
        select = select.replace_geom(geo.persistable(src.geom, src.srid))
    return WriteSpec(ident, full, c.params.mode, select)


TRANSFORMER = Transformer(
    kind="write_table",
    label="Write Table",
    role=Role.WRITER,
    category=Category.SINKS,
    summary="Write the features to a Delta table in the GeoCanvas output schema, with a native GEOMETRY column.",
    docs=(
        "Writes run only when you press Run with writes, or approve the agent's request. Replace is idempotent, so running "
        "twice gives the same table. Append adds rows every time it runs."
    ),
    inputs=(InPort("in", "Features"),),
    outputs=None,
    params=WriteTableParams,
    compile=compile_write_table,
    describe=lambda p: f"{p.mode} {p.table}",
    keywords=("writer", "sink", "output", "save", "delta", "table"),
    examples=(
        Example(
            title="Write two points to a test table",
            params={"table": "test_write_table", "mode": "replace"},
            inputs={"in": Fixture.wkt("POINT(144.9631 -37.8136)", "POINT(144.9671 -37.8183)", name=["a", "b"])},
            writes_geometry_srid=4326,
        ),
    ),
)
