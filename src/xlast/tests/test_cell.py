from __future__ import annotations

from unittest import TestCase

import pytest

from xlast import Cell, parse

tc = TestCase()


@pytest.mark.parametrize(
    "address, sheet_name, column, row, column_fixed, row_fixed",
    [
        ("A1", None, "A", 1, False, False),
        ("$S2", None, "S", 2, True, False),
        ("aa$10", None, "aa", 10, False, True),
        ("$BC$42", None, "BC", 42, True, True),
        ("Rates!A1", "Rates", "A", 1, False, False),
        ("Rates_2!$AB$10", "Rates_2", "AB", 10, True, True),
        ("'O''Brien + Co'!$B$3", "O'Brien + Co", "B", 3, True, True),
    ],
)
def test_cell_attributes(
    address: str,
    sheet_name: str | None,
    column: str,
    row: int,
    column_fixed: bool,
    row_fixed: bool,
) -> None:
    cell = parse(f"={address}")

    assert isinstance(cell, Cell)
    tc.assertEqual(address, cell.address)
    tc.assertEqual(sheet_name, cell.sheet_name)
    tc.assertEqual(column, cell.column)
    tc.assertEqual(row, cell.row)
    tc.assertIs(column_fixed, cell.column_fixed)
    tc.assertIs(row_fixed, cell.row_fixed)


@pytest.mark.parametrize(
    "address", ["", " ", "A0", "$$A1", "A$$1", "A1$", "!A1", "Rates!"]
)
def test_invalid_cell_address(address: str) -> None:
    with tc.assertRaises(ValueError) as error:
        Cell(address)
    tc.assertEqual(f"Expected a cell reference, got {address!r}", str(error.exception))


def test_missing_cell_address() -> None:
    tc.assertRaises(TypeError, Cell, None)
