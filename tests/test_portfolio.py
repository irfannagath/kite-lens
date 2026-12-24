import asyncio
from datetime import datetime, timezone
from decimal import Decimal as D
import re
import sqlite3
from unittest.mock import Mock

import httpx
import pytest

from kite_lens.analytics import overview
from kite_lens.cli import Holdings, Kite, KiteError, SessionRequired
from kite_lens.normalise import normalise
from kite_lens.session import Session
from kite_lens.storage import Store
from kite_lens.web import create_app, money

STOCK = dict(isin="IN1", tradingsymbol="ABC", quantity=2, t1_quantity=0, collateral_quantity=0,
             average_price=100, last_price=120)
FUND = dict(tradingsymbol="MF1", fund="Example Fund", quantity=D("1.5"),
            average_price=40, last_price=44, pledged_quantity=1, pnl=0)


def sample():
    return Holdings("TEST", [STOCK.copy()], [FUND.copy()])


def test_zero_unit_fund_does_not_replace_listed_holding():
    data = sample()
    data.funds[0].update(tradingsymbol="in1", quantity=0)
    portfolio = normalise(data)
    assert overview(portfolio).value == 240
    assert not portfolio.warnings
    data.funds.append(dict(FUND, tradingsymbol="IN1"))
    assert overview(normalise(data)).value == 66


def test_portfolio():
    stats = overview(normalise(sample()))
    assert (stats.cost, stats.value, stats.gain) == (260, 306, 46)
    assert stats.change == D(46) / 260
    assert stats.allocation[0].weight == D(240) / 306
    assert stats.allocation[1].value == 66
    assert money(D("1234567.885")) == "₹12,34,567.89"
    assert money(D("-456")) == "−₹456.00"


def test_quantities_and_overlap():
    data = sample()
    data.listed[0].update(t1_quantity=1, collateral_quantity=3, mtf={"quantity": 7})
    portfolio = normalise(data)
    assert portfolio.positions[0].units == 6
    assert "MTF" in portfolio.warnings[0]
    data.listed[0]["isin"] = "mf1"
    portfolio = normalise(data)
    assert any("duplicate" in w for w in portfolio.warnings)
    assert overview(portfolio).value == 66


def test_folios_and_ranking():
    data = sample()
    data.funds.append(dict(FUND, folio="another", quantity=D("5.01")))
    data.listed.extend(dict(STOCK, isin=str(i), tradingsymbol=str(i), quantity=1, last_price=i)
                       for i in range(1, 6))
    stats = overview(normalise(data))
    assert stats.instruments == 7
    assert len(stats.ranking) == 6
    assert stats.ranking[0].value == D("286.44")
    assert stats.ranking[-1].name == "Others"
    assert stats.ranking[-1].value == 3
    assert sum(r.value for r in stats.ranking) == stats.value


def test_partial_totals_and_zero():
    data = sample()
    data.listed[0]["discrepancy"] = True
    portfolio = normalise(data)
    assert any("NAV date" in w for w in portfolio.warnings)
    stats = overview(portfolio)
    assert (stats.value, stats.cost, stats.gain, stats.matched) == (306, 60, 6, 1)
    data.funds[0].pop("last_price")
    stats = overview(normalise(data))
    assert stats.value == 240 and stats.cost is stats.gain is stats.allocation[1].value is None
    data.listed[0].pop("last_price")
    assert overview(normalise(data)).value is None
    data.listed[0].update(last_price=0, average_price=0, discrepancy=False)
    stats = overview(normalise(data))
    assert stats.value == stats.cost == stats.gain == 0
    assert stats.change is stats.allocation[0].weight is None


def test_ist_upsert_and_isolation(tmp_path):
    store = Store(tmp_path / "test.db")
    data = sample()
    for day, minute, price in [(1, 29, 100), (1, 30, 120), (1, 31, 130), (4, 30, 140)]:
        data.listed[0]["last_price"] = price
        store.save("TEST", normalise(data), datetime(2026, 1, day, 18, minute, tzinfo=timezone.utc))
    assert store.latest("OTHER") is None
    assert store.latest("TEST").portfolio == normalise(data)
    with sqlite3.connect(store.path) as db:
        days = db.execute("SELECT day, checked FROM snapshots ORDER BY day").fetchall()
    assert [day for day, _ in days] == ["2026-01-01", "2026-01-02", "2026-01-05"]
    assert "00:01:" in days[1][1]


def test_bad_sync_retains_snapshot(tmp_path):
    store = Store(tmp_path / "test.db")
    kite = Mock(spec=Kite)
    kite.account.return_value = "TEST"
    kite.holdings.return_value = sample()
    session = Session.start(kite, store)
    before, _ = session.view()
    kite.holdings.return_value = Holdings("TEST", [dict(STOCK, t1_quantity=None)], [])
    session.refresh()
    assert session.error and session.view()[0] == before
    kite.holdings.return_value = Holdings("OTHER", [], [])
    session.refresh()
    assert session.view()[0] is None and "Account changed" in session.error
    assert store.latest("TEST") == before and store.latest("OTHER") is None
    kite.holdings.side_effect = KiteError("Kite request failed.")
    kite.account.return_value = "OTHER"
    with pytest.raises(KiteError):
        Session.start(kite, store)
    kite.account.return_value = "TEST"
    assert Session.start(kite, store).view() == (before, "Kite request failed.")


def test_render_and_refresh(tmp_path):
    async def check():
        kite = Mock(spec=Kite)
        kite.account.return_value = "TEST"
        kite.holdings.return_value = sample()
        session = Session.start(kite, Store(tmp_path / "test.db"))
        url = "http://127.0.0.1:49152"
        app = create_app(url, session)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=url) as client:
            page = (await client.get("/")).text
            assert all(s in page for s in ("₹306.00", "₹260.00", "+₹46.00", "+17.69%", "78.43%"))
            hidden = (await client.get("/?hidden=1")).text
            assert "₹" not in hidden and "306.00" not in hidden and "NAV date" in hidden
            kite.holdings.assert_called_once()
            kite.candles.assert_not_called()
            token = re.search('name="csrf" value="(.*?)"', page)[1]
            kite.holdings.side_effect = SessionRequired("Reconnect by restarting Kite Lens.")
            result = await client.post("/refresh", data={"csrf": token}, headers={"Origin": url})
            assert result.status_code == 303
            stale = (await client.get("/")).text
            assert "Stale balances" in stale and "Reconnect" in stale and "₹306.00" in stale
            kite.login.assert_not_called()
            kite.holdings.side_effect = None
            kite.holdings.return_value = Holdings("TEST", [], [])
            session.refresh()
            assert "No open holdings" in (await client.get("/")).text
            assert session.error is None

    asyncio.run(check())
