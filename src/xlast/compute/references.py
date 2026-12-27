"""Functions that consume references before they are dereferenced."""

import re

from ..tree.ast import Cell, FunctionCall, Range
from ..tree.parser import parse
from .values import NA, OMITTED, REF, VALUE, column, elementwise, grid

REFERENCES = set(
    "CELL ROW COLUMN ROWS COLUMNS FORMULATEXT ISFORMULA ISREF ISBLANK INDIRECT OFFSET SHEET SHEETS AREAS".split()
)


def column_number(column):
    number = 0
    for letter in column.upper():
        number = number * 26 + ord(letter) - ord("A") + 1
    return number


def column_name(number):
    name = ""
    while number > 0:
        number, remainder = divmod(number - 1, 26)
        name = chr(ord("A") + remainder) + name
    return name


def cell_from_key(key: str) -> Cell:
    """Convert a mapping key with a raw sheet name to an Excel reference."""
    sheet, _, cell = key.rpartition("!")
    if sheet:
        cell = "'" + sheet.replace("'", "''") + "'!" + cell
    return Cell(cell)


def bounds(area, location):
    start, end = (area.start, area.end) if isinstance(area, Range) else (area, area)
    sheet = start.sheet_name or location.sheet_name
    if end.sheet_name and end.sheet_name != sheet:
        raise ValueError("Range endpoints must be on the same sheet")
    left, right = sorted((column_number(start.column), column_number(end.column)))
    top, bottom = sorted((start.row, end.row))
    return sheet, top, left, bottom, right


def addresses(area, location):
    sheet, top, left, bottom, right = bounds(area, location)
    prefix = f"{sheet}!" if sheet else ""
    for r in range(top, bottom + 1):
        yield (f"{prefix}{column_name(c)}{r}" for c in range(left, right + 1))


def anchor(area, location):
    sheet, row, col, _, _ = bounds(area, location)
    prefix = f"{sheet}!" if sheet else ""
    return f"{prefix}{column_name(col)}{row}"


def indirect(args, visit):
    text = visit(args[0])
    if len(args) > 1 and not visit(args[1]):
        text = re.sub(
            r"R(\d+)C(\d+)", lambda m: column_name(int(m[2])) + m[1], text, flags=re.I
        )
    try:
        area = parse("=" + text)
    except ValueError:
        return None
    return area if isinstance(area, (Cell, Range)) else None


def offset(args, location, visit):
    area = resolve_area(args[0], location, visit)
    if not isinstance(area, (Cell, Range)):
        return None
    sheet, top, left, bottom, right = bounds(area, location)
    dr, dc, *size = map(visit, args[1:])
    height = size[0] if size and size[0] is not OMITTED else bottom - top + 1
    width = size[1] if len(size) > 1 and size[1] is not OMITTED else right - left + 1
    top += int(dr)
    left += int(dc)
    if min(top, left, height, width) < 1:
        return None
    prefix = "'" + sheet.replace("'", "''") + "'!" if sheet else ""
    start = Cell(f"{prefix}{column_name(left)}{top}")
    if height == width == 1:
        return start
    return Range(start, Cell(f"{column_name(left+int(width)-1)}{top+int(height)-1}"))


def resolve_area(area, location, visit):
    if isinstance(area, FunctionCall):
        if area.native_name == "INDIRECT":
            return indirect(area.arguments, visit)
        if area.native_name == "OFFSET":
            return offset(area.arguments, location, visit)
    return area


def reference(name, args, location, data, visit, sheet_names):
    if name in ("OFFSET", "INDIRECT"):
        area = (
            offset(args, location, visit) if name == "OFFSET" else indirect(args, visit)
        )
        return visit(area) if area else REF
    arg = args[-1] if args and (name != "CELL" or len(args) > 1) else location
    area = resolve_area(arg, location, visit)
    if area is None:
        return REF
    is_ref = isinstance(area, (Cell, Range))
    if name == "ISREF":
        return is_ref
    if name in ("SHEET", "SHEETS"):
        sheets = sheet_names
        if sheets is None:
            sheets = list(dict.fromkeys(k.rpartition("!")[0] for k in data)) or [""]
        if name == "SHEETS":
            return 1 if args else len(sheets)
        sheet = bounds(area, location)[0] or "" if is_ref else visit(area)
        return sheets.index(sheet) + 1 if sheet in sheets else NA
    if not is_ref:
        if name in ("ROWS", "COLUMNS"):
            rows = grid(visit(area))
            return len(rows) if name == "ROWS" else len(rows[0])
        if name == "ISBLANK":
            return elementwise(lambda v: v is None, visit(area), inspect_errors=True)
        return False if name == "ISFORMULA" else VALUE
    sheet, row, col, end_row, end_col = bounds(area, location)
    if name == "AREAS":
        return 1
    if name == "ROWS":
        return end_row - row + 1
    if name == "COLUMNS":
        return end_col - col + 1
    if name == "ROW":
        return row if row == end_row else column(range(row, end_row + 1))
    if name == "COLUMN":
        return col if col == end_col else [list(range(col, end_col + 1))]
    if isinstance(area, Range) and name in ("ISBLANK", "ISFORMULA"):

        def check(key):
            value = data.get(key)
            if name == "ISBLANK":
                return value is None
            return isinstance(value, str) and value.startswith("=")

        return [[check(key) for key in line] for line in addresses(area, location)]
    prefix = f"{sheet}!" if sheet else ""
    value = data.get(f"{prefix}{column_name(col)}{row}")
    formula = isinstance(value, str) and value.startswith("=")
    if name == "ISFORMULA":
        return formula
    if name == "FORMULATEXT":
        return value if formula else NA
    if name == "ISBLANK":
        return value is None
    kind = visit(args[0]).lower()
    if kind in ("contents", "type") and formula:
        value = visit(area)
    return {
        "address": f"${column_name(col)}${row}",
        "row": row,
        "col": col,
        "contents": value if value is not None else 0,
        "type": "b" if value is None else "l" if isinstance(value, str) else "v",
    }.get(kind, VALUE)
