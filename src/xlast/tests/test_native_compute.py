import subprocess
import sys
from pathlib import Path
from typing import NoReturn
from unittest import TestCase

import pytest

from xlast.compute import compute

tc = TestCase()


def test_compute_without_site_packages() -> None:
    source = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            "-c",
            "import sys; sys.path.insert(0, sys.argv[1]); "
            "from xlast.compute import compute; "
            "print(compute('=SUM(FILTER(A1:A3,A1:A3>1))', "
            "{'A1': 1, 'A2': 2, 'A3': '=A1+A2'}))",
            str(source),
        ],
        capture_output=True,
        text=True,
    )
    tc.assertEqual(0, result.returncode, result.stderr)
    tc.assertEqual("5\n", result.stdout)


@pytest.mark.parametrize(
    "expr", ["BASE(#N/A,2)", "COMBIN(#N/A,2)", "TRIM(#N/A)", "CHOOSE(#N/A,1,2)"]
)
def test_error_propagates_through_function(expr: str) -> None:
    tc.assertEqual(9, compute(f"=IFERROR({expr},9)", {}))


def test_blank_is_a_supplied_argument() -> None:
    tc.assertIs(False, compute("=LAMBDA(x,ISOMITTED(x))(A1)", {"A1": None}))


def test_array_broadcasting() -> None:
    tc.assertEqual([[11, 12], [21, 22]], compute("={1,2}+{10;20}", {}))


def test_array_errors_are_local() -> None:
    tc.assertEqual([[5, 0]], compute("=IFERROR(10/{2,0},0)", {}))


def test_nested_reference() -> None:
    tc.assertEqual(2, compute('=ROW(OFFSET(INDIRECT("A1"),1,0))', {}))


def test_indirect_subtotal_skips_nested_subtotals() -> None:
    cells = {"A1": 1, "A2": 2, "A3": "=SUBTOTAL(9,A1:A2)"}
    tc.assertEqual(3, compute('=SUBTOTAL(9,INDIRECT("A1:A3"))', cells))


def test_circular_reference_in_lambda() -> None:
    with tc.assertRaises(ValueError) as error:
        compute("=A1", {"A1": "=MAP({1,2},LAMBDA(x,x+A1))"})
    tc.assertEqual("Circular reference at A1", str(error.exception))


def test_provider_error_in_lambda() -> None:
    def unavailable(url: str) -> NoReturn:
        raise ValueError("Service unavailable")

    with tc.assertRaises(ValueError) as error:
        compute(
            '=MAP({"a","b"},LAMBDA(url,WEBSERVICE(url)))',
            {},
            providers={"WEBSERVICE": unavailable},
        )
    tc.assertEqual("Service unavailable", str(error.exception))


@pytest.mark.parametrize(
    "formula,expected",
    [
        ("=FILTER({1,2;3,4},{TRUE,FALSE})", [[1], [3]]),
        ("=FILTER({1;2},{TRUE;#N/A})", "#N/A"),
        ("=DROP({1,2;3,4},0,1)", [[2], [4]]),
        ("=TAKE({1,2;3,4},0)", "#CALC!"),
        ("=CHOOSECOLS(SEQUENCE(1),1)", 1),
        ("=XLOOKUP(1,{1;2},{3;4},NA())", 3),
        ("=SUMPRODUCT({1,2},{1,#N/A})", "#N/A"),
        ("=SUMXMY2({1},{1,2})", "#NUM!"),
        ("=SUMXMY2({1,2},{1})", "#NUM!"),
        ("=AGGREGATE(9,#N/A,1)", "#N/A"),
        ('=SUM(1,TRUE,"3")', 5),
        ('=SUM({1,TRUE,"3"})', 1),
        ("=MMULT({1,2},{1,2})", "#VALUE!"),
        ("=MINVERSE({1,2;2,4})", "#NUM!"),
        ("=HSTACK({1;2},{3})", [[1, 3], [2, "#N/A"]]),
    ],
)
def test_array_and_aggregate_boundaries(formula: str, expected: object) -> None:
    tc.assertEqual(expected, compute(formula, {}))


@pytest.mark.parametrize(
    "formula,expected",
    [
        ("=LINEST({2,5,8})", [[3, -1]]),
        ("=LINEST({3,4},{1,2},FALSE)", [[2.2, 0]]),
        ("=LINEST({4,4},{0,0},FALSE)", "#NUM!"),
        ("=LINEST({2},{1},FALSE)", "#NUM!"),
        ("=LINEST({2,3},{1,1})", "#NUM!"),
        ("=LINEST({1,2},{1},FALSE)", "#NUM!"),
        ("=CORREL({1,1},{1,2})", "#NUM!"),
        ("=CORREL({1,2},{1})", "#NUM!"),
        ("=COVARIANCE.S({1},{1})", "#NUM!"),
        ("=COVARIANCE.S({1,2},{1,2,3})", "#NUM!"),
    ],
)
def test_paired_statistics(formula: str, expected: object) -> None:
    tc.assertEqual(expected, compute(formula, {}))


@pytest.mark.parametrize(
    "formula,expected",
    [
        ("=BETA.DIST(0.25,2,3,TRUE)", 0.26171875),
        ("=BETA.INV(0.26171875,2,3)", 0.25),
        ("=GAMMA.DIST(2,2,1,TRUE)", 0.593994150290162),
        ("=T.INV.2T(0.05,10)", 2.22813885196494),
        ("=BINOM.DIST(2,5,0.5,TRUE)", 0.5),
        ("=BESSELK(2,1)", 0.139865881816522),
        ("=PMT(0,12,1200)", -100),
        ("=IRR({-100,0,121})", 0.1),
        ("=FORECAST.ETS(9,{3,6,3,6,3,6,3,6},{1,2,3,4,5,6,7,8},2)", 3),
    ],
)
def test_numerical_examples(formula: str, expected: float) -> None:
    result = compute(formula, {})
    assert isinstance(result, (int, float))
    tc.assertAlmostEqual(expected, result, places=9)


@pytest.mark.parametrize(
    "formula,expected",
    [
        ('=FILTERXML("<r><a>One</a><a>Two</a></r>","/r/a")', [["One"], ["Two"]]),
        ('=FILTERXML("<r>","//a")', "#VALUE!"),
        ('=FILTERXML("<!DOCTYPE r><r/>","/r")', "#VALUE!"),
        ("=BAHTTEXT(21.25)", "ยี่สิบเอ็ดบาทยี่สิบห้าสตางค์"),
        ("=DATE(1900,3,1)", 61),
        ("=NETWORKDAYS(DATE(2024,1,1),DATE(2024,1,7),{45293;45294})", 3),
    ],
)
def test_text_and_date_examples(formula: str, expected: object) -> None:
    tc.assertEqual(expected, compute(formula, {}))
