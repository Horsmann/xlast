"""Check formula syntax or inspect and recalculate cells in a JSON workbook."""

import argparse
import json
import math
import sys
from collections import deque
from collections.abc import Sequence
from dataclasses import asdict, fields, is_dataclass
from typing import Optional

from .compute import compute
from .compute.references import addresses, anchor, bounds, cell_from_key, column_number
from .tree.ast import Cell, Range
from .tree.parser import check, parse


def _read_workbook(source: str) -> object:
    if source == "-":
        return json.load(sys.stdin)
    try:
        return json.loads(source)
    except json.JSONDecodeError:
        # Preserve syntax errors for inline workbooks.
        if not source.strip() or source.lstrip().startswith(("{", "[")):
            raise

    try:
        with open(source, "rb") as workbook:
            return json.load(workbook)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"Invalid JSON in {source}: {exc}") from exc
    except FileNotFoundError as exc:
        raise ValueError(f"Workbook file not found: {source}") from exc
    except OSError as exc:
        raise ValueError(f"Cannot read {source}: {exc.strerror}") from exc


def _key(sheet: str, address: str) -> str:
    cell = Cell(address)
    if cell.sheet_name is not None:
        raise ValueError(f"Expected an unqualified cell address, got {address!r}")
    return f"{sheet}!{cell.column.upper()}{cell.row}"


def _flatten(sheets: dict[str, object]) -> dict[str, object]:
    data = {}
    for sheet, cells in sheets.items():
        if not sheet.strip() or not isinstance(cells, dict):
            raise ValueError("Each sheet needs a name and a JSON object of cells")
        for address, value in cells.items():
            key = _key(sheet, address)
            if key in data:
                raise ValueError(f"Duplicate cell {key}")
            if isinstance(value, (dict, list)) or (
                isinstance(value, float) and not math.isfinite(value)
            ):
                raise ValueError(f"Expected a scalar value or null at {key}")
            data[key] = value
    return data


def _target(sheets: dict[str, object], target: str) -> str:
    sheet, sep, address = target.rpartition("!")
    if not sep:
        if len(sheets) != 1:
            raise ValueError("Use Sheet!A1 to select a cell in a multi-sheet workbook")
        sheet = next(iter(sheets))
    elif sheet.startswith("'") and sheet.endswith("'"):
        quoted_sheet = Cell(target).sheet_name
        assert quoted_sheet is not None
        sheet = quoted_sheet

    if sheet not in sheets:
        matches = [name for name in sheets if name.casefold() == sheet.casefold()]
        if not matches:
            names = ", ".join(map(repr, sheets))
            raise ValueError(f"Unknown sheet {sheet!r}. Available sheets: {names}")
        if len(matches) > 1:
            names = ", ".join(map(repr, matches))
            raise ValueError(f"Ambiguous sheet {sheet!r}. Use the exact name: {names}")
        sheet = matches[0]
    return _key(sheet, address)


def _range_refs(area: Range, location: Cell, data: dict[str, object]) -> list[str]:
    """List supplied cells in row order without enumerating huge sparse ranges."""
    sheet, top, left, bottom, right = bounds(area, location)
    if (bottom - top + 1) * (right - left + 1) <= len(data):
        return [key for row in addresses(area, location) for key in row if key in data]

    matches = []
    for key in data:
        if key.rpartition("!")[0] != sheet:
            continue
        cell = cell_from_key(key)
        col = column_number(cell.column)
        if top <= cell.row <= bottom and left <= col <= right:
            matches.append((cell.row, col, key))
    return [key for _, _, key in sorted(matches)]


def _cell_ast(data: dict[str, object], root: str) -> dict[str, object]:
    """Follow static references once per cell, including all branches of a formula."""
    pending = deque([root])
    cells: dict[str, dict[str, object]] = {}

    def encode(node: object, location: Cell) -> object:
        if isinstance(node, Cell):
            ref = anchor(node, location)
            pending.append(ref)
            return {"type": "Cell", "address": node.address, "ref": ref}
        if isinstance(node, Range):
            refs = _range_refs(node, location, data)
            pending.extend(refs)
            return {
                "type": "Range",
                "start": node.start.address,
                "end": node.end.address,
                "refs": refs,
            }
        if isinstance(node, tuple):
            return [encode(item, location) for item in node]
        if is_dataclass(node):
            return {
                "type": type(node).__name__,
                **{
                    field.name: encode(getattr(node, field.name), location)
                    for field in fields(node)
                },
            }
        return node

    while pending:
        key = pending.popleft()
        if key in cells or key not in data:
            continue
        value = data[key]
        if isinstance(value, str) and value.startswith("="):
            try:
                tree = encode(parse(value), cell_from_key(key))
            except ValueError as exc:
                raise ValueError(f"{key}: {exc}") from exc
            cells[key] = {"formula": value, "ast": tree}
        else:
            cells[key] = {"value": value}
    return {"root": root, "cells": cells}


def _json_value(value: object) -> dict[str, object]:
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    raise TypeError("The formula did not return a JSON value")


def main(argv: Optional[Sequence[str]] = None) -> None:
    parser = argparse.ArgumentParser(prog="xlast", description=__doc__)
    parser.add_argument(
        "workbook",
        nargs="?",
        help="path to a JSON workbook, inline JSON, or - for stdin",
    )
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument(
        "--ast", metavar="CELL", help="show formula trees and dependencies"
    )
    actions.add_argument(
        "--compute", metavar="CELL", help="recalculate and print the value"
    )
    actions.add_argument(
        "--check", metavar="FORMULA", help="check formula syntax without a workbook"
    )
    parser.epilog = "Use Sheet!A1, or just A1 for a single sheet. Output is JSON."
    args = parser.parse_args(argv)

    if args.check is not None:
        if args.workbook is not None:
            parser.error("--check takes a formula without a workbook")
        verdict = check(args.check)
        print(json.dumps(asdict(verdict), ensure_ascii=False))
        if not verdict.valid:
            parser.exit(1)
        return
    if args.workbook is None:
        parser.error("a workbook is required for --ast and --compute")

    try:
        sheets = _read_workbook(args.workbook)
        if not isinstance(sheets, dict) or not sheets:
            raise ValueError("Expected a non-empty JSON object of sheets")
        data = _flatten(sheets)
        target = args.ast if args.ast is not None else args.compute
        root = _target(sheets, target)
        if root not in data:
            raise KeyError(root)
        result: object
        if args.ast is not None:
            result = _cell_ast(data, root)
        else:
            result = compute(
                "=" + cell_from_key(root).address, data, sheet_names=list(sheets)
            )
        print(
            json.dumps(result, default=_json_value, allow_nan=False, ensure_ascii=False)
        )
    except KeyError as exc:
        parser.error(f"Missing cell {exc.args[0]}")
    except (IndexError, AttributeError):
        parser.error("Invalid formula arguments")
    except (
        ValueError,
        TypeError,
        ArithmeticError,
        NotImplementedError,
        RecursionError,
    ) as exc:
        parser.error(str(exc))
