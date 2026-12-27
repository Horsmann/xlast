from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

from .ast import (
    _QUOTED_SHEET,
    Add,
    ArrayConstant,
    BinaryOperation,
    Boolean,
    Cell,
    Concatenate,
    Divide,
    Equal,
    ErrorLiteral,
    Expression,
    FunctionCall,
    GreaterThan,
    GreaterThanOrEqual,
    Invoke,
    Lambda,
    LessThan,
    LessThanOrEqual,
    MissingArgument,
    Multiply,
    Name,
    Negate,
    NotEqual,
    Number,
    Percent,
    Power,
    Range,
    Subtract,
    Text,
    Union,
)
from .functions import DOT_FUNCTIONS, NATIVE_FUNCTIONS, canonical_name

_OPERATORS: dict[str, tuple[int, type[BinaryOperation]]] = {
    "<": (1, LessThan),
    ">=": (1, GreaterThanOrEqual),
    ">": (1, GreaterThan),
    "<=": (1, LessThanOrEqual),
    "=": (1, Equal),
    "<>": (1, NotEqual),
    "&": (2, Concatenate),
    "+": (3, Add),
    "-": (3, Subtract),
    "*": (4, Multiply),
    "/": (4, Divide),
    "^": (5, Power),
}
_ERROR_LITERAL = (
    r"(?i:#(?:N/A|DIV/0!|VALUE!|REF!|NAME[?]|NUM!|NULL!|CALC!|SPILL!|FIELD!|"
    r"GETTING_DATA|BLOCKED!|CONNECT!|UNKNOWN!|BUSY!|PYTHON!))"
)
_TOKEN = re.compile(
    r'"(?:[^"]|"")*"(?!")|<=|<>|>=|'
    rf"{_ERROR_LITERAL}|"
    r"(?:[0-9]+[.]?[0-9]*|[.][0-9]+)[Ee][+-]?[0-9]+|"
    rf'(?:{_QUOTED_SHEET}!)?[^\s"+*/<>=&%(),:;{{}}^-]+|\S'
)
_OPEN_CALL = re.compile(r"\s*\(")
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*")


@dataclass(frozen=True)
class CheckResult:
    """Syntax verdict with the first error and its one-based character position."""

    valid: bool
    message: str | None = None
    position: int | None = None


class _ParseError(ValueError):
    """Keep parse()'s exception text while providing more context for check()."""

    def __init__(self, message: str, position: int, detail: str | None = None) -> None:
        super().__init__(message)
        self.position = position
        self.detail = detail or message


def _tokens(source: str) -> Iterator[tuple[str, int]]:
    for match in _TOKEN.finditer(source, 1):
        token = match.group()
        position = match.start() + 1
        # Split A1.GetFields() but keep NORM.S.DIST and sheet names intact.
        if "." in token and _OPEN_CALL.match(source, match.end()):
            receiver, _, method = token.rpartition(".")
            if receiver and "." + method.upper() in DOT_FUNCTIONS:
                yield receiver, position
                position += len(receiver)
                token = "." + method
        yield token, position


class _Parser:
    def __init__(self: _Parser, source: str) -> None:
        self.tokens = _tokens(source)
        self.end = ("", len(source) + 1)
        self.previous = "="
        self.current, self.position = next(self.tokens, self.end)
        self.following, self.next_position = next(self.tokens, self.end)
        self.names: set[str] = set()

    def advance(self: _Parser) -> str:
        self.previous = self.current
        self.current, self.position = self.following, self.next_position
        self.following, self.next_position = next(self.tokens, self.end)
        return self.previous

    def close_parenthesis(self, *, arguments: bool = False) -> None:
        if self.current != ")":
            detail = None
            if arguments and self.current == ";":
                detail = "Use ',' between function arguments"
            elif self.current:
                expected = "',' or ')'" if arguments else "')'"
                detail = f"Expected {expected} before {self.current!r}"
            raise _ParseError("Expected ')'", self.position, detail)
        self.advance()

    def expression(self: _Parser, min_precedence: int = 1) -> Expression:
        left = self.operand()
        while self.current == "%":
            self.advance()
            left = Percent(left)
        while self.current in _OPERATORS:
            precedence, operation = _OPERATORS[self.current]
            if precedence < min_precedence:
                break
            self.advance()
            # Leave equal-precedence operators for this loop to group left to right.
            right = self.expression(precedence + 1)
            left = operation(left, right)
        return left

    def operand(self: _Parser) -> Expression:
        if self.current == "-":
            self.advance()
            return Negate(self.operand())
        if (
            not self.current
            or self.current in _OPERATORS
            or self.current in (",", ")", "}", ";", ":", "%")
        ):
            if self.previous == "," and self.current in ("", ")"):
                detail = "Expected an argument after ','"
            elif self.current:
                detail = f"Expected an expression before {self.current!r}"
            else:
                detail = f"Expected an expression after {self.previous!r}"
            raise _ParseError(
                "Expected a cell reference, got ''", self.position, detail
            )

        result = self.primary()
        while self.current.upper() in DOT_FUNCTIONS and self.following == "(":
            method = self.advance()
            result = FunctionCall(method, self.arguments(), receiver=result)
        return result

    def array_item(self) -> Expression:
        position = self.position
        item = self.expression()
        if isinstance(item, (Text, Boolean, ErrorLiteral)):
            return item
        number = item.operand if isinstance(item, Percent) else item
        if isinstance(number, Negate):
            number = number.operand
        if isinstance(number, Number):
            return item
        raise _ParseError("Expected a literal value in the array constant", position)

    def primary(self: _Parser) -> Expression:
        position = self.position
        token = self.advance()
        if token == "{":
            rows: list[tuple[Expression, ...]] = []
            while True:
                row = [self.array_item()]
                while self.current == ",":
                    self.advance()
                    row.append(self.array_item())
                if rows and len(row) != len(rows[0]):
                    raise _ParseError("Array rows must have equal width", self.position)
                rows.append(tuple(row))
                if self.current == "}":
                    self.advance()
                    return ArrayConstant(tuple(rows))
                if self.current != ";":
                    raise _ParseError("Expected '}'", self.position)
                self.advance()
        if token.startswith("#"):
            if not re.fullmatch(_ERROR_LITERAL, token):
                raise _ParseError(f"Unknown Excel error literal {token!r}", position)
            return ErrorLiteral(token.upper())
        if token == "(":
            grouped = self.expression()
            if self.current == "," and isinstance(grouped, (Cell, Range)):
                areas = [grouped]
                while self.current == ",":
                    self.advance()
                    area_position = self.position
                    area = self.expression()
                    if not isinstance(area, (Cell, Range)):
                        raise _ParseError(
                            "Expected a reference in union", area_position
                        )
                    areas.append(area)
                grouped = Union(tuple(areas))
            self.close_parenthesis()
            return grouped
        if self.current == "(" and _IDENTIFIER.fullmatch(token):
            function: Expression
            if canonical_name(token) == "LAMBDA":
                function = self.lambda_expression()
            elif canonical_name(token) == "LET":
                function = FunctionCall(token, self.let_arguments())
            else:
                function = FunctionCall(token, self.arguments())
            while self.current == "(":
                function = Invoke(function, self.arguments(invocation=True))
            return function
        if token.upper() in self.names:
            return Name(token)
        if token == '"':
            raise _ParseError("Unterminated text string", position)
        if token.startswith('"'):
            return Text(token[1:-1].replace('""', '"'))
        if token.upper() in ("TRUE", "FALSE"):
            return Boolean(token.upper() == "TRUE")
        if re.fullmatch(r"[0-9]+", token):
            return Number(int(token))
        if re.fullmatch(r"(?:[0-9]+[.]?[0-9]*|[.][0-9]+)(?:[Ee][+-]?[0-9]+)?", token):
            return Number(float(token))

        # Higher-order functions such as GROUPBY accept a bare function name.
        if (
            self.current in (",", ")")
            and token.upper() in NATIVE_FUNCTIONS
            and not token.startswith(".")
            and not Cell.is_address(token)
        ):
            return Name(token)
        try:
            start = Cell(token)
        except ValueError as exc:
            detail = None
            if token.startswith("'") and "'" not in token[1:].replace("''", ""):
                detail = "Unterminated quoted sheet name"
            elif re.fullmatch(r"[0-9.]+(?:[Ee][0-9.]*)?", token):
                detail = f"Invalid number {token!r}"
            raise _ParseError(str(exc), position, detail) from exc
        if self.current == ":":
            self.advance()
            try:
                end = Cell(self.current)
            except ValueError as exc:
                raise _ParseError(
                    str(exc), self.position, "Expected a cell reference after ':'"
                ) from exc
            self.advance()
            return Range(start, end)
        return start

    def let_arguments(self: _Parser) -> tuple[Expression, ...]:
        self.advance()  # opening parenthesis
        outer = self.names
        self.names = outer.copy()
        arguments: list[Expression] = []
        while self.following == ",":
            name = self.current
            if not _IDENTIFIER.fullmatch(name) or Cell.is_address(name):
                raise _ParseError(f"Invalid LET name {name!r}", self.position)
            self.advance()
            self.advance()  # comma
            value = self.expression()
            arguments.extend((Name(name), value))
            self.names.add(name.upper())
            if self.current != ",":
                raise _ParseError("Expected ',' after LET value", self.position)
            self.advance()
        if not arguments:
            raise _ParseError("Expected a LET binding", self.position)
        arguments.append(self.expression())
        self.names = outer
        self.close_parenthesis()
        return tuple(arguments)

    def lambda_expression(self: _Parser) -> Lambda:
        self.advance()  # opening parenthesis
        parameters = []
        while self.following == ",":
            name = self.current
            if not _IDENTIFIER.fullmatch(name) or Cell.is_address(name):
                raise _ParseError(f"Invalid LAMBDA parameter {name!r}", self.position)
            self.advance()
            parameters.append(Name(name))
            self.advance()  # comma

        outer = self.names
        self.names = outer | {p.identifier.upper() for p in parameters}
        body = self.expression()
        self.names = outer
        self.close_parenthesis()
        return Lambda(tuple(parameters), body)

    def arguments(self: _Parser, invocation: bool = False) -> tuple[Expression, ...]:
        self.advance()  # opening parenthesis
        arguments: list[Expression] = []
        if self.current != ")":
            while True:
                arguments.append(
                    MissingArgument()
                    if self.current == "," or (invocation and self.current == ")")
                    else self.expression()
                )
                if self.current != ",":
                    break
                self.advance()
        self.close_parenthesis(arguments=True)
        return tuple(arguments)


def parse(formula: str) -> Expression:
    """Parse an equals-prefixed Excel formula into an expression tree."""
    if not formula.startswith("="):
        raise _ParseError("Expected '=' at the start of the formula", 1)

    parser = _Parser(formula)
    result = parser.expression()
    if parser.current:
        token = parser.current
        detail = (
            f"Unmatched {token!r}"
            if token in (")", "}")
            else f"Expected an operator before {token!r}"
        )
        raise _ParseError(f"Unexpected token {token!r}", parser.position, detail)
    return result


def check(formula: str) -> CheckResult:
    """Check formula syntax without evaluating functions or resolving references."""
    if not isinstance(formula, str):
        raise TypeError("Expected a formula string")
    try:
        parse(formula)
    except _ParseError as exc:
        return CheckResult(False, exc.detail, exc.position)
    except RecursionError:
        return CheckResult(False, "Formula is nested too deeply to check")
    except ValueError as exc:
        return CheckResult(False, str(exc))
    return CheckResult(True)
