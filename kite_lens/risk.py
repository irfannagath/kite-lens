"""Concentration and current-weight risk estimates from observed daily closes."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal, localcontext
from itertools import pairwise

from .normalise import Portfolio

ZERO = Decimal(0)
ONE = Decimal(1)
MIN_RETURNS = 20


@dataclass(frozen=True, repr=False)
class Exposure:
    instrument: str
    name: str
    kind: str
    value: Decimal | None
    weight: Decimal | None
    token: int | None
    exclusion: str | None


def concentration(portfolio: Portfolio):
    """Combine priced rows by instrument before squaring the weights."""
    with localcontext() as ctx:
        ctx.prec = 100
        grouped = defaultdict(list)
        for p in portfolio.positions:
            grouped[p.instrument].append(p)
        token_counts = Counter(token for rows in grouped.values() for token in {p.token for p in rows} if token)
        amounts = {key: sum((p.units * p.price for p in rows if p.price is not None), ZERO)
                   for key, rows in grouped.items()}
        total = sum(amounts.values(), ZERO)
        exposures = []
        for key, rows in grouped.items():
            first = rows[0]
            tokens = {p.token for p in rows}
            reason = None
            if first.kind != "Listed":
                reason = "Mutual fund"
            elif any(p.price is None for p in rows):
                reason = "Missing current price"
            elif not amounts[key]:
                reason = "Zero current value"
            elif len(tokens) != 1 or not first.token or token_counts[first.token] != 1:
                reason = "Missing or shared Kite identifier"
            amount = amounts[key] if any(p.price is not None for p in rows) else None
            exposures.append(Exposure(key, first.name, first.kind, amount,
                                      amount / total if amount is not None and total else None,
                                      first.token, reason))
        exposures.sort(key=lambda e: (e.value is None, -(e.value or ZERO), e.name, e.instrument))
        squares = sum((v * v for v in amounts.values()), ZERO)
        top_value = sum((e.value for e in exposures[:5] if e.value is not None), ZERO)
        return dict(exposures=exposures, total=total,
                    effective=total * total / squares if squares else None,
                    largest=exposures[0].weight if total else None,
                    top_five=top_value / total if total else None,
                    eligible=[e for e in exposures if not e.exclusion])


def _center(values):
    # Subtract the first observation before averaging to keep flat series exactly flat.
    offsets = [v - values[0] for v in values]
    mean = sum(offsets, ZERO) / len(values)
    return [v - mean for v in offsets]


def _cov(a, b):
    return sum((x * y for x, y in zip(a, b)), ZERO) / (len(a) - 1)


def _estimate(instruments, returns):
    total = sum((e.value for e in instruments), ZERO)
    weights = [e.value / total for e in instruments]
    centered = [_center(series) for series in returns]
    deviations = [_cov(x, x).sqrt() for x in centered]
    downside = [(sum((min(r, ZERO) ** 2 for r in series), ZERO) / len(series)).sqrt()
                for series in returns]
    # This is a covariance projection at current weights, independent of ownership dates.
    combined = [sum((e.value * r for e, r in zip(instruments, obs)), ZERO) / total
                for obs in zip(*centered)]
    variance = _cov(combined, combined)
    volatility = variance.sqrt()
    standalone = sum((w * sd for w, sd in zip(weights, deviations)), ZERO)
    # Near cancellation makes relative contributions numerically unstable.
    stable = volatility > standalone * Decimal("1e-12")
    risks = []
    for e, w, sd, down, x in zip(instruments, weights, deviations, downside, centered):
        share = w * _cov(x, combined) / variance if stable else None
        risks.append(dict(asset=e, weight=w, volatility=sd, downside=down, share=share,
                          contribution=share * volatility if share is not None else None))
    matrix = [[None] * len(instruments) for _ in instruments]
    strongest = weakest = None
    for i, x in enumerate(centered):
        if not deviations[i]:
            continue
        matrix[i][i] = ONE
        for j in range(i):
            if not deviations[j]:
                continue
            corr = _cov(x, centered[j]) / (deviations[i] * deviations[j])
            matrix[i][j] = matrix[j][i] = max(-ONE, min(ONE, corr))
            pair = (matrix[i][j], instruments[j].name, instruments[i].name)
            if strongest is None or pair[0] > strongest[0]:
                strongest = pair
            if weakest is None or pair[0] < weakest[0]:
                weakest = pair
    return dict(rows=risks, matrix=matrix, volatility=volatility, standalone=standalone,
                strongest=strongest, weakest=weakest,
                ordered=sorted(risks, key=lambda r: -(r["share"] or ZERO)),
                main=max(risks, key=lambda r: r["share"]) if stable else None,
                most_down=max(risks, key=lambda r: r["downside"]) if any(downside) else None,
                benefit=max(ZERO, ONE - volatility / standalone)
                        if standalone and len(instruments) >= 2 else None)


def history_risk(book, histories, today):
    """Use identical adjacent endpoints across instruments. Never fill missing closes."""
    with localcontext() as ctx:
        ctx.prec = 60
        included, excluded, missing = [], [], []
        prices = []
        for asset in book["eligible"]:
            series = histories.get(asset.token, [])
            if not series:
                missing.append(asset.token)
                continue
            valid = {day: price for day, price in series if day < today and price > 0}
            if len(valid) <= MIN_RETURNS:
                excluded.append((asset.name, len(valid)))
                continue
            included.append(asset)
            prices.append(valid)
        dates = sorted(set().union(*prices))
        intervals = [(a, b) for a, b in pairwise(dates)
                     if all(a in series and b in series for series in prices)]
        result = dict(missing=missing, excluded=excluded, included=included,
                      observations=len(intervals), minimum=MIN_RETURNS, model=None,
                      coverage=sum((e.weight for e in included), ZERO))
        if len(intervals) >= MIN_RETURNS:
            returns = [[(series[b] - series[a]) / series[a] for a, b in intervals]
                       for series in prices]
            result.update(first=intervals[0][0], last=intervals[-1][1], model=_estimate(included, returns))
        return result
