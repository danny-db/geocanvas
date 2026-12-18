"""The transformer catalog: one file per transformer in catalog/transformers/."""
from functools import lru_cache

from .spec import Catalog


@lru_cache(maxsize=1)
def get_catalog() -> Catalog:
    return Catalog.discover()
