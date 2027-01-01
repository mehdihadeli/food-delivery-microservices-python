"""Maps entities to BSON documents and back.

Conventions (the counterpart of the .NET `ConventionPack`):

* ``id`` is stored as ``_id``;
* field names are camelCase, including those of nested documents (keys of ``dict`` values are
  kept as they are);
* enums are stored as their value, decimals as ``Decimal128`` and dates as midnight UTC;
* unknown elements in a stored document are ignored when reading.

Entities may be stdlib dataclasses or pydantic models. Do not give pydantic fields aliases that
differ from their names unless ``populate_by_name`` is enabled.
"""

import dataclasses
import types
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from decimal import Decimal
from enum import Enum
from typing import Annotated, Any, Union, cast, get_args, get_origin, get_type_hints

import inflect
from bson import Decimal128
from pydantic import BaseModel, TypeAdapter, ValidationError
from pydantic.alias_generators import to_camel

from platform_core.exceptions import BadRequestException
from platform_core.naming import underscore

ID_ELEMENT = "_id"
_PLURALIZER = inflect.engine()
_SEQUENCE_ORIGINS = (list, set, frozenset, tuple)
_MAPPING_ORIGINS = (dict, Mapping)


@dataclass(frozen=True, slots=True)
class FieldMap:
    """One entity field: its Python name, its element name in the document and its type."""

    name: str
    element: str
    annotation: Any


def collection_name_for(entity_type: type) -> str:
    """The default collection: pluralized snake_case type name (``Category`` -> ``categories``)."""
    return str(_PLURALIZER.plural(underscore(entity_type)))


def _is_model(annotation: object) -> bool:
    return isinstance(annotation, type) and (
        dataclasses.is_dataclass(annotation) or issubclass(annotation, BaseModel)
    )


def _field_names(model: type) -> list[str]:
    if issubclass(model, BaseModel):
        return list(model.model_fields)
    return [field.name for field in dataclasses.fields(cast("Any", model))]


def _field_maps(model: type, id_field: str | None) -> dict[str, FieldMap]:
    hints = get_type_hints(model)
    fields: dict[str, FieldMap] = {}
    for name in _field_names(model):
        element = ID_ELEMENT if name == id_field else to_camel(name)
        fields[name] = FieldMap(name=name, element=element, annotation=hints.get(name, Any))
    return fields


def _unwrap(annotation: Any) -> Any:  # noqa: ANN401 - annotations are arbitrary objects
    while True:
        if get_origin(annotation) is Annotated:
            annotation = get_args(annotation)[0]
        elif isinstance(annotation, types.UnionType) or get_origin(annotation) is Union:
            members = [arg for arg in get_args(annotation) if arg is not type(None)]
            if len(members) != 1:
                return annotation
            annotation = members[0]
        elif hasattr(annotation, "__value__"):  # `type X = ...` aliases
            annotation = annotation.__value__
        else:
            return annotation


def _rename(  # noqa: C901, PLR0911 - one branch per container shape
    value: object,
    annotation: Any,  # noqa: ANN401 - annotations are arbitrary objects
    *,
    to_document: bool,
    id_field: str | None = None,
) -> object:
    """Renames keys of nested models between Python names and document element names."""
    if value is None:
        return None
    annotation = _unwrap(annotation)
    origin = get_origin(annotation)
    args = get_args(annotation)
    if isinstance(annotation, types.UnionType) or origin is Union:
        for member in args:
            if member is type(None):
                continue
            if _is_model(_unwrap(member)) == isinstance(value, Mapping):
                return _rename(value, member, to_document=to_document)
        return value
    if origin in _SEQUENCE_ORIGINS and isinstance(value, list | tuple | set | frozenset):
        item_types = args if origin is tuple and args and args[-1] is not Ellipsis else None
        if item_types is not None:
            return [
                _rename(item, item_type, to_document=to_document)
                for item, item_type in zip(value, item_types, strict=False)
            ]
        item_type = args[0] if args else Any
        return [_rename(item, item_type, to_document=to_document) for item in value]
    if origin in _MAPPING_ORIGINS and isinstance(value, Mapping):
        value_type = args[1] if len(args) == 2 else Any  # noqa: PLR2004
        return {
            key: _rename(item, value_type, to_document=to_document) for key, item in value.items()
        }
    if _is_model(annotation) and isinstance(value, Mapping):
        fields = _field_maps(annotation, id_field)
        by_element = {field.element: field for field in fields.values()}
        renamed: dict[str, object] = {}
        for key, item in value.items():
            field = fields.get(key) if to_document else by_element.get(key)
            if field is None:
                if not to_document:
                    continue  # elements unknown to the entity are ignored
                renamed[key] = item
                continue
            target = field.element if to_document else field.name
            renamed[target] = _rename(item, field.annotation, to_document=to_document)
        return renamed
    return value


def to_bson_value(value: object) -> object:  # noqa: PLR0911 - one branch per BSON mapping
    """Converts Python values BSON cannot store natively (enums, decimals, dates, sets)."""
    if isinstance(value, Enum):
        return to_bson_value(value.value)
    if isinstance(value, Decimal):
        return Decimal128(value)
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, time.min, tzinfo=UTC)
    if isinstance(value, Mapping):
        return {key: to_bson_value(item) for key, item in value.items()}
    if isinstance(value, list | tuple | set | frozenset):
        return [to_bson_value(item) for item in value]
    return value


def _from_bson_value(value: object) -> object:
    if isinstance(value, Decimal128):
        return value.to_decimal()
    if isinstance(value, Mapping):
        return {key: _from_bson_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_from_bson_value(item) for item in value]
    return value


class EntityCodec[TEntity]:
    """Converts one entity type to and from documents, and its filter values to BSON.

    Args:
        entity_type: A dataclass or pydantic model.
        id_field: Name of the identity attribute, stored as ``_id``.
    """

    def __init__(self, entity_type: type[TEntity], *, id_field: str = "id") -> None:
        if not _is_model(entity_type):
            message = f"{entity_type.__name__} must be a dataclass or a pydantic model."
            raise TypeError(message)
        self._entity_type = entity_type
        self._id_field = id_field
        self._fields = _field_maps(entity_type, id_field)
        if id_field not in self._fields:
            message = f"{entity_type.__name__} has no field named '{id_field}'."
            raise TypeError(message)
        self._adapter: TypeAdapter[TEntity] = TypeAdapter(entity_type)

    @property
    def entity_type(self) -> type[TEntity]:
        return self._entity_type

    @property
    def id_field(self) -> str:
        return self._id_field

    @property
    def field_names(self) -> frozenset[str]:
        """The fields queries may use."""
        return frozenset(self._fields)

    def field(self, name: str) -> FieldMap:
        """Returns the mapping of `name`.

        Raises:
            BadRequestException: When the entity has no such field.
        """
        try:
            return self._fields[name]
        except KeyError as error:
            message = f"Unknown field '{name}'."
            raise BadRequestException(message, cause=error) from error

    def to_document(self, entity: TEntity) -> dict[str, Any]:
        """Builds the document to store."""
        data = self._adapter.dump_python(entity, mode="python", by_alias=False)
        renamed = _rename(data, self._entity_type, to_document=True, id_field=self._id_field)
        return cast("dict[str, Any]", to_bson_value(renamed))

    def from_document(self, document: Mapping[str, Any]) -> TEntity:
        """Rebuilds the entity from a stored document."""
        converted = _from_bson_value(document)
        renamed = _rename(converted, self._entity_type, to_document=False, id_field=self._id_field)
        return self._adapter.validate_python(renamed, by_alias=False, by_name=True)

    def to_bson_id(self, entity_id: object) -> object:
        """The value stored under ``_id`` for `entity_id`."""
        return to_bson_value(entity_id)

    def id_of(self, entity: TEntity) -> object:
        return self.to_bson_id(getattr(entity, self._id_field))

    def coerce(self, name: str, value: object) -> object:
        """Converts a (possibly textual) filter value to the field's BSON representation.

        Raises:
            BadRequestException: When the field is unknown or the value does not fit its type.
        """
        field = self.field(name)
        if value is None:
            return None
        try:
            converted = TypeAdapter(field.annotation).validate_python(value)
        except ValidationError as error:
            message = f"Value '{value}' is not valid for field '{name}'."
            raise BadRequestException(message, cause=error) from error
        return to_bson_value(converted)

    def is_text(self, name: str) -> bool:
        """True when the field holds text, so contains/starts_with/ends_with apply."""
        return _unwrap(self.field(name).annotation) is str
