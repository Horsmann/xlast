# Changelog

## 0.1.1 [2026-12-27]

- Check formula syntax without a workbook using `xlast.check()` or
  `xlast --check '=A1+B1'`. Invalid formulas report the first error and
  its character position when available.
- The parser now rejects unknown error literals and nonliteral expressions
  in array constants.

## 0.1.0 [2026-12-27]

The first release of xlast lets you inspect and recalculate Excel formulas
in pure Python, even when a workbook has no cached results. It requires
Python 3.9 or later and has no third-party runtime dependencies.

### Added

- **Formula parsing.** `xlast.parse()` builds an immutable abstract syntax
  tree that preserves operator precedence, function calls, and relative,
  absolute, and mixed A1 references. You can inspect ranges, unions, array
  constants, and references to other sheets without evaluating the formula.
- **Recalculation.** The `compute()` function in `xlast.compute` follows
  dependencies across sheets, detects circular references, and reuses each
  formula cell's result within a single call. A new call picks up changes
  to the input cells.
- **Excel functions.** The parser recognizes 533 function names. Calculation
  covers lookups, conditional aggregates, text, dates, finance, statistics,
  and error handling, including `XLOOKUP`, `SUMIFS`, and `IFERROR`.
- **Dynamic arrays and custom calculations.** Use `FILTER`, `SORT`, and
  `UNIQUE` to work with arrays, bind names with `LET`, and apply a `LAMBDA`
  with `MAP` or `REDUCE`. xlast returns arrays as lists of rows without
  overwriting neighboring cells.
- **Command line.** `xlast --compute` calculates a target cell. `xlast --ast`
  traces its explicit references, including branches skipped during
  calculation. Both commands accept JSON from a file, standard input, or an
  inline argument and write JSON to standard output.

### Compatibility and limits

- xlast works with cell data in memory. Reading and writing `.xlsx` files
  requires a separate tool. The [README](README.md#convert-an-xlsx-file-to-json)
  includes a conversion example.
- Of the 533 recognized functions, 16 require a caller-supplied Python
  provider for external services, host features, or workbook metadata.
  These functions are unavailable in the CLI.
- Results can differ from Excel for type conversions, optional arguments,
  locale-specific formatting, statistical estimates, and error handling.
