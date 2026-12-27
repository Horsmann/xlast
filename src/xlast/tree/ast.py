from __future__ import annotations

import re
import typing
from dataclasses import dataclass, field

from .functions import NATIVE_FUNCTIONS, canonical_name

_QUOTED_SHEET = r"'(?:[^']|'')+'"
_ADDRESS = re.compile(
    rf"(?:(?P<sheet_name>[A-Za-z_][A-Za-z0-9_.]*|{_QUOTED_SHEET})!)?"
    r"(?P<column_fixed>\$?)(?P<column>[A-Za-z]+)"
    r"(?P<row_fixed>\$?)(?P<row>[1-9][0-9]*)"
)


@dataclass(frozen=True)
class Cell:
    """An A1 reference preserving the spelling and explicit sheet in the formula."""

    address: str
    sheet_name: typing.Optional[str] = field(init=False)
    column: str = field(init=False)
    row: int = field(init=False)
    column_fixed: bool = field(init=False)
    row_fixed: bool = field(init=False)

    def __post_init__(self: Cell) -> None:
        match = _ADDRESS.fullmatch(self.address)
        if match is None:
            raise ValueError(f"Expected a cell reference, got {self.address!r}")

        sheet_name = match["sheet_name"]
        if sheet_name and sheet_name.startswith("'"):
            sheet_name = sheet_name[1:-1].replace("''", "'")
        object.__setattr__(self, "sheet_name", sheet_name)
        object.__setattr__(self, "column", match["column"])
        object.__setattr__(self, "row", int(match["row"]))
        object.__setattr__(self, "column_fixed", bool(match["column_fixed"]))
        object.__setattr__(self, "row_fixed", bool(match["row_fixed"]))

    @staticmethod
    def is_address(text: str) -> bool:
        return _ADDRESS.fullmatch(text) is not None


@dataclass(frozen=True)
class Number:
    value: typing.Union[int, float]


@dataclass(frozen=True)
class Text:
    value: str


@dataclass(frozen=True)
class Boolean:
    value: bool


@dataclass(frozen=True)
class ArrayConstant:
    rows: tuple[tuple[Expression, ...], ...]


@dataclass(frozen=True)
class ErrorLiteral:
    value: str


@dataclass(frozen=True)
class Range:
    start: Cell
    end: Cell


@dataclass(frozen=True)
class Union:
    areas: tuple[typing.Union[Cell, Range], ...]


@dataclass(frozen=True)
class MissingArgument:
    """An empty argument slot before a comma."""


@dataclass(frozen=True)
class FunctionCall:
    name: str
    arguments: tuple[Expression, ...]
    receiver: typing.Optional[Expression] = None

    @property
    def native_name(self: FunctionCall) -> typing.Optional[str]:
        """Canonical Excel name, or None for a custom function."""
        name = canonical_name(self.name)
        return name if name in NATIVE_FUNCTIONS else None


@dataclass(frozen=True)
class Name:
    identifier: str


@dataclass(frozen=True)
class Lambda:
    parameters: tuple[Name, ...]
    body: Expression


@dataclass(frozen=True)
class Invoke:
    function: Expression
    arguments: tuple[Expression, ...]


@dataclass(frozen=True)
class Negate:
    operand: Expression


@dataclass(frozen=True)
class Percent:
    operand: Expression


@dataclass(frozen=True)
class BinaryOperation:
    left: Expression
    right: Expression


Expression = typing.Union[
    Cell,
    Number,
    Text,
    Boolean,
    ArrayConstant,
    ErrorLiteral,
    Range,
    Union,
    MissingArgument,
    FunctionCall,
    Name,
    Lambda,
    Invoke,
    Negate,
    Percent,
    BinaryOperation,
]


class Add(BinaryOperation):
    pass


class Subtract(BinaryOperation):
    pass


class Multiply(BinaryOperation):
    pass


class Divide(BinaryOperation):
    pass


class Power(BinaryOperation):
    pass


class GreaterThan(BinaryOperation):
    pass


class LessThanOrEqual(BinaryOperation):
    pass


class Equal(BinaryOperation):
    pass


class NotEqual(BinaryOperation):
    pass


class Concatenate(BinaryOperation):
    pass


class GreaterThanOrEqual(BinaryOperation):
    pass


class LessThan(BinaryOperation):
    pass
