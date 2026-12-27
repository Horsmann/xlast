"""Excel serial dates and calendar calculations."""

import calendar
from datetime import date, time, timedelta

from .values import NUM, VALUE, flat

EPOCH = date(1899, 12, 30)


def serial(day):
    return (day - EPOCH).days - int(day < date(1900, 3, 1))


def day(value):
    return EPOCH + timedelta(days=int(value) + (value < 60))


def date_number(y, m, d):
    y = int(y) + (1900 if y < 1900 else 0)
    years, month = divmod(int(m) - 1, 12)
    return serial(date(y + years, month + 1, 1)) + int(d) - 1


def shift(value, months, last=False):
    start = day(value)
    years, month = divmod(start.month - 1 + int(months), 12)
    year = start.year + years
    end = calendar.monthrange(year, month + 1)[1]
    return serial(date(year, month + 1, end if last else min(start.day, end)))


def datedif(start, end, unit):
    if start > end:
        return NUM
    a, b = day(start), day(end)
    months = (b.year - a.year) * 12 + b.month - a.month - (b.day < a.day)
    match unit.upper():
        case "Y":
            return months // 12
        case "M":
            return months
        case "D":
            return end - start
        case "YM":
            return months % 12
        case "MD":
            return end - shift(start, months)
        case "YD":
            return end - shift(start, months // 12 * 12)
    return VALUE


def days360(start, end, european=False):
    a, b = day(start), day(end)
    first, last = min(a.day, 30), b.day
    if not european and a.month == 2 and (a + timedelta(days=1)).month == 3:
        first = 30
    if european or first == 30:
        last = min(last, 30)
    return (b.year - a.year) * 360 + (b.month - a.month) * 30 + last - first


def yearfrac(start, end, basis=0):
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
        days = (
            366
            if leap or (first.year == last.year and calendar.isleap(first.year))
            else 365
        )
    else:
        days = (date(last.year + 1, 1, 1) - date(first.year, 1, 1)).days / (
            last.year - first.year + 1
        )
    return (last - first).days / days


def workdays(start, end, weekend=1, holidays=None, *, advance=False):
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
    blocked = set(flat(holidays))

    def working(x):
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


def weekday(x, mode=1):
    if mode == 3:
        return day(x).weekday()
    first = {1: 6, 2: 0, **{i: i - 11 for i in range(11, 18)}}.get(mode)
    return VALUE if first is None else (day(x).weekday() - first) % 7 + 1


def weeknum(x, mode=1):
    d = day(x)
    if mode == 21:
        return d.isocalendar().week
    first = date(d.year, 1, 1)
    return ((d - first).days + weekday(serial(first), mode) - 1) // 7 + 1


def timevalue(value):
    t = time.fromisoformat(value)
    return (t.hour * 3600 + t.minute * 60 + t.second) / 86400


def address(row, col, mode=1, a1=True, sheet=None):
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


SCALARS = {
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
FUNCTIONS = {
    "NETWORKDAYS": lambda a, b, h=None: workdays(a, b, 1, h),
    "NETWORKDAYS.INTL": workdays,
    "WORKDAY": lambda a, b, h=None: workdays(a, b, 1, h, advance=True),
    "WORKDAY.INTL": lambda *args: workdays(*args, advance=True),
}
