"""The one registry of SQL functions GeoCanvas may emit.

It feeds three readers from one table: the typed wrappers transformer code calls
(`st.buffer(...)`), the manifest's function list for expression autocomplete, and the
user-expression allowlist in compiler/expr.py. The st_ and h3_ names are exactly the ones
research/databricks-spatial.md verified on the target warehouse, so code cannot emit an
unverified spatial function.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .sql import SqlExpr, join_exprs

Origin = Literal["st", "h3", "builtin", "agg", "window"]


@dataclass(frozen=True, slots=True)
class Fn:
    name: str
    """Canonical spelling used in rendered SQL."""
    origin: Origin
    user_callable: bool


_VERIFIED_ST = """
ST_AddPoint ST_Area ST_AsBinary ST_AsEWKB ST_AsEWKT ST_AsGeoJSON ST_AsText ST_AsWKB ST_AsWKT ST_Azimuth
ST_Boundary ST_Buffer ST_Centroid ST_ClosestPoint ST_Collect ST_Collect_Agg ST_ConcaveHull ST_Contains
ST_ConvexHull ST_Covers ST_Crosses ST_Difference ST_Dimension ST_Disjoint ST_Distance ST_DistanceSphere
ST_DistanceSpheroid ST_Dump ST_DWithin ST_EndPoint ST_Envelope ST_Envelope_Agg ST_Equals ST_EstimateSRID
ST_ExteriorRing ST_FlipCoordinates ST_Force2D ST_GeogFromEWKT ST_GeogFromGeoJSON ST_GeogFromText
ST_GeogFromWKB ST_GeogFromWKT ST_GeoHash ST_GeomFromEWKB ST_GeomFromEWKT ST_GeomFromGeoHash
ST_GeomFromGeoJSON ST_GeomFromText ST_GeomFromWKB ST_GeomFromWKT ST_GeometryN ST_GeometryType
ST_InteriorRingN ST_Intersection ST_Intersects ST_IsEmpty ST_IsValid ST_Length ST_M ST_MakeEnvelope
ST_MakeLine ST_MakePoint ST_MakePolygon ST_MakeValid ST_Multi ST_NDims ST_NPoints ST_NRings
ST_NumGeometries ST_NumInteriorRings ST_NumPoints ST_Overlaps ST_Perimeter ST_Point ST_PointFromGeoHash
ST_PointN ST_PointOnSurface ST_RemovePoint ST_Reverse ST_Rotate ST_Scale ST_SetPoint ST_SetSRID
ST_Simplify ST_SnapToGrid ST_SRID ST_StartPoint ST_Transform ST_Translate ST_Touches ST_Union
ST_Union_Agg ST_Within ST_X ST_XMax ST_XMin ST_Y ST_YMax ST_YMin ST_Z ST_ZMax ST_ZMin
to_geometry to_geography try_to_geometry try_to_geography
"""

_VERIFIED_H3 = """
h3_coverash3 h3_coverash3string h3_longlatash3 h3_longlatash3string h3_pointash3 h3_pointash3string
h3_polyfillash3 h3_polyfillash3string h3_tessellateaswkb h3_try_coverash3 h3_try_coverash3string
h3_try_polyfillash3 h3_try_polyfillash3string h3_try_tessellateaswkb h3_boundaryasgeojson
h3_boundaryaswkb h3_boundaryaswkt h3_centerasgeojson h3_centeraswkb h3_centeraswkt h3_h3tostring
h3_stringtoh3 h3_ischildof h3_ispentagon h3_isvalid h3_try_validate h3_validate h3_distance
h3_try_distance h3_hexring h3_kring h3_kringdistances h3_maxchild h3_minchild h3_resolution
h3_tochildren h3_toparent h3_compact h3_uncompact
"""

_BUILTIN_SCALAR = """
abs round bround floor ceil ceiling sqrt power pow exp ln log log10 log2 sign mod pmod greatest least
sin cos tan asin acos atan atan2 radians degrees pi
coalesce nullif nvl nvl2 ifnull if iff
concat concat_ws lower upper lcase ucase trim ltrim rtrim substring substr left right length char_length
replace regexp_replace regexp_extract regexp_like split split_part lpad rpad initcap format_number
format_string startswith endswith contains instr locate translate reverse repeat
year month day dayofmonth dayofweek dayofyear weekofyear hour minute second quarter date_format
to_date to_timestamp date_add date_sub datediff add_months months_between date_trunc trunc
make_date current_date current_timestamp
cast try_cast string int bigint double float decimal boolean date timestamp
size array element_at array_contains
xxhash64 md5 sha2 uuid rand random
"""

_AGG = "count count_if sum avg mean min max stddev stddev_samp variance median percentile_approx any_value first last collect_list collect_set approx_count_distinct"
_WINDOW = "row_number rank dense_rank ntile percent_rank cume_dist lag lead"


def _build() -> dict[str, Fn]:
    reg: dict[str, Fn] = {}
    for name in _VERIFIED_ST.split():
        reg[name.lower()] = Fn(name, "st", True)
    for name in _VERIFIED_H3.split():
        reg[name.lower()] = Fn(name, "h3", True)
    for name in _BUILTIN_SCALAR.split():
        reg[name.lower()] = Fn(name, "builtin", name not in {"uuid", "rand", "random", "current_timestamp"})
    for name in _AGG.split():
        reg[name.lower()] = Fn(name, "agg", False)
    for name in _WINDOW.split():
        reg[name.lower()] = Fn(name, "window", False)
    return reg


FUNCTIONS: dict[str, Fn] = _build()


def call(name: str, *args: SqlExpr) -> SqlExpr:
    fn = FUNCTIONS.get(name.lower())
    if fn is None:
        raise KeyError(f"{name} is not in the verified function registry")
    return SqlExpr(f"{fn.name}({join_exprs(args)})")


class _Namespace:
    """`st.buffer(g, d)` renders ST_Buffer(g, d); unknown names fail at the call site."""

    def __init__(self, prefix: str) -> None:
        self._prefix = prefix

    def __getattr__(self, name: str):
        key = f"{self._prefix}{name}".lower()
        if key not in FUNCTIONS:
            raise AttributeError(f"{self._prefix}{name} is not a verified function")
        return lambda *args: call(key, *args)


st = _Namespace("st_")
h3 = _Namespace("h3_")
fn = _Namespace("")


def user_callable_names() -> tuple[str, ...]:
    return tuple(sorted(f.name for f in FUNCTIONS.values() if f.user_callable))
