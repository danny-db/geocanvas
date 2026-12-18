from __future__ import annotations

from functools import reduce
from typing import Annotated, Iterable, Literal

from pydantic import Field

from geocanvas.catalog.params import AttrRef, Params, Row, Widget
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.compiler import DiagCode, Geometry, JoinOf, NodeCtx, Proj, Rel, Select, SqlExpr, sql
from geocanvas.catalog.spatial import exists, right_attributes


class KeyPair(Row):
    left: Annotated[AttrRef, Widget(from_input="left")] = Field(description="Attribute on the left input.")
    right: Annotated[AttrRef, Widget(from_input="right")] = Field(description="Attribute on the right input that must equal it.")


class JoinParams(Params):
    keys: list[KeyPair] = Field(min_length=1, max_length=8, description="Pairs of attributes that must be equal for two rows to join. All pairs must match.")
    how: Literal["inner", "left"] = Field("inner", description="Inner keeps only rows that found a match. Left also keeps unmatched left rows, with empty right attributes.")
    right_geometry: Literal["drop", "keep"] = Field("drop", description="Drop keeps the left geometry. Keep gives each joined row the right row's geometry instead.")


def compile_join(c: NodeCtx[JoinParams]) -> dict[str, Select]:
    p = c.params
    left, right = c.input("left").aliased("l"), c.input("right").aliased("r")
    pairs = [(c.attr(k.left, on="left", param="keys"), c.attr(k.right, on="right", param="keys")) for k in p.keys]
    on = reduce(lambda a, b: sql("{a} AND {b}", a=a, b=b), (sql("{a} = {b}", a=left.col(a), b=right.col(b)) for a, b in pairs))

    geom: tuple[Proj, ...] = ()
    if p.right_geometry == "keep":
        if right.schema.geom is None:
            c.fail("right_geometry is keep, but the right input has no geometry", code=DiagCode.NO_GEOMETRY, param="right_geometry",
                   fix="set right_geometry to drop")
        geom = (Proj("geom", right.geom, Geometry(right.srid)),)
    elif left.schema.geom is not None:
        geom = (Proj("geom", left.geom, Geometry(left.srid)),)
    projs = left.attribute_projs() + right_attributes(right, left.schema.names, "right_") + geom

    return {
        "joined": Select(projs, JoinOf(left, right, p.how, on)),
        "unjoined_left": Select.over(left).filter(exists(right, on, negate=True)),
        "unjoined_right": Select.over(right).filter(exists(left, on, negate=True)),
    }


def describe_join(p: JoinParams) -> str:
    keys = ", ".join(k.left if k.left == k.right else f"{k.left} = {k.right}" for k in p.keys)
    return f"{'Left join' if p.how == 'left' else 'Join'} on {keys}" + (", right geometry" if p.right_geometry == "keep" else "")


_LEFT = Fixture.wkt("POINT(144.95 -37.81)", "POINT(144.96 -37.81)", "POINT(144.97 -37.81)", code=["A", "B", "C"], name=["Alpha", "Bravo", "Charlie"])
_RIGHT = Fixture.wkt("POLYGON((144.94 -37.82, 144.96 -37.82, 144.96 -37.80, 144.94 -37.80, 144.94 -37.82))",
                     "POLYGON((144.94 -37.82, 144.96 -37.82, 144.96 -37.80, 144.94 -37.80, 144.94 -37.82))",
                     "POLYGON((144.95 -37.82, 144.97 -37.82, 144.97 -37.80, 144.95 -37.80, 144.95 -37.82))",
                     "POLYGON((144.98 -37.82, 144.99 -37.82, 144.99 -37.80, 144.98 -37.80, 144.98 -37.82))",
                     code=["A", "A", "B", "D"], name=["x", "y", "z", "w"], score=[1, 2, 3, 4])

TRANSFORMER = Transformer(
    kind="join",
    label="Join",
    role=Role.TRANSFORMER,
    category=Category.JOINS,
    summary="Join two inputs where key attributes are equal, and route the rows that found no partner.",
    docs=(
        "Pairs each left row with every right row whose key attributes are equal. A left row with two partners "
        "appears twice. Empty (null) keys never match.\n\n"
        "- **joined** has the left attributes, then the right ones. A right attribute whose name is already used gets a "
        "`right_` prefix. With **left** joins, unmatched left rows appear here too, with empty right attributes.\n"
        "- **unjoined_left** and **unjoined_right** hold the rows of each side that matched nothing, unchanged.\n\n"
        "A stream carries one geometry, so joined rows keep the left geometry. Set **right_geometry** to keep to take "
        "each right partner's geometry instead, for example when the left side is a plain table of statistics. Unmatched "
        "left rows in a left join then have no geometry."
    ),
    inputs=(InPort("left", "Left"), InPort("right", "Right")),
    outputs=StaticPorts((
        OutPort("joined", "Joined", "One row per matching pair of left and right rows.", primary=True),
        OutPort("unjoined_left", "Unjoined left", "Left rows with no matching right row."),
        OutPort("unjoined_right", "Unjoined right", "Right rows with no matching left row."),
    )),
    params=JoinParams,
    compile=compile_join,
    describe=describe_join,
    keywords=("lookup", "merge", "key", "relate", "attribute join", "vlookup", "foreign key", "match"),
    examples=(
        Example(
            title="Inner join on a code, with a repeated right key and clashing names",
            params={"keys": [{"left": "code", "right": "code"}]},
            inputs={"left": _LEFT, "right": _RIGHT},
            expect={
                "joined": Expect(count=3, columns=("code", "name", "right_code", "right_name", "score"),
                                 holds="code = right_code AND ST_GeometryType(geom) = 'ST_Point'",
                                 rows=({"code": "A", "name": "Alpha", "right_name": "x"}, {"code": "A", "right_name": "y"},
                                       {"code": "B", "name": "Bravo", "right_name": "z", "score": 3})),
                "unjoined_left": Expect(count=1, columns=("code", "name"), rows=({"code": "C", "name": "Charlie"},)),
                "unjoined_right": Expect(count=1, columns=("code", "name", "score"), holds="ST_GeometryType(geom) = 'ST_Polygon'",
                                         rows=({"code": "D", "name": "w", "score": 4},)),
            },
        ),
        Example(
            title="Left join that takes the right geometry",
            params={"keys": [{"left": "code", "right": "code"}], "how": "left", "right_geometry": "keep"},
            inputs={"left": _LEFT, "right": _RIGHT},
            expect={
                "joined": Expect(count=4, columns=("code", "name", "right_code", "right_name", "score"),
                                 holds="(code = 'C' AND right_code IS NULL AND geom IS NULL) OR (code = right_code AND ST_GeometryType(geom) = 'ST_Polygon')",
                                 rows=({"code": "C", "right_code": None},)),
                "unjoined_left": Expect(count=1, rows=({"code": "C"},)),
                "unjoined_right": Expect(count=1, rows=({"code": "D"},)),
            },
        ),
        Example(
            title="Real crashes from vic_road_crashes joined to a council lookup by LGA name",
            params={"keys": [{"left": "lga_name", "right": "lga_name"}]},
            inputs={
                "left": Fixture.wkt("POINT(144.97134 -37.79258)", "POINT(144.98357 -37.798885)", "POINT(144.99171 -37.80752)", "POINT(145.00829 -37.819504)",
                                    accident_no=["T20120000139", "T20120000992", "T20120000263", "T20120000411"],
                                    lga_name=["MELBOURNE", "YARRA", "YARRA", "YARRA"]),
                "right": Fixture.wkt("POINT(144.9631 -37.8136)", "POINT(145.0 -37.81)", "POINT(144.96 -37.77)",
                                     lga_name=["MELBOURNE", "YARRA", "MORELAND"], council=["City of Melbourne", "City of Yarra", "Merri-bek City"]),
            },
            expect={
                "joined": Expect(count=4, columns=("accident_no", "lga_name", "right_lga_name", "council"),
                                 rows=({"accident_no": "T20120000139", "council": "City of Melbourne"}, {"accident_no": "T20120000411", "council": "City of Yarra"})),
                "unjoined_left": Expect(count=0),
                "unjoined_right": Expect(count=1, rows=({"lga_name": "MORELAND"},)),
            },
        ),
    ),
)
