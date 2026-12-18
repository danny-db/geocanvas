"""The compiler's relation IR.

Names and geometry are structural: the compiler writes every SELECT list, so it knows the
attribute names and each geometry's SRID exactly. Scalar types are never inferred here;
they come from the warehouse (DESCRIBE QUERY). Transformer code can only put SQL text
together through `sql()`, `lit()`, `Ident` and `Rel.col()`, so a user string never
reaches the warehouse unquoted.
"""
from __future__ import annotations

import difflib
import math
import re
from dataclasses import dataclass, field, replace
from typing import Iterable, Literal, Sequence

from pydantic import JsonValue


@dataclass(frozen=True, slots=True)
class Geometry:
    srid: int


@dataclass(frozen=True, slots=True)
class Column:
    name: str
    geometry: Geometry | None = None
    type: str | None = None
    """Warehouse type_text. Known for source tables; None for compiled ports until described."""


@dataclass(frozen=True)
class Schema:
    """Every feature stream has zero or one active geometry, always named `geom`, always
    GEOMETRY with a known SRID. Attribute names are unique case-insensitively."""

    columns: tuple[Column, ...]
    stream: bool = True
    """False for a source table's own columns, where a text column may be called geom."""

    def __post_init__(self) -> None:
        seen: set[str] = set()
        for c in self.columns:
            key = c.name.lower()
            if key in seen:
                raise ValueError(f"duplicate column {c.name!r}")
            seen.add(key)
            if self.stream and key == "geom" and c.geometry is None:
                raise ValueError("a column named geom must be a geometry")

    def find(self, name: str) -> Column | None:
        key = name.lower()
        return next((c for c in self.columns if c.name.lower() == key), None)

    def suggest(self, name: str) -> tuple[str, ...]:
        lowered = {c.name.lower(): c.name for c in self.columns}
        return tuple(lowered[m] for m in difflib.get_close_matches(name.lower(), list(lowered), n=3, cutoff=0.6))

    @property
    def geom(self) -> Geometry | None:
        col = self.find("geom") if self.stream else None
        return col.geometry if col else None

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(c.name for c in self.columns)

    @property
    def attributes(self) -> tuple[Column, ...]:
        return tuple(c for c in self.columns if c.name.lower() != "geom")


_GEOM_TYPE = re.compile(r"^geometry\((\d+)\)$", re.I)


def parse_type_text(type_text: str) -> Geometry | None | Literal["any"]:
    """"geometry(4326)" gives Geometry(4326). "geometry(any)" or "geography..." gives "any",
    which a reader must resolve with an explicit SRID. Any other type gives None."""
    t = type_text.strip().lower()
    if m := _GEOM_TYPE.match(t):
        return Geometry(int(m.group(1)))
    if t.startswith("geometry") or t.startswith("geography"):
        return "any"
    return None


class Ident:
    """A backtick-quoted identifier: the only way a name reaches SQL text."""

    __slots__ = ("_text",)

    def __init__(self, quoted: str, /) -> None:
        self._text = quoted

    @staticmethod
    def of(name: str) -> Ident:
        return Ident("`" + name.replace("`", "``") + "`")

    @staticmethod
    def table(full_name: str) -> Ident:
        parts = full_name.split(".")
        if len(parts) != 3 or not all(parts):
            raise ValueError(f"table must be catalog.schema.table, got {full_name!r}")
        return Ident(".".join(str(Ident.of(p)) for p in parts))

    def __str__(self) -> str:
        return self._text

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Ident) and other._text == self._text

    def __hash__(self) -> int:
        return hash(self._text)


class SqlExpr:
    """Rendered SQL expression text, built only by sql(), lit(), Rel.col() and the
    expression validator."""

    __slots__ = ("_text",)

    def __init__(self, rendered: str, /) -> None:
        self._text = rendered

    def __str__(self) -> str:
        return self._text

    def __repr__(self) -> str:
        return f"SqlExpr({self._text!r})"


def sql(template: str, /, **parts: SqlExpr | Ident) -> SqlExpr:
    """`sql("ST_Buffer({g}, {d})", g=src.geom, d=lit(50.0))`. Templates live in maintainer
    code; every hole must be a SqlExpr or Ident."""
    for k, v in parts.items():
        if not isinstance(v, (SqlExpr, Ident)):
            raise TypeError(f"sql() part {k!r} must be SqlExpr or Ident, got {type(v).__name__}")
    return SqlExpr(template.format(**{k: str(v) for k, v in parts.items()}))


def lit(value: JsonValue) -> SqlExpr:
    """A SQL literal. Strings use backslash escapes, because on Databricks two adjacent
    quotes concatenate instead of escaping (verified: 'it''s' reads as "its")."""
    if value is None:
        return SqlExpr("NULL")
    if isinstance(value, bool):
        return SqlExpr("TRUE" if value else "FALSE")
    if isinstance(value, int):
        return SqlExpr(str(value))
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("non-finite number")
        return SqlExpr(repr(value))
    if isinstance(value, str):
        return SqlExpr("'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'")
    raise TypeError(f"cannot make a SQL literal from {type(value).__name__}")


def join_exprs(exprs: Sequence[SqlExpr], sep: str = ", ") -> SqlExpr:
    return SqlExpr(sep.join(str(e) for e in exprs))


@dataclass(frozen=True, slots=True)
class Proj:
    name: str
    expr: SqlExpr
    geometry: Geometry | None = None


Alias = Literal["t", "l", "r", "m", "k"]


@dataclass(frozen=True)
class Rel:
    """A compiled relation (a CTE) as downstream nodes see it."""

    cte: Ident
    schema: Schema
    alias: Alias = "t"

    def aliased(self, alias: Alias) -> Rel:
        return replace(self, alias=alias)

    def col(self, name: str) -> SqlExpr:
        return SqlExpr(f"{self.alias}.{Ident.of(name)}")

    @property
    def geom(self) -> SqlExpr:
        if self.schema.geom is None:
            raise ValueError(f"{self.cte} has no geometry")
        return self.col("geom")

    @property
    def srid(self) -> int:
        g = self.schema.geom
        if g is None:
            raise ValueError(f"{self.cte} has no geometry")
        return g.srid

    def passthrough(self, *, drop: Iterable[str] = (), prefix: str = "", include_geom: bool = True) -> tuple[Proj, ...]:
        dropped = {d.lower() for d in drop}
        out = []
        for c in self.schema.columns:
            if c.name.lower() in dropped or (not include_geom and c.name.lower() == "geom"):
                continue
            out.append(Proj(prefix + c.name if prefix and c.name.lower() != "geom" else c.name, self.col(c.name), c.geometry))
        return tuple(out)

    def attribute_projs(self, *, drop: Iterable[str] = ()) -> tuple[Proj, ...]:
        return self.passthrough(drop=drop, include_geom=False)

    def row_hash(self) -> SqlExpr:
        """xxhash64 over every attribute plus the geometry's WKB. Equal hashes mean equal
        rows, so a ROW_NUMBER ordered by it gives interchangeable keys."""
        parts = [str(self.col(c.name)) for c in self.schema.attributes]
        if self.schema.geom is not None:
            parts.append(f"ST_AsBinary({self.geom})")
        return SqlExpr(f"xxhash64({', '.join(parts) or 'NULL'})")


@dataclass(frozen=True, slots=True)
class FromRel:
    rel: Rel


@dataclass(frozen=True, slots=True)
class JoinOf:
    left: Rel
    right: Rel
    how: Literal["inner", "left", "full", "cross"]
    on: SqlExpr | None


@dataclass(frozen=True, slots=True)
class FromTable:
    table: Ident


@dataclass(frozen=True, slots=True)
class FromValues:
    """Literal rows. Column names are aliases on `t`; the projections parse geometry."""

    columns: tuple[str, ...]
    rows: tuple[tuple[JsonValue, ...], ...]


@dataclass(frozen=True, slots=True)
class FromUnion:
    """UNION ALL of selects whose projections are already aligned by name."""

    parts: tuple["Select", ...]


Source = FromRel | JoinOf | FromTable | FromValues | FromUnion

_HOW = {"inner": "INNER JOIN", "left": "LEFT JOIN", "full": "FULL OUTER JOIN", "cross": "CROSS JOIN"}


def _render_source(src: Source) -> str:
    if isinstance(src, FromRel):
        return f"{src.rel.cte} {src.rel.alias}"
    if isinstance(src, JoinOf):
        text = f"{src.left.cte} {src.left.alias} {_HOW[src.how]} {src.right.cte} {src.right.alias}"
        return text + (f" ON {src.on}" if src.on is not None and src.how != "cross" else "")
    if isinstance(src, FromTable):
        return f"{src.table} t"
    if isinstance(src, FromUnion):
        body = "\n    UNION ALL\n    ".join(p.render(indent="      ") for p in src.parts)
        return f"(\n    {body}\n    ) t"
    if isinstance(src, FromValues):
        rows = ", ".join("(" + ", ".join(str(lit(v)) for v in row) + ")" for row in src.rows)
        cols = ", ".join(str(Ident.of(c)) for c in src.columns)
        return f"VALUES {rows} AS t({cols})"
    raise TypeError(src)


@dataclass(frozen=True)
class Select:
    projections: tuple[Proj, ...]
    source: Source
    where: SqlExpr | None = None
    group_by: tuple[SqlExpr, ...] = ()
    qualify: SqlExpr | None = None

    @staticmethod
    def over(rel: Rel) -> Select:
        return Select(rel.passthrough(), FromRel(rel))

    def _index(self, name: str) -> int | None:
        key = name.lower()
        return next((i for i, p in enumerate(self.projections) if p.name.lower() == key), None)

    def replace_geom(self, expr: SqlExpr, srid: int | None = None) -> Select:
        i = self._index("geom")
        if i is None:
            raise ValueError("no geometry to replace")
        old = self.projections[i]
        geom = Geometry(srid) if srid is not None else old.geometry
        projs = list(self.projections)
        projs[i] = Proj("geom", expr, geom)
        return replace(self, projections=tuple(projs))

    def with_column(self, name: str, expr: SqlExpr, geometry: Geometry | None = None) -> Select:
        """Add or overwrite one column, keeping geometry last for readable SQL."""
        projs = list(self.projections)
        i = self._index(name)
        if i is not None:
            projs[i] = Proj(projs[i].name, expr, geometry)
        else:
            g = self._index("geom")
            projs.insert(g if g is not None else len(projs), Proj(name, expr, geometry))
        return replace(self, projections=tuple(projs))

    def without(self, names: Iterable[str]) -> Select:
        drop = {n.lower() for n in names}
        return replace(self, projections=tuple(p for p in self.projections if p.name.lower() not in drop))

    def filter(self, predicate: SqlExpr) -> Select:
        where = predicate if self.where is None else SqlExpr(f"({self.where}) AND ({predicate})")
        return replace(self, where=where)

    def schema(self) -> Schema:
        return Schema(tuple(Column(p.name, p.geometry) for p in self.projections))

    def render(self, indent: str = "    ") -> str:
        """Explicit column lists, never SELECT *. Readable SQL is part of the product."""
        items = []
        for p in self.projections:
            plain = str(p.expr).rsplit(".", 1)[-1] == str(Ident.of(p.name)) and str(p.expr).count(".") == 1
            items.append(str(p.expr) if plain else f"{p.expr} AS {Ident.of(p.name)}")
        lines = [f"SELECT {(',' + chr(10) + indent + '       ').join(items)}", f"{indent}FROM {_render_source(self.source)}"]
        if self.where is not None:
            lines.append(f"{indent}WHERE {self.where}")
        if self.group_by:
            lines.append(f"{indent}GROUP BY {', '.join(str(g) for g in self.group_by)}")
        if self.qualify is not None:
            lines.append(f"{indent}QUALIFY {self.qualify}")
        return "\n".join(lines)


@dataclass(frozen=True, slots=True)
class WriteSpec:
    """What a writer compiles to. The table is already checked against the write policy."""

    table: Ident
    table_name: str
    mode: Literal["create", "replace", "append"]
    select: Select


@dataclass(frozen=True)
class Stage:
    """A CTE registered during compile: an output port or a node-private stage."""

    name: str
    node: str
    select: Select
    deps: frozenset[str] = field(default=frozenset())
