from __future__ import annotations

import operator
from collections.abc import Callable, Iterable, Mapping, Sequence
from functools import partial
from typing import Optional, TypeVar

from ..tree import ast
from ..tree.parser import parse
from .functions import dispatch
from .references import (
    REFERENCES,
    addresses,
    anchor,
    cell_from_key,
    reference,
    resolve_area,
)
from .values import (
    DIV,
    NA,
    OMITTED,
    REF,
    VALUE,
    Error,
    Grid,
    WorksheetFunction,
    column,
    elementwise,
    flat,
    key,
    number,
    public,
    scalar,
    text,
)

T = TypeVar("T")

_BINARY: dict[type[ast.BinaryOperation], WorksheetFunction] = {
    ast.Add: operator.add,
    ast.Subtract: operator.sub,
    ast.Multiply: operator.mul,
    ast.Divide: operator.truediv,
    ast.Power: operator.pow,
}
_COMPARE: dict[type[ast.BinaryOperation], Callable[..., bool]] = {
    ast.Equal: operator.eq,
    ast.NotEqual: operator.ne,
    ast.GreaterThan: operator.gt,
    ast.LessThan: operator.lt,
    ast.GreaterThanOrEqual: operator.ge,
    ast.LessThanOrEqual: operator.le,
}


def binary(kind: type[ast.BinaryOperation], left: object, right: object) -> object:
    if kind is ast.Concatenate:
        return text(left) + text(right)
    if kind in _COMPARE:
        if left is None:
            left = "" if isinstance(right, str) else 0
        if right is None:
            right = "" if isinstance(left, str) else 0
        return _COMPARE[kind](key(left), key(right))
    return _BINARY[kind](number(left), number(right))


def call(function: object, *args: object) -> object:
    if not callable(function):
        raise TypeError(f"'{type(function).__name__}' object is not callable")
    return function(*args)


def choose(condition: object, yes: T, no: T) -> T | Error:
    if isinstance(condition, Error):
        return condition
    if isinstance(condition, str):
        if condition.upper() not in ("TRUE", "FALSE"):
            return VALUE
        condition = condition.upper() == "TRUE"
    return yes if condition else no


EXTERNAL = frozenset(
    """
CALL REGISTER.ID RTD CUBEKPIMEMBER CUBEMEMBER CUBEMEMBERPROPERTY
CUBERANKEDMEMBER CUBESET CUBESETCOUNT CUBEVALUE WEBSERVICE IMAGE
TRANSLATE DETECTLANGUAGE STOCKHISTORY GETPIVOTDATA
""".split()
)


def compute(
    formula: str,
    sheet_data: Mapping[str, object],
    *,
    providers: Optional[Mapping[str, WorksheetFunction]] = None,
    origin: str = "A1",
    sheet_names: Optional[Sequence[str]] = None,
) -> object:
    """Recalculate a formula. Pass sheet_names to include empty sheets in workbook order."""
    active: set[str] = set()
    results: dict[str, object] = {}

    def resolve(address: str, *, blank: bool = False) -> object:
        if address in results:
            return results[address]
        if address in active:
            raise ValueError(f"Circular reference at {address}")
        value = sheet_data.get(address) if blank else sheet_data[address]
        if not isinstance(value, str) or not value.startswith("="):
            return value
        active.add(address)
        try:
            results[address] = evaluate(parse(value), {}, cell_from_key(address))
            return results[address]
        finally:
            active.remove(address)

    def read_grid(
        grid: Iterable[Iterable[str]], skip_nested: bool = False
    ) -> Grid[object]:
        def read(key: str) -> object:
            raw = sheet_data.get(key)
            if skip_nested and isinstance(raw, str) and raw.startswith("="):
                expr = parse(raw)
                if isinstance(expr, ast.FunctionCall) and expr.native_name in (
                    "AGGREGATE",
                    "SUBTOTAL",
                ):
                    return None
            return resolve(key, blank=True)

        return [[read(key) for key in row] for row in grid]

    def apply(name: str, *args: object) -> object:
        if name in EXTERNAL:
            if not providers or name not in providers:
                raise NotImplementedError(f"{name} requires a provider")
            result = providers[name](*(public(arg) for arg in args))
            return scalar(result)
        return scalar(dispatch(name, *args))

    def evaluate(
        node: ast.Expression, scope: dict[str, object], location: ast.Cell
    ) -> object:
        def visit(expr: ast.Expression) -> object:
            return evaluate(expr, scope, location)

        if isinstance(node, (ast.Number, ast.Text, ast.Boolean)):
            return node.value
        if isinstance(node, ast.ErrorLiteral):
            return Error(node.value)
        if isinstance(node, ast.MissingArgument):
            return OMITTED
        if isinstance(node, ast.ArrayConstant):
            return [[visit(v) for v in row] for row in node.rows]
        if isinstance(node, (ast.Cell, ast.Range)):
            if isinstance(node, ast.Cell):
                return resolve(
                    node.address
                    if node.address in sheet_data and not location.sheet_name
                    else anchor(node, location)
                )
            return read_grid(addresses(node, location))
        if isinstance(node, ast.Union):
            return column(x for area in node.areas for x in flat(visit(area)))
        if isinstance(node, ast.Name):
            key = node.identifier.upper()
            return scope.get(key, partial(apply, key))
        if isinstance(node, ast.Lambda):
            captured = scope.copy()

            def invoke(*args: object) -> object:
                if len(args) > len(node.parameters):
                    return VALUE
                local = captured.copy()
                for i, parameter in enumerate(node.parameters):
                    local[parameter.identifier.upper()] = (
                        args[i] if i < len(args) else OMITTED
                    )
                return evaluate(node.body, local, location)

            return invoke
        if isinstance(node, ast.Invoke):
            return call(visit(node.function), *map(visit, node.arguments))
        if isinstance(node, (ast.Percent, ast.Negate)):
            if isinstance(node, ast.Percent):
                return elementwise(lambda x: number(x) / 100, visit(node.operand))
            return elementwise(lambda x: -number(x), visit(node.operand))
        if isinstance(node, ast.BinaryOperation):
            return elementwise(
                partial(binary, type(node)), visit(node.left), visit(node.right)
            )

        identifier = node.name.upper()
        args = node.arguments
        if identifier in scope:
            return call(scope[identifier], *map(visit, args))
        name = node.native_name
        if name is None:
            raise NotImplementedError("Cannot compute FunctionCall")
        if name == "LET":
            local = scope.copy()
            for binding, expr in zip(args[:-1:2], args[1::2]):
                assert isinstance(binding, ast.Name)
                local[binding.identifier.upper()] = evaluate(expr, local, location)
            return evaluate(args[-1], local, location)
        if name == "AREAS" and isinstance(args[0], ast.Union):
            return len(args[0].areas)
        if name == "INDEX" and isinstance(args[0], ast.Union):
            area_index = visit(args[3]) if len(args) > 3 else 1
            if not isinstance(area_index, (int, float, str)):
                raise TypeError("Expected a numeric area index")
            area = int(area_index)
            if not 1 <= area <= len(args[0].areas):
                return REF
            return apply(name, visit(args[0].areas[area - 1]), *map(visit, args[1:3]))
        if name == "GETPIVOTDATA" and isinstance(args[1], (ast.Cell, ast.Range)):
            address = anchor(args[1], location)
            return apply(name, visit(args[0]), address, *map(visit, args[2:]))
        if name in ("SUBTOTAL", "AGGREGATE"):
            count = 1 if name == "SUBTOTAL" else 2
            controls: list[float] = []
            for control in map(visit, args[:count]):
                if isinstance(control, Error):
                    return control
                if not isinstance(control, (int, float)):
                    return VALUE
                controls.append(control)
            if len(controls) != count:
                return VALUE
            skip_nested = name == "SUBTOTAL" or controls[1] < 4

            def values(arg: ast.Expression) -> object:
                if not skip_nested:
                    return visit(arg)
                area = resolve_area(arg, location, visit)
                if not isinstance(area, (ast.Cell, ast.Range)):
                    return visit(arg)
                return read_grid(addresses(area, location), skip_nested=True)

            return apply(name, *controls, *map(values, args[count:]))
        if name in REFERENCES:
            return reference(name, args, location, sheet_data, visit, sheet_names)
        if name == "ISOMITTED":
            return visit(args[0]) is OMITTED
        if name == "IF":
            condition = scalar(visit(args[0]))
            if isinstance(condition, list):
                return elementwise(
                    choose,
                    condition,
                    visit(args[1]),
                    visit(args[2]) if len(args) > 2 else False,
                    inspect_errors=True,
                )
            selected = choose(condition, 1, 2)
            if isinstance(selected, Error):
                return selected
            return visit(args[selected]) if selected < len(args) else False
        if name in ("IFERROR", "IFNA"):
            value = scalar(visit(args[0]))

            def caught(x: object) -> bool:
                return isinstance(x, Error) and (name == "IFERROR" or x == NA)

            if not any(map(caught, flat(value))):
                return value
            return elementwise(
                lambda x, y: y if caught(x) else x,
                value,
                visit(args[1]),
                inspect_errors=True,
            )
        if name == "CHOOSE":
            index = scalar(visit(args[0]))
            if isinstance(index, list):
                return elementwise(
                    lambda i, *values: (
                        values[int(i) - 1] if 1 <= i <= len(values) else VALUE
                    ),
                    index,
                    *map(visit, args[1:]),
                )
            if isinstance(index, Error):
                return index
            return (
                visit(args[int(index)])
                if isinstance(index, (int, float)) and 1 <= index < len(args)
                else VALUE
            )
        if node.receiver is not None:
            args = (node.receiver, *args)
        return apply(name, *map(visit, args))

    result = scalar(evaluate(parse(formula), {}, ast.Cell(origin)))
    if result == DIV:
        raise ZeroDivisionError("division by zero")
    return public(result)
