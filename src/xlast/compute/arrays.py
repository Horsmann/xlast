"""Array construction, slicing and higher-order functions."""

import math
import random
from collections import Counter, defaultdict
from itertools import zip_longest

from .values import (
    CALC,
    NA,
    NUM,
    OMITTED,
    REF,
    VALUE,
    Error,
    broadcast,
    column,
    flat,
    grid,
    key,
    strict_zip,
    transpose,
)


def makearray(rows, columns, fn):
    if min(rows, columns) < 1:
        return VALUE
    return [[fn(i + 1, j + 1) for j in range(int(columns))] for i in range(int(rows))]


def sequence(rows=1, columns=1, start=1, step=1):
    rows, columns, start, step = [
        1 if x is OMITTED else x for x in (rows, columns, start, step)
    ]
    return makearray(
        rows, columns, lambda i, j: start + step * ((i - 1) * int(columns) + j - 1)
    )


def randarray(rows=1, columns=1, minimum=0, maximum=1, whole=False):
    rows, columns, minimum, maximum = [
        d if x is OMITTED else x
        for x, d in zip((rows, columns, minimum, maximum), (1, 1, 0, 1))
    ]
    if whole:
        minimum, maximum = math.ceil(minimum), math.floor(maximum)
    if maximum < minimum:
        return VALUE
    draw = random.randint if whole else random.uniform
    return makearray(rows, columns, lambda i, j: draw(minimum, maximum))


def index(array, row, column=None, area=1):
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


def select(array, include, empty=CALC):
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


def trimrange(array, rows=3, columns=3):
    result = grid(array)
    for mode in rows, columns:
        filled = [i for i, row in enumerate(result) if any(x is not None for x in row)]
        if not filled:
            return CALC
        first = filled[0] if int(mode) & 1 else 0
        last = filled[-1] + 1 if int(mode) & 2 else len(result)
        result = transpose(result[first:last])
    return result


def slice_array(array, rows, columns=OMITTED, *, drop=False):
    def span(n):
        if n is OMITTED or drop and n == 0:
            return slice(None)
        if n == 0:
            return slice(0)
        return slice(int(n), None) if (n > 0) == drop else slice(None, int(n))

    result = [row[span(columns)] for row in grid(array)[span(rows)]]
    return result if result and result[0] else CALC


def expand(array, rows, columns=OMITTED, pad=NA):
    data = grid(array)
    height = len(data) if rows is OMITTED else int(rows)
    width = len(data[0]) if columns is OMITTED else int(columns)
    if height < len(data) or width < len(data[0]):
        return VALUE
    return [r + [pad] * (width - len(r)) for r in data] + [
        [pad] * width for _ in range(height - len(data))
    ]


def stack(*arrays):
    rows = [row for a in arrays for row in grid(a)]
    width = max(map(len, rows))
    return [row + [NA] * (width - len(row)) for row in rows]


def wrap(data, count, pad=NA):
    cells = flat(data)
    return [list(row) for row in zip_longest(*[cells] * int(count), fillvalue=pad)]


def vector(data, ignore=0, by_column=False):
    return [
        v
        for v in flat(transpose(data) if by_column else data)
        if not (ignore & 1 and v is None or ignore & 2 and isinstance(v, Error))
    ]


def unique(data, by_column=False, once=False):
    rows = transpose(data) if by_column else grid(data)
    counts = Counter(map(tuple, rows))
    result = [list(r) for r, n in counts.items() if not once or n == 1]
    return transpose(result) if by_column else result


def sort(data, index=1, order=1, by_column=False):
    rows = transpose(data) if by_column else grid(data)
    result = sorted(rows, key=lambda r: key(r[int(index) - 1]), reverse=order < 0)
    return transpose(result) if by_column else result


def sortby(data, *args):
    rows = grid(data)
    indices = list(range(len(rows)))
    for i in reversed(range(0, len(args), 2)):
        keys = list(map(key, flat(args[i])))
        indices.sort(
            key=keys.__getitem__, reverse=i + 1 < len(args) and args[i + 1] < 0
        )
    return [rows[i] for i in indices]


def fold(initial, array, fn, scan=False):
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


def groupby(labels, data, fn, headers=0, totals=0, order=1):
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


def pivotby(labels, columns, data, fn, headers=0, row_totals=0, order=1, col_totals=0):
    groups = defaultdict(list)
    for r, c, v in strict_zip(flat(labels), flat(columns), flat(data)):
        groups[r, c].append(v)
    keys = sorted(set(flat(columns)))
    result = [["", *keys]]
    for r in sorted(set(flat(labels)), reverse=order < 0):
        result.append(
            [r, *[fn(column(groups[r, c])) if (r, c) in groups else None for c in keys]]
        )
    return result


def match(value, lookup, mode=0, search=1):
    keys = list(map(key, flat(lookup)))
    target = key(value)
    indices = range(len(keys))
    if search < 0:
        indices = reversed(indices)
    nearest = None
    for i in indices:
        if keys[i] == target:
            return i + 1
        if (
            mode == -1
            and keys[i] < target
            and (nearest is None or keys[i] > keys[nearest])
        ):
            nearest = i
        if (
            mode == 1
            and keys[i] > target
            and (nearest is None or keys[i] < keys[nearest])
        ):
            nearest = i
    return NA if nearest is None else nearest + 1


def xlookup(value, lookup, result, missing=NA, mode=0, search=1):
    pos = match(value, lookup, mode, search)
    if pos == NA:
        return NA if missing is OMITTED else missing
    return index(result, 0, pos) if len(grid(lookup)) == 1 else index(result, pos, 0)


def vlookup(value, table, col, approx=True):
    rows = grid(table)
    pos = match(value, column(r[0] for r in rows), -1 if approx else 0)
    return NA if pos == NA else index(rows, pos, col)


def lookup(value, lookup, result=None):
    pos = match(value, lookup, -1)
    return (
        NA if pos == NA else list(flat(lookup if result is None else result))[pos - 1]
    )


def identity(n):
    return [[int(i == j) for j in range(n)] for i in range(n)]


def eliminate(data, inverse=False):
    rows = grid(data)
    n = len(rows)
    if n != len(rows[0]):
        return VALUE
    work = [r + unit for r, unit in zip(rows, identity(n))]
    det = 1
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


def mmult(left, right):
    rows, cols = grid(left), transpose(right)
    if len(rows[0]) != len(cols[0]):
        return VALUE
    return [[sum(x * y for x, y in zip(row, col)) for col in cols] for row in rows]


FUNCTIONS = {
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
