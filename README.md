# xlast

**Inspect and recalculate Excel formulas in pure Python.** The name
**xlast** combines **XL** (Excel) and **AST** (abstract syntax tree).
The tree represents a formula's operations and cell references so you
can [inspect its structure](#inspect-a-formula) before evaluating it.
xlast has **zero third-party runtime dependencies**.

xlast bridges the gap between **reading a workbook** and **recalculating
its formulas**. When you load an `.xlsx` file with pandas, Polars, or
openpyxl, a formula's [cached result](https://learn.microsoft.com/en-us/office/open-xml/spreadsheet/working-with-formulas)
may be missing in a new workbook or stale after an input changes. Use a
reader that preserves formula text, then pass the formulas and current
cell values to xlast. It follows references across sheets and calculates
fresh results without opening Excel.

## Quick start

Change one input and recalculate the same report cell.

```python
from xlast.compute import compute

cells = {
    "Data!A1": 2,
    "Data!A2": "=A1*3",
    "Report!B1": "=SUM(Data!A1:A2)",
}

assert compute("=Report!B1", cells) == 8

cells["Data!A1"] = 5
assert compute("=Report!B1", cells) == 20
```

On the second call, xlast recalculates `Data!A2` as 15 and adds it to 5.
Neither formula needs a saved result.

An AI agent that writes Excel workbooks can use these same checks before
saving a file. It can call [`check()`](#check-formula-syntax) to check formula syntax, then use
`compute()` to verify that the report total changes from 8 to 20 when
the input changes. The agent can reuse xlast for each workbook without
writing its own calculation code for every formula.

xlast works with cell data in memory and doesn't open or save workbook files.
Starting with an `.xlsx` file? The [standalone conversion example](#convert-an-xlsx-file-to-json)
shows how to prepare input for the [command line](#command-line).
You can also [inspect a formula](#inspect-a-formula) with `parse()`.

## Installation

xlast requires Python 3.9 or later. To install a published release of the
library and CLI from PyPI, run

```sh
python -m pip install xlast
```

To install from a checkout, run `python -m pip install .` from the repository
root. With uv, run `uv sync` and use `uv run python` or `uv run xlast`.

## Recalculate a formula

Pass `compute()` a formula string and a flat mapping of A1 addresses to
values or formulas. Strings starting with `=` are formulas. Within a single call,
`compute()` evaluates each referenced formula cell once and reuses its result.
The next call starts fresh.

```python
from xlast.compute import compute

cells = {"A1": 2, "A2": 4, "A3": "=SUM(A1:A2)"}
assert compute("=A3*50%", cells) == 3
assert compute("=FILTER(A1:A3,A1:A3>=4)", cells) == [[4], [6]]
assert compute("=MAP({1,2},LAMBDA(x,x*2))", {}) == [[2, 4]]
```

### Sheets and cell addresses

Use keys such as `Rates!A1` or `Sales 2026!B2`. Quote sheet names with
spaces inside formulas, as in `='Sales 2026'!B2`. Unqualified references
use the sheet of the cell containing the formula.

Set `origin="C5"` to give the formula a location for functions such as
`ROW()` and `COLUMN()`. The default is `A1`. Sheet order follows first
appearance in the mapping. Pass `sheet_names` to specify the order or
include empty sheets.

### Results and errors

- Use `None` for a blank cell. Missing entries in ranges count as blanks.
  A direct reference to a missing key raises `KeyError`.
- Arrays return lists of rows. A single value is unwrapped. xlast leaves
  the mapping unchanged, including cells where Excel would spill an array.
- Dates use Excel's 1900 serial system. `TODAY` and `NOW` use local time.
- Circular references raise `ValueError`.
- Use `ISERROR`, `IFNA`, or `IFERROR` to handle Excel errors inside formulas.
  A final scalar `#DIV/0!` raises `ZeroDivisionError`. Other Excel errors
  return their spelling, such as `"#N/A"`.

## Check formula syntax

Use `check()` to validate a formula without a workbook. It returns a
`CheckResult` with the first syntax error and its one-based character
position, counting the leading `=`. A position just past the end means
the formula ended too soon.

```python
from xlast import check

assert check("=SUM(A1:A5)").valid

result = check("=A1+")
assert not result.valid
assert result.message == "Expected an expression after '+'"
assert result.position == 5
```

The check uses xlast's parser and its supported Excel syntax. Use commas
between arguments. A successful check leaves `message` and `position` as
`None`. It doesn't resolve references, check function signatures, or run
calculations. For example, `=1/0` and `=tools.Score(A1)` both pass.

## Inspect a formula

`parse(formula)` returns the root of an abstract syntax tree (AST). Each
node is a frozen Python dataclass. The tree shows how operations are grouped,
so you can inspect a formula without evaluating it.

```python
from xlast import Add, Cell, Multiply, Number, parse

tree = parse("=$A1+B$2*3")
assert tree == Add(Cell("$A1"), Multiply(Cell("B$2"), Number(3)))
assert tree.left.column_fixed
assert tree.right.left.row_fixed
```

Formulas must start with `=`. Use commas between function arguments.
In array constants, commas separate columns and semicolons separate rows,
as in `={1,2;3,4}`. Invalid syntax raises `ValueError`.

| Expression | Node | Fields to inspect |
| --- | --- | --- |
| `'Sales 2026'!$B2` | `Cell` | `address`, `sheet_name`, `column`, `row`, `column_fixed`, `row_fixed` |
| `A1:B3` or `(A1:B3,D1)` | `Range` or `Union` | `start` and `end`, or `areas` |
| `42`, `"yes"`, `TRUE`, `#N/A` | `Number`, `Text`, `Boolean`, `ErrorLiteral` | `value` |
| `{1,2;3,4}` | `ArrayConstant` | `rows` |
| `-A1` or `50%` | `Negate` or `Percent` | `operand` |
| `A1+B1`, `A1>=B1`, `A1&B1` | `Add`, `GreaterThanOrEqual`, `Concatenate` | `left`, `right` |
| `SUM(A1:A3)` | `FunctionCall` | `name`, `native_name`, `arguments`, `receiver` |
| `LAMBDA(x,x*2)` | `Lambda` | `parameters`, `body` |
| `LAMBDA(x,x*2)(3)` | `Invoke` | `function`, `arguments` |

### Native Excel functions

`xlast.NATIVE_FUNCTIONS` contains 533 names from
[Microsoft's alphabetical index](https://support.microsoft.com/en-us/excel/excel-functions-alphabetical).
For a `FunctionCall`, `name` preserves the original spelling. `native_name`
returns the uppercase catalog name after removing compatibility prefixes
such as `_xlfn.`, or `None` for a custom function.

```python
from xlast import parse

call = parse('=A1.HasField("City")')
assert call.native_name == ".HASFIELD"
assert call.receiver.address == "A1"
assert call.arguments[0].value == "City"
assert parse("=tools.Score(A1)").native_name is None
```

Skipped arguments before a comma become `MissingArgument` nodes.
Parsing doesn't check function signatures. You can inspect custom calls,
but evaluating an unknown function raises `NotImplementedError`.

## Command line

Pass a formula directly to `--check`. Quote it to keep the shell from
interpreting operators or expanding `$` in cell addresses.

```sh
xlast --check '=SUM(A1:A5)'
# {"valid": true, "message": null, "position": null}

xlast --check '=A1+'
# {"valid": false, "message": "Expected an expression after '+'", "position": 5}
```

`--check` writes JSON to standard output and exits with code 0 for valid
syntax or 1 for invalid syntax. Incorrect CLI usage exits with code 2.

For `--compute` and `--ast`, the CLI groups cells by sheet.
Save the following JSON as `workbook.json`.
Each sheet maps local A1 addresses to numbers, strings, booleans, or `null`
for blanks.

```json
{
  "Data": {"A1": 2, "A2": "=A1*3"},
  "Report": {"B1": "=SUM(Data!A1:A2)"}
}
```

```sh
xlast workbook.json --compute 'Report!B1'
# 8

xlast workbook.json --ast 'Report!B1'
```

Choose one operation per invocation. Both write JSON to standard output.

- `--compute` returns the target's value, including arrays as lists of rows.
- `--ast` returns a `root` address and a `cells` object. Each supplied cell
  reachable through explicit references appears once, even in a cycle.
  Entries contain the original `formula` and typed `ast`, or a literal `value`.
  Follow `ref` on a cell node or `refs` on a range node to trace dependencies.
  Missing cells have no entry.

In this example, the range in `Report!B1` points to both `Data!A1` and
`Data!A2`. The formula in `Data!A2` points back to the same `Data!A1` entry.
The tree includes all formula branches, even those skipped during calculation.
Only computation resolves dynamic references such as `INDIRECT("A1")`.

For a single sheet, the target can be just `A1`. For multiple sheets,
include the sheet name, as in `'Sales 2026!A1'`. A case-insensitive match
works when the target sheet name is unambiguous. You can also read from
standard input or pass inline JSON.

```sh
xlast - --compute 'Report!B1' < workbook.json
# 8

xlast '{"Data":{"A1":2,"A2":"=A1*3"}}' --compute A2
# 6
```

Invalid input, missing targets, and calculation failures produce a diagnostic
on standard error and exit code 2.

### Convert an XLSX file to JSON

**Optional example only.** This standalone script is separate from xlast.
Only the script needs pandas and openpyxl. xlast itself still has zero
third-party runtime dependencies.

Save the following as `xlsx_to_json.py` in the repository root. It reads
every worksheet and keeps the formula text so xlast can recalculate cells
even when cached results are missing.

```python
import argparse
import json
from datetime import date, time
from pathlib import Path

import pandas as pd
from openpyxl.utils import get_column_letter

parser = argparse.ArgumentParser(description="Convert an Excel workbook to xlast JSON")
parser.add_argument("input_path", type=Path)
parser.add_argument("output_path", type=Path)
args = parser.parse_args()
input_path = args.input_path
output_path = args.output_path

sheets = pd.read_excel(
    input_path,
    sheet_name=None,  # Read every worksheet.
    header=None,
    dtype=object,
    na_filter=False,
    engine="openpyxl",
    engine_kwargs={"data_only": False},  # Keep the formula text.
)

workbook = {}
for name, sheet in sheets.items():
    cells = {}
    for row_number, row in enumerate(sheet.itertuples(index=False, name=None), 1):
        for column_number, value in enumerate(row, 1):
            if value == "" or pd.isna(value):
                continue
            address = f"{get_column_letter(column_number)}{row_number}"
            if isinstance(value, (date, time)):
                value = value.isoformat()
            cells[address] = value
    workbook[name] = cells

with output_path.open("w", encoding="utf-8") as output:
    json.dump(workbook, output, ensure_ascii=False, indent=2, allow_nan=False)
    output.write("\n")
```

Replace `"Sales Report.xlsx"` with the path to your workbook. The second
path is the JSON file to create or overwrite. uv installs the script's
dependencies in a temporary environment without adding them to your project.

```sh
uv run --no-project --with pandas --with openpyxl xlsx_to_json.py "Sales Report.xlsx" workbook.json
```

Then run xlast from the repository root, replacing `Report!B1` with the
sheet and cell you want to recalculate.

```sh
uv run xlast workbook.json --compute 'Report!B1'
```

The script skips blank cells and writes dates and times as ISO strings.
If a formula expects Excel date serial numbers, adapt the date conversion.

## External functions

Sixteen functions need a host, service, or workbook data outside the cell
mapping. In Python, supply a callable for each one you want to enable.
Without a provider, evaluation raises `NotImplementedError`. The CLI has no
providers. xlast makes no network requests or native calls by default.

```python
from xlast.compute import compute

translations = {("Hello", "en", "de"): "Hallo"}
result = compute(
    '=TRANSLATE("Hello","en","de")',
    {},
    providers={"TRANSLATE": lambda *args: translations[args]},
)
assert result == "Hallo"
```

| Context | Provider keys |
| --- | --- |
| Host automation | `CALL`, `REGISTER.ID`, `RTD` |
| OLAP connection | `CUBEKPIMEMBER`, `CUBEMEMBER`, `CUBEMEMBERPROPERTY`, `CUBERANKEDMEMBER`, `CUBESET`, `CUBESETCOUNT`, `CUBEVALUE` |
| PivotTable metadata | `GETPIVOTDATA` |
| Online data | `WEBSERVICE`, `IMAGE`, `STOCKHISTORY`, `DETECTLANGUAGE`, `TRANSLATE` |

Handlers receive evaluated positional arguments. For `GETPIVOTDATA` the
second argument is the anchor address. Return a scalar or a list of rows.
Treat all arguments as workbook input and restrict the actions a handler
can perform.

## Compatibility

The [catalog tests](https://github.com/Horsmann/xlast/blob/main/src/xlast/tests/test_catalog.py) provide a runnable
example for every catalog name, including provider contracts. Run the
suite with `uv run pytest` or select a function with `uv run pytest -k XLOOKUP`.

Results can differ from Excel for optional arguments, type coercion,
locale-specific text, formatting, statistical estimates, and error handling.
The cell mapping has no workbook styles or hidden-row flags. Aggregates
treat rows as visible. `CELL` and `INFO` expose limited metadata, and
`HYPERLINK` returns the display value.

For richer cell values, `xlast.compute` exports `Entity` for named fields,
`FormattedNumber` for display formats, and `PhoneticText` for explicit
readings. For example, use `PhoneticText("東京", "トウキョウ")` to supply
the reading for `PHONETIC`.

## License

[Apache License 2.0](https://github.com/Horsmann/xlast/blob/main/LICENSE)
