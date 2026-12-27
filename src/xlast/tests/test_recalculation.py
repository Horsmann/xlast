from __future__ import annotations

from unittest import TestCase

import pytest

from xlast import ArrayConstant, Number, parse
from xlast.compute import compute

tc = TestCase()


def test_array_constant() -> None:
    tc.assertEqual(
        ArrayConstant(((Number(1), Number(2)), (Number(3), Number(4)))),
        parse("={1,2;3,4}"),
    )


def test_ragged_array() -> None:
    with tc.assertRaises(ValueError) as error:
        parse("={1,2;3}")
    tc.assertEqual("Array rows must have equal width", str(error.exception))


def test_filter_using_comparisons() -> None:
    tc.assertEqual(
        [[2], [3]],
        compute(
            "=FILTER(A1:A4,(A1:A4>=2)*(A1:A4<4))", {"A1": 1, "A2": 2, "A3": 3, "A4": 4}
        ),
    )


def test_array_reference_blank_cells() -> None:
    tc.assertEqual(
        [[False], [True], [False]], compute("=ISBLANK(A1:A3)", {"A1": 0, "A3": ""})
    )


def test_named_lambda_closure() -> None:
    tc.assertEqual([[5, 6]], compute("=LET(k,4,f,LAMBDA(x,x+k),MAP({1,2},f))", {}))


def test_omitted_last_argument() -> None:
    tc.assertIs(True, compute("=LAMBDA(x,y,ISOMITTED(y))(1,)", {}))


def test_recalculate_quoted_sheet() -> None:
    data = {
        "Other sheet!B2": "=SUM(A1:A2)+ROW()",
        "Other sheet!A1": 2,
        "Other sheet!A2": 4,
    }
    tc.assertEqual(8, compute("='Other sheet'!B2", data))


def test_function_origin() -> None:
    tc.assertEqual(9, compute("=ROW()+COLUMN()", {}, origin="C6"))


def test_omitted_offset_height() -> None:
    tc.assertEqual(
        [[2, 3], [5, 6]],
        compute("=OFFSET(A1:A2,0,1,,2)", {"B1": 2, "C1": 3, "B2": 5, "C2": 6}),
    )


def test_vertical_index() -> None:
    tc.assertEqual([[2], [4]], compute("=INDEX({1,2;3,4},0,2)", {}))


def test_lazy_if() -> None:
    tc.assertEqual(4, compute('=IF("FALSE",WEBSERVICE("url"),4)', {}))


def test_error_literal() -> None:
    tc.assertEqual(7, compute("=IFNA(#N/A,7)", {}))


def test_error_propagation() -> None:
    tc.assertEqual(8, compute("=IFERROR(NA()+1,8)", {}))


def test_cache_is_local_to_one_recalculation() -> None:
    calls: list[str] = []

    def query(url: str) -> int:
        calls.append(url)
        return len(calls)

    data = {"A1": '=WEBSERVICE("source")'}
    tc.assertEqual(2, compute("=A1+A1", data, providers={"WEBSERVICE": query}))
    tc.assertEqual(4, compute("=A1+A1", data, providers={"WEBSERVICE": query}))
    tc.assertEqual(["source", "source"], calls)


@pytest.mark.parametrize(
    "formula,expected",
    [
        ("=COMBIN(-1,2)", "#NUM!"),
        ("=COMBIN(3,4)", "#NUM!"),
        ("=COMBINA(0,0)", 1),
        ("=BASE(1,37)", "#NUM!"),
        ("=DEC2BIN(1,256)", "#VALUE!"),
        ("=PPMT(0.1,0,10,500)", "#VALUE!"),
        ("=PERCENTOF({#N/A},{4})", "#VALUE!"),
        ("=RANDARRAY(1,2,1.1,1.9,TRUE)", "#VALUE!"),
        ("=XMATCH(3,{4,2,1},-1,-1)", 2),
        ("=XMATCH(3,{4,2,1},1,-1)", 1),
        ('=FIELDVALUE(ENTITY("A","b",1),"missing")', "#FIELD!"),
        ('=IFERROR(FIELDVALUE(ENTITY("A","b",1),"missing"),99)', 99),
        ("=IFERROR(QUOTIENT(3,0),42)", 42),
        ("=IFNA(1/0,0)", None),
        ('=IFERROR(IMDIV("bad","1"),42)', 42),
        ('=ISNUMBER(FORMATNUMBER(1,"0.00"))', True),
        ("=TRIMRANGE(A1:A2)", "#CALC!"),
        ("=IFERROR(SQRT(-1),42)", 42),
        ("=AGGREGATE(9,6,{1,#N/A,3})", 4),
        ("=SUM(1E-3,.5,50%)", 1.001),
    ],
)
def test_boundaries(formula: str, expected: str | float | None) -> None:
    if expected is None:
        with tc.assertRaises(ZeroDivisionError):
            compute(formula, {})
    else:
        tc.assertEqual(expected, compute(formula, {}))


def test_saved_workbook_function_prefixes() -> None:
    tc.assertEqual(
        [[2], [3]], compute("=_xlfn._xlws.FILTER({1;2;3},{FALSE;TRUE;TRUE})", {})
    )


def test_areas_in_union() -> None:
    tc.assertEqual(2, compute("=AREAS((A1:B2,D1:D3))", {}))


def test_index_selects_area() -> None:
    tc.assertEqual(8, compute("=INDEX((A1:A2,B1:B2),2,1,2)", {"B2": 8}))


def test_nested_subtotal() -> None:
    tc.assertEqual(
        5, compute("=SUBTOTAL(9,A1:A3)", {"A1": 2, "A2": 3, "A3": "=SUBTOTAL(9,A1:A2)"})
    )


def test_database_criteria_rows_are_alternatives() -> None:
    tc.assertEqual(
        8,
        compute(
            '=DSUM({"Key","Amount";"A",1;"A",3;"B",5},"Amount",{"Key","Amount";"A",">1";"B",">4"})',
            {},
        ),
    )


def test_duplicate_database_records() -> None:
    tc.assertEqual(
        "#NUM!", compute('=DGET({"ID","Price";1,3;1,4},"Price",{"ID";1})', {})
    )
