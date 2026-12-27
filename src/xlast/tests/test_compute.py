import unittest

import pytest

from xlast.compute import compute

tc = unittest.TestCase()


def test_add() -> None:
    formula = "=B3+B1"
    sheet_data = {"B3": 32, "B1": 8}
    result = compute(formula, sheet_data)
    tc.assertEqual(40, result)


def test_subtract() -> None:
    formula = "=B3 - B1"
    sheet_data = {"B3": 32, "B1": 8}
    result = compute(formula, sheet_data)
    tc.assertEqual(24, result)


def test_divide() -> None:
    formula = "=B3/B1"
    sheet_data = {"B3": 32, "B1": 8}
    result = compute(formula, sheet_data)
    tc.assertEqual(4, result)


def test_multiply() -> None:
    formula = "=B3*B1"
    sheet_data = {"B3": 32, "B1": 8}
    result = compute(formula, sheet_data)
    tc.assertEqual(32 * 8, result)


def test_nested_simple() -> None:
    formula = "=B3+B1"
    sheet_data = {"B3": 32, "B1": "=A1*2", "A1": 4}
    result = compute(formula, sheet_data)
    tc.assertEqual(40, result)


def test_nested_cascading() -> None:
    formula = "=SUM(A1:A3)/9 + 9 + AVERAGE(A1:A3)"
    sheet_data = {"A1": 3, "A2": 3, "A3": "=3^2/3"}
    result = compute(formula, sheet_data)
    tc.assertEqual(13, result)


def test_cascading_formulas_share_dependencies() -> None:
    sheet_data = {"A1": 4, "B1": "=A1*2", "C1": "=B1+1", "D1": "=C1+B1"}
    tc.assertEqual(17, compute("=D1", sheet_data))
    sheet_data["A1"] = 5
    tc.assertEqual(21, compute("=D1", sheet_data))


def test_nested_fixed_reference() -> None:
    tc.assertIs(
        True, compute("=Rates!$B$2", {"Rates!B2": "=Rates!A1>3", "Rates!A1": 4})
    )


@pytest.mark.parametrize("sheet_data", [{"A1": "=A1"}, {"A1": "=B1", "B1": "=$a$1"}])
def test_circular_reference(sheet_data: dict[str, str]) -> None:
    with tc.assertRaises(ValueError) as error:
        compute("=A1", sheet_data)
    tc.assertEqual("Circular reference at A1", str(error.exception))


def test_nested_arithmetic() -> None:
    formula = "=-A1+2*B1^2-C1/2"
    tc.assertEqual(12.5, compute(formula, {"A1": 4, "B1": 3, "C1": 3}))


@pytest.mark.parametrize("value, expected", [(2, False), (3, False), (4, True)])
def test_comparison(value: int, expected: bool) -> None:
    tc.assertIs(expected, compute("=A1>3", {"A1": value}))


def test_fixed_references_use_sheet_values() -> None:
    formula = "=Rates!$B$2+$a1"
    tc.assertEqual(5, compute(formula, {"Rates!B2": 5, "A1": 0}))


def test_missing_cell() -> None:
    with tc.assertRaises(KeyError) as error:
        compute("=A1", {})
    tc.assertEqual(("A1",), error.exception.args)


def test_division_by_zero() -> None:
    with tc.assertRaises(ZeroDivisionError):
        compute("=A1/B1", {"A1": 1, "B1": 0})


def test_sum_rectangular_range_with_formula() -> None:
    data = {"Z1": 1, "AA1": 2, "Z2": 3, "AA2": "=Z1+AA1"}
    tc.assertEqual(9, compute("=sum($Z$1:AA2)", data))


def test_sumifs_totals_paid_invoices_for_selected_region() -> None:
    formula = "=SUMIFS(C2:C5,A2:A5,E2,B2:B5,F2)"
    sheet_data = {
        "A1": "Region",
        "B1": "Status",
        "C1": "Invoice amount",
        "A2": "West",
        "B2": "Paid",
        "C2": 1250,
        "A3": "West",
        "B3": "Pending",
        "C3": 800,
        "A4": "East",
        "B4": "Paid",
        "C4": 600,
        "A5": "West",
        "B5": "Paid",
        "C5": 475,
        "E2": "West",
        "F2": "Paid",
    }

    result = compute(formula, sheet_data)

    tc.assertEqual(1725, result)


def test_vlookup_returns_sample_standard_deviation_of_selected_stores_monthly_sales() -> (
    None
):
    formula = "=VLOOKUP(G2,A2:E4,5,FALSE)"
    sheet_data = {
        "A1": "Store",
        "B1": "Jan",
        "C1": "Feb",
        "D1": "Mar",
        "E1": "Sales std. dev.",
        "A2": "Berlin",
        "B2": 900,
        "C2": 950,
        "D2": 1000,
        "E2": "=STDEV.S(B2:D2)",
        "A3": "Munich",
        "B3": 1200,
        "C3": 1000,
        "D3": 1400,
        "E3": "=STDEV.S(B3:D3)",
        "A4": "Hamburg",
        "B4": 800,
        "C4": 800,
        "D4": 800,
        "E4": "=STDEV.S(B4:D4)",
        "G1": "Selected store",
        "G2": "Munich",
    }

    result = compute(formula, sheet_data)

    tc.assertEqual(200, result)


def test_average_counts_each_cell_and_scalar() -> None:
    data = {"Rates!A1": 2, "Rates!B1": 4}
    tc.assertEqual(4, compute("=AVERAGE(Rates!A1:B1,SUM(1,5))", data))


def test_circular_reference_in_range() -> None:
    with tc.assertRaises(ValueError) as error:
        compute("=A2", {"A1": 1, "A2": "=SUM(A1:A2)"})
    tc.assertEqual("Circular reference at A2", str(error.exception))


def test_unsupported_function() -> None:
    with tc.assertRaises(NotImplementedError) as error:
        compute("=CUSTOM(A1:A2)", {})
    tc.assertEqual("Cannot compute FunctionCall", str(error.exception))
