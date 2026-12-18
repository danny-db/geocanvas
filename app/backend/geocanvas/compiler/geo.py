"""Geometry, SRID and unit rules, in one place.

Metres on geographic data: a unary operation runs in each feature's own UTM
zone, `ST_Transform(op(ST_Transform(g, ST_EstimateSRID(g))), srid)`, which types back to
geometry(srid) and is accurate anywhere (a 50 m buffer measured 7,821 m2 against the
ideal 7,854). A binary operation (within a distance, nearest) moves both sides into one
UTM zone chosen from the left side's extent. Measurements use GEOGRAPHY, which is metres
on the WGS84 spheroid. Projected SRIDs in metres use the GEOMETRY functions directly.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Literal, Sequence

from pydantic import BaseModel, model_validator

from .functions import st
from .sql import FromRel, Geometry, Proj, Rel, Select, SqlExpr, lit, sql

GEOGRAPHIC = {4326, 4283, 7844, 4269, 4258}


def is_projected_metres(srid: int) -> bool:
    return (
        srid in {3111, 7899, 3577, 3112, 2193, 27700, 2154, 25832, 3035}
        or 28348 <= srid <= 28358  # GDA94 MGA zones
        or 7846 <= srid <= 7859  # GDA2020 MGA zones
        or 32601 <= srid <= 32660  # WGS 84 UTM north
        or 32701 <= srid <= 32760  # WGS 84 UTM south
    )


COMMON_SRIDS: tuple[tuple[int, str], ...] = (
    (4326, "WGS 84 (longitude, latitude)"),
    (7844, "GDA2020 (longitude, latitude)"),
    (7855, "GDA2020 / MGA zone 55 (metres)"),
    (7854, "GDA2020 / MGA zone 54 (metres)"),
    (28355, "GDA94 / MGA zone 55 (metres)"),
    (3111, "GDA94 / Vicgrid (metres)"),
    (3577, "GDA94 / Australian Albers (metres)"),
    (3857, "Web Mercator (display)"),
)


class Length(BaseModel):
    """A distance. Accepts 50 (metres), "50 m", "2 km", "0.01 native" (SRID units), or
    {"value": 2, "unit": "km"}."""

    value: float
    unit: Literal["m", "km", "native"] = "m"

    @model_validator(mode="before")
    @classmethod
    def _parse(cls, raw):
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            return {"value": raw, "unit": "m"}
        if isinstance(raw, str):
            text = raw.strip().lower().replace("metres", "m").replace("meters", "m").replace("metre", "m")
            for unit in ("km", "native", "m"):
                if text.endswith(unit):
                    return {"value": float(text[: -len(unit)].strip()), "unit": unit}
            return {"value": float(text), "unit": "m"}
        return raw

    @property
    def metres(self) -> float:
        return self.value * 1000 if self.unit == "km" else self.value

    def __str__(self) -> str:
        return f"{self.value:g} {self.unit}"


def _utm(g: SqlExpr, srid: int) -> SqlExpr:
    """An SRID expression for the feature's UTM zone. Non-4326 input is placed via 4326."""
    base = g if srid == 4326 else st.transform(g, lit(4326))
    return st.estimatesrid(base)


def in_metres(g: SqlExpr, srid: int, op: Callable[[SqlExpr], SqlExpr]) -> SqlExpr:
    """Apply a metre-based unary op to g and return geometry in the original SRID."""
    if is_projected_metres(srid):
        return op(g)
    projected = st.transform(g, _utm(g, srid))
    return st.transform(op(projected), lit(srid))


def buffer(g: SqlExpr, srid: int, distance: Length) -> SqlExpr:
    if distance.unit == "native":
        return st.buffer(g, lit(distance.value))
    return in_metres(g, srid, lambda x: st.buffer(x, lit(distance.metres)))


def simplify(g: SqlExpr, srid: int, tolerance: Length) -> SqlExpr:
    if tolerance.unit == "native":
        return st.simplify(g, lit(tolerance.value))
    return in_metres(g, srid, lambda x: st.simplify(x, lit(tolerance.metres)))


@dataclass(frozen=True)
class MetricFrame:
    """How a binary metre operation sees both sides: an SRID expression shared by both."""

    srid_expr: SqlExpr
    native: bool

    def place(self, g: SqlExpr, srid: int) -> SqlExpr:
        if self.native:
            return g
        source = g if srid == 4326 else st.transform(g, lit(4326))
        return st.transform(source, self.srid_expr)


def metric_frame(left: Rel, srid: int) -> MetricFrame:
    """One UTM zone for a two-input metre operation, from the centre of the left side's
    extent (verified: a scalar-subquery SRID works and joins stay fast)."""
    if is_projected_metres(srid):
        return MetricFrame(lit(srid), native=True)
    base = "geom" if srid == 4326 else f"ST_Transform(geom, 4326)"
    return MetricFrame(SqlExpr(f"(SELECT ST_EstimateSRID(ST_Centroid(ST_Envelope_Agg({base}))) FROM {left.cte})"), native=False)


def measure(g: SqlExpr, srid: int, what: Literal["area", "length", "perimeter"], unit: str) -> SqlExpr:
    """Metres on the spheroid for geographic data, SRID units when unit is native."""
    if unit == "native":
        base = {"area": st.area, "length": st.length, "perimeter": st.perimeter}[what](g)
        return base
    if is_projected_metres(srid):
        metric = {"area": st.area, "length": st.length, "perimeter": st.perimeter}[what](g)
    else:
        geog = st.geogfromwkb(st.asbinary(g if srid == 4326 else st.transform(g, lit(4326))))
        metric = {"area": st.area, "length": st.length, "perimeter": st.perimeter}[what](geog)
    factor = {"m": 1.0, "m2": 1.0, "km": 1e-3, "km2": 1e-6, "ha": 1e-4}.get(unit, 1.0)
    return metric if factor == 1.0 else sql("{m} * {f}", m=metric, f=lit(factor))


def display_geojson(g: SqlExpr, srid: int, tolerance_deg: float) -> SqlExpr:
    """Map display only: GeoJSON in 4326, lightly simplified. Never used for data."""
    in_4326 = g if srid == 4326 else st.transform(g, lit(4326))
    return st.asgeojson(st.simplify(in_4326, lit(tolerance_deg)))


def persistable(g: SqlExpr, srid: int) -> SqlExpr:
    """The one place a writer could force a concrete GEOMETRY(srid). Every constructor,
    overlay, aggregate and transform we emit already types as geometry(srid) (verified in
    research/probes/synthesis_probes.sql), so this is the identity today."""
    return g


def dissolve(rel: Rel, keys: Sequence[str], how: Literal["union", "collect"] = "union", aggregates: Sequence[Proj] = ()) -> Select:
    """GROUP BY the keys with ST_Union_Agg (merge) or ST_Collect_Agg (keep parts) of geom.
    No keys means one feature for the whole input."""
    agg = st.union_agg(rel.geom) if how == "union" else st.collect_agg(rel.geom)
    projs = tuple(Proj(k, rel.col(k)) for k in keys) + tuple(aggregates) + (Proj("geom", agg, Geometry(rel.srid)),)
    return Select(projs, FromRel(rel), group_by=tuple(rel.col(k) for k in keys))
