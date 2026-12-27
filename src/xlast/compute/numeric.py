"""Arithmetic, engineering, and complex functions."""

from __future__ import annotations

import cmath
import math
import operator
import random
from collections.abc import Callable
from decimal import ROUND_DOWN, ROUND_HALF_UP, ROUND_UP, Decimal
from functools import partial

from .values import DIV, NA, NUM, VALUE, Error, WorksheetFunction, flat


def rounded(value: float, digits: float = 0, mode: str = ROUND_HALF_UP) -> float:
    return float(
        Decimal(str(value)).quantize(Decimal(1).scaleb(-int(digits)), rounding=mode)
    )


def multiple(value: float, step: float = 1, mode: int = 0, *, ceiling: bool) -> float:
    if not step:
        return 0
    size = abs(step)
    up = not ceiling if value < 0 and mode else ceiling
    return (math.ceil if up else math.floor)(value / size) * size


def combinations(n: float, k: float, repeat: bool = False) -> int | Error:
    n, k = int(n), int(k)
    if n < 0 or k < 0 or (not repeat and k > n):
        return NUM
    if repeat and n == 0:
        return 1 if k == 0 else NUM
    return math.comb(n + k - 1 if repeat else n, k)


def base(number: float, radix: float, length: float = 0) -> str | Error:
    if not 2 <= radix <= 36 or not 0 <= number < 2**53 or not 0 <= length <= 255:
        return NUM
    digits = ""
    n = int(number)
    while n:
        n, i = divmod(n, int(radix))
        digits = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"[i] + digits
    return (digits or "0").zfill(int(length))


def convert_base(
    source: int, target: int, value: str | float, places: float = 0
) -> str | int | Error:
    n = int(str(value), source) if source != 10 else int(value)
    if source != 10:
        if not 0 <= n < source**10:
            return NUM
        if n >= source**10 // 2:
            n -= source**10
    if target == 10:
        return n
    if not -(target**10) // 2 <= n < target**10 // 2:
        return NUM
    result = base(n % target**10, target, places)
    if n >= 0 and places:
        if isinstance(result, Error):
            return VALUE
        if len(result) > places:
            return NUM
    return result


_ROMAN = [
    (1000, "M"),
    (900, "CM"),
    (500, "D"),
    (400, "CD"),
    (100, "C"),
    (90, "XC"),
    (50, "L"),
    (40, "XL"),
    (10, "X"),
    (9, "IX"),
    (5, "V"),
    (4, "IV"),
    (1, "I"),
]


def roman(n: float) -> str | Error:
    if not 0 <= n < 4000:
        return VALUE
    result = ""
    for size, symbol in _ROMAN:
        count, n = divmod(int(n), size)
        result += symbol * count
    return result


def arabic(s: str) -> int | Error:
    s = s.strip().upper()
    result = 0
    for size, symbol in _ROMAN:
        while s.startswith(symbol):
            result += size
            s = s[len(symbol) :]
    return VALUE if s else result


def convert(value: float, source: str, target: str) -> float | Error:
    units = {
        "m": ("length", 1),
        "km": ("length", 1000),
        "cm": ("length", 0.01),
        "mm": ("length", 0.001),
        "in": ("length", 0.0254),
        "ft": ("length", 0.3048),
        "mi": ("length", 1609.344),
        "yd": ("length", 0.9144),
        "g": ("mass", 1),
        "kg": ("mass", 1000),
        "lbm": ("mass", 453.59237),
        "sec": ("time", 1),
        "mn": ("time", 60),
        "hr": ("time", 3600),
        "day": ("time", 86400),
    }
    if source in ("C", "F", "K") and target in ("C", "F", "K"):
        c = {"C": value, "F": (value - 32) * 5 / 9, "K": value - 273.15}[source]
        return {"C": c, "F": c * 9 / 5 + 32, "K": c + 273.15}[target]
    if (
        source not in units
        or target not in units
        or units[source][0] != units[target][0]
    ):
        return NA
    return value * units[source][1] / units[target][1]


def complex_text(real: float, imag: float, suffix: str = "i") -> str | Error:
    if suffix not in ("i", "j"):
        return VALUE
    if not imag:
        return f"{real:.15g}"
    sign = "-" if imag < 0 else "+" if real else ""
    return (
        (f"{real:.15g}" if real else "")
        + sign
        + ("" if abs(imag) == 1 else f"{abs(imag):.15g}")
        + suffix
    )


def imaginary(
    fn: Callable[..., complex | float | Error], *args: object
) -> float | str | Error:
    values = list(flat(*args))
    numbers = [complex(str(v).replace("i", "j")) for v in values]
    result = fn(*numbers)
    if isinstance(result, complex):
        return complex_text(
            result.real, result.imag, "j" if any("j" in str(v) for v in values) else "i"
        )
    return result


def bessel(kind: str, x: float, order: float) -> float | Error:
    """Integer-order power series, with recurrence for Y and K."""
    n = int(order)
    if n < 0 or (kind in "YK" and x <= 0):
        return NUM
    modified = kind in "IK"

    def series(k: int) -> tuple[float, float]:
        term = (x / 2) ** k / math.factorial(k)
        terms = [term]
        corrections = []
        harmonic: float = 0
        for j in range(1, 500):
            term *= (1 if modified else -1) * x * x / (4 * j * (j + k))
            harmonic += 1 / j
            terms.append(term)
            corrections.append(term * harmonic)
            if abs(term) < 1e-17:
                break
        return math.fsum(terms), math.fsum(corrections)

    if kind in "IJ":
        return series(n)[0]
    f, h = series(0)
    log = math.log(x / 2) + 0.5772156649015329
    # Differentiate the order-zero logarithmic series to obtain order one.
    term: float = 1
    harmonic: float = 0
    derivative: float = 0
    for j in range(1, 500):
        term *= (1 if modified else -1) * x * x / (4 * j * j)
        harmonic += 1 / j
        derivative += 2 * j * term * harmonic / x
        if abs(term) < 1e-17:
            break
    factor = -1 if modified else 2 / math.pi
    a = factor * (log * f - h)
    b = factor * (derivative - f / x - log * (1 if modified else -1) * series(1)[0])
    for i in range(1, n):
        a, b = b, 2 * i * b / x + (a if modified else -a)
    return a if n == 0 else b


SCALARS: dict[str, WorksheetFunction] = {
    "ABS": abs,
    "PI": lambda: math.pi,
    "INT": math.floor,
    "SIGN": lambda x: (x > 0) - (x < 0),
    "POWER": operator.pow,
    "MOD": operator.mod,
    "QUOTIENT": lambda x, y: math.trunc(x / y),
    "ROUND": rounded,
    "ROUNDUP": partial(rounded, mode=ROUND_UP),
    "ROUNDDOWN": partial(rounded, mode=ROUND_DOWN),
    "TRUNC": partial(rounded, mode=ROUND_DOWN),
    "MROUND": lambda x, y: rounded(x / y) * y if y else 0,
    "EVEN": lambda x: math.copysign(math.ceil(abs(x) / 2) * 2, x),
    "ODD": lambda x: math.copysign(math.ceil((abs(x) - 1) / 2) * 2 + 1, x),
    "LN": math.log,
    "LOG": lambda x, b=10: math.log(x, b),
    "SQRTPI": lambda x: math.sqrt(x * math.pi),
    "ATAN2": lambda x, y: math.atan2(y, x),
    "ACOT": lambda x: math.atan2(1, x),
    "ACOTH": lambda x: math.atanh(1 / x),
    "ERF": lambda a, b=None: math.erf(a) if b is None else math.erf(b) - math.erf(a),
    "ERF.PRECISE": math.erf,
    "ERFC.PRECISE": math.erfc,
    "GAMMALN": math.lgamma,
    "GAMMALN.PRECISE": math.lgamma,
    "FISHER": math.atanh,
    "FISHERINV": math.tanh,
    "FACT": lambda n: math.factorial(int(n)),
    "FACTDOUBLE": lambda n: math.prod(range(int(n), 0, -2)),
    "COMBIN": combinations,
    "COMBINA": partial(combinations, repeat=True),
    "PERMUT": math.perm,
    "PERMUTATIONA": operator.pow,
    "BASE": base,
    "DECIMAL": lambda s, r: int(s, r),
    "ROMAN": roman,
    "ARABIC": arabic,
    "CONVERT": convert,
    "COMPLEX": complex_text,
    "BITAND": operator.and_,
    "BITOR": operator.or_,
    "BITXOR": operator.xor,
    "BITLSHIFT": lambda x, n: x << n if n >= 0 else x >> -n,
    "BITRSHIFT": lambda x, n: x >> n if n >= 0 else x << -n,
    "DELTA": lambda x, y=0: int(x == y),
    "GESTEP": lambda x, y=0: int(x >= y),
    "RAND": random.random,
    "RANDBETWEEN": lambda a, b: random.randint(math.ceil(a), math.floor(b)),
}
FUNCTIONS: dict[str, WorksheetFunction] = {
    "GCD": lambda *args: math.gcd(*flat(*args)),
    "LCM": lambda *args: math.lcm(*flat(*args)),
    "MULTINOMIAL": lambda *args: math.factorial(sum(flat(*args)))
    // math.prod(map(math.factorial, flat(*args))),
    "SERIESSUM": lambda x, n, m, a: sum(
        v * x ** (n + i * m) for i, v in enumerate(flat(a))
    ),
    "IMSUM": partial(imaginary, lambda *v: sum(v)),
    "IMPRODUCT": partial(imaginary, lambda *v: math.prod(v)),
}
_MATH = "sin cos tan sinh cosh tanh asin acos atan asinh acosh atanh degrees radians exp log10 sqrt erfc gamma"
for name in _MATH.split():
    SCALARS[name.upper()] = getattr(math, name)
for name in (
    "CEILING",
    "CEILING.MATH",
    "CEILING.PRECISE",
    "ISO.CEILING",
    "FLOOR",
    "FLOOR.MATH",
    "FLOOR.PRECISE",
):
    SCALARS[name] = partial(multiple, ceiling="CEILING" in name)
for kind in "IJKY":
    SCALARS["BESSEL" + kind] = partial(bessel, kind)
bases = {"BIN": 2, "OCT": 8, "DEC": 10, "HEX": 16}
for source, s in bases.items():
    for target, t in bases.items():
        if s != t:
            SCALARS[source + "2" + target] = partial(convert_base, s, t)
_complex: dict[str, Callable[..., complex | float | Error]] = {
    "ABS": abs,
    "REAL": lambda z: z.real,
    "AGINARY": lambda z: z.imag,
    "ARGUMENT": lambda z: cmath.phase(z) if z else DIV,
    "CONJUGATE": lambda z: z.conjugate(),
    "SUB": operator.sub,
    "DIV": lambda x, y: x / y if y else NUM,
    "POWER": operator.pow,
    "LN": cmath.log,
    "LOG2": lambda z: cmath.log(z, 2),
}
for name in "cos cosh sin sinh tan exp log10 sqrt".split():
    _complex[name.upper()] = getattr(cmath, name)
for name, fn in {
    "COT": "tan",
    "COTH": "tanh",
    "SEC": "cos",
    "SECH": "cosh",
    "CSC": "sin",
    "CSCH": "sinh",
}.items():
    SCALARS[name] = lambda x, f=getattr(math, fn): 1 / f(x)
    _complex[name] = lambda z, f=getattr(cmath, fn): 1 / f(z)
for name, operation in _complex.items():
    SCALARS["IM" + name] = partial(imaginary, operation)
