"""The transformer definition and the catalog.

One file per transformer under catalog/transformers/<kind>.py exports TRANSFORMER.
Catalog.discover() imports them all, so adding a transformer adds one file. The palette,
parameter forms, canvas ports, agent catalog reference, compiler and warehouse tests all
derive from that one object.
"""
from __future__ import annotations

import enum
import hashlib
import importlib
import json
import pkgutil
import re
from dataclasses import dataclass, field
from functools import cached_property
from typing import TYPE_CHECKING, Any, Callable, Generic, Iterator, Literal, Mapping, Sequence, TypeVar

from pydantic import JsonValue

from ..compiler.functions import user_callable_names
from ..domain import SLUG, Doc
from .params import ParamSpec, Params, param_specs

if TYPE_CHECKING:
    from ..compiler.compile import Emit, NodeCtx


class Role(enum.StrEnum):
    READER = "reader"
    TRANSFORMER = "transformer"
    WRITER = "writer"


class Category(enum.StrEnum):
    """Declaration order is palette order."""

    SOURCES = "sources"
    ATTRIBUTES = "attributes"
    FILTERS = "filters"
    AGGREGATE = "aggregate"
    JOINS = "joins"
    GEOMETRY = "geometry"
    MEASURE = "measure"
    GRIDS = "grids"
    SINKS = "sinks"


_CATEGORY_ORDER = {c: i for i, c in enumerate(Category)}


@dataclass(frozen=True, slots=True)
class InPort:
    name: str
    label: str
    requires_geometry: bool = False
    optional: bool = False


@dataclass(frozen=True, slots=True)
class OutPort:
    name: str
    label: str
    doc: str = ""
    primary: bool = False
    """The agent's verification gate wants previews of primary ports that end a branch.
    Secondary ports (failed, rejected, unfiltered, unjoined) are exempt."""


@dataclass(frozen=True, slots=True)
class StaticPorts:
    ports: tuple[OutPort, ...]


@dataclass(frozen=True, slots=True)
class PerRowPorts:
    """One output port per row of a rows parameter, plus fixed extras such as `unfiltered`."""

    param: str
    name_field: str
    row_port: OutPort
    extra: tuple[OutPort, ...] = ()


OutputPorts = StaticPorts | PerRowPorts
_SLUG = re.compile(SLUG)


def resolve_ports(outputs: OutputPorts | None, params: Mapping[str, Any]) -> tuple[str, ...]:
    """Output port names from raw params, so the canvas can run the same rule before any
    compile. frontend/src/workflow/ports.ts mirrors this; tests/backend/test_ports.py writes
    the shared conformance vectors."""
    if outputs is None:
        return ()
    if isinstance(outputs, StaticPorts):
        return tuple(p.name for p in outputs.ports)
    names: list[str] = []
    rows = params.get(outputs.param) or []
    if isinstance(rows, list):
        for row in rows:
            value = row.get(outputs.name_field) if isinstance(row, dict) else None
            if isinstance(value, str) and _SLUG.match(value) and value not in names:
                names.append(value)
    for extra in outputs.extra:
        if extra.name not in names:
            names.append(extra.name)
    return tuple(names)


# ---- Examples: test case, docs example and agent example in one


@dataclass(frozen=True)
class Fixture:
    """Inline input rows, compiled through the same path as create_features."""

    features: tuple[dict[str, Any], ...]
    srid: int = 4326

    @staticmethod
    def wkt(*wkts: str, srid: int = 4326, **attrs: Sequence[JsonValue]) -> Fixture:
        rows = []
        for i, w in enumerate(wkts):
            rows.append({"wkt": w, "attributes": {k: v[i] for k, v in attrs.items()}})
        return Fixture(tuple(rows), srid)


@dataclass(frozen=True)
class Expect:
    count: int | None = None
    holds: str | None = None
    """A boolean SQL predicate every output row must satisfy, over the port's columns."""
    columns: tuple[str, ...] | None = None
    """Exact output attribute names (geometry excluded), checked against DESCRIBE QUERY."""
    rows: tuple[Mapping[str, JsonValue], ...] | None = None
    """Subset match on these attributes, order-insensitive. Floats compare to 1e-6."""


@dataclass(frozen=True)
class Example:
    title: str
    params: Mapping[str, JsonValue]
    inputs: Mapping[str, Fixture] = field(default_factory=dict)
    expect: Mapping[str, Expect] = field(default_factory=dict)
    writes_geometry_srid: int | None = None
    """Writers only: the written table's geom column must be geometry(<srid>) (P5)."""


P = TypeVar("P", bound=Params)


@dataclass(frozen=True)
class Transformer(Generic[P]):
    kind: str
    label: str
    role: Role
    category: Category
    summary: str
    """One line for the palette, Quick Add and the agent's catalog reference."""
    docs: str
    """Markdown for the docs panel, in our own words."""
    inputs: tuple[InPort, ...]
    outputs: OutputPorts | None
    params: type[P]
    compile: Callable[[NodeCtx[P]], Emit]
    describe: Callable[[P], str]
    """The summary under the node, also used in the agent's view of the workflow."""
    examples: tuple[Example, ...]
    sources: Callable[[P], tuple[str, ...]] = lambda _p: ()
    """Readers name the tables they need schemas for, so the server resolves them first."""
    keywords: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        problems = []
        if not _SLUG.match(self.kind):
            problems.append("kind must be a slug")
        if not self.examples:
            problems.append("needs at least one example (it is the warehouse test)")
        if self.role is Role.READER and self.inputs:
            problems.append("a reader has no inputs")
        if self.role is Role.WRITER and self.outputs is not None:
            problems.append("a writer has no outputs")
        if self.role is not Role.WRITER and self.outputs is None:
            problems.append("only writers have no outputs")
        names = [p.name for p in self.inputs]
        if len(set(names)) != len(names):
            problems.append("duplicate input port names")
        if isinstance(self.outputs, StaticPorts):
            outs = [p.name for p in self.outputs.ports]
            if len(set(outs)) != len(outs):
                problems.append("duplicate output port names")
            if not any(p.primary for p in self.outputs.ports):
                problems.append("needs a primary output port")
        if isinstance(self.outputs, PerRowPorts) and self.outputs.param not in self.params.model_fields:
            problems.append(f"PerRowPorts.param {self.outputs.param!r} is not a parameter")
        if problems:
            raise ValueError(f"transformer {self.kind!r}: " + "; ".join(problems))


# ---- Manifest (wire)


class InPortSpec(Doc):
    name: str
    label: str
    requires_geometry: bool
    optional: bool


class OutPortSpec(Doc):
    name: str
    label: str
    doc: str
    primary: bool


class StaticPortsSpec(Doc):
    kind: Literal["static"] = "static"
    ports: tuple[OutPortSpec, ...]


class PerRowPortsSpec(Doc):
    kind: Literal["per_row"] = "per_row"
    param: str
    name_field: str
    row_port: OutPortSpec
    extra: tuple[OutPortSpec, ...]


class ExampleSpec(Doc):
    title: str
    params: dict[str, JsonValue]


class TransformerSpec(Doc):
    kind: str
    label: str
    role: Role
    category: Category
    summary: str
    docs_md: str
    keywords: tuple[str, ...]
    inputs: tuple[InPortSpec, ...]
    outputs: StaticPortsSpec | PerRowPortsSpec | None
    params: tuple[ParamSpec, ...]
    examples: tuple[ExampleSpec, ...]


class CatalogManifest(Doc):
    version: str
    transformers: tuple[TransformerSpec, ...]
    functions: tuple[str, ...]
    """Functions allowed in user expressions, for autocomplete."""


def _out(p: OutPort) -> OutPortSpec:
    return OutPortSpec(name=p.name, label=p.label, doc=p.doc, primary=p.primary)


def _spec(t: Transformer[Any]) -> TransformerSpec:
    default_input = t.inputs[0].name if t.inputs else "in"
    outputs: StaticPortsSpec | PerRowPortsSpec | None
    if isinstance(t.outputs, StaticPorts):
        outputs = StaticPortsSpec(ports=tuple(_out(p) for p in t.outputs.ports))
    elif isinstance(t.outputs, PerRowPorts):
        outputs = PerRowPortsSpec(param=t.outputs.param, name_field=t.outputs.name_field,
                                  row_port=_out(t.outputs.row_port), extra=tuple(_out(p) for p in t.outputs.extra))
    else:
        outputs = None
    return TransformerSpec(
        kind=t.kind, label=t.label, role=t.role, category=t.category, summary=t.summary, docs_md=t.docs,
        keywords=t.keywords,
        inputs=tuple(InPortSpec(name=p.name, label=p.label, requires_geometry=p.requires_geometry, optional=p.optional) for p in t.inputs),
        outputs=outputs,
        params=param_specs(t.params, default_input=default_input),
        examples=tuple(ExampleSpec(title=e.title, params=dict(e.params)) for e in t.examples),
    )


class Catalog:
    def __init__(self, transformers: Sequence[Transformer[Any]]) -> None:
        kinds = [t.kind for t in transformers]
        dupes = {k for k in kinds if kinds.count(k) > 1}
        if dupes:
            raise ValueError(f"duplicate transformer kinds: {sorted(dupes)}")
        self._items = tuple(sorted(transformers, key=lambda t: (_CATEGORY_ORDER[t.category], t.label)))
        self._by_kind = {t.kind: t for t in self._items}

    @staticmethod
    def discover(package: str = "geocanvas.catalog.transformers") -> Catalog:
        pkg = importlib.import_module(package)
        found = []
        for info in pkgutil.iter_modules(pkg.__path__):
            module = importlib.import_module(f"{package}.{info.name}")
            t = getattr(module, "TRANSFORMER", None)
            if t is None:
                raise ValueError(f"{module.__name__} has no TRANSFORMER")
            if t.kind != info.name:
                raise ValueError(f"{module.__name__} defines kind {t.kind!r}; the file name must equal the kind")
            found.append(t)
        return Catalog(found)

    def get(self, kind: str) -> Transformer[Any] | None:
        return self._by_kind.get(kind)

    def __iter__(self) -> Iterator[Transformer[Any]]:
        return iter(self._items)

    def __len__(self) -> int:
        return len(self._items)

    @property
    def kinds(self) -> tuple[str, ...]:
        return tuple(self._by_kind)

    @cached_property
    def _manifest(self) -> CatalogManifest:
        specs = tuple(_spec(t) for t in self._items)
        functions = user_callable_names()
        body = json.dumps([s.model_dump(mode="json") for s in specs] + list(functions), sort_keys=True)
        return CatalogManifest(version=hashlib.sha256(body.encode()).hexdigest()[:12], transformers=specs, functions=functions)

    def manifest(self) -> CatalogManifest:
        return self._manifest
