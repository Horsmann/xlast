"""Internal values. A grid is a list of rows, a blank is None."""

import math
import sys
from dataclasses import dataclass
from functools import partial
from itertools import zip_longest

OMITTED = object()

if sys.version_info >= (3, 10):
    strict_zip = partial(zip, strict=True)
else:

    def strict_zip(*iterables):
        """Reject mismatched ranges on Python 3.9, including one-shot iterators."""
        missing = object()
        for row in zip_longest(*iterables, fillvalue=missing):
            if any(item is missing for item in row):
                raise ValueError("Expected equally sized ranges")
            yield row


@dataclass(frozen=True)
class Error:
    code: str


NULL, DIV, VALUE, REF, NAME, NUM, NA, CALC = ERROR_CODES = tuple(
    Error(code)
    for code in "#NULL! #DIV/0! #VALUE! #REF! #NAME? #NUM! #N/A #CALC!".split()
)


def grid(value):
    return value if isinstance(value, list) else [[value]]


def flat(*args):
    for arg in args:
        if isinstance(arg, list):
            for row in arg:
                yield from row
        else:
            yield arg


def column(values):
    return [[x] for x in values]


def transpose(value):
    return [list(row) for row in strict_zip(*grid(value))]


def scalar(value):
    if isinstance(value, list) and len(value) == 1 and len(value[0]) == 1:
        return value[0][0]
    return value


def public(value):
    if isinstance(value, list):
        return [[public(x) for x in row] for row in value]
    if isinstance(value, Error):
        return value.code
    return None if value is OMITTED else value


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def number(value):
    if value is None or value is OMITTED:
        return 0
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            raise TypeError("Expected a numeric value") from None
    return value


def text(value):
    if value is None or value is OMITTED:
        return ""
    if isinstance(value, Error):
        return value.code
    if isinstance(value, bool):
        return str(value).upper()
    if isinstance(value, float):
        return format(value, ".15g")
    return str(value)


def key(value):
    return value.casefold() if isinstance(value, str) else value


def calculate(function, *args):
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


def elementwise(function, *args, inspect_errors=False):
    """Evaluate scalar functions over equally sized or singleton axes."""

    def call(*items):
        if not inspect_errors:
            for item in items:
                if isinstance(item, Error):
                    return item
        return calculate(function, *items)

    return broadcast(call, *args)


def broadcast(call, *args):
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
