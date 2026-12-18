from __future__ import annotations

from typing import Literal

from pydantic import Field

from geocanvas.catalog.params import Params
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.compiler import NodeCtx, Select, SqlExpr, h3, lit, sql, st


class H3CellsParams(Params):
    mode: Literal["point", "cover", "polyfill"] = Field(
        "point", description="point gives the one cell at each point (or centroid); cover gives every cell the geometry touches; polyfill gives the cells whose centres lie inside a polygon.")
    resolution: int = Field(9, ge=0, le=15, description="H3 resolution, 0 (continent-sized) to 15 (about 1 m2). 9 is about 0.1 km2 per cell.")
    geometry: Literal["keep", "cell"] = Field("keep", description="keep the original geometry, or replace it with the hexagon of the cell.")


def _cells(g: SqlExpr, p: H3CellsParams) -> SqlExpr:
    res = lit(p.resolution)
    if p.mode == "point":
        centre = st.centroid(g)
        return h3.longlatash3(st.x(centre), st.y(centre), res)
    if p.mode == "polyfill":
        # The try_ form returns NULL for points and lines, which explode turns into no rows instead of a failed run.
        return sql("explode({cells})", cells=h3.try_polyfillash3(st.asbinary(g), res))
    # The H3 cover parser rejects points, so (multi)points take the cell of each point instead.
    each = SqlExpr("p")
    points = sql("array_distinct(transform({parts}, p -> {cell}))", parts=st.dump(g), cell=h3.longlatash3(st.x(each), st.y(each), res))
    return sql("explode(CASE WHEN {dim} = 0 THEN {points} ELSE {cover} END)", dim=st.dimension(g), points=points, cover=h3.coverash3(st.asbinary(g), res))


def compile_h3_cells(c: NodeCtx[H3CellsParams]) -> dict[str, Select]:
    src = c.input("in")
    lonlat = src.geom if src.srid == 4326 else st.transform(src.geom, lit(4326))
    indexed = Select.over(src).with_column("h3_cell", _cells(lonlat, c.params))
    if c.params.geometry == "keep":
        return {"out": indexed}
    cells = c.stage("cells", indexed)
    return {"out": Select.over(cells).replace_geom(st.geomfromwkt(h3.boundaryaswkt(cells.col("h3_cell")), lit(4326)), 4326)}


# 615838891036901375 is the resolution 8 cell holding Flinders Street Station; this is its hexagon.
_PARENT_HEX = (
    "POLYGON((144.968857187 -37.820176644, 144.970056127 -37.815070369, 144.965091718 -37.81165939, "
    "144.958928395 -37.813354405, 144.957728813 -37.818460483, 144.962693197 -37.821871743, 144.968857187 -37.820176644))"
)
# A 20 m square in MGA zone 55 around the centre of a resolution 7 cell (edges about 1.2 km), so it touches only that cell.
_SMALL_SQUARE_MGA = "POLYGON((320771.87 5812551.95, 320791.87 5812551.95, 320791.87 5812571.95, 320771.87 5812571.95, 320771.87 5812551.95))"
_HEX_OF_CELL = "ST_GeomFromWKT(h3_boundaryaswkt(h3_cell), 4326)"

TRANSFORMER = Transformer(
    kind="h3_cells",
    label="H3 Cells",
    role=Role.TRANSFORMER,
    category=Category.GRIDS,
    summary="Index features on the H3 hexagon grid, as one cell per point or every cell covering a shape.",
    docs=(
        "Adds **h3_cell**, a 64-bit H3 cell id, so features can be counted, joined and mapped on a regular hexagon grid.\n\n"
        "- **point**: one cell per feature, at the point itself or at the centroid of a line or area.\n"
        "- **cover**: one feature per cell that the geometry touches, so the cells together cover it completely. Points get "
        "the cell they sit in.\n"
        "- **polyfill**: one feature per cell whose centre is inside a polygon. Small polygons can get no cells at a coarse "
        "resolution, and points and lines get none.\n\n"
        "With geometry **cell**, each feature's geometry becomes its hexagon in 4326, ready to map. With **keep** the "
        "original geometry and SRID stay. H3 works in longitude and latitude, so other coordinate systems are converted first."
    ),
    inputs=(InPort("in", "Features", requires_geometry=True),),
    outputs=StaticPorts((OutPort("out", "Cells", "Features with their H3 cell; one row per cell for cover and polyfill.", primary=True),)),
    params=H3CellsParams,
    compile=compile_h3_cells,
    describe=lambda p: f"H3 {p.mode} at resolution {p.resolution}" + (", as hexagons" if p.geometry == "cell" else ""),
    keywords=("h3 hexagonal indexer", "h3", "hexagon", "hex", "grid", "bin", "index", "tessellate", "polyfill"),
    examples=(
        Example(
            title="The resolution 9 cell of a point contains the point",
            params={"mode": "point", "resolution": 9},
            inputs={"in": Fixture.wkt("POINT(144.9631 -37.8136)", name=["Flinders St"])},
            expect={"out": Expect(count=1, columns=("name", "h3_cell"),
                                  holds=f"h3_resolution(h3_cell) = 9 AND ST_SRID(geom) = 4326 AND ST_GeometryType(geom) = 'ST_Point' AND ST_Contains({_HEX_OF_CELL}, geom)")},
        ),
        Example(
            title="A polygon indexed at its centroid, replaced by the hexagon",
            params={"mode": "point", "resolution": 8, "geometry": "cell"},
            inputs={"in": Fixture.wkt("POLYGON((144.962 -37.815, 144.964 -37.815, 144.964 -37.813, 144.962 -37.813, 144.962 -37.815))", name=["block"])},
            expect={"out": Expect(count=1, columns=("name", "h3_cell"),
                                  holds="h3_resolution(h3_cell) = 8 AND ST_SRID(geom) = 4326 AND ST_GeometryType(geom) = 'ST_Polygon' AND ST_NPoints(geom) = 7 "
                                        "AND ST_Contains(geom, ST_Point(144.963, -37.814, 4326))")},
        ),
        Example(
            title="Polyfilling a resolution 8 hexagon at resolution 9 gives its 7 children",
            params={"mode": "polyfill", "resolution": 9, "geometry": "cell"},
            inputs={"in": Fixture.wkt(_PARENT_HEX, name=["parent"])},
            expect={"out": Expect(count=7, columns=("name", "h3_cell"),
                                  holds="h3_toparent(h3_cell, 8) = 615838891036901375 AND h3_resolution(h3_cell) = 9 AND ST_SRID(geom) = 4326")},
        ),
        Example(
            title="Covering a small MGA square keeps its geometry and SRID",
            params={"mode": "cover", "resolution": 7},
            inputs={"in": Fixture.wkt(_SMALL_SQUARE_MGA, srid=7855, name=["site"])},
            expect={"out": Expect(count=1, columns=("name", "h3_cell"),
                                  holds=f"ST_SRID(geom) = 7855 AND h3_resolution(h3_cell) = 7 AND ST_Contains({_HEX_OF_CELL}, ST_Transform(geom, 4326))")},
        ),
        Example(
            title="Covering a multi-point gives one row per distinct cell",
            params={"mode": "cover", "resolution": 9},
            inputs={"in": Fixture.wkt("MULTIPOINT((144.96 -37.81), (144.97 -37.82), (144.96 -37.81))", name=["stops"])},
            expect={"out": Expect(count=2, columns=("name", "h3_cell"),
                                  holds=f"h3_resolution(h3_cell) = 9 AND ST_GeometryType(geom) = 'ST_MultiPoint' AND ST_Intersects({_HEX_OF_CELL}, geom)")},
        ),
    ),
)
