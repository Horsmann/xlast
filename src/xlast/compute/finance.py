"""Annuities, cash flows, depreciation, and fixed-income calculations."""

from __future__ import annotations

import math
from collections.abc import Callable
from functools import partial

from .dates import days360, shift
from .dates import yearfrac as date_yearfrac
from .numeric import rounded
from .values import (
    NUM,
    Error,
    Numbers,
    WorksheetFunction,
    flat,
    require_number,
    strict_zip,
)


def yearfrac(start: float, end: float, basis: int) -> float:
    return require_number(date_yearfrac(start, end, basis))


def annuity(rate: float, n: float, due: float) -> float:
    return (
        n if rate == 0 else (1 + rate * due) * math.expm1(n * math.log1p(rate)) / rate
    )


def payment(rate: float, n: float, pv: float, fv: float = 0, due: float = 0) -> float:
    growth: float = (1 + rate) ** n
    return -(pv * growth + fv) / annuity(rate, n, due)


def future(rate: float, n: float, pmt: float, pv: float = 0, due: float = 0) -> float:
    growth: float = (1 + rate) ** n
    return -pv * growth - pmt * annuity(rate, n, due)


def periods(rate: float, pmt: float, pv: float, fv: float = 0, due: float = 0) -> float:
    if not rate:
        return -(pv + fv) / pmt
    payments = pmt * (1 + rate * due) / rate
    return math.log((payments - fv) / (payments + pv)) / math.log1p(rate)


def interest(
    rate: float, period: float, n: float, pv: float, fv: float = 0, due: float = 0
) -> float | Error:
    if not 1 <= period <= n:
        return NUM
    if period == 1 and due:
        return 0
    pmt = payment(rate, n, pv, fv, due)
    return rate * future(rate, period - 1, pmt, pv, due) / (1 + rate * due)


def principal(
    rate: float, period: float, n: float, pv: float, fv: float = 0, due: float = 0
) -> float:
    return payment(rate, n, pv, fv, due) - require_number(
        interest(rate, period, n, pv, fv, due)
    )


def cumulative(
    fn: Callable[[float, int, float, float, float, float], float | Error],
    rate: float,
    n: float,
    pv: float,
    start: int,
    end: int,
    due: float,
) -> float:
    return sum(
        require_number(fn(rate, k, n, pv, 0, due)) for k in range(start, end + 1)
    )


def solve(fn: Callable[[float], float], guess: float = 0.1) -> float | Error:
    """Newton iteration with a numerical derivative and a rate floor of -1."""
    rate = guess
    for _ in range(100):
        value = fn(rate)
        if abs(value) < 1e-11:
            return rate
        step = 1e-6 * max(1, abs(rate))
        slope = (fn(rate + step) - value) / step
        if not slope:
            return NUM
        new = rate - value / slope
        if abs(new - rate) < 1e-13:
            return new
        rate = new if new > -1 else (rate - 1) / 2
    return NUM


def npv(rate: float, *values: Numbers) -> float:
    return sum(v / (1 + rate) ** i for i, v in enumerate(flat(*values), 1))


def xnpv(rate: float, values: Numbers, dates: Numbers) -> float:
    times = list(flat(dates))
    total: float = sum(
        v / (1 + rate) ** ((t - times[0]) / 365)
        for v, t in strict_zip(flat(values), times)
    )
    return total


def irr(values: Numbers, guess: float = 0.1) -> float | Error:
    flows = list(flat(values))
    if not min(flows) < 0 < max(flows):
        return NUM
    return solve(lambda r: sum(v / (1 + r) ** k for k, v in enumerate(flows)), guess)


def mirr(values: Numbers, finance: float, reinvest: float) -> float:
    flows = list(flat(values))
    n = len(flows) - 1
    income = sum(max(0, v) * (1 + reinvest) ** (n - i) for i, v in enumerate(flows))
    cost = sum(max(0, -v) / (1 + finance) ** i for i, v in enumerate(flows))
    growth: float = (income / cost) ** (1 / n)
    return growth - 1


def declining(
    cost: float, salvage: float, life: float, period: int, month: int = 12
) -> float:
    rate = rounded(1 - (salvage / cost) ** (1 / life), 3)
    amount = cost * rate * month / 12
    for i in range(2, period + 1):
        cost -= amount
        amount = cost * rate * ((12 - month) / 12 if i > life else 1)
    return amount


def variable(
    cost: float,
    salvage: float,
    life: float,
    start: float,
    end: float,
    factor: float = 2,
    no_switch: bool = False,
) -> float | Error:
    if not 0 <= start <= end <= life:
        return NUM
    total: float = 0
    for i in range(math.ceil(end)):
        amount = min(cost - salvage, cost * factor / life)
        if not no_switch:
            amount = max(amount, (cost - salvage) / (life - i))
        total += amount * max(0, min(end, i + 1) - max(start, i))
        cost -= amount
    return total


def amortize(
    cost: float,
    purchase: float,
    first: float,
    salvage: float,
    period: int,
    rate: float,
    basis: int = 0,
    *,
    accelerated: bool = False,
) -> float:
    life = 1 / rate
    if accelerated:
        rate *= 2.5 if life > 6 else 2 if life >= 5 else 1.5 if life >= 3 else 1
    amount = cost * rate * yearfrac(purchase, first, basis)
    balance = cost
    for i in range(period + 1):
        if i:
            amount = (balance if accelerated else cost) * rate
        amount = min(amount, balance - salvage)
        if accelerated:
            amount = rounded(amount)
        balance -= amount
    return amount


def coupons(
    settlement: float, maturity: float, frequency: int, basis: int = 0
) -> tuple[float, float, float, int, int, int]:
    if frequency not in (1, 2, 4) or settlement >= maturity:
        raise ValueError("Invalid coupon schedule")
    months = 12 // frequency
    count = 1
    previous = shift(maturity, -months)
    while previous > settlement:
        count += 1
        previous = shift(maturity, -months * count)
    following = shift(maturity, -months * (count - 1))
    elapsed = (
        days360(previous, settlement, basis == 4)
        if basis in (0, 4)
        else settlement - previous
    )
    period = (
        following - previous if basis == 1 else (365 if basis == 3 else 360) / frequency
    )
    remaining = period - elapsed if basis in (0, 4) else following - settlement
    return elapsed, period, remaining, following, count, previous


def bond(
    settlement: float,
    maturity: float,
    rate: float,
    yld: float,
    redemption: float,
    frequency: int,
    basis: int = 0,
    *,
    duration: bool = False,
) -> float:
    accrued, period, left, _, count, _ = coupons(settlement, maturity, frequency, basis)
    payment = 100 * rate / frequency
    discount = 1 + yld / frequency
    if count == 1 and not duration:
        return (redemption + payment) / (
            1 + yld * left / period / frequency
        ) - payment * accrued / period
    price: float = 0
    weighted: float = 0
    for i in range(count):
        t = i + left / period
        cash = (payment + (redemption if i == count - 1 else 0)) / discount**t
        price += cash
        weighted += cash * t
    return (
        weighted / (frequency * price)
        if duration
        else price - payment * accrued / period
    )


def duration(s: float, m: float, r: float, y: float, f: int, b: int = 0) -> float:
    return bond(s, m, r, y, 100, f, b, duration=True)


def maturity_price(
    s: float, m: float, issue: float, rate: float, yld: float, basis: int = 0
) -> float:
    return 100 * (
        (1 + yearfrac(issue, m, basis) * rate) / (1 + yearfrac(s, m, basis) * yld)
        - yearfrac(issue, s, basis) * rate
    )


def maturity_yield(
    s: float, m: float, issue: float, rate: float, price: float, basis: int = 0
) -> float:
    return (
        (1 + yearfrac(issue, m, basis) * rate)
        / (price / 100 + yearfrac(issue, s, basis) * rate)
        - 1
    ) / yearfrac(s, m, basis)


def odd_last(
    s: float,
    m: float,
    last: float,
    rate: float,
    yld: float,
    redemption: float,
    frequency: int,
    basis: int = 0,
) -> float:
    accrued = 100 * rate * yearfrac(last, s, basis)
    final = redemption + 100 * rate * yearfrac(last, m, basis)
    return final / (1 + yld * yearfrac(s, m, basis)) - accrued


def odd_first(
    s: float,
    m: float,
    issue: float,
    first: float,
    rate: float,
    yld: float,
    redemption: float,
    frequency: int,
    basis: int = 0,
) -> float:
    periods = round(yearfrac(first, m, basis) * frequency)
    discount = 1 + yld / frequency
    delay = frequency * yearfrac(s, first, basis)
    value = 100 * rate * yearfrac(issue, first, basis) + redemption / discount**periods
    value += sum(100 * rate / frequency / discount**i for i in range(1, periods + 1))
    discount_factor: float = discount**delay
    return value / discount_factor - 100 * rate * yearfrac(issue, s, basis)


def dollar(value: float, fraction: float, *, decimal: bool) -> float:
    scale: float = 10 ** math.ceil(math.log10(fraction))
    whole = math.trunc(value)
    return whole + (value - whole) * (scale / fraction if decimal else fraction / scale)


SCALARS: dict[str, WorksheetFunction] = {
    "FV": future,
    "PMT": payment,
    "IPMT": interest,
    "PPMT": principal,
    "NPER": periods,
    "ISPMT": lambda r, k, n, pv: -pv * r * (1 - k / n),
    "CUMIPMT": partial(cumulative, interest),
    "CUMPRINC": partial(cumulative, principal),
    "PV": lambda r, n, pmt, fv=0, due=0: -(fv + pmt * annuity(r, n, due))
    / (1 + r) ** n,
    "RATE": lambda n, pmt, pv, fv=0, due=0, guess=0.1: solve(
        lambda r: future(r, n, pmt, pv, due) - fv, guess
    ),
    "RRI": lambda n, pv, fv: (fv / pv) ** (1 / n) - 1,
    "PDURATION": lambda r, pv, fv: math.log(fv / pv) / math.log1p(r),
    "EFFECT": lambda r, n: (1 + r / n) ** n - 1,
    "NOMINAL": lambda r, n: n * ((1 + r) ** (1 / n) - 1),
    "DOLLARDE": partial(dollar, decimal=True),
    "DOLLARFR": partial(dollar, decimal=False),
    "DB": declining,
    "DDB": lambda c, s, n, k, f=2: variable(c, s, n, k - 1, k, f, True),
    "VDB": variable,
    "SLN": lambda c, s, n: (c - s) / n,
    "SYD": lambda c, s, n, k: (c - s) * 2 * (n - k + 1) / (n * (n + 1)),
    "AMORDEGRC": partial(amortize, accelerated=True),
    "AMORLINC": amortize,
    "ACCRINT": lambda issue, first, s, r, par=1000, f=2, b=0, method=True: par
    * r
    * yearfrac(issue if method or s <= first else first, s, b),
    "ACCRINTM": lambda issue, s, r, par=1000, b=0: par * r * yearfrac(issue, s, b),
    "PRICE": bond,
    "YIELD": lambda s, m, r, p, v, f, b=0: solve(
        lambda y: bond(s, m, r, y, v, f, b) - p
    ),
    "DURATION": duration,
    "MDURATION": lambda s, m, r, y, f, b=0: duration(s, m, r, y, f, b) / (1 + y / f),
    "PRICEMAT": maturity_price,
    "YIELDMAT": maturity_yield,
    "ODDFPRICE": odd_first,
    "ODDFYIELD": lambda s, m, i, first, r, p, v, f, b=0: solve(
        lambda y: odd_first(s, m, i, first, r, y, v, f, b) - p
    ),
    "ODDLPRICE": odd_last,
    "ODDLYIELD": lambda s, m, last, r, p, v, f, b=0: solve(
        lambda y: odd_last(s, m, last, r, y, v, f, b) - p
    ),
    "DISC": lambda s, m, p, v, b=0: (1 - p / v) / yearfrac(s, m, b),
    "PRICEDISC": lambda s, m, d, v, b=0: v * (1 - d * yearfrac(s, m, b)),
    "INTRATE": lambda s, m, p, v, b=0: (v / p - 1) / yearfrac(s, m, b),
    "YIELDDISC": lambda s, m, p, v, b=0: (v / p - 1) / yearfrac(s, m, b),
    "RECEIVED": lambda s, m, p, d, b=0: p / (1 - d * yearfrac(s, m, b)),
    "TBILLEQ": lambda s, m, d: 365 * d / (360 - d * (m - s)),
    "TBILLPRICE": lambda s, m, d: 100 * (1 - d * (m - s) / 360),
    "TBILLYIELD": lambda s, m, p: (100 / p - 1) * 360 / (m - s),
}
for i, name in enumerate(
    "COUPDAYBS COUPDAYS COUPDAYSNC COUPNCD COUPNUM COUPPCD".split()
):
    SCALARS[name] = lambda *args, index=i: coupons(*args)[index]

FUNCTIONS: dict[str, WorksheetFunction] = {
    "NPV": npv,
    "XNPV": xnpv,
    "MIRR": mirr,
    "IRR": irr,
    "XIRR": lambda values, dates, guess=0.1: solve(
        lambda r: xnpv(r, values, dates), guess
    ),
    "FVSCHEDULE": lambda principal, rates: principal
    * math.prod(1 + r for r in flat(rates)),
}
