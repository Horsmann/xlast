"""Excel serial dates and calendar calculations."""

from __future__ import annotations

import calendar
from datetime import date, time, timedelta

from .values import NUM, VALUE, Error, Numbers, WorksheetFunction, flat

EPOCH = date(1899, 12, 30)


def serial(day: date) -> int:
    return (day - EPOCH).days - int(day < date(1900, 3, 1))


def day(value: float) -> date:
    return EPOCH + timedelta(days=int(value) + (value < 60))


def date_number(y: float, m: float, d: float) -> int:
    y = int(y) + (1900 if y < 1900 else 0)
    years, month = divmod(int(m) - 1, 12)
    return serial(date(y + years, month + 1, 1)) + int(d) - 1


def shift(value: float, months: float, last: bool = False) -> int:
    start = day(value)
    years, month = divmod(start.month - 1 + int(months), 12)
    year = start.year + years
    end = calendar.monthrange(year, month + 1)[1]
    return serial(date(year, month + 1, end if last else min(start.day, end)))


def datedif(start: float, end: float, unit: str) -> float | Error:
    if start > end:
        return NUM
    a, b = day(start), day(end)
    months = (b.year - a.year) * 12 + b.month - a.month - (b.day < a.day)
    unit = unit.upper()
    if unit == "Y":
        return months // 12
    if unit == "M":
        return months
    if unit == "D":
        return end - start
    if unit == "YM":
        return months % 12
    if unit == "MD":
        return end - shift(start, months)
    if unit == "YD":
        return end - shift(start, months // 12 * 12)
    return VALUE


def days360(start: float, end: float, european: bool = False) -> int:
    a, b = day(start), day(end)
    first, last = min(a.day, 30), b.day
    if not european and a.month == 2 and (a + timedelta(days=1)).month == 3:
        first = 30
    if european or first == 30:
        last = min(last, 30)
    return (b.year - a.year) * 360 + (b.month - a.month) * 30 + last - first


def yearfrac(start: float, end: float, basis: int = 0) -> float | Error:
    start, end = sorted((start, end))
    if basis in (0, 4):
        return days360(start, end, basis == 4) / 360
    if basis in (2, 3):
        return (end - start) / (360 if basis == 2 else 365)
    if basis != 1:
        return NUM
    first, last = day(start), day(end)
    if (last.year, last.month, last.day) <= (first.year + 1, first.month, first.day):
        leap = any(
            calendar.isleap(y) and first <= date(y, 2, 29) <= last
            for y in range(first.year, last.year + 1)
        )
        days: float = (
            366
            if leap or (first.year == last.year and calendar.isleap(first.year))
            else 365
        )
    else:
        days = (date(last.year + 1, 1, 1) - date(first.year, 1, 1)).days / (
            last.year - first.year + 1
        )
    return (last - first).days / days


def workdays(
    start: float,
    end: float,
    weekend: int | str = 1,
    holidays: Numbers | None = None,
    *,
    advance: bool = False,
) -> float | Error:
    if isinstance(weekend, str):
        if len(weekend) != 7 or set(weekend) - set("01"):
            return VALUE
        off = {i for i, c in enumerate(weekend) if c == "1"}
    elif 1 <= weekend <= 7:
        off = {(weekend + 4) % 7, (weekend + 5) % 7}
    elif 11 <= weekend <= 17:
        off = {(weekend - 12) % 7}
    else:
        return NUM
    blocked = set(flat(holidays)) if holidays is not None else set()

    def working(x: float) -> bool:
        return day(x).weekday() not in off and x not in blocked

    if advance:
        if len(off) == 7:
            return VALUE
        remaining = abs(int(end))
        while remaining:
            start += 1 if end > 0 else -1
            remaining -= working(start)
        return start
    lo, hi = sorted((int(start), int(end)))
    return sum(working(x) for x in range(lo, hi + 1)) * (1 if end >= start else -1)


def weekday(x: float, mode: int = 1) -> int | Error:
    if mode == 3:
        return day(x).weekday()
    first = {1: 6, 2: 0, **{i: i - 11 for i in range(11, 18)}}.get(mode)
    return VALUE if first is None else (day(x).weekday() - first) % 7 + 1


def weeknum(x: float, mode: int = 1) -> int | Error:
    d = day(x)
    if mode == 21:
        return d.isocalendar().week
    first = date(d.year, 1, 1)
    offset = weekday(serial(first), mode)
    if isinstance(offset, Error):
        return offset
    return ((d - first).days + offset - 1) // 7 + 1


def timevalue(value: str) -> float:
    t = time.fromisoformat(value)
    return (t.hour * 3600 + t.minute * 60 + t.second) / 86400


def address(
    row: float, col: float, mode: int = 1, a1: bool = True, sheet: str | None = None
) -> str:
    from .references import column_name

    prefix = ""
    if sheet:
        prefix = (
            sheet if sheet.isalnum() else "'" + sheet.replace("'", "''") + "'"
        ) + "!"
    r, c = str(int(row)), str(int(col))
    if not a1:
        return (
            prefix
            + "R"
            + (r if mode in (1, 2) else f"[{r}]")
            + "C"
            + (c if mode in (1, 3) else f"[{c}]")
        )
    return (
        prefix
        + ("$" if mode in (1, 3) else "")
        + column_name(int(col))
        + ("$" if mode in (1, 2) else "")
        + r
    )


SCALARS: dict[str, WorksheetFunction] = {
    "ADDRESS": address,
    "DATE": date_number,
    "DATEVALUE": lambda s: serial(date.fromisoformat(s)),
    "DAYS": lambda end, start: end - start,
    "DATEDIF": datedif,
    "DAYS360": days360,
    "YEARFRAC": yearfrac,
    "DAY": lambda x: 29 if int(x) == 60 else day(x).day,
    "MONTH": lambda x: day(x).month,
    "YEAR": lambda x: day(x).year,
    "EDATE": shift,
    "EOMONTH": lambda x, n: shift(x, n, True),
    "ISOWEEKNUM": lambda x: weeknum(x, 21),
    "WEEKDAY": weekday,
    "WEEKNUM": weeknum,
    "TIME": lambda h, m, s: ((h * 3600 + m * 60 + s) % 86400) / 86400,
    "TIMEVALUE": timevalue,
    "HOUR": lambda x: round(x * 86400) // 3600 % 24,
    "MINUTE": lambda x: round(x * 86400) // 60 % 60,
    "SECOND": lambda x: round(x * 86400) % 60,
}
FUNCTIONS: dict[str, WorksheetFunction] = {
    "NETWORKDAYS": lambda a, b, h=None: workdays(a, b, 1, h),
    "NETWORKDAYS.INTL": workdays,
    "WORKDAY": lambda a, b, h=None: workdays(a, b, 1, h, advance=True),
    "WORKDAY.INTL": lambda *args: workdays(*args, advance=True),
}
