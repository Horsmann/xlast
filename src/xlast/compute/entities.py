"""Values that carry Excel display metadata or named fields."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Optional, cast

from .values import Array, Error, WorksheetFunction, column, flat, strict_zip

FIELD_ERROR = Error("#FIELD!")


class PhoneticText(str):
    """Cell text with its workbook-supplied furigana reading."""

    reading: str

    def __new__(cls: type[PhoneticText], value: str, reading: str) -> PhoneticText:
        text = super().__new__(cls, value)
        text.reading = reading
        return text


class FormattedNumber(float):
    number_format: str

    def __new__(
        cls: type[FormattedNumber], value: float, number_format: str
    ) -> FormattedNumber:
        number = super().__new__(cls, value)
        number.number_format = number_format
        return number


def format_number(value: object, number_format: str | None = None) -> object:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return value
    return FormattedNumber(value, number_format) if number_format else float(value)


@dataclass(frozen=True)
class Entity:
    text: object
    fields: dict[str, object] = field(default_factory=dict)
    icon: Optional[str] = None

    def key(self: Entity, name: str) -> str:
        return next((k for k in self.fields if k.casefold() == name.casefold()), name)


def set_fields(value: object, *pairs: object) -> Entity:
    entity = value if isinstance(value, Entity) else Entity(value)
    fields = entity.fields.copy()
    for names, values in strict_zip(pairs[::2], pairs[1::2]):
        # Alternating arguments supply field names and arbitrary values.
        for name, item in strict_zip(flat(cast(Array[str], names)), flat(values)):
            fields[entity.key(name)] = item
    return replace(entity, fields=fields)


def remove_fields(entity: Entity, *names: Array[str]) -> Entity:
    fields = entity.fields.copy()
    for name in names:
        for key in flat(name):
            fields.pop(entity.key(key), None)
    return replace(entity, fields=fields)


def field_value(value: object, name: str) -> object:
    if isinstance(value, Entity):
        return value.fields.get(value.key(name), FIELD_ERROR)
    if isinstance(value, dict):
        return value.get(name, FIELD_ERROR)
    return FIELD_ERROR


FUNCTIONS: dict[str, WorksheetFunction] = {
    "ENTITY": set_fields,
    "FIELDVALUE": field_value,
    ".SETFIELDS": set_fields,
    ".REMOVEFIELDS": remove_fields,
    ".GETFIELDS": lambda e: [[k, v] for k, v in e.fields.items()],
    ".GETFIELDVALUES": lambda e: column(e.fields.values()),
    ".GETFIELDNAMES": lambda e: column(e.fields),
    ".HASFIELD": lambda e, key: isinstance(e, Entity) and e.key(key) in e.fields,
    ".SETENTITYTEXT": lambda e, text: replace(e, text=text),
    ".SETICON": lambda e, icon: replace(e, icon=icon),
}
