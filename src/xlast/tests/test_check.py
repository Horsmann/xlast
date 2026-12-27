from __future__ import annotations

from unittest import TestCase

import pytest

from xlast import CheckResult, check

tc = TestCase()


@pytest.mark.parametrize(
    "formula",
    [
        "=0",
        "=1/0",
        "=tools.Score('O''Brien Co'!$A$1:B2)",
        "=XLOOKUP(A1,B1:B5,C1:C5,,0)",
        '=IF(TRUE,"He said ""Hi""",#N/A)',
        "=IFERROR(#DIV/0!,0)",
        "=#n/a",
        "=LET(x,2,LAMBDA(y,x+y)(3))",
        "=SUM({1,2;3,4})",
        '={-2,"a";TRUE,#VALUE!}',
        "={-5%,10%}",
        '=A1.HasField("City")',
    ],
)
def test_check_validates_syntax_without_evaluating(formula: str) -> None:
    tc.assertEqual(CheckResult(True, None, None), check(formula))


def test_check_requires_a_string() -> None:
    with tc.assertRaises(TypeError) as error:
        check(None)  # type: ignore[arg-type]
    tc.assertEqual("Expected a formula string", str(error.exception))


@pytest.mark.parametrize("formula", ["", "   ", "A1+B2", " =1"])
def test_check_requires_leading_equals(formula: str) -> None:
    tc.assertEqual(
        CheckResult(False, "Expected '=' at the start of the formula", 1),
        check(formula),
    )


@pytest.mark.parametrize(
    "formula, message, position",
    [
        ("=", "Expected an expression after '='", 2),
        ("=   ", "Expected an expression after '='", 5),
        ("=A1 +  ", "Expected an expression after '+'", 8),
        ("= /B2", "Expected an expression before '/'", 3),
        ("=A1**B2", "Expected an expression before '*'", 5),
        ("=IF(A1>,2,3)", "Expected an expression before ','", 8),
        ("=()", "Expected an expression before ')'", 3),
        ("=A1)", "Unmatched ')'", 4),
        ("=1 2", "Expected an operator before '2'", 4),
        ("=2*(A1+B1", "Expected ')'", 10),
        ("=SUM(A1", "Expected ')'", 8),
        ("=SUM(A1 B2)", "Expected ',' or ')' before 'B2'", 9),
        ("=SUM(A1;B2)", "Use ',' between function arguments", 8),
        ("=SUM(A1,)", "Expected an argument after ','", 9),
        ("=SUM(A1:)", "Expected a cell reference after ':'", 9),
        ("=A1:2", "Expected a cell reference after ':'", 5),
        ("=A1+A0", "Expected a cell reference, got 'A0'", 5),
        ("=1.2.3", "Invalid number '1.2.3'", 2),
        ("=1E+", "Invalid number '1E'", 2),
        ('=IF(A1,"yes,0)', "Unterminated text string", 8),
        ('="unfinished""', "Unterminated text string", 2),
        ("='Sales 2026!A1", "Unterminated quoted sheet name", 2),
        ("='O''Brien Co!A1", "Unterminated quoted sheet name", 2),
        ("=#BAD!", "Unknown Excel error literal '#BAD!'", 2),
        ("=(A1,42)", "Expected a reference in union", 6),
        ("={1,2;3}", "Array rows must have equal width", 8),
        ("={1,2", "Expected '}'", 6),
        ("={1,,2}", "Expected an expression before ','", 5),
        ("={A1,2}", "Expected a literal value in the array constant", 3),
        ("={1,2+3}", "Expected a literal value in the array constant", 5),
        ("={{1}}", "Expected a literal value in the array constant", 3),
        ("=LET(A1,1,A1)", "Invalid LET name 'A1'", 6),
        ("=LET(x,1)", "Expected ',' after LET value", 9),
        ("=LAMBDA(A1,A1)", "Invalid LAMBDA parameter 'A1'", 9),
        ('=A1.HasField("x") + *2', "Expected an expression before '*'", 21),
    ],
)
def test_check_reports_first_syntax_error(
    formula: str, message: str, position: int
) -> None:
    tc.assertEqual(CheckResult(False, message, position), check(formula))
