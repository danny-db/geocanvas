from __future__ import annotations

from geocanvas.catalog.params import Params
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.compiler import FromRel, Geometry, JoinOf, NodeCtx, Proj, Rel, Select, SqlExpr, fn, geo, sql, st

DIM = "_gc_dim"


class ClipParams(Params):
    pass


def compile_clip(c: NodeCtx[ClipParams]) -> dict[str, Select]:
    srid = c.same_srid("candidate", "clipper")
    cand = c.input("candidate").aliased("l")
    clipper = c.stage("clipper_union", geo.dissolve(c.input("clipper"), ())).aliased("k")

    def cut(label: str, piece: SqlExpr) -> Rel:
        projs = cand.attribute_projs() + (Proj(DIM, st.dimension(cand.geom)), Proj("geom", piece, Geometry(srid)))
        return c.stage(label, Select(projs, JoinOf(cand, clipper, "cross", None)))

    inside = cut("inside_cut", st.intersection(cand.geom, clipper.geom))
    # With no clipper rows the union is NULL, and nothing is inside, so everything is outside.
    outside = cut("outside_cut", fn.coalesce(st.difference(cand.geom, clipper.geom), cand.geom))
    # A polygon that only shares an edge with the clipper cuts to a line; that is not "inside".
    return {
        "inside": Select(inside.passthrough(drop=(DIM,)), FromRel(inside)).filter(
            sql("NOT ST_IsEmpty({g}) AND ST_Dimension({g}) = {d}", g=inside.geom, d=inside.col(DIM))),
        "outside": Select(outside.passthrough(drop=(DIM,)), FromRel(outside)).filter(sql("NOT ST_IsEmpty({g})", g=outside.geom)),
    }


_SQUARE = "POLYGON((144.95 -37.82, 144.97 -37.82, 144.97 -37.80, 144.95 -37.80, 144.95 -37.82))"
_FITZROY = "POLYGON((144.97574574099838 -37.792900176995694,144.98515186999703 -37.7938852359969,144.98255889199942 -37.80890849500199,144.97319408499803 -37.80790968400437,144.97574574099838 -37.792900176995694))"
_COLLINGWOOD = ("POLYGON((144.98515186999703 -37.7938852359969,144.99006504499485 -37.79438522800216,144.99199262199497 -37.79508391199901,"
                "144.9937579039965 -37.79528626699814,144.99133655200245 -37.809843818996974,144.98255889199942 -37.80890849500199,144.98515186999703 -37.7938852359969))")

TRANSFORMER = Transformer(
    kind="clip",
    label="Clip",
    role=Role.TRANSFORMER,
    category=Category.GEOMETRY,
    summary="Cut features into the part inside a set of clipping areas and the part outside them.",
    docs=(
        "The clipping features are merged into one area first, so overlapping clippers never cut a feature twice. "
        "Each candidate then splits in two, keeping its attributes on both pieces:\n\n"
        "- **inside** holds the part that falls within the clipping area. A line crossing it keeps only the stretch inside.\n"
        "- **outside** holds what is left over.\n\n"
        "A candidate entirely on one side appears only on that side. A piece is dropped when it is empty, or when it is "
        "lower-dimensional than the candidate, such as the shared edge of a polygon that only touches the clipper."
    ),
    inputs=(InPort("candidate", "Candidates", requires_geometry=True), InPort("clipper", "Clipping areas", requires_geometry=True)),
    outputs=StaticPorts((
        OutPort("inside", "Inside", "The parts of candidates within the clipping area.", primary=True),
        OutPort("outside", "Outside", "The parts of candidates outside the clipping area."),
    )),
    params=ClipParams,
    compile=compile_clip,
    describe=lambda p: "Split at the clipping area",
    keywords=("cut", "cookie cutter", "intersection", "difference", "overlay", "mask", "crop", "erase", "trim"),
    examples=(
        Example(
            title="Two points inside a square, one outside",
            params={},
            inputs={"candidate": Fixture.wkt("POINT(144.955 -37.81)", "POINT(144.965 -37.805)", "POINT(144.99 -37.81)", name=["a", "b", "c"]),
                    "clipper": Fixture.wkt(_SQUARE, zone=["study"])},
            expect={"inside": Expect(count=2, columns=("name",), holds="name IN ('a', 'b') AND ST_GeometryType(geom) = 'ST_Point'"),
                    "outside": Expect(count=1, columns=("name",), rows=({"name": "c"},))},
        ),
        Example(
            title="Area, line and point against two overlapping clippers, and a square that only touches them",
            params={},
            inputs={
                "candidate": Fixture.wkt(
                    "POLYGON((144.90 -37.84, 144.94 -37.84, 144.94 -37.82, 144.90 -37.82, 144.90 -37.84))",
                    "LINESTRING(144.905 -37.83, 144.93 -37.83)",
                    "POINT(144.922 -37.83)",
                    "POLYGON((144.925 -37.835, 144.935 -37.835, 144.935 -37.825, 144.925 -37.825, 144.925 -37.835))",
                    name=["area", "line", "point", "touching"]),
                # The union is 144.91 to 144.925 by -37.835 to -37.825: 0.015 by 0.01 degrees.
                "clipper": Fixture.wkt("POLYGON((144.91 -37.835, 144.92 -37.835, 144.92 -37.825, 144.91 -37.825, 144.91 -37.835))",
                                       "POLYGON((144.915 -37.835, 144.925 -37.835, 144.925 -37.825, 144.915 -37.825, 144.915 -37.835))",
                                       zone=["one", "two"]),
            },
            expect={
                "inside": Expect(count=3, columns=("name",),
                                 holds="(name = 'area' AND abs(ST_Area(geom) - 0.00015) < 1e-9) OR (name = 'line' AND abs(ST_Length(geom) - 0.015) < 1e-9)"
                                       " OR (name = 'point' AND ST_GeometryType(geom) = 'ST_Point')"),
                "outside": Expect(count=3, columns=("name",),
                                  holds="(name = 'area' AND abs(ST_Area(geom) - 0.00065) < 1e-9) OR (name = 'line' AND abs(ST_Length(geom) - 0.01) < 1e-9)"
                                        " OR (name = 'touching' AND abs(ST_Area(geom) - 0.0001) < 1e-9)"),
            },
        ),
        Example(
            title="Real crashes from vic_road_crashes clipped to the real Fitzroy and Collingwood boundaries",
            params={},
            inputs={
                "candidate": Fixture.wkt("POINT(144.98357 -37.798885)", "POINT(144.97787 -37.798275)", "POINT(144.98323 -37.804977)",
                                         "POINT(144.98897 -37.799442)", "POINT(144.99171 -37.80752)", "POINT(144.97134 -37.79258)",
                                         "POINT(144.99603 -37.810093)",
                                         accident_no=["T20120000992", "T20120001057", "T20120001089", "T20120000258", "T20120000263",
                                                      "T20120000139", "T20120000245"]),
                "clipper": Fixture.wkt(_FITZROY, _COLLINGWOOD, locality=["FITZROY", "COLLINGWOOD"]),
            },
            expect={"inside": Expect(count=5, columns=("accident_no",)),
                    "outside": Expect(count=2, columns=("accident_no",), holds="accident_no IN ('T20120000139', 'T20120000245')")},
        ),
    ),
)
