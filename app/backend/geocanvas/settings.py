"""Every deployment-specific value, read once from env at startup.

In a Databricks App, the bundle (databricks.yml) sets these, so porting the app to another
workspace means editing config only. Running locally, export the same variables (README);
the model endpoints default to the Foundation Model API names.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache


class SettingsError(RuntimeError):
    pass


@dataclass(frozen=True)
class Settings:
    in_apps: bool
    host: str | None
    warehouse_id: str
    serving_endpoint: str
    fallback_endpoint: str | None
    write_schema: tuple[str, str]
    workflows_table: str
    search_catalogs: tuple[str, ...]
    preview_limit_max: int
    local_profile: str | None


def _required(name: str, local_default: str | None, in_apps: bool) -> str:
    value = os.getenv(name, "").strip()
    if value:
        return value
    if in_apps:
        raise SettingsError(f"{name} is not set; add it to the app's env in databricks.yml")
    if local_default is None:
        raise SettingsError(f"{name} is not set; export it before starting the app locally (see README)")
    return local_default


@lru_cache(maxsize=1)
def load_settings() -> Settings:
    in_apps = bool(os.getenv("DATABRICKS_APP_NAME") or os.getenv("DATABRICKS_APP_PORT"))
    write = _required("GEOCANVAS_WRITE_SCHEMA", None, in_apps)
    parts = tuple(write.split("."))
    if len(parts) != 2 or not all(parts):
        raise SettingsError(f"GEOCANVAS_WRITE_SCHEMA must be catalog.schema, got {write!r}")
    host = os.getenv("DATABRICKS_HOST")
    if host and not host.startswith("http"):
        host = "https://" + host
    return Settings(
        in_apps=in_apps,
        host=host,
        warehouse_id=_required("DATABRICKS_WAREHOUSE_ID", None, in_apps),
        serving_endpoint=_required("GEOCANVAS_SERVING_ENDPOINT", "databricks-claude-opus-5-5", in_apps),
        fallback_endpoint=os.getenv("GEOCANVAS_FALLBACK_ENDPOINT", "databricks-claude-sonnet-5-5") or None,
        write_schema=(parts[0], parts[1]),
        workflows_table=os.getenv("GEOCANVAS_WORKFLOWS_TABLE") or f"{write}.workflows",
        search_catalogs=tuple(c.strip() for c in (os.getenv("GEOCANVAS_SEARCH_CATALOGS") or parts[0]).split(",") if c.strip()),
        preview_limit_max=int(os.getenv("GEOCANVAS_PREVIEW_LIMIT_MAX", "2000")),
        local_profile=None if in_apps else (os.getenv("GEOCANVAS_LOCAL_PROFILE") or None),
    )
