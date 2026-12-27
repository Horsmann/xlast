from __future__ import annotations

import re
from collections.abc import Iterator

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
_TOKEN = re.compile(
    r'"(?:[^"]|"")*"|<=|<>|>=|'
    r"#(?:N/A|DIV/0!|VALUE!|REF!|NAME[?]|NUM!|NULL!|CALC!|SPILL!)|"
    r"(?:[0-9]+[.]?[0-9]*|[.][0-9]+)[Ee][+-]?[0-9]+|"
    rf'(?:{_QUOTED_SHEET}!)?[^\s"+*/<>=&%(),:;{{}}^-]+|\S'
)
_OPEN_CALL = re.compile(r"\s*\(")
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*")


def _tokens(source: str) -> Iterator[str]:
    for match in _TOKEN.finditer(source):
        token = match.group()
        # Split A1.GetFields() but keep NORM.S.DIST and sheet names intact.
        if "." in token and _OPEN_CALL.match(source, match.end()):
            receiver, _, method = token.rpartition(".")
            if receiver and "." + method.upper() in DOT_FUNCTIONS:
                yield receiver
                token = "." + method
        yield token


class _Parser:
    def __init__(self: _Parser, source: str) -> None:
        self.tokens = _tokens(source)
        self.current = next(self.tokens, "")
        self.following = next(self.tokens, "")
        self.names: set[str] = set()

    def advance(self: _Parser) -> str:
        token = self.current
        self.current = self.following
        self.following = next(self.tokens, "")
        return token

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
        if self.current in _OPERATORS or self.current in (",", ")"):
            raise ValueError("Expected a cell reference, got ''")

        result = self.primary()
        while self.current.upper() in DOT_FUNCTIONS and self.following == "(":
            method = self.advance()
            result = FunctionCall(method, self.arguments(), receiver=result)
        return result

    def primary(self: _Parser) -> Expression:
        token = self.advance()
        if token == "{":
            rows: list[tuple[Expression, ...]] = []
            while True:
                row = [self.expression()]
                while self.current == ",":
                    self.advance()
                    row.append(self.expression())
                if rows and len(row) != len(rows[0]):
                    raise ValueError("Array rows must have equal width")
                rows.append(tuple(row))
                separator = self.advance()
                if separator == "}":
                    return ArrayConstant(tuple(rows))
                if separator != ";":
                    raise ValueError("Expected '}'")
        if token.startswith("#"):
            return ErrorLiteral(token.upper())
        if token == "(":
            grouped = self.expression()
            if self.current == "," and isinstance(grouped, (Cell, Range)):
                areas = [grouped]
                while self.current == ",":
                    self.advance()
                    area = self.expression()
                    if not isinstance(area, (Cell, Range)):
                        raise ValueError("Expected a reference in union")
                    areas.append(area)
                grouped = Union(tuple(areas))
            if self.advance() != ")":
                raise ValueError("Expected ')'")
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
        if token.startswith('"') and len(token) >= 2:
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
        start = Cell(token)
        if self.current == ":":
            self.advance()
            return Range(start, Cell(self.advance()))
        return start

    def let_arguments(self: _Parser) -> tuple[Expression, ...]:
        self.advance()  # opening parenthesis
        outer = self.names
        self.names = outer.copy()
        arguments: list[Expression] = []
        while self.following == ",":
            name = self.advance()
            if not _IDENTIFIER.fullmatch(name) or Cell.is_address(name):
                raise ValueError(f"Invalid LET name {name!r}")
            self.advance()  # comma
            value = self.expression()
            arguments.extend((Name(name), value))
            self.names.add(name.upper())
            if self.advance() != ",":
                raise ValueError("Expected ',' after LET value")
        if not arguments:
            raise ValueError("Expected a LET binding")
        arguments.append(self.expression())
        self.names = outer
        if self.advance() != ")":
            raise ValueError("Expected ')'")
        return tuple(arguments)

    def lambda_expression(self: _Parser) -> Lambda:
        self.advance()  # opening parenthesis
        parameters = []
        while self.following == ",":
            name = self.advance()
            if not _IDENTIFIER.fullmatch(name) or Cell.is_address(name):
                raise ValueError(f"Invalid LAMBDA parameter {name!r}")
            parameters.append(Name(name))
            self.advance()  # comma

        outer = self.names
        self.names = outer | {p.identifier.upper() for p in parameters}
        body = self.expression()
        self.names = outer
        if self.advance() != ")":
            raise ValueError("Expected ')'")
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
        if self.advance() != ")":
            raise ValueError("Expected ')'")
        return tuple(arguments)


def parse(formula: str) -> Expression:
    """Parse an equals-prefixed Excel formula into an expression tree."""
    if not formula.startswith("="):
        raise ValueError("Expected '=' at the start of the formula")

    parser = _Parser(formula[1:])
    result = parser.expression()
    if parser.current:
        raise ValueError(f"Unexpected token {parser.current!r}")
    return result
