"""Worksheet functions grouped by argument handling."""

from __future__ import annotations

import platform
import re
from datetime import datetime

from . import (
    aggregates,
    arrays,
    dates,
    distributions,
    entities,
    finance,
    numeric,
    statistics,
    texts,
)
from .values import (
    ERROR_CODES,
    NA,
    VALUE,
    Error,
    WorksheetFunction,
    calculate,
    elementwise,
    flat,
    is_number,
)


def now() -> float:
    return (datetime.now() - datetime(1899, 12, 30)).total_seconds() / 86400


def info(key: str) -> str | Error:
    key = key.lower()
    if key == "recalc":
        return "Automatic"
    if key == "system":
        return "mac" if platform.system() == "Darwin" else "pcdos"
    if key == "osversion":
        return platform.platform()
    return VALUE


def switch(value: object, *pairs: object) -> object:
    for option, result in zip(pairs[::2], pairs[1::2]):
        if value == option:
            return result
    return pairs[-1] if len(pairs) % 2 else NA


def conditions(*args: object) -> object:
    for condition, value in zip(args[::2], args[1::2]):
        if isinstance(condition, Error):
            return condition
        if condition:
            return value
    return NA


def value_type(x: object) -> int:
    if isinstance(x, list):
        return 64
    if isinstance(x, Error):
        return 16
    if isinstance(x, bool):
        return 4
    return 2 if isinstance(x, str) else 1


INSPECT: dict[str, WorksheetFunction] = {
    "ISERROR": lambda x: isinstance(x, Error),
    "ISERR": lambda x: isinstance(x, Error) and x != NA,
    "ISNA": lambda x: x == NA,
    "ISNUMBER": is_number,
    "ISLOGICAL": lambda x: isinstance(x, bool),
    "ISTEXT": lambda x: isinstance(x, str),
    "ISNONTEXT": lambda x: not isinstance(x, str),
    "ERROR.TYPE": lambda x: ERROR_CODES.index(x) + 1 if x in ERROR_CODES else NA,
}
SCALARS: dict[str, WorksheetFunction] = {
    **distributions.SCALARS,
    **finance.SCALARS,
    **numeric.SCALARS,
    **texts.SCALARS,
    **dates.SCALARS,
}
SCALARS |= {
    "NA": lambda: NA,
    "TRUE": lambda: True,
    "FALSE": lambda: False,
    "NOW": now,
    "TODAY": lambda: int(now()),
    "INFO": info,
    "NOT": lambda x: not x,
    "ISEVEN": lambda x: int(x) % 2 == 0,
    "ISODD": lambda x: int(x) % 2 != 0,
    "N": lambda x: int(x) if isinstance(x, bool) else x if is_number(x) else 0,
    "T": lambda x: x if isinstance(x, str) else "",
    "FORMATNUMBER": entities.format_number,
    ".SETNUMBERFORMAT": entities.format_number,
}
FUNCTIONS: dict[str, WorksheetFunction] = {
    **entities.FUNCTIONS,
    **aggregates.FUNCTIONS,
    **distributions.FUNCTIONS,
    **statistics.FUNCTIONS,
    **finance.FUNCTIONS,
    **numeric.FUNCTIONS,
    **arrays.FUNCTIONS,
    **texts.FUNCTIONS,
    **dates.FUNCTIONS,
    "AND": lambda *args: all(flat(*args)),
    "OR": lambda *args: any(flat(*args)),
    "XOR": lambda *args: bool(sum(map(bool, flat(*args))) % 2),
    "SWITCH": switch,
    "IFS": conditions,
    "TYPE": value_type,
}


def dispatch(name: str, *args: object) -> object:
    if name in INSPECT:
        return elementwise(INSPECT[name], *args, inspect_errors=True)
    if name in SCALARS:
        try:
            return elementwise(SCALARS[name], *args)
        except re.error:
            return VALUE
    if name not in FUNCTIONS:
        raise NotImplementedError(f"No implementation for {name}")
    # Lambda bodies can raise provider and circular-reference exceptions.
    # Only ordinary worksheet arithmetic should translate Python exceptions.
    if name in (
        "MAP",
        "BYROW",
        "BYCOL",
        "REDUCE",
        "SCAN",
        "MAKEARRAY",
        "GROUPBY",
        "PIVOTBY",
    ):
        return FUNCTIONS[name](*args)
    if name not in ("TYPE", "IFS", "COUNT", "COUNTA", "AGGREGATE", "XLOOKUP", "FILTER"):
        for arg in args:
            if isinstance(arg, Error):
                return arg
    return calculate(FUNCTIONS[name], *args)
