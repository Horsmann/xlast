"""Text, formatting, and currency functions."""

from __future__ import annotations

import re
import unicodedata
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import quote
from xml.etree import ElementTree

from .entities import PhoneticText
from .values import (
    NA,
    OMITTED,
    VALUE,
    Error,
    Grid,
    Omitted,
    WorksheetFunction,
    column,
    flat,
    grid,
    text,
)


def dollar(value: float, decimals: float = 2) -> str:
    digits = int(decimals)
    number = Decimal(str(value)).quantize(
        Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP
    )
    text = f"${abs(number):,.{max(0, digits)}f}"
    return f"({text})" if number < 0 else text


def full_width(text: str) -> str:
    return "".join(
        chr(ord(c) + 0xFEE0) if "!" <= c <= "~" else "　" if c == " " else c
        for c in unicodedata.normalize("NFKC", text)
    )


_RATES = {
    "EUR": 1,
    "ATS": 13.7603,
    "BEF": 40.3399,
    "DEM": 1.95583,
    "ESP": 166.386,
    "FIM": 5.94573,
    "FRF": 6.55957,
    "IEP": 0.787564,
    "ITL": 1936.27,
    "LUF": 40.3399,
    "NLG": 2.20371,
    "PTE": 200.482,
    "GRD": 340.75,
    "SIT": 239.64,
    "CYP": 0.585274,
    "MTL": 0.4293,
    "SKK": 30.126,
    "EEK": 15.6466,
    "LVL": 0.702804,
    "LTL": 3.4528,
    "HRK": 7.5345,
}


def euroconvert(
    value: float,
    source: str,
    target: str,
    full_precision: bool = False,
    triangulation: float | None = None,
) -> float | Error:
    source, target = source.upper(), target.upper()
    if source not in _RATES or target not in _RATES:
        return VALUE
    euros = value / _RATES[source]
    if triangulation is not None and "EUR" not in (source, target):
        if triangulation < 3:
            return VALUE
        euros = round(euros, int(triangulation))
    amount = euros * _RATES[target]
    decimals = 0 if target in {"BEF", "ESP", "ITL", "LUF"} else 2
    return (
        amount
        if full_precision
        else float(
            Decimal(str(amount)).quantize(
                Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP
            )
        )
    )


def filterxml(xml: str, path: str) -> Grid[str] | Error:
    if "<!DOCTYPE" in xml:
        return VALUE
    try:
        root = ElementTree.fromstring(xml)
        if path.startswith("//"):
            path = "." + path
        elif path.startswith("/"):
            name, _, rest = path[1:].partition("/")
            if name != root.tag:
                return VALUE
            path = rest or "."
        nodes = root.findall(path)
    except (ElementTree.ParseError, SyntaxError, KeyError):
        return VALUE
    return column("".join(node.itertext()) for node in nodes) or VALUE


def bahttext(value: float) -> str:
    digits = "ศูนย์ หนึ่ง สอง สาม สี่ ห้า หก เจ็ด แปด เก้า".split()

    def words(n: int) -> str:
        if n >= 1000000:
            whole, rest = divmod(n, 1000000)
            return words(whole) + "ล้าน" + (words(rest) if rest else "")
        result = ""
        for pos, unit in enumerate(["", "สิบ", "ร้อย", "พัน", "หมื่น", "แสน"]):
            d = n // 10**pos % 10
            if d:
                word = digits[d]
                if pos == 1 and d in (1, 2):
                    word = "" if d == 1 else "ยี่"
                if not pos and d == 1 and n > 10:
                    word = "เอ็ด"
                result = word + unit + result
        return result or digits[0]

    whole, sub = divmod(
        int((Decimal(str(abs(value))) * 100).to_integral_value(rounding=ROUND_HALF_UP)),
        100,
    )
    return (
        ("ลบ" if value < 0 else "")
        + (words(whole) + "บาท" if whole or not sub else "")
        + (words(sub) + "สตางค์" if sub else "ถ้วน")
    )


def value_text(x: object, mode: int = 0) -> str:
    return '"' + x.replace('"', '""') + '"' if mode and isinstance(x, str) else text(x)


def array_text(data: object, mode: int = 0) -> str:
    if not mode:
        return ", ".join(map(text, flat(data)))
    return (
        "{"
        + ";".join(",".join(value_text(x, 1) for x in row) for row in grid(data))
        + "}"
    )


def fixed(value: float, places: float = 2, plain: bool = False) -> str:
    digits = int(places)
    number = Decimal(str(value)).quantize(
        Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP
    )
    return format(number, ("" if plain else ",") + f".{max(0,digits)}f")


def formatted(value: float, pattern: str) -> str:
    if pattern.lower() in ("yyyy-mm-dd", "mm/dd/yyyy", "dd/mm/yyyy"):
        from .dates import day

        return day(value).strftime(
            pattern.lower()
            .replace("yyyy", "%Y")
            .replace("mm", "%m")
            .replace("dd", "%d")
        )
    if pattern.lower() == "general":
        return text(value)
    digits = pattern.partition(".")[2].count("0")
    percent = "%" in pattern
    result = fixed(value * 100 if percent else value, digits, "," not in pattern)
    if not digits and pattern.strip("0") == "":
        result = result.zfill(len(pattern))
    return ("$" if "$" in pattern else "") + result + ("%" if percent else "")


def find(needle: str, string: str, start: float = 1) -> int | Error:
    i = string.find(needle, int(start) - 1)
    return i + 1 if i >= 0 else VALUE


def substitute(s: str, old: str, new: str, n: float | None = None) -> str:
    if n is None:
        return s.replace(old, new)
    parts = s.split(old, int(n))
    if len(parts) <= n:
        return s
    return old.join(parts[:-1]) + new + parts[-1]


def split(
    s: str,
    col: str | Omitted,
    row: str | Omitted | None = None,
    ignore: bool = False,
    mode: int = 0,
    pad: object = NA,
) -> Grid[object]:
    rows = [s] if row is OMITTED or row is None else s.split(row)
    data = [
        [v for v in (r.split(col) if col is not OMITTED else [r]) if v or not ignore]
        for r in rows
    ]
    width = max(map(len, data))
    return [r + [pad] * (width - len(r)) for r in data]


def portion(
    s: str,
    delimiter: str,
    n: int = 1,
    match: int = 0,
    end: bool = False,
    missing: object = NA,
    *,
    after: bool,
) -> object:
    hits = list(re.finditer(re.escape(delimiter), s, re.I if match else 0))
    if not n or abs(n) > len(hits):
        return missing
    found = hits[n - 1 if n > 0 else n]
    return s[found.end() :] if after else s[: found.start()]


def regexextract(
    s: str, pattern: str, mode: int = 0, case: int = 0
) -> str | Grid[str | None] | Error:
    found = list(re.finditer(pattern, s, re.I if case else 0))
    if not found:
        return NA
    if mode == 1:
        return [list(m.group() for m in found)]
    return [list(found[0].groups())] if mode == 2 else found[0].group()


def numeric(s: str, decimal: str = ".", group: str = ",") -> float | Error:
    value = s.strip().replace(group, "").replace(decimal, ".")
    try:
        divisor: int = 100 ** value.count("%")
        return float(value.rstrip("%")) / divisor
    except ValueError:
        return VALUE


FUNCTIONS: dict[str, WorksheetFunction] = {
    "ARRAYTOTEXT": array_text,
    "TEXTJOIN": lambda sep, ignore, *args: sep.join(
        text(v) for v in flat(*args) if not ignore or v not in (None, "")
    ),
    "CONCAT": lambda *args: "".join(map(text, flat(*args))),
    "PHONETIC": lambda value: "".join(
        v.reading if isinstance(v, PhoneticText) else text(v) for v in flat(value)
    ),
}
FUNCTIONS["CONCATENATE"] = FUNCTIONS["CONCAT"]
SCALARS: dict[str, WorksheetFunction] = {
    "BAHTTEXT": bahttext,
    "FILTERXML": filterxml,
    "EUROCONVERT": euroconvert,
    "DOLLAR": dollar,
    "FIXED": fixed,
    "TEXT": formatted,
    "VALUETOTEXT": value_text,
    "VALUE": numeric,
    "NUMBERVALUE": numeric,
    "ENCODEURL": lambda s: quote(s, safe=""),
    "DBCS": full_width,
    "JIS": full_width,
    "ASC": lambda s: unicodedata.normalize("NFKC", s),
    "CHAR": chr,
    "UNICHAR": chr,
    "CODE": lambda s: ord(s[0]),
    "UNICODE": lambda s: ord(s[0]),
    "CLEAN": lambda s: re.sub(r"[\x00-\x1f]", "", s),
    "TRIM": lambda s: re.sub(" +", " ", s.strip(" ")),
    "UPPER": lambda s: text(s).upper(),
    "LOWER": lambda s: text(s).lower(),
    "PROPER": lambda s: text(s).title(),
    "EXACT": lambda a, b: text(a) == text(b),
    "REPT": lambda s, n: s * int(n),
    "LEN": lambda s: len(text(s)),
    "LEFT": lambda s, n=1: text(s)[: int(n)],
    "RIGHT": lambda s, n=1: text(s)[-int(n) :] if n else "",
    "MID": lambda s, start, n: text(s)[start - 1 : start - 1 + n],
    "FIND": find,
    "SEARCH": lambda a, b, i=1: find(a.casefold(), b.casefold(), i),
    "REPLACE": lambda s, start, n, new: s[: start - 1] + new + s[start - 1 + n :],
    "SUBSTITUTE": substitute,
    "REGEXTEST": lambda s, p, case=0: bool(re.search(p, s, re.I if case else 0)),
    "REGEXEXTRACT": regexextract,
    "REGEXREPLACE": lambda s, p, new: re.sub(p, new, s),
    "TEXTSPLIT": split,
    "TEXTAFTER": lambda *a: portion(*a, after=True),
    "TEXTBEFORE": lambda *a: portion(*a, after=False),
    "HYPERLINK": lambda target, label=None: target if label is None else label,
}
for name in "LEN LEFT RIGHT MID FIND SEARCH REPLACE".split():
    SCALARS[name + "B"] = SCALARS[name]
