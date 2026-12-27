"""Probability distributions and hypothesis tests using standard-library math."""

from __future__ import annotations

import math
import statistics as stats
from collections.abc import Callable

from .values import (
    NUM,
    Error,
    Numbers,
    WorksheetFunction,
    flat,
    grid,
    require_number,
    strict_zip,
)

normal = stats.NormalDist()


def quantile(
    cdf: Callable[[float], float], p: float, upper: float | None = None
) -> float:
    if not 0 < p < 1:
        raise ValueError("Probability outside (0,1)")
    lo = 0.0
    hi = upper or 1.0
    if upper is None:
        for _ in range(128):
            if cdf(hi) >= p:
                break
            hi *= 2
        else:
            raise ValueError("Unbounded quantile")
    for _ in range(100):
        mid = (lo + hi) / 2
        if cdf(mid) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def beta_density(x: float, a: float, b: float) -> float:
    if not 0 <= x <= 1 or min(a, b) <= 0:
        raise ValueError("Invalid beta parameters")
    density: float = (
        math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b))
        * x ** (a - 1)
        * (1 - x) ** (b - 1)
    )
    return density


def beta(x: float, a: float, b: float) -> float:
    """Regularized incomplete beta via the continued fraction on its smaller tail."""
    if not 0 <= x <= 1 or min(a, b) <= 0:
        raise ValueError("Invalid beta parameters")
    if x == 0 or x == 1:
        return x
    if x > (a + 1) / (a + b + 2):
        return 1 - beta(1 - x, b, a)
    scale = (
        math.exp(
            math.lgamma(a + b)
            - math.lgamma(a)
            - math.lgamma(b)
            + a * math.log(x)
            + b * math.log1p(-x)
        )
        / a
    )
    c: float = 1
    d = 1 / (1 - (a + b) * x / (a + 1))
    result = d
    for m in range(1, 501):
        k = a + 2 * m
        for coefficient in (
            m * (b - m) * x / ((k - 1) * k),
            -(a + m) * (a + b + m) * x / (k * (k + 1)),
        ):
            d = 1 / (1 + coefficient * d)
            c = 1 + coefficient / c
            delta = c * d
            result *= delta
        if abs(delta - 1) < 1e-14:
            return scale * result
    raise ValueError("Beta fraction did not converge")


def beta_dist(
    x: float, a: float, b: float, cumulative: bool = True, lo: float = 0, hi: float = 1
) -> float:
    z = (x - lo) / (hi - lo)
    return beta(z, a, b) if cumulative else beta_density(z, a, b) / (hi - lo)


def beta_inv(p: float, a: float, b: float, lo: float = 0, hi: float = 1) -> float:
    return lo + (hi - lo) * quantile(lambda z: beta(z, a, b), p, 1)


def gamma_dist(x: float, a: float, scale: float, cumulative: bool) -> float | Error:
    if x < 0 or a <= 0 or scale <= 0:
        return NUM
    z = x / scale
    if not cumulative:
        density: float = z ** (a - 1) * math.exp(-z) / math.gamma(a) / scale
        return density
    if z == 0:
        return 0
    factor = math.exp(a * math.log(z) - z - math.lgamma(a))
    if z < a + 1:
        term = total = 1 / a
        for i in range(1, 10000):
            term *= z / (a + i)
            total += term
            if term < 1e-15 * total:
                return total * factor
    else:
        # Continued fraction for the complementary gamma probability.
        b = z + 1 - a
        c = 1e300
        d = result = 1 / b
        for i in range(1, 10000):
            b += 2
            an = i * (a - i)
            d = 1 / (b + an * d)
            c = b + an / c
            result *= d * c
            if abs(d * c - 1) < 1e-14:
                return 1 - result * factor
    return NUM


def gamma_inv(p: float, a: float, scale: float) -> float:
    return quantile(lambda x: require_number(gamma_dist(x, a, scale, True)), p)


def t_dist(x: float, df: float, cumulative: bool = True) -> float:
    if not cumulative:
        density: float = (
            math.exp(math.lgamma((df + 1) / 2) - math.lgamma(df / 2))
            / math.sqrt(df * math.pi)
            * (1 + x * x / df) ** (-(df + 1) / 2)
        )
        return density
    tail = beta(df / (df + x * x), df / 2, 0.5) / 2
    return tail if x < 0 else 1 - tail


def t_inv(p: float, df: float) -> float:
    if p == 0.5:
        return 0
    if p < 0.5:
        return -t_inv(1 - p, df)
    return quantile(lambda x: t_dist(x, df), p)


def f_dist(x: float, a: float, b: float, cumulative: bool = True) -> float:
    z = a * x / (a * x + b)
    return (
        beta(z, a / 2, b / 2)
        if cumulative
        else beta_density(z, a / 2, b / 2) * a * b / (a * x + b) ** 2
    )


def f_inv(p: float, a: float, b: float) -> float:
    return quantile(lambda x: f_dist(x, a, b), p)


def normal_dist(x: float, mean: float, sd: float, cumulative: bool = True) -> float:
    dist = stats.NormalDist(mean, sd)
    return dist.cdf(x) if cumulative else dist.pdf(x)


def binomial(k: int, n: int, p: float, cumulative: bool) -> float | Error:
    if not 0 <= k <= n or not 0 <= p <= 1:
        return NUM
    if cumulative:
        return 1 if k == n else beta(1 - p, n - k, k + 1)
    return math.comb(n, k) * p**k * (1 - p) ** (n - k)


def binomial_inv(n: int, p: float, alpha: float) -> int | Error:
    if not 0 <= alpha <= 1 or not 0 <= p <= 1:
        return NUM
    lo, hi = 0, int(n)
    while lo < hi:
        mid = (lo + hi) // 2
        if require_number(binomial(mid, n, p, True)) < alpha:
            lo = mid + 1
        else:
            hi = mid
    return lo


def hypergeom(
    k: int, draws: int, successes: int, total: int, cumulative: bool = False
) -> float:
    return sum(
        math.comb(successes, i) * math.comb(total - successes, draws - i)
        for i in range(0 if cumulative else k, k + 1)
    ) / math.comb(total, draws)


def poisson(k: int, mean: float, cumulative: bool) -> float:
    if cumulative:
        return 1 - require_number(gamma_dist(mean, k + 1, 1, True))
    return math.exp(-mean) * mean**k / math.factorial(k)


def weibull(x: float, a: float, b: float, cumulative: bool) -> float:
    tail = math.exp(-((x / b) ** a))
    return 1 - tail if cumulative else a / b * (x / b) ** (a - 1) * tail


def chi_test(observed: Numbers, expected: Numbers) -> float:
    rows = grid(observed)
    r, c = len(rows), len(rows[0])
    df = (r - 1) * (c - 1) or max(r, c) - 1
    statistic = sum(
        (x - y) ** 2 / y for x, y in strict_zip(flat(observed), flat(expected))
    )
    return 1 - require_number(gamma_dist(statistic, df / 2, 2, True))


def f_test(a: Numbers, b: Numbers) -> float:
    x, y = list(flat(a)), list(flat(b))
    p = f_dist(stats.variance(x) / stats.variance(y), len(x) - 1, len(y) - 1)
    return 2 * min(p, 1 - p)


def t_test(a: Numbers, b: Numbers, tails: int, kind: int) -> float | Error:
    x, y = list(flat(a)), list(flat(b))
    n, m = len(x), len(y)
    if kind == 1:
        diffs = [v - w for v, w in strict_zip(x, y)]
        df: float = n - 1
        se = stats.stdev(diffs) / math.sqrt(n)
    elif kind == 2:
        df = n + m - 2
        se = math.sqrt(
            ((n - 1) * stats.variance(x) + (m - 1) * stats.variance(y))
            / df
            * (1 / n + 1 / m)
        )
    elif kind == 3:
        u, v = stats.variance(x) / n, stats.variance(y) / m
        df = (u + v) ** 2 / (u * u / (n - 1) + v * v / (m - 1))
        se = math.sqrt(u + v)
    else:
        return NUM
    return tails * t_dist(-abs(stats.mean(x) - stats.mean(y)) / se, df)


def z_test(data: Numbers, x: float, sigma: float | None = None) -> float:
    values = list(flat(data))
    return normal.cdf(
        (x - stats.mean(values))
        * math.sqrt(len(values))
        / (stats.stdev(values) if sigma is None else sigma)
    )


SCALARS: dict[str, WorksheetFunction] = {
    "BETA.DIST": beta_dist,
    "BETADIST": lambda x, a, b, lo=0, hi=1: beta_dist(x, a, b, True, lo, hi),
    "BETA.INV": beta_inv,
    "BINOM.DIST": binomial,
    "BINOM.INV": binomial_inv,
    "BINOM.DIST.RANGE": lambda n, p, k, end=None: sum(
        require_number(binomial(i, n, p, False))
        for i in range(k, (end if end is not None else k) + 1)
    ),
    "NEGBINOM.DIST": lambda k, r, p, c=False: (
        beta(p, r, k + 1) if c else math.comb(k + r - 1, k) * p**r * (1 - p) ** k
    ),
    "HYPGEOM.DIST": hypergeom,
    "POISSON.DIST": poisson,
    "WEIBULL.DIST": weibull,
    "EXPON.DIST": lambda x, rate, c: (
        1 - math.exp(-rate * x) if c else rate * math.exp(-rate * x)
    ),
    "GAMMA.DIST": gamma_dist,
    "GAMMA.INV": gamma_inv,
    "CHISQ.DIST": lambda x, d, c: gamma_dist(x, d / 2, 2, c),
    "CHISQ.DIST.RT": lambda x, d: 1 - require_number(gamma_dist(x, d / 2, 2, True)),
    "CHISQ.INV": lambda p, d: gamma_inv(p, d / 2, 2),
    "CHISQ.INV.RT": lambda p, d: gamma_inv(1 - p, d / 2, 2),
    "F.DIST": f_dist,
    "F.DIST.RT": lambda x, a, b: 1 - f_dist(x, a, b),
    "F.INV": f_inv,
    "F.INV.RT": lambda p, a, b: f_inv(1 - p, a, b),
    "T.DIST": t_dist,
    "T.DIST.RT": lambda x, d: t_dist(-x, d),
    "T.DIST.2T": lambda x, d: 2 * t_dist(-x, d),
    "TDIST": lambda x, d, t: t * t_dist(-x, d),
    "T.INV": t_inv,
    "T.INV.2T": lambda p, d: t_inv(1 - p / 2, d),
    "CONFIDENCE.NORM": lambda a, sd, n: normal.inv_cdf(1 - a / 2) * sd / math.sqrt(n),
    "CONFIDENCE.T": lambda a, sd, n: t_inv(1 - a / 2, n - 1) * sd / math.sqrt(n),
    "NORM.DIST": normal_dist,
    "NORM.INV": lambda p, m, s: stats.NormalDist(m, s).inv_cdf(p),
    "NORM.S.DIST": lambda x, c=True: normal_dist(x, 0, 1, c),
    "NORM.S.INV": normal.inv_cdf,
    "GAUSS": lambda x: normal.cdf(x) - 0.5,
    "PHI": normal.pdf,
    "STANDARDIZE": lambda x, m, s: (x - m) / s,
    "LOGNORM.DIST": lambda x, m, s, c=True: normal_dist(math.log(x), m, s, c)
    / (1 if c else x),
    "LOGNORM.INV": lambda p, m, s: math.exp(stats.NormalDist(m, s).inv_cdf(p)),
}
FUNCTIONS: dict[str, WorksheetFunction] = {
    "F.TEST": f_test,
    "CHISQ.TEST": chi_test,
    "T.TEST": t_test,
    "Z.TEST": z_test,
}
for old, new in {
    "BETAINV": "BETA.INV",
    "BINOMDIST": "BINOM.DIST",
    "GAMMADIST": "GAMMA.DIST",
    "GAMMAINV": "GAMMA.INV",
    "HYPGEOMDIST": "HYPGEOM.DIST",
    "NEGBINOMDIST": "NEGBINOM.DIST",
    "POISSON": "POISSON.DIST",
    "NORMDIST": "NORM.DIST",
    "NORMINV": "NORM.INV",
    "NORMSDIST": "NORM.S.DIST",
    "NORMSINV": "NORM.S.INV",
    "LOGNORMDIST": "LOGNORM.DIST",
    "EXPONDIST": "EXPON.DIST",
    "CHIDIST": "CHISQ.DIST.RT",
    "CHIINV": "CHISQ.INV.RT",
    "FDIST": "F.DIST.RT",
    "FINV": "F.INV.RT",
    "TINV": "T.INV.2T",
    "LOGINV": "LOGNORM.INV",
    "CRITBINOM": "BINOM.INV",
    "CONFIDENCE": "CONFIDENCE.NORM",
    "WEIBULL": "WEIBULL.DIST",
}.items():
    SCALARS[old] = SCALARS[new]

FUNCTIONS.update(
    {"CHITEST": chi_test, "FTEST": f_test, "TTEST": t_test, "ZTEST": z_test}
)
