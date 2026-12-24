"""Convert validated Kite rows into the fields used by the local portfolio."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from .cli import Holdings, KiteError


@dataclass(frozen=True, repr=False)
class Position:
    instrument: str
    name: str
    kind: str
    units: Decimal
    average: Decimal | None
    price: Decimal | None
    nav_date: str | None
    exchange: str | None = None
    token: int | None = None
    close: Decimal | None = None


@dataclass(frozen=True, repr=False)
class Portfolio:
    positions: list[Position]
    warnings: list[str]


def number(value):
    if value is None:
        return None
    if type(value) not in (int, Decimal):
        raise KiteError("Invalid numeric field in holdings.")
    amount = Decimal(value)
    if not amount.is_finite() or amount < 0 or amount.adjusted() > 20 or amount.as_tuple().exponent < -24:
        raise KiteError("Invalid amount in holdings.")
    return amount


def nav_date(value):
    try:
        return date.fromisoformat(value).isoformat()
    except (ValueError, TypeError):
        return None


def daily_closes(candles, end, zone):
    by_day = {}
    for candle in candles:
        if not isinstance(candle, list) or len(candle) < 5:
            continue
        try:
            stamp = datetime.fromisoformat(candle[0])
            day = stamp.astimezone(zone).date() if stamp.tzinfo else stamp.date()
            close = number(candle[4])
        except (TypeError, ValueError, OverflowError, KiteError):
            continue
        if close and end - timedelta(days=89) <= day <= end:
            by_day[day.isoformat()] = close
    return sorted(by_day.items())


def normalise(data: Holdings) -> Portfolio:
    positions = []
    warnings = []
    active_funds = [row for row in data.funds if number(row["quantity"])]
    fund_ids = {r["tradingsymbol"].strip().upper() for r in active_funds}
    for row in data.listed:
        symbol = row["tradingsymbol"].strip()
        isin = row["isin"].strip().upper()
        mtf = row.get("mtf")
        if mtf is not None:
            if not isinstance(mtf, dict) or number(mtf.get("quantity")) is None:
                raise KiteError("Invalid MTF data.")
            if mtf["quantity"]:
                warnings.append(f"{symbol} · MTF units excluded.")
        parts = [number(row.get(k)) for k in ("quantity", "t1_quantity", "collateral_quantity")]
        if None in parts or any(n != n.to_integral_value() for n in parts):
            raise KiteError("Incomplete listed quantity breakdown.")
        units = sum(parts)
        if not units:
            continue
        if isin in fund_ids:
            warnings.append(f"{symbol} · Possible duplicate. Only mutual fund rows counted for this ISIN.")
            continue
        if type(row.get("discrepancy", False)) is not bool:
            raise KiteError("Invalid discrepancy flag.")
        average = number(row.get("average_price"))
        if row.get("discrepancy"):
            average = None
            warnings.append(f"{symbol} · Kite flagged a cost discrepancy.")
        exchange = row.get("exchange")
        token = row.get("instrument_token")
        positions.append(Position(isin, symbol, "Listed", units, average,
                                  number(row.get("last_price")), None,
                                  exchange.strip() if isinstance(exchange, str) else None,
                                  token if type(token) is int and 0 < token < 2**63 else None,
                                  number(row.get("close_price")) or None))

    for row in active_funds:
        units = Decimal(row["quantity"])
        name = row["fund"].strip()
        stamp = nav_date(row.get("last_price_date"))
        if stamp is None:
            warnings.append(f"{name} · NAV date unavailable.")
        positions.append(Position(row["tradingsymbol"].strip().upper(), name, "Mutual funds",
                                  units, number(row.get("average_price")),
                                  number(row.get("last_price")), stamp))
    for p in positions:
        if p.price is None:
            warnings.append(f"{p.name} · Latest price or NAV unavailable.")
        if p.average is None:
            warnings.append(f"{p.name} · Excluded from cost and gain.")
    return Portfolio(positions, list(dict.fromkeys(warnings)))
