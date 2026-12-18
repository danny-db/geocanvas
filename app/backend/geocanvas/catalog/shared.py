"""Parameter models shared by more than one transformer."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

if TYPE_CHECKING:
    from ..compiler.sql import Schema


class GeometrySource(BaseModel):
    """How a reader builds `geom`. `auto` picks the table's GEOMETRY column, then a
    longitude/latitude pair, then a WKT text column."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: Literal["auto", "geometry", "lonlat", "wkt", "none"] = "auto"
    column: str | None = Field(None, description="GEOMETRY or WKT column, for those modes.")
    lon: str | None = Field(None, description="Longitude (x) column, for lonlat.")
    lat: str | None = Field(None, description="Latitude (y) column, for lonlat.")
    srid: int | None = Field(None, ge=1, le=999_999, description="SRID of the coordinates. Defaults to 4326 for lonlat and WKT.")


class FeatureRow(BaseModel):
    """One literal feature: geometry as WKT or GeoJSON, plus attributes."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    wkt: str | None = None
    geojson: str | dict | None = None
    attributes: dict[str, JsonValue] = {}

    @model_validator(mode="after")
    def _one_geometry(self) -> FeatureRow:
        if (self.wkt is None) == (self.geojson is None):
            raise ValueError("give exactly one of wkt or geojson")
        return self


_LON = re.compile(r"^(lon|lng|long|longitude|x|x_coord)$", re.I)
_LAT = re.compile(r"^(lat|latitude|y|y_coord)$", re.I)
_WKT = re.compile(r"^(wkt|geom_wkt|geometry_wkt|the_geom|shape_wkt)$", re.I)
_NUMERIC = ("double", "float", "decimal", "int", "bigint", "smallint")


def _geometry_column(schema: "Schema") -> str | None:
    geoms = [c for c in schema.columns if c.geometry is not None or (c.type or "").lower().startswith(("geometry", "geography"))]
    candidates = [c for c in geoms if c.name.lower() in ("geom", "geometry", "shape")] or geoms
    return candidates[0].name if candidates else None


def detect_geometry(schema: "Schema") -> GeometrySource:
    """How read_table's auto mode builds geometry for a table: GEOMETRY column, then lon/lat, then WKT."""
    if (col := _geometry_column(schema)) is not None:
        return GeometrySource(mode="geometry", column=col)
    lon = next((c.name for c in schema.columns if _LON.match(c.name) and (c.type or "").lower().startswith(_NUMERIC)), None)
    lat = next((c.name for c in schema.columns if _LAT.match(c.name) and (c.type or "").lower().startswith(_NUMERIC)), None)
    if lon and lat:
        return GeometrySource(mode="lonlat", lon=lon, lat=lat)
    wkt = next((c.name for c in schema.columns if _WKT.match(c.name) and (c.type or "").lower() == "string"), None)
    if wkt:
        return GeometrySource(mode="wkt", column=wkt)
    return GeometrySource(mode="none")
