"""User expressions: parse, allowlist, resolve, re-render.

An expression (in calculate, test_condition, route_by_conditions) may compute one scalar
over one row of its node's input. It may not read tables, run subqueries, call functions
outside the registry, or carry a second statement. The text that reaches the warehouse is
re-rendered from the parsed tree, never the user's own string.
"""
from __future__ import annotations

from dataclasses import dataclass

import sqlglot
from sqlglot import exp

from .functions import FUNCTIONS
from .sql import Rel, SqlExpr

MAX_EXPRESSION_LENGTH = 2000

_ALLOWED_NODES: tuple[type[exp.Expression], ...] = (
    exp.Literal, exp.Boolean, exp.Null, exp.Column, exp.Identifier, exp.Paren, exp.Neg, exp.Not,
    exp.Add, exp.Sub, exp.Mul, exp.Div, exp.Mod, exp.IntDiv, exp.DPipe,
    exp.EQ, exp.NEQ, exp.NullSafeEQ, exp.GT, exp.GTE, exp.LT, exp.LTE,
    exp.And, exp.Or, exp.Xor, exp.Is, exp.Like, exp.ILike, exp.RegexpLike, exp.Between, exp.In, exp.Tuple,
    exp.Case, exp.If, exp.Cast, exp.TryCast, exp.DataType, exp.DataTypeParam, exp.Interval, exp.Var,
    exp.BitwiseAnd, exp.BitwiseOr, exp.BitwiseXor,
)
_FORBIDDEN_NODES: tuple[type[exp.Expression], ...] = (
    exp.Select, exp.Subquery, exp.Union, exp.Except, exp.Intersect, exp.Table, exp.Star, exp.Window,
    exp.Lambda, exp.Placeholder, exp.Command, exp.Block, exp.Drop, exp.Insert, exp.Update, exp.Delete,
    exp.Create, exp.AggFunc,
)


class ExpressionError(ValueError):
    def __init__(self, code: str, message: str, suggestions: tuple[str, ...] = ()) -> None:
        super().__init__(message)
        self.code = code
        self.suggestions = suggestions


@dataclass(frozen=True)
class TypedExpr:
    sql: SqlExpr
    refs: tuple[str, ...]
    """Canonical attribute names the expression reads."""


def _function_name(node: exp.Func) -> str:
    """The function's name in the SQL Databricks runs. sqlglot parses some calls into its own classes, such as year(d)
    into Year(TsOrDsToDate(d)) and lpad into Pad, whose class names (TS_OR_DS_TO_DATE, PAD) nobody typed and the
    registry doesn't list; rendered, they are YEAR(d) and LPAD(...). 22 listed functions failed this way until
    2026-12-21, year, month, day and date_add among them."""
    if isinstance(node, exp.Anonymous):
        return str(node.name)
    head = node.sql(dialect="databricks").split("(", 1)[0].strip()
    return head if head.replace("_", "").isalnum() else node.sql_name()


def validate_expression(text: str, rel: Rel) -> TypedExpr:
    if not text or not text.strip():
        raise ExpressionError("bad_expression", "the expression is empty")
    if len(text) > MAX_EXPRESSION_LENGTH:
        raise ExpressionError("bad_expression", f"the expression is longer than {MAX_EXPRESSION_LENGTH} characters")
    try:
        tree = sqlglot.parse_one(text, read="databricks")
    except sqlglot.errors.ParseError as e:
        raise ExpressionError("bad_expression", f"could not parse the expression: {str(e).splitlines()[0]}") from None

    refs: list[str] = []
    for node in tree.walk():
        if isinstance(node, _FORBIDDEN_NODES):
            raise ExpressionError("forbidden_expression", f"{type(node).__name__} is not allowed in an expression")
        if isinstance(node, exp.Func) and not isinstance(node, _ALLOWED_NODES):
            name = _function_name(node)
            fn = FUNCTIONS.get(name.lower())
            if fn is None or not fn.user_callable:
                raise ExpressionError("forbidden_expression", f"function {name} is not available in expressions")
            continue
        if not isinstance(node, _ALLOWED_NODES):
            raise ExpressionError("forbidden_expression", f"{type(node).__name__} is not allowed in an expression")
        if isinstance(node, exp.Column):
            if node.table:
                raise ExpressionError("forbidden_expression", "refer to attributes by name only, without a table prefix")
            col = rel.schema.find(node.name)
            if col is None:
                raise ExpressionError("unknown_attribute", f"unknown attribute {node.name!r}", rel.schema.suggest(node.name))
            refs.append(col.name)
            node.set("this", exp.to_identifier(col.name, quoted=True))
            node.set("table", exp.to_identifier(rel.alias))

    rendered = tree.sql(dialect="databricks")
    return TypedExpr(SqlExpr(f"({rendered})"), tuple(dict.fromkeys(refs)))
