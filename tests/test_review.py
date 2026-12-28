import asyncio
from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal as D
import re
from unittest.mock import Mock

import httpx
import pytest

from kite_lens.analytics import overview
from kite_lens.cli import Holdings, Kite, KiteError
from kite_lens.normalise import daily_closes, normalise
from kite_lens.preferences import ALL, Preferences
from kite_lens.review import analyse, balances, movement, price_metrics
from kite_lens.session import Session
from kite_lens.storage import IST, Store
from kite_lens.web import create_app


def example():
    stock = dict(isin="IN1", tradingsymbol="Example", instrument_token=17, quantity=2,
                 t1_quantity=0, collateral_quantity=0, average_price=100, last_price=120,
                 close_price=115)
    fund = dict(tradingsymbol="MF1", fund="Fund", average_price=40, last_price=44,
                quantity=D("1.5"), last_price_date="2026-01-21")
    return Holdings("A", [stock], [fund, dict(fund, quantity=1, average_price=60)])


@pytest.fixture
def session(tmp_path):
    kite = Mock(spec=Kite)
    kite.account.return_value = "A"
    kite.holdings.return_value = example()
    return Session.start(kite, Store(tmp_path / "data.db"))


def test_folios_net_before_counting_and_impact():
    portfolio = normalise(example())
    stats = overview(portfolio)
    review = analyse(portfolio, stats)
    assert review["gross"] == 40 and review["drag"] == -10
    assert review["dependence"] == 1 and review["remainder"] == -10
    assert review["groups"] == [("Above cost", 1, 240), ("Below cost", 1, 110)]
    assert review["concentration"] == 1
    stock, fund = review["items"]
    assert stock.impact == D("0.125") and fund.impact == D("-0.03125")
    assert stock.impact + fund.impact == stats.change
    assert abs(stock.shift + fund.shift) < D("1e-26")
    assert review["close_total"] == 10 and review["covered"] == review["listed"] == 1


def test_breadth_shows_break_even_instrument():
    data = example()
    data.listed[0].update(last_price=100)
    portfolio = normalise(data)
    review = analyse(portfolio, overview(portfolio))
    assert review["groups"] == [("Above cost", 0, 0), ("Below cost", 1, 110), ("At cost", 1, 200)]
    assert review["drivers"]["below"] == D("0.5")


def test_missing_and_zero_cost():
    data = example()
    data.funds.clear()
    data.listed[0].update(average_price=0, close_price=None)
    p = normalise(data)
    result = analyse(p, overview(p))
    assert result["items"][0].impact is result["items"][0].shift is result["close_total"] is None
    data.listed[0].update(last_price=None)
    assert movement(p, normalise(data)) is None
    assert analyse(normalise(data), overview(normalise(data)))["items"] == []


def test_balance_bridge_and_gaps(session):
    before = example()
    before.listed[0].update(quantity=1, last_price=100)
    before.funds.clear()
    old, new = normalise(before), normalise(example())
    delta = movement(old, new)
    assert (delta["previous_value"], delta["current_value"]) == (100, 350)
    assert (delta["total"], delta["prices"], delta["quantities"]) == (250, 20, 230)
    reverse = movement(new, old)
    assert (reverse["total"], reverse["prices"], reverse["quantities"]) == (-250, -40, -210)
    then = datetime.now(IST) - timedelta(days=5)
    session.store.save("A", old, then)
    points = balances(session.store.history("A"))
    assert len(points) == 2 and points[0] == (then.date().isoformat(), 100, 100)
    assert points[-1][1:] == (350, 320)


def test_value_change_windows_end_on_latest_saved_ist_day(session):
    session.store.clear("A")
    latest = datetime(2026, 9, 30, 0, 5, tzinfo=IST)
    portfolio = normalise(example())
    for age in (0, 5, 30, 89, 91):
        session.store.save("A", portfolio, latest - timedelta(days=age))

    async def check():
        url = "http://127.0.0.1:8142"
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(url, session)),
                                     base_url=url) as client:
            for period, span, start in [("7", 5, "25 Sep"), ("30", 30, "31 Aug"), ("90", 89, "03 Jul")]:
                response = await client.get("/", params={"period": period})
                assert f"{span} calendar days" in response.text
                assert f"{start} 2026 to 30 Sep 2026 (IST)" in response.text
                assert ("No saved snapshot at the start" in response.text) == (period != "30")

            session.store.save("A", portfolio, latest + timedelta(days=8))
            assert "No earlier snapshot in the 7 days ending 08 Oct 2026" in (await client.get("/")).text

    asyncio.run(check())


def test_saved_settings_and_launch_without_holdings(session):
    prefs = Preferences("deep", ("drivers", "close"), "dark", True, False)
    session.store.configure("A", prefs)
    session.kite.reset_mock()
    resumed = Session.start(session.kite, Store(session.store.path))
    assert resumed.paused and resumed.view()[0] == session.view()[0]
    session.kite.account.assert_called_once()
    session.kite.holdings.assert_not_called()
    assert resumed.store.preferences("A") == prefs
    assert resumed.store.preferences("B") == Preferences()
    resumed.refresh()
    session.kite.holdings.assert_called_once()
    assert not resumed.paused


def candles():
    today = datetime.now(IST).date()
    return [[(today - timedelta(days=n)).isoformat(), 0, 0, 0, price]
            for n, price in [(90, 300), (89, 100), (15, 125), (12, 100), (4, 110),
                             (3, 0), (2, None), (-2, 200)]]


def test_drawdown_and_cache(session):
    with pytest.raises(KiteError):
        session.prices(17)
    session.store.configure("A", Preferences("deep", ALL))
    with pytest.raises(KiteError):
        session.prices(99)
    session.kite.candles.assert_not_called()
    session.kite.candles.return_value = candles()
    result = session.prices(17)
    assert result == daily_closes(candles(), datetime.now(IST).date(), IST)
    assert len(result) == 4 and price_metrics(result) == (D("0.1"), D("-0.2"))
    assert session.prices(17) == result
    session.kite.candles.assert_called_once()
    assert not session.store.prices("B", 17, result[0][0], datetime.now(IST).date().isoformat())


def test_short_history_is_not_cached(session):
    session.store.configure("A", Preferences("deep", ALL))
    session.kite.candles.return_value = [candles()[1], [], ["bad", 1, 2, 3, 4]]
    with pytest.raises(KiteError, match="Fewer"):
        session.prices(17)
    session.kite.candles.return_value = candles()
    assert len(session.prices(17)) == 4


def test_clear_and_failed_refresh_have_distinct_empty_state(session):
    async def check():
        url = "http://127.0.0.1:49152"
        app = create_app(url, session)
        session.clear()
        session.kite.holdings.side_effect = KiteError("Kite request failed.")
        session.refresh()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=url) as client:
            page = (await client.get("/")).text
            assert "No open holdings" not in page and "Stale balances" not in page
            assert "No saved snapshot" in page and "Kite request failed." in page
    asyncio.run(check())


def test_disabled_prices_do_not_reload_after_unrelated_sync_failure(session):
    async def check():
        url = "http://127.0.0.1:49152"
        app = create_app(url, session)
        session.error = "Kite timed out."
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=url) as client:
            page = (await client.get("/holdings")).text
            token = re.search('name="csrf" value="(.*?)"', page)[1]
            response = await client.post("/prices/17", data={"csrf": token}, headers={"Origin": url})
            assert response.json()["reload"] is False
            session.kite.candles.assert_not_called()
    asyncio.run(check())


def test_settings_privacy_and_clear(session):
    async def check():
        url = "http://127.0.0.1:49152"
        transport = httpx.ASGITransport(app=create_app(url, session))
        async with httpx.AsyncClient(transport=transport, base_url=url, headers={"Origin": url}) as client:
            page = (await client.get("/settings")).text
            csrf = re.search('name="csrf" value="(.*?)"', page)[1]
            form = {"csrf": csrf}
            assert (await client.post("/settings", data={"theme": "dark"})).status_code == 403
            assert (await client.post("/settings", data={**form, "theme": "bad"})).status_code == 400
            assert (await client.post("/prices/17", data=form)).json()["error"]
            session.kite.candles.assert_not_called()
            session.kite.candles.return_value = candles()
            saved = await client.post("/settings", data={**form, "theme": "dark", "preset": "deep",
                                      "hidden": "on", "section": ["prices", "balances", "impact"]})
            assert saved.status_code == 303
            assert session.store.preferences("A").sections == ("balances", "impact", "prices")
            overview_page = (await client.get("/")).text
            assert 'data-theme="dark"' in overview_page and "What drives" not in overview_page
            assert "₹" not in overview_page and "data-series" not in overview_page
            table = (await client.get("/holdings")).text
            assert "₹" not in table and "Portfolio impact" in table
            assert (await client.post("/prices/17", data=form)).json()["series"] == []
            assert (await client.post("/clear", data=form)).status_code == 400
            assert session.view()[0] is not None
            session.store.save("B", normalise(example()), datetime.now(IST))
            assert (await client.post("/clear", data={**form, "confirm": "yes"})).status_code == 303
            assert session.view()[0] is None and session.store.latest("B")
            assert session.store.preferences("A").hidden
            assert "No saved snapshot" in (await client.get("/settings")).text
            await client.post("/settings", data={**form, "reset": "yes"})
            assert session.store.preferences("A") == Preferences()

    asyncio.run(check())
