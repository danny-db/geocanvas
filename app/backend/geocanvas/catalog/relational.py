"""Attribute-level helpers shared by several transformers: new attribute names and row ordering."""
from __future__ import annotations

from geocanvas.catalog.params import AttrRef, Params, Row
from geocanvas.catalog.params import Expr, Params, Row
from geocanvas.catalog.spec import Category, Example, Expect, Fixture, InPort, OutPort, Role, StaticPorts, Transformer
from geocanvas.compiler import DiagCode, NodeCtx, Rel, Select
from geocanvas.compiler import DiagCode, NodeCtx, Rel, Select, SqlExpr, fn, sql, st
from geocanvas.compiler.expr import ExpressionError, TypedExpr, validate_expression
from pydantic import AfterValidator, Field
from pydantic import Field
from typing import Annotated, Any
from typing import Any, Literal, Sequence
import re


_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,127}$")


def _attr_name(v: str) -> str:
    if not _NAME.match(v):
        raise ValueError(f"{v!r} is not a valid name: start with a letter and use only letters, digits and underscores")
    return v


AttrName = Annotated[str, AfterValidator(_attr_name)]


def check_new_name(c: NodeCtx[Any], name: str, *, param: str) -> None:
    if name.lower() == "geom":
        c.fail(f"{param}: geom is the geometry, not an attribute", code=DiagCode.BAD_PARAMS, param=param,
               fix="choose another attribute name")


class OrderKey(Row):
    attribute: AttrRef = Field(description="Attribute to order by.")
    direction: Literal["asc", "desc"] = Field("asc", description="Ascending puts the smallest value first.")


def _list(exprs: Sequence[SqlExpr]) -> SqlExpr:
    return SqlExpr(", ".join(str(e) for e in exprs))


def row_number(c: NodeCtx[Any], rel: Rel, order_by: Sequence[OrderKey], partition_by: Sequence[str] = (), *,
               order_param: str = "order_by", partition_param: str = "group_by") -> SqlExpr:
    """ROW_NUMBER over the user's order. Ties fall back to the row hash, so every run numbers
    the rows the same way and two statements over one port agree on which row is first."""
    keys = []
    for k in order_by:
        name = c.attr(k.attribute, on="in", param=order_param)
        if name.lower() == "geom":
            c.fail(f"{order_param}: geometries have no order", code=DiagCode.BAD_PARAMS, param=order_param,
                   fix="order by an attribute, or calculate one first, such as ST_X(geom)")
        keys.append(sql("{c} DESC" if k.direction == "desc" else "{c} ASC", c=rel.col(name)))
    keys.append(rel.row_hash())
    # Geometry is never a grouping key directly (unprobed); its WKB is.
    parts = [st.asbinary(rel.geom) if n.lower() == "geom" else rel.col(n) for n in c.attrs(partition_by, on="in", param=partition_param)]
    if parts:
        return sql("{rn} OVER (PARTITION BY {p} ORDER BY {o})", rn=fn.row_number(), p=_list(parts), o=_list(keys))
    return sql("{rn} OVER (ORDER BY {o})", rn=fn.row_number(), o=_list(keys))


def describe_order(order_by: Sequence[OrderKey]) -> str:
    return ", ".join(k.attribute + (" desc" if k.direction == "desc" else "") for k in order_by)
