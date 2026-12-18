from __future__ import annotations

from typing import Annotated

from pydantic import Field

from geocanvas.catalog.params import Expr, Params, PortLabel, Row, Widget
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, PerRowPorts, Role, Transformer
from geocanvas.compiler import DiagCode, FromRel, NodeCtx, Select, SqlExpr, lit, sql

UNFILTERED = "unfiltered"
_STAGE = "routed"


class Route(Row):
    port: PortLabel = Field(description="Output port name, such as fatal. Rows may share a port.")
    condition: Annotated[Expr, Widget(returns="boolean")] = Field(description="A true or false SQL condition.")


class RouteByConditionsParams(Params):
    routes: list[Route] = Field(min_length=1, description="Tried top to bottom. Each feature goes to the first route whose condition is true.")


def compile_route_by_conditions(c: NodeCtx[RouteByConditionsParams]) -> dict[str, Select]:
    src = c.input("in")
    routes = c.params.routes
    for reserved, why in ((UNFILTERED, "the port for features no route takes"), (_STAGE, "the name of this node's routing step")):
        if any(r.port == reserved for r in routes):
            c.fail(f"routes: {reserved} is {why}", code=DiagCode.BAD_PARAMS, param="routes", fix="name the route something else")
    whens = [sql("WHEN {cond} THEN {port}", cond=c.expr(r.condition, on="in", param="routes").sql, port=lit(r.port)) for r in routes]
    case = SqlExpr("CASE " + " ".join(str(w) for w in whens) + " END")
    routed = c.stage(_STAGE, Select.over(src).with_column("_gc_route", case))

    def port(where: SqlExpr) -> Select:
        return Select(routed.passthrough(drop=("_gc_route",)), FromRel(routed), where=where)

    out = {name: port(sql("{r} = {p}", r=routed.col("_gc_route"), p=lit(name))) for name in dict.fromkeys(r.port for r in routes)}
    out[UNFILTERED] = port(sql("{r} IS NULL", r=routed.col("_gc_route")))
    return out


TRANSFORMER = Transformer(
    kind="route_by_conditions",
    label="Route by Conditions",
    role=Role.TRANSFORMER,
    category=Category.FILTERS,
    summary="Send each feature to the first of several named outputs whose condition is true.",
    docs=(
        "Each row adds an output port with a condition. Conditions are tried in order and the first true one wins, "
        "so every feature leaves by exactly one port. Features that match nothing, including those where every condition "
        "is null, go to **unfiltered**. Give two rows the same port name to send either case to one output."
    ),
    inputs=(InPort("in", "Features"),),
    outputs=PerRowPorts(
        param="routes", name_field="port",
        row_port=OutPort("route", "Route", "Features whose first true condition is this row's."),
        extra=(OutPort(UNFILTERED, "Unfiltered", "Features no condition was true for."),),
    ),
    params=RouteByConditionsParams,
    compile=compile_route_by_conditions,
    describe=lambda p: f"{len(p.routes)} route{'s' if len(p.routes) != 1 else ''}: " + ", ".join(dict.fromkeys(r.port for r in p.routes)),
    keywords=("switch", "case", "branch", "classify", "filter", "multiple conditions", "router", "if else"),
    examples=(
        Example(
            title="Fast, very fast and slow, where the first true condition wins",
            params={"routes": [{"port": "fast", "condition": "speed > 60"},
                               {"port": "very_fast", "condition": "speed > 100"},
                               {"port": "slow", "condition": "speed < 50"}]},
            inputs={"in": Fixture.wkt("POINT(144.96 -37.81)", "POINT(144.97 -37.82)", "POINT(144.98 -37.83)", "POINT(144.99 -37.84)",
                                      name=["a", "b", "c", "d"], speed=[30, 70, 120, None])},
            expect={"fast": Expect(count=2, columns=("name", "speed"), holds="speed > 60", rows=({"name": "b"}, {"name": "c", "speed": 120})),
                    "very_fast": Expect(count=0, columns=("name", "speed")),
                    "slow": Expect(count=1, columns=("name", "speed"), rows=({"name": "a", "speed": 30},)),
                    "unfiltered": Expect(count=1, columns=("name", "speed"), holds="speed IS NULL", rows=({"name": "d"},))},
        ),
        Example(
            title="Two rows sharing one port",
            params={"routes": [{"port": "edge", "condition": "speed < 40"}, {"port": "edge", "condition": "speed > 100"}]},
            inputs={"in": Fixture.wkt("POINT(144.96 -37.81)", "POINT(144.97 -37.82)", "POINT(144.98 -37.83)", speed=[30, 70, 120])},
            expect={"edge": Expect(count=2, holds="speed IN (30, 120)"), "unfiltered": Expect(count=1, holds="speed = 70")},
        ),
    ),
)
