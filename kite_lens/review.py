"""Cross-instrument comparisons over covered positions and saved observations."""
from dataclasses import dataclass
from decimal import Decimal, localcontext

from .analytics import holdings, overview
from .risk import concentration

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


def _drivers(items, winners, gross, drag, stats):
    """Measure dependency on the highest rupee gains, removing their costs too."""
    excluded = winners[:3]
    other_cost = stats.cost - sum((i.cost for i in excluded), ZERO) if excluded else None
    other_gain = stats.gain - sum((i.gain for i in excluded), ZERO) if excluded else None
    # Include all ties at the threshold so the cost share cannot depend on input order.
    leaders = []
    gains = ZERO
    for item in winners:
        if gains >= gross * Decimal("0.8") and item.gain != leaders[-1].gain:
            break
        leaders.append(item)
        gains += item.gain
    capital = sum((i.cost for i in leaders), ZERO)
    return dict(excluded=excluded, other_cost=other_cost,
                other_return=other_gain / other_cost if other_cost else None,
                leaders=leaders, leader_gain=gains / gross if gross else None,
                leader_cost=capital / stats.cost if leaders and stats.cost else None,
                absorption=-drag / gross if gross else None,
                breadth=Decimal(len(winners)) / len(items) if items else None,
                below=Decimal(sum(i.gain < 0 for i in items)) / len(items) if items else None)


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
        items = sorted(grouped.values(), key=lambda i: (-abs(i.gain), i.instrument))
        for item in items:
            item.change = item.gain / item.cost if item.cost else None
            item.impact = item.gain / stats.cost if stats.cost else None
            item.weight = item.value / matched_value if matched_value else None
            if matched_value and stats.cost:
                item.shift = item.weight - item.cost / stats.cost
        winners = [i for i in items if i.gain > 0]
        losers = [i for i in items if i.gain < 0]
        at_cost = [i for i in items if not i.gain]
        breadth_groups = [("Above cost", winners), ("Below cost", losers)]
        if at_cost:
            breadth_groups.append(("At cost", at_cost))
        groups = [(name, len(group), sum((i.value for i in group), ZERO))
                  for name, group in breadth_groups]
        gross = sum((i.gain for i in winners), ZERO)
        drag = sum((i.gain for i in losers), ZERO)
        top = winners[0] if winners else None
        book = concentration(portfolio)
        shifted = max((i for i in items if i.shift), key=lambda i: abs(i.shift), default=None)
        return dict(items=items, groups=groups, gross=gross, drag=drag, shifted=shifted,
                    gain_share=gross / (gross - drag) if gross or drag else None,
                    top=top, bottom=losers[0] if losers else None,
                    dependence=top.gain / gross if top else None,
                    remainder=stats.gain - top.gain if top else None,
                    concentration=book["top_five"], book=book,
                    drivers=_drivers(items, winners, gross, drag, stats),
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
        previous_value = sum((value for _, value, _ in before.values()), ZERO)
        current_value = sum((value for _, value, _ in after.values()), ZERO)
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
        return dict(previous_value=previous_value, current_value=current_value,
                    prices=prices, quantities=quantities, total=current_value - previous_value,
                    changes=sorted(changes, key=lambda c: -abs(c[2])))


def price_metrics(points):
    peak = points[0][1]
    drawdown = ZERO
    for _, price in points:
        peak = max(peak, price)
        drawdown = min(drawdown, (price - peak) / peak)
    return (points[-1][1] - points[0][1]) / points[0][1], drawdown
