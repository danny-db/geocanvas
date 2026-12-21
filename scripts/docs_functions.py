"""Write docs/11-functions.md: every function a GeoCanvas expression may call, from the app's own registry.

    .venv/bin/python scripts/docs_functions.py          # rewrite the page
    .venv/bin/python scripts/docs_functions.py --check  # exit 1 if the page is out of date (used by the tests)

The list comes from geocanvas.compiler.functions.FUNCTIONS, the same registry the expression allowlist reads, so the
page can't promise a function the app refuses. Each name links to its page in the Databricks SQL reference.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app" / "backend"))
os.environ.setdefault("GEOCANVAS_WRITE_SCHEMA", "main.geocanvas")  # settings import needs these, nothing connects
os.environ.setdefault("DATABRICKS_WAREHOUSE_ID", "docs")

from geocanvas.compiler.functions import FUNCTIONS  # noqa: E402

PAGE = ROOT / "docs" / "11-functions.md"
DOCS = "https://docs.databricks.com/aws/en/sql/language-manual/functions/{}"

# The handful a GIS analyst reaches for first, with what each is for.
FAVOURITES = [
    ("ST_X / ST_Y", "st_x", "The longitude and latitude (or easting and northing) of a point: `round(ST_X(geom), 5)`"),
    ("ST_Area", "st_area", "Area, in the units of the coordinate system. For square metres anywhere, use the Measure transformer."),
    ("ST_Length", "st_length", "Length of a line, in the units of the coordinate system."),
    ("ST_DistanceSpheroid", "st_distancespheroid", "Distance in metres between two longitude and latitude points."),
    ("ST_GeometryType", "st_geometrytype", "The kind of shape, such as `ST_Polygon`: `ST_GeometryType(geom) = 'ST_Point'`"),
    ("ST_NumPoints", "st_numpoints", "How many vertices a shape has, handy before and after Simplify."),
    ("ST_IsValid", "st_isvalid", "True when the shape is valid: `NOT ST_IsValid(geom)` finds the broken ones."),
    ("ST_AsText", "st_astext", "The shape as WKT text, to show or export it."),
    ("ST_SRID", "st_srid", "The coordinate system code of the shape: `ST_SRID(geom) = 4326`"),
    ("h3_longlatash3", "h3_longlatash3", "The H3 cell of a longitude and latitude, at a resolution."),
]


def _links(names: list[str]) -> str:
    return " · ".join(f"[`{n}`]({DOCS.format(n.lower())})" for n in names)


def render() -> str:
    callable_ = [f for f in FUNCTIONS.values() if f.user_callable]
    by = {o: sorted(f.name for f in callable_ if f.origin == o) for o in ("st", "h3", "builtin")}
    lines = [
        "# 11. Functions you can use",
        "",
        "[← Lakeflow Designer](09-lakeflow-designer.md) · [User guide](README.md)",
        "",
        "These are the Databricks SQL functions you can call in a formula or condition: in [Calculate](transformers/calculate.md), "
        "[Test Condition](transformers/test_condition.md), [Route by Conditions](transformers/route_by_conditions.md) and the "
        "**Filter** of [Read Table](transformers/read_table.md). GeoCanvas checks every expression against this list before it "
        "runs, and a function that isn't here shows an error under the setting, naming it.",
        "",
        f"There are {len(callable_)} of them: {len(by['st'])} spatial, {len(by['h3'])} for the H3 grid and {len(by['builtin'])} "
        "general ones. Each name links to its page in the Databricks SQL reference.",
        "",
        "!!! tip \"Geometry is called `geom`\"",
        "    Inside a formula, the feature's geometry is `geom`, as in `ST_X(geom)`. Spatial functions work in the units of the "
        "coordinate system, which are degrees for longitude and latitude. For distances and areas in metres, the transformers "
        "(Buffer, Measure, Nearest Neighbour and others) handle the conversion for you. See "
        "[Coordinate systems and units](05-coordinate-systems.md).",
        "",
        "## The ones you'll use most",
        "",
        "| Function | What it's for |",
        "|---|---|",
        *[f"| [`{label}`]({DOCS.format(key)}) | {what} |" for label, key, what in FAVOURITES],
        "",
        f"## Spatial ({len(by['st'])})",
        "",
        _links(by["st"]),
        "",
        f"## H3 grid ({len(by['h3'])})",
        "",
        _links(by["h3"]),
        "",
        f"## General ({len(by['builtin'])})",
        "",
        "Text, numbers, dates, conversions and logic.",
        "",
        _links(by["builtin"]),
        "",
        "Statistics such as `count`, `sum` and `avg` aren't available in formulas: use [Summary Statistics]"
        "(transformers/summary_statistics.md) or [Dissolve](transformers/dissolve.md) instead.",
        "",
        "*This page is generated from the app's function list by `scripts/docs_functions.py`.*",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    text = render()
    if "--check" in sys.argv:
        current = PAGE.read_text() if PAGE.exists() else ""
        if current != text:
            sys.exit(f"{PAGE.relative_to(ROOT)} is out of date: run scripts/docs_functions.py")
        print(f"{PAGE.relative_to(ROOT)} is up to date")
    else:
        PAGE.write_text(text)
        print(f"wrote {PAGE.relative_to(ROOT)}")
