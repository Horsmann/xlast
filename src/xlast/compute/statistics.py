"""Descriptive statistics, single-variable regression and forecasting."""

from __future__ import annotations

import math
import statistics as stats
import sys
from bisect import bisect_left
from collections.abc import Callable, Sequence
from functools import partial
from typing import NamedTuple

from .values import (
    NA,
    NUM,
    OMITTED,
    VALUE,
    Array,
    Error,
    Grid,
    Numbers,
    Omitted,
    WorksheetFunction,
    column,
    elementwise,
    flat,
    grid,
    strict_zip,
)


def rank(
    x: float, data: Numbers, order: int = 0, average: bool = False
) -> float | Error:
    values = sorted(flat(data), reverse=not order)
    if x not in values:
        return NA
    return values.index(x) + 1 + ((values.count(x) - 1) / 2 if average else 0)


def percentrank(
    data: Numbers, x: float, significance: int = 3, *, exclusive: bool = False
) -> float | Error:
    values = sorted(flat(data))
    if not values[0] <= x <= values[-1]:
        return NA
    i = bisect_left(values, x)
    position = (
        i
        if values[i] == x
        else i - 1 + (x - values[i - 1]) / (values[i] - values[i - 1])
    )
    fraction = (position + exclusive) / (len(values) - 1 + 2 * exclusive)
    scale: float = 10**significance
    return math.trunc(fraction * scale) / scale


def frequency(data: Numbers, bins: Numbers) -> Grid[int]:
    limits = sorted(flat(bins))
    counts = [0] * (len(limits) + 1)
    for x in flat(data):
        counts[bisect_left(limits, x)] += 1
    return column(counts)


def probability(
    x: Numbers, p: Numbers, lower: float, upper: float | None = None
) -> float | Error:
    if upper is None:
        upper = lower
    pairs = list(strict_zip(flat(x), flat(p)))
    if not math.isclose(sum(weight for _, weight in pairs), 1) or any(
        not 0 <= w <= 1 for _, w in pairs
    ):
        return NUM
    return sum(weight for value, weight in pairs if lower <= value <= upper)


class _Regression(NamedTuple):
    slope: float
    intercept: float


def _paired_sums(
    x: Sequence[float], y: Sequence[float], center: bool = True
) -> tuple[float, float, float, float, float]:
    """Compute sums of products for statistics missing on older Python versions."""
    if len(x) != len(y) or len(x) < 2:
        raise ValueError("Expected at least two paired observations")
    mean_x = stats.fmean(x) if center else 0.0
    mean_y = stats.fmean(y) if center else 0.0
    xx = math.fsum((a - mean_x) ** 2 for a in x)
    yy = math.fsum((b - mean_y) ** 2 for b in y)
    xy = math.fsum((a - mean_x) * (b - mean_y) for a, b in zip(x, y))
    return mean_x, mean_y, xx, yy, xy


def regression(
    y: Numbers,
    x: Numbers | Omitted | None = None,
    const: bool = True,
    log: bool = False,
) -> _Regression:
    values = list(flat(y))
    if log:
        values = list(map(math.log, values))
    times = range(1, len(values) + 1) if x is None or x is OMITTED else list(flat(x))
    if sys.version_info >= (3, 11):
        return _Regression(
            *stats.linear_regression(times, values, proportional=not const)
        )
    mean_x, mean_y, xx, _, xy = _paired_sums(times, values, center=const)
    if not xx:
        raise ValueError("Cannot fit a slope without variation in x")
    slope = xy / xx
    return _Regression(slope, mean_y - slope * mean_x)


def trend(
    y: Numbers,
    x: Numbers | Omitted | None = None,
    new: Numbers | Omitted | None = None,
    const: bool = True,
    *,
    log: bool = False,
) -> Array[float | Error]:
    slope, intercept = regression(y, x, const, log)
    if new is None or new is OMITTED:
        new = x
        if new is None or new is OMITTED:
            times = range(1, len(list(flat(y))) + 1)
            new = [list(times)] if len(grid(y)) == 1 else column(times)

    def predict(t: float) -> float:
        result = slope * t + intercept
        return math.exp(result) if log else result

    return elementwise(predict, new)


def steyx(y: Numbers, x: Numbers) -> float:
    slope, intercept = regression(y, x)
    errors = [v - (slope * t + intercept) for v, t in strict_zip(flat(y), flat(x))]
    return math.sqrt(sum(e * e for e in errors) / (len(errors) - 2))


def covariance(x: Numbers, y: Numbers, population: bool = False) -> float:
    a, b = list(flat(x)), list(flat(y))
    if sys.version_info >= (3, 10):
        return stats.covariance(a, b) * ((len(a) - 1) / len(a) if population else 1)
    _, _, _, _, xy = _paired_sums(a, b)
    return xy / (len(a) if population else len(a) - 1)


def correlation(x: Numbers, y: Numbers) -> float:
    a, b = list(flat(x)), list(flat(y))
    if sys.version_info >= (3, 10):
        return stats.correlation(a, b)
    _, _, xx, yy, xy = _paired_sums(a, b)
    if not xx or not yy:
        raise ValueError("Cannot correlate constant values")
    return xy / (math.sqrt(xx) * math.sqrt(yy))


def seasonality(values: Numbers, timeline: Numbers) -> int:
    data = [y for _, y in sorted(strict_zip(flat(timeline), flat(values)))]
    # A repeating pattern in first differences survives a linear trend.
    diffs = [b - a for a, b in zip(data, data[1:])]
    if not diffs or not stats.pvariance(diffs):
        return 0
    for lag in range(2, len(data) // 2 + 1):
        error = stats.mean((a - b) ** 2 for a, b in zip(diffs, diffs[lag:]))
        if error < 0.25 * stats.pvariance(diffs):
            return lag
    return 0


def smoothing(
    values: Numbers, timeline: Numbers, period: int
) -> tuple[Callable[[float], float], list[float]]:
    """Fit additive level, trend and seasonal components on a regular timeline."""
    pairs = sorted(strict_zip(flat(timeline), flat(values)))
    times: tuple[float, ...]
    data: tuple[float, ...]
    times, data = zip(*pairs)
    step = times[1] - times[0]
    if step <= 0 or any(b - a != step for a, b in zip(times, times[1:])):
        raise ValueError("Expected regular observations")
    if period == 1:
        period = seasonality(values, timeline)
    if period < 0 or period * 2 > len(data):
        raise ValueError("Insufficient seasonal observations")
    start = period or 1
    trend = (
        (stats.mean(data[period : 2 * period]) - stats.mean(data[:period])) / period
        if period
        else data[1] - data[0]
    )
    level = stats.mean(data[:start]) + trend * (start - 1) / 2
    offsets = [x - level + trend * (start - 1 - i) for i, x in enumerate(data[:start])]
    best = None
    for alpha in (0.2, 0.5, 0.8):
        for beta in (0.1, 0.5, 0.9):
            for gamma in ((0.1, 0.5, 0.9) if period else (0,)):
                base, slope, season = level, trend, offsets.copy()
                errors = []
                for i in range(start, len(data)):
                    j = i % start
                    error = data[i] - base - slope - season[j]
                    errors.append(error)
                    base += slope + alpha * error
                    slope += beta * alpha * error
                    season[j] += gamma * (1 - alpha) * error
                mse = stats.mean(e * e for e in errors)
                if best is None or mse < best[0]:
                    best = mse, base, slope, season, alpha, beta, gamma, errors
    assert best is not None
    mse, base, slope, season, alpha, beta, gamma, errors = best
    mae = stats.mean(map(abs, errors))
    baseline = stats.mean(abs(b - a) for a, b in zip(data, data[1:]))
    smape = stats.mean(
        2 * abs(e) / (abs(y) + abs(y - e)) if e else 0
        for e, y in zip(errors, data[start:])
    )
    metrics = [
        alpha,
        beta,
        gamma,
        mae / baseline if baseline else 0,
        smape,
        mae,
        math.sqrt(mse),
        step,
    ]

    def forecast(target: float) -> float:
        horizon = (target - times[-1]) / step
        return base + slope * horizon + season[(len(data) - 1 + round(horizon)) % start]

    return forecast, metrics


def confidence(
    target: float,
    values: Numbers,
    timeline: Numbers,
    level: float = 0.95,
    period: int = 1,
) -> float:
    _, metrics = smoothing(values, timeline, period)
    horizon = (target - max(flat(timeline))) / metrics[-1]
    return (
        stats.NormalDist().inv_cdf((1 + level) / 2)
        * metrics[6]
        * math.sqrt(max(1, horizon))
    )


FUNCTIONS: dict[str, WorksheetFunction] = {
    "RANK": rank,
    "RANK.EQ": rank,
    "RANK.AVG": partial(rank, average=True),
    "PERCENTRANK": percentrank,
    "PERCENTRANK.INC": percentrank,
    "PERCENTRANK.EXC": lambda *args: percentrank(*args, exclusive=True),
    "FREQUENCY": frequency,
    "PROB": probability,
    "CORREL": correlation,
    "PEARSON": correlation,
    "COVAR": lambda a, b: covariance(a, b, True),
    "COVARIANCE.P": lambda a, b: covariance(a, b, True),
    "COVARIANCE.S": covariance,
    "RSQ": lambda x, y: correlation(x, y) ** 2,
    "SLOPE": lambda y, x: regression(y, x).slope,
    "INTERCEPT": lambda y, x: regression(y, x).intercept,
    "STEYX": steyx,
    "FORECAST": lambda t, y, x: trend(y, x, t),
    "FORECAST.LINEAR": lambda t, y, x: trend(y, x, t),
    "LINEST": lambda y, x=None, const=True: [list(regression(y, x, const))],
    "LOGEST": lambda y, x=None, const=True: [
        list(map(math.exp, regression(y, x, const, True)))
    ],
    "TREND": trend,
    "GROWTH": lambda *args: trend(*args, log=True),
    "FORECAST.ETS.SEASONALITY": seasonality,
    "FORECAST.ETS": lambda t, y, x, period=1: smoothing(y, x, period)[0](t),
    "FORECAST.ETS.CONFINT": confidence,
    "FORECAST.ETS.STAT": lambda y, x, k, period=1: (
        smoothing(y, x, period)[1][k - 1] if 1 <= k <= 8 else VALUE
    ),
}
