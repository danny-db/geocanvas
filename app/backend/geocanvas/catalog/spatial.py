"""Spatial-join helpers shared by join, spatial_join, filter_by_location and nearest_neighbour."""
from __future__ import annotations

from dataclasses import dataclass
from functools import reduce
from geocanvas.catalog.params import AttrRef, Params, Row, Widget
from geocanvas.catalog.params import Params
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.compiler import DiagCode, Geometry, JoinOf, NodeCtx, Proj, Rel, Select, SqlExpr, sql
from geocanvas.compiler import FromRel, Geometry, JoinOf, Length, NodeCtx, Proj, Rel, Select, SqlExpr, fn, geo, lit, sql, st
from pydantic import Field
from pydantic import Field, ValidationInfo, field_validator
from typing import Annotated, Iterable, Literal
from typing import Literal, Optional


def exists(rel: Rel, on: SqlExpr, *, negate: bool = False) -> SqlExpr:
    """EXISTS over `rel`, read through its alias. Keep `on` an equality: the warehouse plans a
    spatial predicate here as a nested loop (110 s for crashes against SA2s)."""
    return sql(f"{'NOT ' if negate else ''}EXISTS (SELECT 1 FROM {{cte}} {rel.alias} WHERE {{on}})", cte=rel.cte, on=on)


def right_attributes(right: Rel, taken: Iterable[str], prefix: str, skip: Iterable[str] = ()) -> tuple[Proj, ...]:
    """The right side's attributes, each renamed `<prefix><name>` for as long as its name is taken."""
    used = {n.lower() for n in taken}
    skipped = {s.lower() for s in skip}
    projs = []
    for col in right.schema.attributes:
        if col.name.lower() in skipped:
            continue
        name = col.name
        while name.lower() in used:
            name = prefix + name
        used.add(name.lower())
        projs.append(Proj(name, right.col(col.name)))
    return tuple(projs)


RID, MG = "_gc_rid", "_gc_mg"


INTERNAL = (RID, MG)


Predicate = Literal["intersects", "contains", "within", "covers", "touches", "crosses", "overlaps", "equals", "disjoint", "within_distance"]


class LocationTest(Params):
    predicate: Predicate = Field("intersects", description="The spatial test between a left and a right feature, read as left <predicate> right.")
    distance: Optional[Length] = Field(None, validate_default=True, description="For within_distance: how far apart features may be, such as 100 m or 2 km.")

    @field_validator("distance")
    @classmethod
    def _needs_distance(cls, distance: Length | None, info: ValidationInfo) -> Length | None:
        if distance is None and info.data.get("predicate") == "within_distance":
            raise ValueError("give a distance, such as 100 m, when predicate is within_distance")
        return distance

    def phrase(self) -> str:
        return {"within_distance": f"within {self.distance} of", "disjoint": "disjoint from"}.get(self.predicate, self.predicate)


@dataclass(frozen=True)
class Match:
    """Two inputs ready to pair. `left` carries the row key `_gc_rid`, so pairs can be
    counted per row and unmatched rows found with an equality anti-join."""

    left: Rel
    right: Rel
    a: SqlExpr
    b: SqlExpr
    """The geometries the test compares: `geom`, or both sides moved into one metric frame."""
    on: SqlExpr

    def pairs(self, c: NodeCtx, *aggregates: Proj) -> Rel:
        """`_gc_rid` once per matching pair, or once per matched left row with `aggregates`."""
        rid = self.left.col(RID)
        select = Select((Proj(RID, rid),) + aggregates, JoinOf(self.left, self.right, "inner", self.on), group_by=(rid,) if aggregates else ())
        return c.stage("pairs", select).aliased("m")

    def same_row(self, pairs: Rel) -> SqlExpr:
        return sql("{m} = {l}", m=pairs.col(RID), l=self.left.col(RID))

    def left_rows(self, pairs: Rel, *, matched: bool) -> Select:
        """Left rows as they came in, kept when they do (or do not) appear in `pairs`."""
        return Select(self.left.passthrough(drop=INTERNAL), FromRel(self.left)).filter(exists(pairs, self.same_row(pairs), negate=not matched))

    def attached(self, prefix: str, *reserved: str) -> Select:
        """One row per matching pair: left attributes, right attributes renamed on a clash, left geometry."""
        taken = [n for n in self.left.schema.names if n not in INTERNAL] + list(reserved)
        projs = self.left.attribute_projs(drop=INTERNAL) + right_attributes(self.right, taken, prefix, skip=INTERNAL)
        return Select(projs + (Proj("geom", self.left.geom, Geometry(self.left.srid)),), JoinOf(self.left, self.right, "inner", self.on))


def match(c: NodeCtx, left_port: str, right_port: str, predicate: str, distance: Length | None) -> Match:
    srid = c.same_srid(left_port, right_port)
    left, right = c.input(left_port), c.input(right_port)
    # A window, not the bare row hash: with a hash key the optimizer folds the anti-join back into a
    # spatial nested loop (109 s against 1.6 s for crashes against SA2s).
    keyed = Select.over(left).with_column(RID, sql("ROW_NUMBER() OVER (ORDER BY {h})", h=left.row_hash()))
    measuring = predicate == "within_distance" and distance is not None
    frame = geo.metric_frame(left, srid) if measuring and distance.unit != "native" else None
    placed = frame is not None and not frame.native
    if placed:
        keyed = keyed.with_column(MG, frame.place(left.geom, srid))
        right = c.stage("placed", Select.over(right).with_column(MG, frame.place(right.geom, srid)))
    left_k, right_r = c.stage("keyed", keyed).aliased("l"), right.aliased("r")
    a, b = (left_k.col(MG), right_r.col(MG)) if placed else (left_k.geom, right_r.geom)
    if measuring:
        on = st.dwithin(a, b, lit(distance.value if distance.unit == "native" else distance.metres))
    else:
        on = getattr(st, predicate)(a, b)
    return Match(left_k, right_r, a, b, on)
