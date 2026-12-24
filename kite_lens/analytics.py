"""Decimal calculations over unrounded positions."""
from dataclasses import dataclass
from decimal import Decimal, localcontext

from .normalise import Portfolio, Position


@dataclass(frozen=True, repr=False)
class Holding:
    position: Position
    cost: Decimal | None
    value: Decimal | None
    weight: Decimal | None
    gain: Decimal | None
    change: Decimal | None
    close_delta: Decimal | None = None


def holdings(portfolio: Portfolio, covered_value: Decimal | None) -> list[Holding]:
    """Keep folios separate. Filtering never changes the portfolio denominator."""
    results = []
    for p in portfolio.positions:
        with localcontext() as ctx:
            ctx.prec = 100
            cost = p.units * p.average if p.average is not None else None
            value = p.units * p.price if p.price is not None else None
            gain = value - cost if value is not None and cost is not None else None
            delta = value - p.close * p.units if value is not None and p.close else None
            ctx.prec = 28
            weight = value / covered_value if covered_value and value is not None else None
            change = gain / cost if cost and gain is not None else None
            results.append(Holding(p, cost, value, weight, gain, change, delta))
    return results


@dataclass(frozen=True)
class Slice:
    name: str
    value: Decimal | None
    weight: Decimal | None


@dataclass(frozen=True)
class Overview:
    value: Decimal | None
    cost: Decimal | None
    gain: Decimal | None
    change: Decimal | None
    total: int
    priced: int
    matched: int
    instruments: int
    allocation: list[Slice]
    ranking: list[Slice]


def overview(portfolio: Portfolio) -> Overview:
    with localcontext() as ctx:
        ctx.prec = 100
        rows = portfolio.positions
        priced = [p for p in rows if p.price is not None]
        matched = [p for p in priced if p.average is not None]
        value = sum((p.units * p.price for p in priced), Decimal(0)) if priced or not rows else None
        cost = gain = None
        if matched or not rows:
            cost = sum((p.units * p.average for p in matched), Decimal(0))
            gain = sum((p.units * p.price for p in matched), Decimal(0)) - cost

        def share(name, amount):
            with localcontext() as ratio:
                ratio.prec = 28
                return Slice(name, amount, amount / value if value and amount is not None else None)

        allocation = []
        for kind in ("Listed", "Mutual funds"):
            amounts = [p.units * p.price for p in priced if p.kind == kind]
            amount = sum(amounts, Decimal(0)) if amounts or not any(p.kind == kind for p in rows) else None
            allocation.append(share(kind, amount))

        names, values = {}, {}
        for p in priced:
            names.setdefault(p.instrument, p.name)
            values[p.instrument] = values.get(p.instrument, Decimal(0)) + p.units * p.price
        keys = sorted(values, key=lambda k: (-values[k], names[k]))
        ranking = [share(names[k], values[k]) for k in keys[:5]]
        if len(keys) > 5:
            ranking.append(share("Others", sum(values[k] for k in keys[5:])))
        # Keep ratios at the standard Decimal precision for consumers.
        ctx.prec = 28
        return Overview(value, cost, gain, gain / cost if cost else None,
                        len(rows), len(priced), len(matched), len(keys), allocation, ranking)
