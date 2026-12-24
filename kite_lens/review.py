"""Cross-instrument comparisons over covered positions and saved observations."""
from dataclasses import dataclass
from decimal import Decimal, localcontext

from .analytics import holdings, overview

ZERO = Decimal(0)


@dataclass
class Instrument:
    name: str
    instrument: str
    kind: str
    value: Decimal = ZERO
    cost: Decimal = ZERO
    gain: Decimal = ZERO
    count: int = 0
    impact: Decimal | None = None
    shift: Decimal | None = None
    weight: Decimal | None = None
    change: Decimal | None = None
    token: int | None = None


def analyse(portfolio, stats):
    with localcontext() as ctx:
        ctx.prec = 100
        grouped = {}
        matched_value = ZERO
        close_total = ZERO
        listed = covered = 0
        for row in holdings(portfolio, stats.value):
            p = row.position
            if p.kind == "Listed":
                listed += 1
                if row.close_delta is not None:
                    covered += 1
                    close_total += row.close_delta
            if row.gain is None:
                continue
            item = grouped.setdefault(p.instrument, Instrument(p.name, p.instrument, p.kind))
            if not item.count:
                item.token = p.token
            elif item.token != p.token:
                item.token = None
            item.value += row.value
            item.cost += row.cost
            item.gain += row.gain
            item.count += 1
            matched_value += row.value
        items = sorted(grouped.values(), key=lambda i: -abs(i.gain))
        for item in items:
            item.change = item.gain / item.cost if item.cost else None
            item.impact = item.gain / stats.cost if stats.cost else None
            item.weight = item.value / matched_value if matched_value else None
            if matched_value and stats.cost:
                item.shift = item.weight - item.cost / stats.cost
        winners = [i for i in items if i.gain > 0]
        losers = [i for i in items if i.gain < 0]
        flat = [i for i in items if not i.gain]
        groups = [(name, len(group), sum((i.value for i in group), ZERO))
                  for name, group in (("Above cost", winners), ("Below cost", losers), ("Flat", flat))]
        gross = sum((i.gain for i in winners), ZERO)
        drag = sum((i.gain for i in losers), ZERO)
        top = winners[0] if winners else None
        top5 = sum((s.value for s in stats.ranking[:5]), ZERO)
        shifted = max((i for i in items if i.shift), key=lambda i: abs(i.shift), default=None)
        return dict(items=items, groups=groups, gross=gross, drag=drag, shifted=shifted,
                    gain_share=gross / (gross - drag) if gross or drag else None,
                    top=top, bottom=losers[0] if losers else None,
                    dependence=top.gain / gross if top else None,
                    remainder=stats.gain - top.gain if top else None,
                    concentration=top5 / stats.value if stats.value else None,
                    close_total=close_total if covered else None, listed=listed, covered=covered)


def balances(snapshots):
    result = []
    for snapshot in snapshots:
        stats = overview(snapshot.portfolio)
        result.append((snapshot.checked.date().isoformat(),
                       stats.value if stats.priced == stats.total else None,
                       stats.cost if stats.matched == stats.total else None))
    return result


def _positions(portfolio):
    totals = {}
    for p in portfolio.positions:
        if p.price is None:
            return None
        units, value, _ = totals.get(p.instrument, (ZERO, ZERO, None))
        totals[p.instrument] = units + p.units, value + p.units * p.price, p.name
    return totals


def movement(previous, current):
    """Reprice previous quantities first, then value quantity differences at latest prices."""
    with localcontext() as ctx:
        ctx.prec = 100
        before, after = _positions(previous), _positions(current)
        if before is None or after is None:
            return None
        prices = quantities = ZERO
        changes = []
        for key in sorted(before.keys() | after.keys()):
            old_units, old_value, old_name = before.get(key, (ZERO, ZERO, None))
            units, value, name = after.get(key, (ZERO, ZERO, None))
            delta = value - old_value
            market = value * old_units / units - old_value if units and old_units else ZERO
            prices += market
            quantities += delta - market
            state = ("Added" if not old_units else "Removed" if not units else
                     "Units increased" if units > old_units else
                     "Units decreased" if units < old_units else "Price only")
            if delta or units != old_units:
                changes.append((name or old_name, state, delta))
        return dict(prices=prices, quantities=quantities, total=prices + quantities,
                    changes=sorted(changes, key=lambda c: -abs(c[2])))


def price_metrics(points):
    peak = points[0][1]
    drawdown = ZERO
    for _, price in points:
        peak = max(peak, price)
        drawdown = min(drawdown, (price - peak) / peak)
    return (points[-1][1] - points[0][1]) / points[0][1], drawdown
