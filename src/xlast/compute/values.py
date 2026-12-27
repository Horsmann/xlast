"""Internal values. A grid is a list of rows, a blank is None."""

from __future__ import annotations

import math
import sys
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from enum import Enum
from itertools import zip_longest
from typing import TYPE_CHECKING, TypeVar, Union, cast, overload

if sys.version_info >= (3, 10):
    from typing import TypeGuard
elif TYPE_CHECKING:
    from typing_extensions import TypeGuard

T = TypeVar("T")
U = TypeVar("U")
V = TypeVar("V")
Grid = list[list[T]]
Array = Union[Grid[T], T]
Numbers = Array[float]
# Worksheet functions have different arities and may return provider-defined values.
WorksheetFunction = Callable[..., object]


class Omitted(Enum):
    ARGUMENT = 0


OMITTED = Omitted.ARGUMENT


@overload
def strict_zip(a: Iterable[T], b: Iterable[U], /) -> Iterator[tuple[T, U]]: ...


@overload
def strict_zip(
    a: Iterable[T], b: Iterable[U], c: Iterable[V], /
) -> Iterator[tuple[T, U, V]]: ...


@overload
def strict_zip(*iterables: Iterable[T]) -> Iterator[tuple[T, ...]]: ...


def strict_zip(*iterables: Iterable[T]) -> Iterator[tuple[T, ...]]:
    """Reject mismatched ranges, including one-shot iterators on Python 3.9."""
    if sys.version_info >= (3, 10):
        yield from zip(*iterables, strict=True)
    else:
        missing = object()
        for row in zip_longest(*iterables, fillvalue=missing):
            if any(item is missing for item in row):
                raise ValueError("Expected equally sized ranges")
            yield cast(tuple[T, ...], row)


@dataclass(frozen=True)
class Error:
    code: str


NULL, DIV, VALUE, REF, NAME, NUM, NA, CALC = ERROR_CODES = tuple(
    Error(code)
    for code in "#NULL! #DIV/0! #VALUE! #REF! #NAME? #NUM! #N/A #CALC!".split()
)


@overload
def grid(value: Grid[T]) -> Grid[T]: ...


@overload
def grid(value: Array[T]) -> Grid[T]: ...


def grid(value: Array[T]) -> Grid[T]:
    return value if isinstance(value, list) else [[value]]


@overload
def flat(*args: Grid[T]) -> Iterator[T]: ...


@overload
def flat(*args: Array[T]) -> Iterator[T]: ...


def flat(*args: Array[T]) -> Iterator[T]:
    for arg in args:
        if isinstance(arg, list):
            for row in arg:
                yield from row
        else:
            yield arg


def column(values: Iterable[T]) -> Grid[T]:
    return [[x] for x in values]


@overload
def transpose(value: Grid[T]) -> Grid[T]: ...


@overload
def transpose(value: Array[T]) -> Grid[T]: ...


def transpose(value: Array[T]) -> Grid[T]:
    return [list(row) for row in strict_zip(*grid(value))]


def scalar(value: object) -> object:
    if isinstance(value, list) and len(value) == 1 and len(value[0]) == 1:
        return value[0][0]
    return value


def public(value: object) -> object:
    if isinstance(value, list):
        return [[public(x) for x in row] for row in value]
    if isinstance(value, Error):
        return value.code
    return None if value is OMITTED else value


def is_number(value: object) -> TypeGuard[float]:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def number(value: T) -> float | T:
    if value is None or value is OMITTED:
        return 0
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            raise TypeError("Expected a numeric value") from None
    return value


def require_number(result: Numbers | Error) -> float:
    """Reject nonnumeric results before using them in worksheet arithmetic."""
    if isinstance(result, (Error, list)):
        raise TypeError("Expected a numeric result")
    return result


def text(value: object) -> str:
    if value is None or value is OMITTED:
        return ""
    if isinstance(value, Error):
        return value.code
    if isinstance(value, bool):
        return str(value).upper()
    if isinstance(value, float):
        return format(value, ".15g")
    return str(value)


def key(value: object) -> object:
    return value.casefold() if isinstance(value, str) else value


def calculate(function: Callable[..., T], *args: object) -> T | Error:
    """Translate arithmetic failures at the worksheet function boundary."""
    try:
        result = function(*args)
        if (
            isinstance(result, complex)
            or isinstance(result, float)
            and not math.isfinite(result)
        ):
            return NUM
        return result
    except ZeroDivisionError:
        return DIV
    except (ValueError, ArithmeticError):
        return NUM
    except (TypeError, IndexError):
        return VALUE


def elementwise(
    function: Callable[..., T], *args: object, inspect_errors: bool = False
) -> Array[T | Error]:
    """Evaluate scalar functions over equally sized or singleton axes."""

    def call(*items: object) -> T | Error:
        if not inspect_errors:
            for item in items:
                if isinstance(item, Error):
                    return item
        return calculate(function, *items)

    return broadcast(call, *args)


def broadcast(call: Callable[..., T], *args: object) -> Array[T] | Error:
    if not any(isinstance(arg, list) for arg in args):
        return call(*args)
    arrays = [grid(arg) for arg in args]
    if not all(arrays):
        return CALC
    height = max(len(a) for a in arrays)
    width = max(len(a[0]) for a in arrays)
    if any(len(a) not in (1, height) or len(a[0]) not in (1, width) for a in arrays):
        return VALUE
    return [
        [
            call(
                *(
                    a[0 if len(a) == 1 else r][0 if len(a[0]) == 1 else c]
                    for a in arrays
                )
            )
            for c in range(width)
        ]
        for r in range(height)
    ]
