"""Parameter types for transformer definitions, and the manifest form specs derived from them.

A transformer's params model is a pydantic model whose annotations say what each field
means. The annotation picks the form widget, the agent's docs and the compile-time check,
so there is no second description of a parameter anywhere.
"""
from __future__ import annotations

import types
from dataclasses import dataclass
from enum import Enum
from typing import Annotated, Any, Literal, Union, get_args, get_origin

from pydantic import BaseModel, ConfigDict, Field, JsonValue, StringConstraints
from pydantic.fields import FieldInfo

from ..compiler.geo import COMMON_SRIDS, Length
from ..domain import SLUG, Doc

TABLE_NAME = r"^[A-Za-z0-9_]+\.[A-Za-z0-9_]+\.[A-Za-z0-9_]+$"


@dataclass(frozen=True, slots=True)
class Semantic:
    kind: Literal["attribute", "expression", "table_read", "table_write", "srid", "port_name"]


@dataclass(frozen=True, slots=True)
class Widget:
    """UI hints attached with Annotated[...]. Read only by manifest derivation."""

    from_input: str | None = None
    filter: Literal["any", "numeric", "string", "geometry"] = "any"
    returns: Literal["boolean", "any"] = "any"


AttrRef = Annotated[str, Semantic("attribute")]
Expr = Annotated[str, Semantic("expression")]
SourceTable = Annotated[str, StringConstraints(pattern=TABLE_NAME), Semantic("table_read")]
TargetTable = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,62}$"), Semantic("table_write")]
"""A table name inside the configured write schema."""
SridParam = Annotated[int, Field(ge=1, le=999_999), Semantic("srid")]
PortLabel = Annotated[str, StringConstraints(pattern=SLUG), Semantic("port_name")]


class Params(BaseModel):
    """Base for every transformer's params model. Unknown keys are errors."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class Row(Params):
    """Base for the row model of a rows parameter (a small editable table in the form)."""


# ---- Manifest form specs (wire)


class ChoiceOption(Doc):
    value: str
    label: str


class SridOption(Doc):
    srid: int
    name: str


class NumberWidget(Doc):
    type: Literal["number"] = "number"
    min: float | None = None
    max: float | None = None
    integer: bool = False


class LengthWidget(Doc):
    type: Literal["length"] = "length"


class ChoiceWidget(Doc):
    type: Literal["choice"] = "choice"
    options: tuple[ChoiceOption, ...]


class BoolWidget(Doc):
    type: Literal["bool"] = "bool"


class TextWidget(Doc):
    type: Literal["text"] = "text"


class AttributeWidget(Doc):
    type: Literal["attribute"] = "attribute"
    from_input: str
    filter: Literal["any", "numeric", "string", "geometry"] = "any"
    multiple: bool = False


class ExpressionWidget(Doc):
    type: Literal["expression"] = "expression"
    from_input: str
    returns: Literal["boolean", "any"] = "any"


class TableWidget(Doc):
    type: Literal["table"] = "table"
    mode: Literal["read", "write"]


class SridWidget(Doc):
    type: Literal["srid"] = "srid"
    common: tuple[SridOption, ...]


class RowsWidget(Doc):
    type: Literal["rows"] = "rows"
    columns: tuple["ParamSpec", ...]


class GeometrySourceWidget(Doc):
    type: Literal["geometry_source"] = "geometry_source"


class FeaturesWidget(Doc):
    type: Literal["features"] = "features"


ParamWidget = Annotated[
    Union[NumberWidget, LengthWidget, ChoiceWidget, BoolWidget, TextWidget, AttributeWidget, ExpressionWidget,
          TableWidget, SridWidget, RowsWidget, GeometrySourceWidget, FeaturesWidget],
    Field(discriminator="type"),
]


class ParamSpec(Doc):
    name: str
    label: str
    help: str
    required: bool
    default: JsonValue | None = None
    widget: ParamWidget


RowsWidget.model_rebuild()


def _label(name: str) -> str:
    return name.replace("_", " ").capitalize()


def _find(meta: list[Any], cls: type) -> Any:
    return next((m for m in meta if isinstance(m, cls)), None)


def _unwrap(annotation: Any) -> tuple[Any, list[Any]]:
    """Strip Annotated and Optional, collecting Annotated metadata."""
    meta: list[Any] = []
    while True:
        origin = get_origin(annotation)
        if origin is Annotated:
            args = get_args(annotation)
            annotation, meta = args[0], meta + list(args[1:])
            continue
        if origin in (Union, types.UnionType):
            args = [a for a in get_args(annotation) if a is not type(None)]
            if len(args) == 1:
                annotation = args[0]
                continue
        return annotation, meta


def _widget(annotation: Any, meta: list[Any], default_input: str) -> ParamWidget:
    ann, inner = _unwrap(annotation)
    meta = meta + inner
    semantic: Semantic | None = _find(meta, Semantic)
    hint: Widget = _find(meta, Widget) or Widget()
    source = hint.from_input or default_input
    origin = get_origin(ann)

    if origin in (list, tuple):
        (item,) = [a for a in get_args(ann) if a is not Ellipsis][:1]
        item_ann, item_meta = _unwrap(item)
        item_sem: Semantic | None = _find(item_meta, Semantic)
        if item_sem and item_sem.kind == "attribute":
            return AttributeWidget(from_input=source, filter=hint.filter, multiple=True)
        if isinstance(item_ann, type) and issubclass(item_ann, BaseModel):
            from .shared import FeatureRow
            if issubclass(item_ann, FeatureRow):
                return FeaturesWidget()
            return RowsWidget(columns=param_specs(item_ann, default_input=source))
        return TextWidget()
    if semantic is not None:
        if semantic.kind == "attribute":
            return AttributeWidget(from_input=source, filter=hint.filter)
        if semantic.kind == "expression":
            return ExpressionWidget(from_input=source, returns=hint.returns)
        if semantic.kind in ("table_read", "table_write"):
            return TableWidget(mode="read" if semantic.kind == "table_read" else "write")
        if semantic.kind == "srid":
            return SridWidget(common=tuple(SridOption(srid=s, name=n) for s, n in COMMON_SRIDS))
        if semantic.kind == "port_name":
            return TextWidget()
    if ann is Length:
        return LengthWidget()
    if isinstance(ann, type) and issubclass(ann, BaseModel):
        from .shared import GeometrySource
        if issubclass(ann, GeometrySource):
            return GeometrySourceWidget()
    if get_origin(ann) is Literal:
        return ChoiceWidget(options=tuple(ChoiceOption(value=str(v), label=_label(str(v))) for v in get_args(ann)))
    if isinstance(ann, type) and issubclass(ann, Enum):
        return ChoiceWidget(options=tuple(ChoiceOption(value=str(m.value), label=_label(str(m.value))) for m in ann))
    if ann is bool:
        return BoolWidget()
    if ann in (int, float):
        lo = next((m.ge for m in meta if getattr(m, "ge", None) is not None), None)
        hi = next((m.le for m in meta if getattr(m, "le", None) is not None), None)
        return NumberWidget(min=lo, max=hi, integer=ann is int)
    return TextWidget()


def _json_default(field: FieldInfo) -> JsonValue | None:
    if field.is_required():
        return None
    value = field.get_default(call_default_factory=True)
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, (list, tuple)):
        return [v.model_dump(mode="json") if isinstance(v, BaseModel) else v for v in value]
    if isinstance(value, Enum):
        return value.value
    return value


def param_specs(model: type[BaseModel], default_input: str = "in") -> tuple[ParamSpec, ...]:
    specs = []
    for name, field in model.model_fields.items():
        meta = list(field.metadata)
        specs.append(ParamSpec(
            name=name,
            label=field.title or _label(name),
            help=field.description or "",
            required=field.is_required(),
            default=_json_default(field),
            widget=_widget(field.annotation, meta, default_input),
        ))
    return tuple(specs)
