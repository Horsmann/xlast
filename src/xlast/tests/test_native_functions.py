from unittest import TestCase

from xlast import (
    NATIVE_FUNCTIONS,
    Add,
    Cell,
    FunctionCall,
    Lambda,
    MissingArgument,
    Name,
    Number,
    Range,
    Text,
    parse,
)

tc = TestCase()


def test_dot_calls_keep_the_receiver_separate_from_arguments() -> None:
    ast = parse(
        '=(A2+1).SetFields(A2.GetFieldNames(),A2.GetFieldValues()).HasField("ID")'
    )
    fields = FunctionCall(
        ".SetFields",
        (
            FunctionCall(".GetFieldNames", (), receiver=Cell("A2")),
            FunctionCall(".GetFieldValues", (), receiver=Cell("A2")),
        ),
        receiver=Add(Cell("A2"), Number(1)),
    )
    tc.assertEqual(FunctionCall(".HasField", (Text("ID"),), receiver=fields), ast)
    assert isinstance(ast, FunctionCall)
    tc.assertEqual(".HASFIELD", ast.native_name)


def test_native_name_preserves_original_call_spelling() -> None:
    ast = parse("=norm.s.inv(LOG10(A1))")
    tc.assertEqual(
        FunctionCall("norm.s.inv", (FunctionCall("LOG10", (Cell("A1"),)),)), ast
    )
    assert isinstance(ast, FunctionCall)
    tc.assertEqual("NORM.S.INV", ast.native_name)


def test_custom_function_is_preserved() -> None:
    ast = parse("=tools.Score(A1)")
    tc.assertEqual(FunctionCall("tools.Score", (Cell("A1"),)), ast)
    assert isinstance(ast, FunctionCall)
    tc.assertIsNone(ast.native_name)


def test_groupby_with_function_reference() -> None:
    tc.assertEqual(
        FunctionCall(
            "GROUPBY",
            (Range(Cell("A1"), Cell("A5")), Range(Cell("B1"), Cell("B5")), Name("SUM")),
        ),
        parse("=GROUPBY(A1:A5,B1:B5,SUM)"),
    )


def test_omitted_optional_arguments() -> None:
    ast = parse("=XLOOKUP(A1,B1:B5,C1:C5,,0)")
    tc.assertEqual(
        FunctionCall(
            "XLOOKUP",
            (
                Cell("A1"),
                Range(Cell("B1"), Cell("B5")),
                Range(Cell("C1"), Cell("C5")),
                MissingArgument(),
                Number(0),
            ),
        ),
        ast,
    )


def test_native_catalog_parses_case_insensitively() -> None:
    tc.assertEqual(533, len(NATIVE_FUNCTIONS))
    for name in sorted(NATIVE_FUNCTIONS):
        with tc.subTest(name=name):
            spelling = name.lower()
            if name == "LAMBDA":
                tc.assertEqual(Lambda((Name("x"),), Name("x")), parse("=lambda(x,x)"))
                continue
            if name == "LET":
                ast = parse("=let(x,1,x)")
                tc.assertEqual(
                    FunctionCall("let", (Name("x"), Number(1), Name("x"))), ast
                )
            elif name.startswith("."):
                ast = parse(f"=$A$1{spelling}()")
                tc.assertEqual(FunctionCall(spelling, (), receiver=Cell("$A$1")), ast)
            else:
                ast = parse(f"={spelling}()")
                tc.assertEqual(FunctionCall(spelling, ()), ast)
            assert isinstance(ast, FunctionCall)
            tc.assertEqual(name, ast.native_name)


def test_native_aliases_and_compatibility_names() -> None:
    for name in (
        "BETA.INV",
        "BETAINV",
        "FIND",
        "FINDB",
        "LEFTB",
        "LENB",
        "MIDB",
        "REPLACEB",
        "RIGHTB",
        "SEARCHB",
        "T.DIST.2T",
        "TRUE",
        "FALSE",
    ):
        with tc.subTest(name=name):
            ast = parse(f"={name}()")
            assert isinstance(ast, FunctionCall)
            tc.assertEqual(name, ast.native_name)


def test_reduce_omits_initial_value() -> None:
    tc.assertEqual(
        FunctionCall(
            "REDUCE", (MissingArgument(), Range(Cell("A1"), Cell("A5")), Name("SUM"))
        ),
        parse("=REDUCE(,A1:A5,SUM)"),
    )


def test_cell_like_function_name_without_parentheses_is_a_cell() -> None:
    tc.assertEqual(FunctionCall("SUM", (Cell("LOG10"),)), parse("=SUM(LOG10)"))
