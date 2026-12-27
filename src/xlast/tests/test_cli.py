from __future__ import annotations

from io import StringIO
from pathlib import Path
from unittest import TestCase

import pytest

from xlast import main

tc = TestCase()

USAGE = "usage: xlast [-h] (--ast CELL | --compute CELL | --check FORMULA) [workbook]\n"


def test_check_without_workbook(capsys: pytest.CaptureFixture[str]) -> None:
    main(["--check", "=SUM(Data!A1:A2)"])
    tc.assertEqual(
        ('{"valid": true, "message": null, "position": null}\n', ""),
        capsys.readouterr(),
    )


def test_check_invalid_formula(capsys: pytest.CaptureFixture[str]) -> None:
    with tc.assertRaises(SystemExit) as error:
        main(["--check", "=A1+"])
    tc.assertEqual(1, error.exception.code)
    tc.assertEqual(
        (
            """{"valid": false, "message": "Expected an expression after '+'", "position": 5}\n""",
            "",
        ),
        capsys.readouterr(),
    )


@pytest.mark.parametrize("target", ["C8", "Sales!C8", "sales!c8", "'SALES'!$C$8"])
def test_compute_sales_result_with_different_target_spellings(
    tmp_path: Path, target: str, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "sales.json"
    path.write_text(
        r"""{"Sales": {
            "C5": "North",
            "C8": "=SUMIFS(G16:G21,C16:C21,C5,D16:D21,\"Paid\")",
            "C16": "North", "D16": "Paid", "G16": "=E16*F16", "E16": 4, "F16": 80,
            "C18": "North", "D18": "Pending", "G18": 600,
            "C20": "North", "D20": "Paid", "G20": "=E20*F20", "E20": 6, "F20": 30
        }}""",
        encoding="utf-8",
    )
    main([str(path), "--compute", target])
    tc.assertEqual(("500\n", ""), capsys.readouterr())


def test_ast_preserves_sheet_name_when_target_case_differs(
    capsys: pytest.CaptureFixture[str],
) -> None:
    main(['{"Sales":{"C8":"=C5","C5":"North"},"Other":{}}', "--ast", "SALES!c8"])
    tc.assertEqual(
        (
            '{"root": "Sales!C8", "cells": {"Sales!C8": {"formula": "=C5", '
            '"ast": {"type": "Cell", "address": "C5", "ref": "Sales!C5"}}, '
            '"Sales!C5": {"value": "North"}}}\n',
            "",
        ),
        capsys.readouterr(),
    )


def test_exact_sheet_name_wins_when_only_case_differs(
    capsys: pytest.CaptureFixture[str],
) -> None:
    main(['{"Sales":{"C8":1},"sales":{"C8":2}}', "--compute", "sales!C8"])
    tc.assertEqual(("2\n", ""), capsys.readouterr())


def test_compute_from_json_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "Sales report.json"
    path.write_text(
        '{"Data":{"A1":2,"A2":"=A1*3"},"Report":{"B1":"=SUM(Data!A1:A2)"}}',
        encoding="utf-8",
    )
    main([str(path), "--compute", "Report!B1"])
    tc.assertEqual(("8\n", ""), capsys.readouterr())


def test_ast_from_relative_json_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "workbook.json").write_text(
        '{"S":{"A1":"München","A2":"=A1"}}', encoding="utf-8"
    )
    main(["--ast", "A2", "workbook.json"])
    tc.assertEqual(
        (
            '{"root": "S!A2", "cells": {"S!A2": {"formula": "=A1", '
            '"ast": {"type": "Cell", "address": "A1", "ref": "S!A1"}}, '
            '"S!A1": {"value": "München"}}}\n',
            "",
        ),
        capsys.readouterr(),
    )


@pytest.mark.parametrize(
    "content, message",
    [
        (None, "Workbook file not found: book.json"),
        ("", "Invalid JSON in book.json: Expecting value: line 1 column 1 (char 0)"),
        (
            '{"S":\n}',
            "Invalid JSON in book.json: Expecting value: line 2 column 1 (char 6)",
        ),
        ("[]", "Expected a non-empty JSON object of sheets"),
    ],
)
def test_workbook_file_errors(
    content: str | None,
    message: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    if content is not None:
        (tmp_path / "book.json").write_text(content, encoding="utf-8")
    with tc.assertRaises(SystemExit) as error:
        main(["book.json", "--compute", "A1"])
    tc.assertEqual(2, error.exception.code)
    tc.assertEqual(
        (
            "",
            f"{USAGE}xlast: error: {message}\n",
        ),
        capsys.readouterr(),
    )


def test_compute_counts_empty_sheets_and_preserves_sheet_order(
    capsys: pytest.CaptureFixture[str],
) -> None:
    main(['{"Empty":{},"Data":{"A1":"=SHEET()*10+SHEETS()"}}', "--compute", "Data!A1"])
    tc.assertEqual(("22\n", ""), capsys.readouterr())


def test_compute_cascading_cross_sheet_ranges_and_origin(
    capsys: pytest.CaptureFixture[str],
) -> None:
    workbook = """{
        "Totals": {"B4": "=SUM('O''Brien Co'!A1:A3)+ROW()", "A1": 99},
        "O'Brien Co": {"$a$1": 2, "A3": "=$A1*C2", "C2": "=COLUMN()"}
    }"""
    main([workbook, "--compute", "Totals!$b4"])
    tc.assertEqual(("12\n", ""), capsys.readouterr())


def test_compute_dynamic_reference_from_stdin(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    workbook = '{"My sheet":{"A1":"B2","A2":"=INDIRECT(A1)","B2":"={1,2;3,4}"}}'
    monkeypatch.setattr("sys.stdin", StringIO(workbook))
    main(["--compute", "'My sheet'!A2", "-"])
    tc.assertEqual(("[[1, 2], [3, 4]]\n", ""), capsys.readouterr())


@pytest.mark.parametrize(
    "value", ["null", "false", "true", "0", "1.25", '""', '" "', '"München"']
)
def test_compute_literal_cell(value: str, capsys: pytest.CaptureFixture[str]) -> None:
    main(['{"Sheet":{"A1":' + value + "}}", "--compute", "A1"])
    tc.assertEqual((value + "\n", ""), capsys.readouterr())


def test_compute_only_evaluates_selected_branch(
    capsys: pytest.CaptureFixture[str],
) -> None:
    main(['{"S":{"A1":"=IF(FALSE,B1,3)","B1":"=1/0"}}', "--compute", "A1"])
    tc.assertEqual(("3\n", ""), capsys.readouterr())


def test_compute_entity(capsys: pytest.CaptureFixture[str]) -> None:
    main(
        [r'{"S":{"A1":"=ENTITY(\"Paris\",\"Country\",\"France\")"}}', "--compute", "A1"]
    )
    tc.assertEqual(
        ('{"text": "Paris", "fields": {"Country": "France"}, "icon": null}\n', ""),
        capsys.readouterr(),
    )


def test_ast_large_sparse_range_in_row_order(
    capsys: pytest.CaptureFixture[str],
) -> None:
    workbook = """{
        "S": {"A1": "=Data!XFD1048576:B2"},
        "Data": {"A2": 1, "XFD1048576": 2, "AA2": 3, "Z2": 4}
    }"""
    main([workbook, "--ast", "S!A1"])
    tc.assertEqual(
        (
            '{"root": "S!A1", "cells": {"S!A1": {"formula": "=Data!XFD1048576:B2", '
            '"ast": {"type": "Range", "start": "Data!XFD1048576", "end": "B2", '
            '"refs": ["Data!Z2", "Data!AA2", "Data!XFD1048576"]}}, '
            '"Data!Z2": {"value": 4}, "Data!AA2": {"value": 3}, '
            '"Data!XFD1048576": {"value": 2}}}\n',
            "",
        ),
        capsys.readouterr(),
    )


def test_ast_follows_range_and_shared_reference_once_and_skips_unrelated_cells(
    capsys: pytest.CaptureFixture[str],
) -> None:
    workbook = """{
        "Total": {"B2": "=SUM(Rates!A1:A3)", "A1": "=invalid"},
        "Rates": {"A1": 2, "A3": "=$a1+4"}
    }"""
    main([workbook, "--ast", "Total!B2"])
    tc.assertEqual(
        (
            '{"root": "Total!B2", "cells": {'
            '"Total!B2": {"formula": "=SUM(Rates!A1:A3)", "ast": {'
            '"type": "FunctionCall", "name": "SUM", "arguments": ['
            '{"type": "Range", "start": "Rates!A1", "end": "A3", '
            '"refs": ["Rates!A1", "Rates!A3"]}], "receiver": null}}, '
            '"Rates!A1": {"value": 2}, '
            '"Rates!A3": {"formula": "=$a1+4", "ast": {"type": "Add", '
            '"left": {"type": "Cell", "address": "$a1", "ref": "Rates!A1"}, '
            '"right": {"type": "Number", "value": 4}}}}}\n',
            "",
        ),
        capsys.readouterr(),
    )


def test_ast_includes_inactive_branch_and_terminates_on_cycle(
    capsys: pytest.CaptureFixture[str],
) -> None:
    main(['{"S":{"A1":"=IF(FALSE,B1,3)","B1":"=A1"}}', "--ast", "A1"])
    tc.assertEqual(
        (
            '{"root": "S!A1", "cells": {"S!A1": {"formula": "=IF(FALSE,B1,3)", '
            '"ast": {"type": "FunctionCall", "name": "IF", "arguments": ['
            '{"type": "Boolean", "value": false}, '
            '{"type": "Cell", "address": "B1", "ref": "S!B1"}, '
            '{"type": "Number", "value": 3}], "receiver": null}}, '
            '"S!B1": {"formula": "=A1", "ast": '
            '{"type": "Cell", "address": "A1", "ref": "S!A1"}}}}\n',
            "",
        ),
        capsys.readouterr(),
    )


def test_ast_for_blank_target(capsys: pytest.CaptureFixture[str]) -> None:
    main(['{"S":{"B1":null}}', "--ast", "B1"])
    tc.assertEqual(
        ('{"root": "S!B1", "cells": {"S!B1": {"value": null}}}\n', ""),
        capsys.readouterr(),
    )


@pytest.mark.parametrize(
    "arguments, message",
    [
        (["{}"], "one of the arguments --ast --compute --check is required"),
        (["--ast", "A1"], "a workbook is required for --ast and --compute"),
        (["--compute", "A1"], "a workbook is required for --ast and --compute"),
        (["{}", "--check", "=1"], "--check takes a formula without a workbook"),
        (
            ["--ast", "A1", "--check", "=1"],
            "argument --check: not allowed with argument --ast",
        ),
        (
            ["{}", "--ast", "A1", "--compute", "A1"],
            "argument --compute: not allowed with argument --ast",
        ),
        (["", "--ast", "A1"], "Expecting value: line 1 column 1 (char 0)"),
        (["{}", "--ast", "A1"], "Expected a non-empty JSON object of sheets"),
        (["null", "--compute", "A1"], "Expected a non-empty JSON object of sheets"),
        (
            ['{"S":[]}', "--ast", "A1"],
            "Each sheet needs a name and a JSON object of cells",
        ),
        (
            ['{" ":{}}', "--ast", "A1"],
            "Each sheet needs a name and a JSON object of cells",
        ),
        (['{"S":{"A1":[]}}', "--ast", "A1"], "Expected a scalar value or null at S!A1"),
        (
            ['{"S":{"A1":{}}}', "--compute", "A1"],
            "Expected a scalar value or null at S!A1",
        ),
        (
            ['{"S":{"A1":NaN}}', "--compute", "A1"],
            "Expected a scalar value or null at S!A1",
        ),
        (['{"S":{"A1":1,"$a1":2}}', "--ast", "A1"], "Duplicate cell S!A1"),
        (
            ['{"S":{"S!A1":1}}', "--compute", "A1"],
            "Expected an unqualified cell address, got 'S!A1'",
        ),
        (
            ['{"S":{},"T":{}}', "--ast", "A1"],
            "Use Sheet!A1 to select a cell in a multi-sheet workbook",
        ),
        (['{"S":{}}', "--ast", "A0"], "Expected a cell reference, got 'A0'"),
        (
            ['{"Sales":{"C8":1}}', "--compute", "Sheet1!C8"],
            "Unknown sheet 'Sheet1'. Available sheets: 'Sales'",
        ),
        (
            ['{"Sales":{"C8":1},"sales":{"C8":2}}', "--ast", "SALES!C8"],
            "Ambiguous sheet 'SALES'. Use the exact name: 'Sales', 'sales'",
        ),
        (['{"S":{}}', "--ast", "A1"], "Missing cell S!A1"),
        (['{"S":{"A1":"=B2"}}', "--compute", "A1"], "Missing cell S!B2"),
        (
            ['{"S":{"A1":"=B2","B2":"=1+"}}', "--ast", "A1"],
            "S!B2: Expected a cell reference, got ''",
        ),
        (['{"S":{"A1":"=A1"}}', "--compute", "A1"], "Circular reference at S!A1"),
        (['{"S":{"A1":"=1/0"}}', "--compute", "A1"], "division by zero"),
        (['{"S":{"A1":"=IF()"}}', "--compute", "A1"], "Invalid formula arguments"),
        (
            ['{"S":{"A1":"=LAMBDA(x,x)"}}', "--compute", "A1"],
            "The formula did not return a JSON value",
        ),
        (
            ['{"S":{"A1":"=IMAGE(A2)","A2":"url"}}', "--compute", "A1"],
            "IMAGE requires a provider",
        ),
    ],
)
def test_cli_errors(
    arguments: list[str], message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with tc.assertRaises(SystemExit) as error:
        main(arguments)
    tc.assertEqual(2, error.exception.code)
    tc.assertEqual(
        (
            "",
            f"{USAGE}xlast: error: {message}\n",
        ),
        capsys.readouterr(),
    )
