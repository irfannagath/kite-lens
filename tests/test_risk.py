"""Synthetic fixtures and independent checks of concentration and covariance estimates."""
import asyncio
from datetime import date, datetime, timedelta
from decimal import Decimal as D, localcontext
import math
from random import Random
import re
import statistics
from unittest.mock import Mock

import httpx
import pytest

from kite_lens.analytics import overview
from kite_lens.cli import AccountChanged, Holdings, Kite, KiteError, SessionRequired
from kite_lens.normalise import normalise
from kite_lens.review import analyse
from kite_lens.risk import concentration, history_risk
from kite_lens.session import Session
from kite_lens.storage import IST, Store
from kite_lens.web import correlation_cells, correlation_label, create_app


TODAY = date(2026, 5, 1)


def test_matrix_and_pair_labels_round_consistently():
    matrix = [[D(1), D(".125"), None], [D(".125"), D(1), None], [None, None, None]]
    assert correlation_cells({"model": {"matrix": matrix}}) == [[100], [13, 100], [None, None, None]]
    assert correlation_label(D(".125")) == "+0.13"
    assert correlation_label(D("-.125")) == "-0.13"
    assert correlation_label(D("-.001")) == "0.00"


def listed(i, price=100, cost=100, **extra):
    result = dict(isin=f"IN{i}", tradingsymbol=f"Stock {i}", instrument_token=i, quantity=1,
                  t1_quantity=0, collateral_quantity=0, average_price=cost, last_price=price)
    result.update(extra)
    return result


def portfolio(*stocks, funds=None):
    return normalise(Holdings("TEST", list(stocks), funds or []))


def drivers(p):
    return analyse(p, overview(p))["drivers"]


def series(prices, end=TODAY):
    return [((end - timedelta(days=len(prices) - i)).isoformat(), D(v)) for i, v in enumerate(prices)]


def risk(values, prices):
    p = portfolio(*(listed(i, v) for i, v in enumerate(values, 1)))
    return history_risk(concentration(p), dict(enumerate(prices, 1)), TODAY.isoformat())


def test_dependency_removes_cost_and_gains():
    p = portfolio(listed(1, 200), listed(2, 130), listed(3, 110), listed(4, 105),
                  listed(5, 50), listed(6, 100), listed(7, None))
    d = drivers(p)
    assert [item.gain for item in d["excluded"]] == [100, 30, 10]
    assert d["other_cost"] == 300 and d["other_return"] == D("-0.15")
    assert abs(d["breadth"] * 6 - 4) < D("1e-24")
    assert len(d["leaders"]) == 2
    assert abs(d["leader_cost"] * 3 - 1) < D("1e-25")
    assert abs(d["leader_gain"] * 145 - 130) < D("1e-24")
    assert abs(d["absorption"] * 145 - 50) < D("1e-24")


def test_cutoff_ties_and_loss_over_100_percent():
    p = portfolio(listed(1, 170), listed(2, 110), listed(3, 210, 200), listed(4, 110),
                  listed(5, 20, 200))
    d = drivers(p)
    assert len(d["leaders"]) == 4
    assert d["leader_gain"] == 1 and d["absorption"] == D("1.8")
    assert d["below"] == D("0.2")
    assert [a.instrument for a in d["excluded"]] == ["IN1", "IN2", "IN3"]


def test_zero_denominators_and_no_winners():
    p = portfolio(listed(1, 0), listed(2, 100))
    d = drivers(p)
    assert d["other_return"] is d["leader_gain"] is d["absorption"] is None
    assert d["breadth"] == 0
    d = drivers(portfolio(listed(1, 10, 0)))
    assert d["other_return"] is d["leader_cost"] is None
    assert d["leader_gain"] == 1
    assert drivers(portfolio())["breadth"] is None
    assert concentration(portfolio(listed(1, 0)))["effective"] is None


def test_folios_are_combined_before_squaring_and_netting():
    funds = [dict(fund="Fund", tradingsymbol="MF", quantity=1, last_price=25, average_price=c)
             for c in (10, 45)]
    p = portfolio(listed(1, 50, 40), funds=funds)
    book = concentration(p)
    assert book["effective"] == 2 and book["largest"] == D(".5")
    assert book["top_five"] == 1 and len(book["eligible"]) == 1
    d = drivers(p)
    assert d["breadth"] == D(".5") and d["absorption"] == D(".5")
    assert d["other_return"] < 0
    assert concentration(portfolio(listed(1, 90), listed(2, 10)))["effective"].quantize(D(".01")) == D("1.22")


def test_top_five_and_tokens():
    p = portfolio(*(listed(i) for i in range(1, 11)), listed(11, None), listed(12, 0))
    book = concentration(p)
    assert book["top_five"] == D("0.5")
    assert book["effective"] == 10 and len(book["eligible"]) == 10
    p = portfolio(listed(1), listed(2, instrument_token=1), listed(3, instrument_token=None))
    assert concentration(p)["eligible"] == []
    assert concentration(portfolio(listed(1), listed(1, instrument_token=5)))["eligible"] == []


def test_partial_concentration_keeps_missing_distinct_from_zero():
    p = portfolio(listed(1, 100), listed(2, None), listed(3, 0))
    book = analyse(p, overview(p))["book"]
    assert book["top_five"] == book["effective"] == 1
    assert [e.weight for e in book["exposures"]] == [1, 0, None]


def alternating(sign=1, n=20):
    prices = [D(100)]
    with localcontext() as ctx:
        # Exact synthetic prices for the ideal positive and negative correlation cases.
        ctx.prec = 2 * n + 10
        for i in range(n):
            prices.append(prices[-1] * (1 + D("0.01") * sign * (-1) ** i))
    return series(prices)


def test_roundoff_near_perfect_hedge_does_not_create_huge_risk_shares():
    a, b = alternating(), alternating(-1)
    b[-1] = (b[-1][0], b[-1][1] + D("1e-18"))
    model = risk([50, 50], [a, b])["model"]
    assert model["volatility"] > 0
    assert all(r["share"] is None for r in model["rows"])


def test_perfect_correlation_and_downside():
    a = alternating()
    result = risk([75, 25], [a, a])
    assert result["observations"] == 20
    model = result["model"]
    assert model["matrix"] == [[1, 1], [1, 1]]
    assert model["benefit"] == 0
    assert abs(model["rows"][0]["share"] - D(".75")) < D("1e-24")
    assert abs(model["rows"][1]["downside"] ** 2 - D("0.00005")) < D("1e-25")


def test_perfect_offset_and_negative_contributions():
    a, b = alternating(), alternating(-1)
    model = risk([50, 50], [a, b])["model"]
    assert model["matrix"][0][1] == -1
    assert model["benefit"] == 1 and model["volatility"] == 0
    assert all(r["share"] is r["contribution"] is None for r in model["rows"])
    model = risk([75, 25], [a, b])["model"]
    assert model["rows"][0]["share"] == D("1.5")
    assert model["rows"][1]["share"] == D("-0.5")
    assert abs(model["benefit"] - D(".5")) < D("1e-24")


def test_flat_and_single_instrument():
    flat = series([100] * 25)
    model = risk([10, 20], [flat, flat])["model"]
    assert model["matrix"] == [[None, None], [None, None]]
    assert model["benefit"] is None and model["volatility"] == 0
    assert model["most_down"] is None
    model = risk([10], [alternating()])["model"]
    assert model["benefit"] is None and model["rows"][0]["share"] == 1


def test_short_missing_partial_and_disjoint_histories():
    full = alternating()
    short = full[1:] + [(TODAY.isoformat(), D(1234))]
    result = risk([50, 25, 25], [full, short, []])
    assert result["excluded"] == [("Stock 2", 20)] and result["missing"] == [3]
    assert result["coverage"] == D(".5") and result["model"]["rows"][0]["weight"] == 1
    far = series(range(100, 125), TODAY - timedelta(days=35))
    result = risk([40, 60], [full, far])
    assert result["observations"] == 0 and result["model"] is None


def test_gap_never_becomes_a_synthetic_daily_return():
    full = series(range(100, 122))
    gap = full[:10] + full[11:]
    result = risk([40, 60], [full, gap])
    assert result["observations"] == 19 and result["model"] is None


@pytest.mark.parametrize("seed", range(10))
def test_independent_sample_covariance_oracle(seed):
    rng = Random(seed)
    n = rng.randint(2, 10)
    values = list(range(n * 100, 0, -100))
    raw = [[rng.randrange(800, 1200) for _ in range(42)] for _ in values]
    model = risk(values, [series(p) for p in raw])["model"]
    weights = [v / sum(values) for v in values]
    returns = [[b / a - 1 for a, b in zip(p, p[1:])] for p in raw]
    combined = [sum(w * v for w, v in zip(weights, day)) for day in zip(*returns)]
    sd = statistics.stdev(combined)
    assert float(model["volatility"]) == pytest.approx(sd)
    assert float(sum(row["contribution"] for row in model["rows"])) == pytest.approx(sd)
    assert float(sum(row["share"] for row in model["rows"])) == pytest.approx(1)
    assert float(model["benefit"]) == pytest.approx(
        1 - sd / sum(w * statistics.stdev(r) for w, r in zip(weights, returns)))
    for i, r in enumerate(returns):
        assert float(model["rows"][i]["downside"]) == pytest.approx(
            math.sqrt(statistics.mean(min(v, 0) ** 2 for v in r)))
        assert float(model["rows"][i]["share"]) == pytest.approx(
            weights[i] * statistics.covariance(r, combined) / sd**2)
        for j, other in enumerate(returns):
            assert float(model["matrix"][i][j]) == pytest.approx(statistics.correlation(r, other))


@pytest.fixture
def session(tmp_path):
    kite = Mock(spec=Kite)
    kite.account.return_value = "TEST"
    kite.holdings.return_value = Holdings("TEST", [listed(1), listed(2)], [])
    today = datetime.now(IST).date()
    kite.candles.return_value = [[day, 0, 0, 0, price] for day, price in series(range(100, 130), today)]
    return Session.start(kite, Store(tmp_path / "db"))


def test_risk_loading_cache_and_privacy(session):
    async def run():
        url = "http://127.0.0.1:49152"
        app = create_app(url, session)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=url,
                                     headers={"Origin": url}) as client:
            first = (await client.get("/risk")).text
            assert 'Load price history' in first
            session.kite.candles.assert_not_called()
            csrf = re.search('name="csrf" value="(.*?)"', first)[1]
            form = dict(csrf=csrf, snapshot=re.search('data-snapshot="(.*?)"', first)[1],
                        day=re.search('data-day="(.*?)"', first)[1])
            assert (await client.post("/risk/load/1")).status_code == 403
            for token, fields in [(3, form), (1, {**form, "snapshot": "stale"})]:
                assert "error" in (await client.post(f"/risk/load/{token}", data=fields)).json()
            session.kite.candles.assert_not_called()
            for token in [1, 1, 2]:
                result = await client.post(f"/risk/load/{token}", data=form)
                assert result.json() == {"loaded": True}
            assert session.kite.candles.call_count == 2
            with pytest.raises(KiteError):
                session.prices(1)
            page = (await client.get("/risk?hidden=1")).text
            assert "Correlation matrix" in page and "29 shared returns" in page
            assert "₹" not in page and "data-series" not in page
            assert "Load price history" not in page
            assert "200.00" not in page
            session.clear()
            assert not session.store.price_window("TEST", "2000-01-01", form["day"])
            assert "Start a new snapshot" in (await client.get("/risk")).text
    asyncio.run(run())


def test_partial_download_shows_failure_until_retry(session):
    async def run():
        url = "http://127.0.0.1:49152"
        app = create_app(url, session)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=url,
                                     headers={"Origin": url}) as client:
            first = (await client.get("/risk")).text
            form = dict(csrf=re.search('name="csrf" value="(.*?)"', first)[1],
                        snapshot=session.view()[0].checked.isoformat(), day=datetime.now(IST).date().isoformat())
            session.kite.candles.side_effect = KiteError("Kite timed out.")
            await client.post("/risk/load/1", data=form)
            session.kite.candles.side_effect = None
            await client.post("/risk/load/2", data=form)
            partial = (await client.get("/risk")).text
            assert "Kite timed out." in partial and "Retry missing" in partial
            assert "Stale balances" not in partial
            await client.post("/risk/load/1", data=form)
            complete = (await client.get("/risk")).text
            assert "Kite timed out." not in complete and "Retry missing" not in complete
            assert "2 of 2 eligible" in complete
            session.refresh()
            stale = await client.post("/risk/load/1", data=form)
            assert stale.json()["reload"] is True
            assert session.kite.candles.call_count == 3
    asyncio.run(run())


@pytest.mark.parametrize("exc", [SessionRequired("Reconnect"), AccountChanged("Switch")])
def test_failed_identity_check_discards_history(session, exc):
    revision = (session.view()[0].checked.isoformat(), datetime.now(IST).date().isoformat())
    session.kite.candles.side_effect = exc
    with pytest.raises(type(exc)):
        session.prices(1, risk_snapshot=revision)
    assert not session.store.price_window("TEST", "2000-01-01", revision[1])
    assert bool(session.error) and session.account_changed == isinstance(exc, AccountChanged)


@pytest.mark.parametrize("prices", [[], [None], [0], [100, None], [100, None, 0], [100, 50, 25, 0]])
def test_pages_handle_incomplete_snapshots(session, prices):
    session.kite.holdings.return_value = Holdings("TEST", [
        listed(i, price, cost=0 if i == 1 else 50) for i, price in enumerate(prices, 1)
    ], [])
    session.refresh()

    async def run():
        url = "http://127.0.0.1:49152"
        app = create_app(url, session)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=url) as client:
            for path in ("/", "/risk", "/holdings", "/settings"):
                response = await client.get(path + "?hidden=1")
                assert response.status_code == 200
                assert "₹" not in response.text
                if None in prices:
                    assert "Latest price or NAV unavailable" in response.text
        session.kite.candles.assert_not_called()
    asyncio.run(run())
