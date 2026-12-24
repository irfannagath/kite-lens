"""Optional Chrome smoke test. Run with python -m tests.smoke_ui from the project root."""
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import Mock

from playwright.sync_api import sync_playwright
import uvicorn

from kite_lens.cli import Holdings, Kite, SessionRequired
from kite_lens.normalise import normalise
from kite_lens.session import Session
from kite_lens.storage import IST, Store
from kite_lens.web import create_app


def example(store):
    now = datetime.now(IST)
    kite = Mock(spec=Kite)
    kite.account.return_value = "DEMO"
    stocks = [
        dict(isin=f"DEMO{i}", tradingsymbol=name, exchange="NSE", instrument_token=i + 1,
             quantity=1, close_price=100, t1_quantity=0, collateral_quantity=0,
             average_price=150, last_price=price)
        for i, (name, price) in enumerate([("ALPHA", Decimal("1234567.89")), ("BETA", 0), ("GAMMA", 80)])
    ]
    fund = dict(tradingsymbol="FUND1", fund="Example Long Duration Diversified Direct Growth Fund",
                quantity=Decimal("1.5"), average_price=60, last_price=44)
    kite.holdings.return_value = Holdings("DEMO", stocks, [fund])
    kite.candles.return_value = [
        [(now - timedelta(days=n)).date().isoformat(), 0, 0, 0, price]
        for n, price in [(5, 100), (3, 120), (1, 90)]
    ]
    store.save("DEMO", normalise(Holdings("DEMO", stocks[1:], [fund])), now - timedelta(days=2))
    return Session.start(kite, store)


def review(page, url, session, theme):
    def fits():
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    def visit(name):
        page.get_by_role("link", name=name, exact=True).click()
        page.get_by_role("heading", name=name, exact=True).wait_for()
        fits()

    page.goto(url)
    assert "₹12,34,567.89" in page.content()
    visit("Holdings")
    page.locator("#impact .expand").first.press("Enter")
    assert page.locator("#impact .detail").first.is_visible()
    session.kite.candles.assert_not_called()
    page.get_by_role("button", name="Mutual funds", exact=True).click()
    page.get_by_role("searchbox").fill("fund1")
    page.get_by_role("button", name="Position details").click()
    assert page.locator("#positions tbody:visible").count() == 1
    assert page.get_by_role("searchbox").input_value() == "fund1"
    page.get_by_role("searchbox").fill("missing")
    page.get_by_role("button", name="Clear filters").click()
    assert page.locator("#positions tbody:visible").count() == 4
    if page.locator("#positions thead").is_visible():
        page.get_by_role("button", name="Value", exact=True).press("Enter")
    else:
        page.get_by_role("button", name="Sort ascending").click()
    assert "BETA" in page.locator("#positions tbody").first.inner_text()
    visit("Settings")
    page.get_by_text("Deep dive", exact=True).click()
    page.locator("[name=theme]").select_option(theme)
    page.get_by_text("Unsaved changes").wait_for()
    page.get_by_role("button", name="Save changes").click()
    page.get_by_text("Preferences saved", exact=False).wait_for()
    visit("Overview")
    page.locator("#history").wait_for()
    assert page.evaluate('Boolean(window.Chart && Chart.getChart("history"))')
    visit("Holdings")
    for view in ("impact", "positions"):
        if view == "positions":
            page.get_by_role("button", name="Position details").click()
        page.locator(f"#{view} .expand").first.press("Enter")
        page.locator(f"#{view} .instrument canvas").first.wait_for()
        fits()
    session.kite.candles.assert_called_once()
    page.get_by_role("button", name="Hide amounts").click()
    page.get_by_role("button", name="Show amounts").wait_for()
    assert "₹" not in page.content() and "1234567" not in page.content()
    page.locator("#impact .expand").first.press("Enter")
    page.get_by_text("Maximum drawdown", exact=False).first.wait_for()
    assert not page.locator("canvas").count()
    session.kite.holdings.side_effect = SessionRequired("Reconnect by restarting Kite Lens.")
    page.get_by_role("button", name="Refresh", exact=True).click()
    page.get_by_text("Stale balances", exact=False).first.wait_for()
    assert "₹" not in page.content()
    visit("Settings")
    page.get_by_role("button", name="Reset to defaults").click()
    assert not page.locator("[value=prices]").is_checked()
    page.get_by_role("button", name="Save changes").click()
    page.get_by_text("Preferences saved", exact=False).wait_for()
    page.get_by_text("Clear local history", exact=True).click()
    page.locator("[name=confirm]").check()
    page.get_by_role("button", name="Delete this account", exact=False).click()
    page.get_by_text("Local history cleared", exact=False).wait_for()
    assert session.view()[0] is None


def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        for width, theme in [(1280, "light"), (1051, "dark"), (768, "light"), (390, "dark"), (320, "light")]:
            with TemporaryDirectory() as folder, socket.socket() as sock:
                session = example(Store(Path(folder) / "demo.db"))
                sock.bind(("127.0.0.1", 0))
                sock.listen()
                url = f"http://127.0.0.1:{sock.getsockname()[1]}"
                server = uvicorn.Server(uvicorn.Config(create_app(url, session), log_level="warning",
                                                        timeout_graceful_shutdown=2))
                thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
                thread.start()
                page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=theme)
                page.set_default_timeout(5000)
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                try:
                    review(page, url, session, theme)
                    assert not errors, errors
                    print(width, theme, "passed", flush=True)
                finally:
                    page.close()
                    server.should_exit = True
                    thread.join(timeout=4)
        browser.close()


if __name__ == "__main__":
    main()
