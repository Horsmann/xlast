"""Array construction, slicing and higher-order functions."""

from __future__ import annotations

import math
import operator
import random
from collections import Counter, defaultdict
from collections.abc import Callable
from itertools import zip_longest
from typing import TypeVar, Union, cast

from .values import (
    CALC,
    NA,
    NUM,
    OMITTED,
    REF,
    VALUE,
    Array,
    Error,
    Grid,
    Numbers,
    Omitted,
    WorksheetFunction,
    broadcast,
    column,
    flat,
    grid,
    key,
    strict_zip,
    transpose,
)

T = TypeVar("T")
Label = TypeVar("Label", bound=Union[str, float])


def makearray(
    rows: float, columns: float, fn: Callable[[int, int], T]
) -> Grid[T] | Error:
    if min(rows, columns) < 1:
        return VALUE
    return [[fn(i + 1, j + 1) for j in range(int(columns))] for i in range(int(rows))]


def sequence(
    rows: float | Omitted = 1,
    columns: float | Omitted = 1,
    start: float | Omitted = 1,
    step: float | Omitted = 1,
) -> Grid[float] | Error:
    rows, columns, start, step = [
        1 if x is OMITTED else x for x in (rows, columns, start, step)
    ]
    return makearray(
        rows, columns, lambda i, j: start + step * ((i - 1) * int(columns) + j - 1)
    )


def randarray(
    rows: float | Omitted = 1,
    columns: float | Omitted = 1,
    minimum: float | Omitted = 0,
    maximum: float | Omitted = 1,
    whole: bool = False,
) -> Grid[float] | Error:
    rows, columns, minimum, maximum = [
        d if x is OMITTED else x
        for x, d in zip((rows, columns, minimum, maximum), (1, 1, 0, 1))
    ]
    if whole:
        lower, upper = math.ceil(minimum), math.floor(maximum)
        if upper < lower:
            return VALUE
        return makearray(rows, columns, lambda i, j: random.randint(lower, upper))
    if maximum < minimum:
        return VALUE
    return makearray(rows, columns, lambda i, j: random.uniform(minimum, maximum))


def index(
    array: object,
    row: float | Omitted,
    column: float | Omitted | None = None,
    area: float = 1,
) -> Grid[object] | Error:
    rows = grid(array)
    if area != 1:
        return REF
    if column is None:
        if len(rows) == 1:
            row, column = 1, row
        else:
            column = 0
    r = 0 if row is OMITTED else int(row)
    c = 0 if column is OMITTED else int(column)
    if not 0 <= r <= len(rows) or not 0 <= c <= len(rows[0]):
        return REF
    selected = rows[r - 1 : r] if r else rows
    return [line[c - 1 : c] if c else line[:] for line in selected]


def select(array: object, include: object, empty: object = CALC) -> object:
    rows = grid(array)
    flags = list(flat(include))
    for flag in flags:
        if isinstance(flag, Error):
            return flag
    if len(grid(include)[0]) == 1 and len(flags) == len(rows):
        return [r for r, keep in zip(rows, flags) if keep] or empty
    if len(grid(include)) == 1 and len(flags) == len(rows[0]):
        return (
            [[v for v, keep in zip(r, flags) if keep] for r in rows]
            if any(flags)
            else empty
        )
    return VALUE


def trimrange(
    array: object, rows: float = 3, columns: float = 3
) -> Grid[object] | Error:
    result = grid(array)
    for mode in rows, columns:
        filled = [i for i, row in enumerate(result) if any(x is not None for x in row)]
        if not filled:
            return CALC
        first = filled[0] if int(mode) & 1 else 0
        last = filled[-1] + 1 if int(mode) & 2 else len(result)
        result = transpose(result[first:last])
    return result


def slice_array(
    array: object,
    rows: float | Omitted,
    columns: float | Omitted = OMITTED,
    *,
    drop: bool = False,
) -> Grid[object] | Error:
    def span(n: float | Omitted) -> slice:
        if n is OMITTED or drop and n == 0:
            return slice(None)
        if n == 0:
            return slice(0)
        return slice(int(n), None) if (n > 0) == drop else slice(None, int(n))

    result = [row[span(columns)] for row in grid(array)[span(rows)]]
    return result if result and result[0] else CALC


def expand(
    array: object,
    rows: float | Omitted,
    columns: float | Omitted = OMITTED,
    pad: object = NA,
) -> Grid[object] | Error:
    data = grid(array)
    height = len(data) if rows is OMITTED else int(rows)
    width = len(data[0]) if columns is OMITTED else int(columns)
    if height < len(data) or width < len(data[0]):
        return VALUE
    return [r + [pad] * (width - len(r)) for r in data] + [
        [pad] * width for _ in range(height - len(data))
    ]


def stack(*arrays: object) -> Grid[object]:
    rows = [row for a in arrays for row in grid(a)]
    width = max(map(len, rows))
    return [row + [NA] * (width - len(row)) for row in rows]


def wrap(data: object, count: float, pad: object = NA) -> Grid[object]:
    cells = flat(data)
    return [list(row) for row in zip_longest(*[cells] * int(count), fillvalue=pad)]


def vector(data: object, ignore: int = 0, by_column: bool = False) -> list[object]:
    return [
        v
        for v in flat(transpose(data) if by_column else data)
        if not (ignore & 1 and v is None or ignore & 2 and isinstance(v, Error))
    ]


def unique(data: object, by_column: bool = False, once: bool = False) -> Grid[object]:
    rows = transpose(data) if by_column else grid(data)
    counts = Counter(map(tuple, rows))
    result = [list(r) for r, n in counts.items() if not once or n == 1]
    return transpose(result) if by_column else result


def sort_key(value: object) -> str | float:
    return cast(Union[str, float], key(value))


def sort(
    data: object, index: float = 1, order: float = 1, by_column: bool = False
) -> Grid[object]:
    rows = transpose(data) if by_column else grid(data)
    result = sorted(rows, key=lambda r: sort_key(r[int(index) - 1]), reverse=order < 0)
    return transpose(result) if by_column else result


def sortby(data: object, *args: object) -> Grid[object]:
    rows = grid(data)
    indices = list(range(len(rows)))
    for i in reversed(range(0, len(args), 2)):
        keys = list(map(sort_key, flat(args[i])))
        order = args[i + 1] if i + 1 < len(args) else 1
        if not isinstance(order, (int, float)):
            raise TypeError("Expected a numeric sort order")
        indices.sort(key=keys.__getitem__, reverse=order < 0)
    return [rows[i] for i in indices]


def fold(
    initial: object,
    array: object,
    fn: Callable[[object, object], object],
    scan: bool = False,
) -> object:
    result = []
    acc = initial
    for row in grid(array):
        line = []
        for x in row:
            acc = x if acc is OMITTED else fn(acc, x)
            if scan:
                line.append(acc)
        result.append(line)
    return result if scan else acc


def groupby(
    labels: Array[Label],
    data: object,
    fn: Callable[[object], object],
    headers: int = 0,
    totals: int = 0,
    order: int = 1,
) -> Grid[object]:
    groups = defaultdict(list)
    for label, value in strict_zip(flat(labels), flat(data)):
        groups[label].append(value)
    rows = [
        [label, fn(column(groups[label]))]
        for label in sorted(groups, reverse=order < 0)
    ]
    if totals:
        rows.append(["Total", fn(data)])
    return rows


def pivotby(
    labels: Array[Label],
    columns: Array[Label],
    data: object,
    fn: Callable[[object], object],
    headers: int = 0,
    row_totals: int = 0,
    order: int = 1,
    col_totals: int = 0,
) -> Grid[object]:
    groups = defaultdict(list)
    for r, c, v in strict_zip(flat(labels), flat(columns), flat(data)):
        groups[r, c].append(v)
    keys = sorted(set(flat(columns)))
    result: Grid[object] = [["", *keys]]
    for r in sorted(set(flat(labels)), reverse=order < 0):
        result.append(
            [r, *[fn(column(groups[r, c])) if (r, c) in groups else None for c in keys]]
        )
    return result


def match(value: object, lookup: object, mode: int = 0, search: int = 1) -> int | Error:
    keys = list(map(key, flat(lookup)))
    target = key(value)
    compare: Callable[..., bool] = operator.lt if mode == -1 else operator.gt
    indices = range(len(keys))
    if search < 0:
        indices = indices[::-1]
    nearest = None
    for i in indices:
        if keys[i] == target:
            return i + 1
        if (
            mode in (-1, 1)
            and compare(keys[i], target)
            and (nearest is None or compare(keys[nearest], keys[i]))
        ):
            nearest = i
    return NA if nearest is None else nearest + 1


def xlookup(
    value: object,
    lookup: object,
    result: object,
    missing: object = NA,
    mode: int = 0,
    search: int = 1,
) -> object:
    pos = match(value, lookup, mode, search)
    if isinstance(pos, Error):
        return NA if missing is OMITTED else missing
    return index(result, 0, pos) if len(grid(lookup)) == 1 else index(result, pos, 0)


def vlookup(
    value: object, table: object, col: float, approx: bool = True
) -> Grid[object] | Error:
    rows = grid(table)
    pos = match(value, column(r[0] for r in rows), -1 if approx else 0)
    return NA if isinstance(pos, Error) else index(rows, pos, col)


def lookup(value: object, lookup: object, result: object | None = None) -> object:
    pos = match(value, lookup, -1)
    return (
        NA
        if isinstance(pos, Error)
        else list(flat(lookup if result is None else result))[pos - 1]
    )


def identity(n: int) -> Grid[int]:
    return [[int(i == j) for j in range(n)] for i in range(n)]


def eliminate(data: Numbers, inverse: bool = False) -> float | Grid[float] | Error:
    rows = grid(data)
    n = len(rows)
    if n != len(rows[0]):
        return VALUE
    work: Grid[float] = [[*r, *unit] for r, unit in zip(rows, identity(n))]
    det: float = 1
    for i in range(n):
        pivot = max(range(i, n), key=lambda j: abs(work[j][i]))
        if not work[pivot][i]:
            return NUM if inverse else 0
        if pivot != i:
            work[i], work[pivot] = work[pivot], work[i]
            det = -det
        det *= work[i][i]
        work[i] = [x / work[i][i] for x in work[i]]
        for j in range(n):
            if j != i:
                work[j] = [a - work[j][i] * b for a, b in zip(work[j], work[i])]
    return [r[n:] for r in work] if inverse else det


def mmult(left: Numbers, right: Numbers) -> Grid[float] | Error:
    rows, cols = grid(left), transpose(right)
    if len(rows[0]) != len(cols[0]):
        return VALUE
    return [[sum(x * y for x, y in zip(row, col)) for col in cols] for row in rows]


FUNCTIONS: dict[str, WorksheetFunction] = {
    "SEQUENCE": sequence,
    "RANDARRAY": randarray,
    "MAKEARRAY": makearray,
    "INDEX": index,
    "FILTER": select,
    "TRIMRANGE": trimrange,
    "TRANSPOSE": transpose,
    "TAKE": slice_array,
    "DROP": lambda *args: slice_array(*args, drop=True),
    "EXPAND": expand,
    "CHOOSEROWS": lambda a, *indices: [
        grid(a)[i - 1 if i > 0 else i] for i in flat(*indices)
    ],
    "CHOOSECOLS": lambda a, *indices: [
        [r[i - 1 if i > 0 else i] for i in flat(*indices)] for r in grid(a)
    ],
    "VSTACK": stack,
    "HSTACK": lambda *args: transpose(stack(*map(transpose, args))),
    "WRAPROWS": wrap,
    "WRAPCOLS": lambda *args: transpose(wrap(*args)),
    "TOROW": lambda *args: [vector(*args)],
    "TOCOL": lambda *args: column(vector(*args)),
    "UNIQUE": unique,
    "SORT": sort,
    "SORTBY": sortby,
    "REDUCE": fold,
    "SCAN": lambda a, x, f: fold(a, x, f, True),
    "BYROW": lambda a, f: column(f([r]) for r in grid(a)),
    "BYCOL": lambda a, f: [[f(column(r)) for r in transpose(a)]],
    "MAP": lambda *args: broadcast(args[-1], *args[:-1]),
    "GROUPBY": groupby,
    "PIVOTBY": pivotby,
    "XMATCH": match,
    "XLOOKUP": xlookup,
    "LOOKUP": lookup,
    "MATCH": lambda v, a, mode=1: match(v, a, -mode),
    "VLOOKUP": vlookup,
    "HLOOKUP": lambda v, a, i, approx=True: vlookup(v, transpose(a), i, approx),
    "MUNIT": identity,
    "MDETERM": eliminate,
    "MINVERSE": lambda a: eliminate(a, True),
    "MMULT": mmult,
}
