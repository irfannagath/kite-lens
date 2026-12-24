import asyncio
from datetime import datetime
from decimal import Decimal
import json
import re
import sqlite3
from unittest.mock import Mock

import httpx

from kite_lens.analytics import holdings, overview
from kite_lens.cli import Holdings, Kite, SessionRequired
from kite_lens.normalise import normalise
from kite_lens.session import Session
from kite_lens.storage import IST, Store
from kite_lens.web import create_app, ranked_rows, units


def example():
    return Holdings("TEST", [
        dict(isin="IN1", tradingsymbol="ABC", exchange="NSE", quantity=2, t1_quantity=0,
             collateral_quantity=0, average_price=100, last_price=120)
    ], [
        dict(tradingsymbol="MF1", fund="Fund", quantity=Decimal("1.5"), pnl=0,
             average_price=40, last_price=44, last_price_date="2026-01-22")
    ])


def test_rows_reconcile_with_overview():
    portfolio = normalise(example())
    stats = overview(portfolio)
    rows = holdings(portfolio, stats.value)
    listed, fund = rows
    assert listed.position.exchange == "NSE"
    assert fund.position.nav_date == "2026-01-22"
    assert listed.weight == Decimal(240) / 306
    assert fund.value == 66 and fund.cost == 60 and fund.gain == 6
    assert fund.change == Decimal("0.10")
    assert sum(r.gain for r in rows) == stats.gain == 46
    assert sum(r.value for r in rows) == stats.value == 306
    assert sum(r.cost for r in rows) == stats.cost == 260
    assert units(Decimal("1234567.00500")) == "12,34,567.005"


def test_separate_folios_missing_zero_and_loss():
    data = example()
    fund = data.funds[0]
    data.funds.extend([dict(fund, last_price=None), dict(fund, average_price=0),
                       dict(fund, last_price=0), dict(fund, last_price=Decimal("44.001"))])
    portfolio = normalise(data)
    rows = holdings(portfolio, overview(portfolio).value)
    assert len(rows) == 6
    assert rows[2].cost == 60 and rows[2].gain is rows[2].value is rows[2].weight is None
    assert rows[3].change is None and rows[3].gain == 66
    assert rows[4].change == -1 and rows[4].gain == -60 and rows[4].weight == 0
    ranks = [keys for _, keys in ranked_rows(rows)]
    assert ranks[2][4] is None
    assert ranks[1][4] == ranks[3][4] < ranks[5][4]


def test_older_snapshot_without_exchange(tmp_path):
    store = Store(tmp_path / "db")
    store.save("TEST", normalise(example()), datetime.now(IST))
    with sqlite3.connect(store.path) as db:
        payload = json.loads(db.execute("SELECT portfolio FROM snapshots").fetchone()[0])
        for position in payload["positions"]:
            position.pop("exchange")
        db.execute("UPDATE snapshots SET portfolio=?", (json.dumps(payload),))
    assert store.latest("TEST").portfolio.positions[0].exchange is None


def test_holdings_page(tmp_path):
    async def check():
        kite = Mock(spec=Kite)
        kite.account.return_value = "TEST"
        kite.holdings.return_value = example()
        session = Session.start(kite, Store(tmp_path / "db"))
        url = "http://127.0.0.1:49152"
        app = create_app(url, session)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=url) as client:
            page = (await client.get("/holdings")).text
            for text in ("₹240.00", "₹200.00", "NSE", "78.43%", "+₹6.00", "+10.00%", "2026-01-22"):
                assert text in page
            hidden = (await client.get("/holdings?hidden=1")).text
            assert "₹" not in hidden and "240.00" not in hidden and "78.43%" in hidden
            assert 'href="/?hidden=1"' in hidden
            kite.holdings.assert_called_once()
            kite.candles.assert_not_called()
            assert (await client.post("/holdings/refresh")).status_code == 403
            kite.holdings.side_effect = SessionRequired("Restart Kite Lens.")
            token = re.search('name="csrf" value="(.*?)"', hidden)[1]
            result = await client.post("/holdings/refresh?hidden=1", data={"csrf": token},
                                       headers={"Origin": url})
            assert result.headers["location"] == "/holdings?hidden=1"
            stale = (await client.get(result.headers["location"])).text
            assert "Stale balances" in stale and "₹" not in stale and " IST" in stale
            kite.holdings.side_effect = None
            kite.holdings.return_value = Holdings("TEST", [], [])
            session.refresh()
            assert "No open holdings" in (await client.get("/holdings")).text

    asyncio.run(check())
