"""Reductions, criteria, and numbered aggregate operations."""

from __future__ import annotations

import math
import operator
import re
import statistics as stats
from collections.abc import Callable
from functools import partial

from .values import (
    DIV,
    NA,
    NUM,
    VALUE,
    Error,
    Grid,
    Numbers,
    WorksheetFunction,
    column,
    flat,
    grid,
    is_number,
    key,
    require_number,
    strict_zip,
)


def matches(value: object, criterion: object) -> bool:
    if not isinstance(criterion, str):
        return value == criterion
    match = re.fullmatch(r"(<=|>=|<>|<|>|=)?(.*)", criterion, re.S)
    assert match is not None
    op, expected = match.groups()
    op = op or "="
    if isinstance(value, str):
        value = value.casefold()
        expected = expected.casefold()
        if op in ("=", "<>") and any(c in expected for c in "*?~"):
            pattern = "".join(
                (
                    re.escape(c[1])
                    if len(c) == 2
                    else {"*": ".*", "?": "."}.get(c, re.escape(c))
                )
                for c in re.findall(r"~.|.", expected)
            )
            return bool(re.fullmatch(pattern, value, re.S)) == (op == "=")
    elif value is None:
        value = ""
    else:
        try:
            expected = float(expected)
        except ValueError:
            return op == "<>"
    comparisons: dict[str, Callable[..., bool]] = {
        "=": operator.eq,
        "<>": operator.ne,
        ">": operator.gt,
        ">=": operator.ge,
        "<": operator.lt,
        "<=": operator.le,
    }
    return comparisons[op](value, expected)


def conditional(operation: str, values: object, *pairs: object) -> Numbers | Error:
    rows = grid(values)
    criteria = pairs[1::2]
    ranges = [grid(r) for r in pairs[::2]]
    if (
        not criteria
        or len(criteria) != len(ranges)
        or any(len(r) != len(rows) or len(r[0]) != len(rows[0]) for r in ranges)
    ):
        return VALUE
    selected = [
        v
        for v, *cells in zip(flat(rows), *map(flat, ranges))
        if all(matches(x, c) for x, c in zip(cells, criteria))
    ]
    return (
        len(selected) if operation == "COUNT" else reduce_values(operation, [selected])
    )


def reduce_values(name: str, *args: object) -> float | Grid[float] | Error:
    if name == "SUM":
        try:
            args = tuple(
                int(x) if isinstance(x, bool) else float(x) if isinstance(x, str) else x
                for x in args
            )
        except ValueError:
            return VALUE
    items = list(flat(*args))
    if name == "COUNTA":
        return sum(x is not None for x in items)
    if name == "COUNTBLANK":
        return sum(x is None or x == "" for x in items)
    if name == "COUNT":
        return sum(is_number(x) for x in items)
    for x in items:
        if isinstance(x, Error):
            return x
    if name.endswith("A"):
        values = [
            x if is_number(x) else int(x) if isinstance(x, bool) else 0
            for x in items
            if x is not None
        ]
        name = name[:-1]
    else:
        values = [x for x in items if is_number(x)]
    if not values:
        return 0 if name in ("MAX", "MIN", "SUM", "PRODUCT", "SUMSQ") else DIV
    if name.startswith("MODE"):
        modes = stats.multimode(values)
        if len(modes) == len(values):
            return NA
        return column(modes) if name == "MODE.MULT" else modes[0]
    try:
        return REDUCTIONS[name](values)
    except stats.StatisticsError:
        return DIV


def moment(values: list[float], order: int, population: bool = False) -> float:
    n = len(values)
    mean = stats.mean(values)
    deviation = stats.pstdev(values) if population else stats.stdev(values)
    total = sum(((x - mean) / deviation) ** order for x in values)
    if population:
        return total / n
    if order == 3:
        return total * n / ((n - 1) * (n - 2))
    return (n * (n + 1) * total / (n - 1) - 3 * (n - 1) ** 2) / ((n - 2) * (n - 3))


def average_deviation(values: list[float]) -> float:
    mean = stats.mean(values)
    return stats.mean(abs(x - mean) for x in values)


def sumproduct(*args: object) -> float | Error:
    rows = grid(args[0])
    if any(
        len(grid(arg)) != len(rows) or len(grid(arg)[0]) != len(rows[0]) for arg in args
    ):
        return VALUE
    total: float = 0
    for cells in zip(*map(flat, args)):
        for value in cells:
            if isinstance(value, Error):
                return value
        total += math.prod(x if is_number(x) else 0 for x in cells)
    return total


REDUCTIONS: dict[str, Callable[[list[float]], float]] = {
    "SUM": sum,
    "PRODUCT": math.prod,
    "MAX": max,
    "MIN": min,
    "MEDIAN": stats.median,
    "AVERAGE": stats.mean,
    "GEOMEAN": stats.geometric_mean,
    "HARMEAN": stats.harmonic_mean,
    "STDEV.S": stats.stdev,
    "STDEV": stats.stdev,
    "STDEV.P": stats.pstdev,
    "STDEVP": stats.pstdev,
    "VAR.S": stats.variance,
    "VAR": stats.variance,
    "VAR.P": stats.pvariance,
    "VARP": stats.pvariance,
    "SUMSQ": lambda v: sum(x * x for x in v),
    "DEVSQ": lambda v: stats.pvariance(v) * len(v),
    "AVEDEV": average_deviation,
    "SKEW": partial(moment, order=3),
    "SKEW.P": partial(moment, order=3, population=True),
    "KURT": partial(moment, order=4),
}


def percentile(data: object, fraction: float, exclusive: bool = False) -> float | Error:
    values = sorted(x for x in flat(data) if is_number(x))
    index = (
        fraction * (len(values) + 1) - 1 if exclusive else fraction * (len(values) - 1)
    )
    if not 0 <= index <= len(values) - 1:
        return NUM
    lo = math.floor(index)
    return values[lo] + (index - lo) * (values[math.ceil(index)] - values[lo])


_AGGREGATES = """
AVERAGE COUNT COUNTA MAX MIN PRODUCT STDEV.S STDEV.P SUM VAR.S VAR.P
MEDIAN MODE.SNGL LARGE SMALL PERCENTILE.INC QUARTILE.INC PERCENTILE.EXC QUARTILE.EXC
""".split()


def aggregate(number: float, options: float, *args: object) -> object:
    if not 1 <= number <= 19 or not 0 <= options <= 7:
        return VALUE
    if options in (2, 3, 6, 7):
        count = len(args) if number <= 13 else 1
        args = (
            *(
                column(x for x in flat(a) if not isinstance(x, Error))
                for a in args[:count]
            ),
            *args[count:],
        )
    return FUNCTIONS[_AGGREGATES[int(number) - 1]](*args)


def subtotal(number: float, *args: object) -> object:
    if number > 100:
        number -= 100
    return aggregate(number, 4, *args) if 1 <= number <= 11 else VALUE


def database(
    operation: str, table: Grid[object], field: str | float, criteria: Grid[object]
) -> object:
    headers = [key(x) for x in table[0]]
    try:
        index = headers.index(key(field)) if isinstance(field, str) else int(field) - 1
        columns = [headers.index(key(h)) for h in criteria[0]]
    except ValueError:
        return VALUE
    if not 0 <= index < len(headers):
        return VALUE

    def qualifies(row: list[object], conditions: list[object]) -> bool:
        return all(
            c in (None, "") or matches(row[i], c) for i, c in zip(columns, conditions)
        )

    values = [
        row[index] for row in table[1:] if any(qualifies(row, c) for c in criteria[1:])
    ]
    if operation == "GET":
        if not values:
            return VALUE
        return values[0] if len(values) == 1 else NUM
    return reduce_values(operation, [values])


def order_stat(data: object, n: float, reverse: bool) -> float | Error:
    values = sorted((x for x in flat(data) if is_number(x)), reverse=reverse)
    return values[int(n) - 1] if 1 <= n <= len(values) else NUM


def trimmean(data: Numbers, percent: float) -> float:
    values = sorted(flat(data))
    k = int(len(values) * percent / 2)
    return stats.mean(values[k : len(values) - k])


FUNCTIONS: dict[str, WorksheetFunction] = {
    "AGGREGATE": aggregate,
    "SUBTOTAL": subtotal,
    "COUNTIF": lambda a, c: conditional("COUNT", a, a, c),
    "COUNTIFS": lambda a, c, *pairs: conditional("COUNT", a, a, c, *pairs),
    "SUMIF": lambda a, c, v=None: conditional("SUM", a if v is None else v, a, c),
    "AVERAGEIF": lambda a, c, v=None: conditional(
        "AVERAGE", a if v is None else v, a, c
    ),
    "TRIMMEAN": trimmean,
    "LARGE": partial(order_stat, reverse=True),
    "SMALL": partial(order_stat, reverse=False),
    "PERCENTOF": lambda a, b: require_number(reduce_values("SUM", a))
    / require_number(reduce_values("SUM", b)),
    "SUMPRODUCT": sumproduct,
    "SUMX2MY2": lambda a, b: sum(
        x * x - y * y for x, y in strict_zip(flat(a), flat(b))
    ),
    "SUMX2PY2": lambda a, b: sum(
        x * x + y * y for x, y in strict_zip(flat(a), flat(b))
    ),
    "SUMXMY2": lambda a, b: sum((x - y) ** 2 for x, y in strict_zip(flat(a), flat(b))),
}
for name in [
    *REDUCTIONS,
    *"COUNT COUNTA COUNTBLANK MAXA MINA STDEVA STDEVPA VARA VARPA AVERAGEA MODE MODE.MULT MODE.SNGL".split(),
]:
    FUNCTIONS[name] = partial(reduce_values, name)
for name in ("SUM", "AVERAGE", "MAX", "MIN"):
    FUNCTIONS[name + "IFS"] = partial(conditional, name)
_DATABASE = "AVERAGE COUNT COUNTA GET MAX MIN PRODUCT STDEV STDEVP SUM VAR VARP"
for operation in _DATABASE.split():
    FUNCTIONS["D" + operation] = partial(database, operation)
for suffix in ("", ".INC", ".EXC"):
    FUNCTIONS["PERCENTILE" + suffix] = partial(percentile, exclusive=suffix == ".EXC")
    FUNCTIONS["QUARTILE" + suffix] = (
        lambda a, q, exclusive=suffix == ".EXC": percentile(a, q / 4, exclusive)
    )
