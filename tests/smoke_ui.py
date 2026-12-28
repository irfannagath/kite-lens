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

from kite_lens.cli import Holdings, Kite, KiteError, SessionRequired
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
    def candles(held, token, end):
        return [[(end - timedelta(days=n)).isoformat(), 0, 0, 0, 100 + (n * token) % 13]
                for n in range(40, 0, -1)]
    kite.candles.side_effect = candles
    previous_stocks = [stocks[1], dict(stocks[2], last_price=100)]
    store.save("DEMO", normalise(Holdings("DEMO", previous_stocks, [fund])), now - timedelta(days=2))
    store.save("DEMO", normalise(Holdings("DEMO", [], [fund])), now - timedelta(days=30))
    return Session.start(kite, store)


def review(page, url, session, theme):
    def fits():
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    def visit(name):
        page.get_by_role("link", name=name, exact=True).click()
        page.get_by_role("heading", name=name, exact=True).wait_for()
        page.wait_for_load_state("load")
        fits()

    page.goto(url)
    assert "₹12,34,567.89" in page.content()
    page.get_by_role("heading", name="Return without top gainers").wait_for()
    page.get_by_role("heading", name="Largest holdings").wait_for()
    assert "Effective holdings" not in page.locator(".mix").inner_text()
    page.get_by_text("See the instruments and calculation").click()
    change = page.get_by_role("region", name="Holdings value change")
    assert "2 calendar days" in change.inner_text()
    change.get_by_role("link", name="30 days", exact=True).press("Enter")
    assert "30 calendar days" in change.inner_text()
    assert change.get_by_role("link", name="30 days", exact=True).get_attribute("aria-current") == "true"
    change.get_by_role("link", name="7 days", exact=True).click()
    assert change.locator(".bridge b").all_text_contents() == [
        "₹166.00", "₹12,34,713.89", "+₹12,34,547.89",
    ]
    assert change.locator(".pair").filter(has_text="Prices and NAVs").locator("b").inner_text() == "−₹20.00"
    assert change.locator(".pair").filter(has_text="Units held").locator("b").inner_text() == "+₹12,34,567.89"
    change.get_by_text("See net value changes by holding").press("Enter")
    change.get_by_text("Added", exact=True).wait_for()
    fits()
    visit("Risk")
    page.get_by_text("Effective holdings", exact=True).wait_for()
    session.kite.candles.assert_not_called()
    # Intercept the first pending request so stopping is deterministic on fast machines.
    def stop_after_first(route):
        page.get_by_role("button", name="Stop", exact=True).click()
        route.continue_()

    page.route("**/risk/load/*", stop_after_first, times=1)
    page.get_by_role("button", name="Load price history").click()
    page.get_by_text("Price history needed for 1 holding").wait_for()
    session.kite.candles.assert_called_once()
    candles = session.kite.candles.side_effect
    session.kite.candles.side_effect = KiteError("Kite timed out.")
    page.get_by_role("button", name="Load price history").click()
    page.locator("#failed-load").get_by_text("Kite timed out.", exact=False).wait_for()
    session.kite.candles.side_effect = candles
    page.get_by_role("button", name="Retry missing").click()
    page.get_by_text("2 of 2 eligible listed instruments", exact=False).wait_for()
    page.get_by_role("heading", name="Correlation matrix").wait_for()
    assert page.locator(".matrix tbody tr").count() == 2
    page.locator("#focus-instrument").select_option("0")
    assert page.locator(".matrix tbody tr").count() == 1
    assert page.locator(".matrix tbody th").inner_text() != page.locator(".matrix thead th").last.inner_text()
    page.locator("#focus-instrument").select_option("")
    assert page.locator(".matrix tbody tr").count() == 2
    page.locator("#risk-order").select_option("weight")
    assert page.locator(".contributions tbody th").first.inner_text() == "ALPHA"
    assert session.kite.candles.call_count == 3
    page.get_by_text("Portfolio share by holding", exact=True).click()
    if page.viewport_size["width"] > 800:
        for selector in (".exposure", ".volatility"):
            row = page.locator(selector).first
            label = row.locator("span").bounding_box()
            amount = row.locator("b").bounding_box()
            assert label["y"] <= amount["y"] + amount["height"] and amount["y"] <= label["y"] + label["height"]
    fits()
    visit("Holdings")
    if page.locator("#impact thead").is_visible():
        page.locator("#impact thead button").first.click()
    else:
        page.locator("#impact .direction").click()
    page.get_by_role("button", name="Reset sort").click()
    assert page.locator("#impact select").input_value() == "-1"
    assert "ALPHA" in page.locator("#impact tbody").first.inner_text()
    page.locator("#impact .expand").first.press("Enter")
    assert page.locator("#impact .detail").first.is_visible()
    assert session.kite.candles.call_count == 3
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
    assert "Risk" in page.locator("#preview h3").all_text_contents()
    page.get_by_text("Deep dive", exact=True).click()
    page.locator("[name=theme]").select_option(theme)
    page.get_by_text("Unsaved changes").wait_for()
    page.get_by_role("button", name="Save changes").click()
    page.get_by_text("Preferences saved", exact=False).wait_for()
    visit("Overview")
    page.locator("#history").wait_for()
    page.wait_for_function('Boolean(window.Chart && Chart.getChart("history"))')
    visit("Holdings")
    for view in ("impact", "positions"):
        if view == "positions":
            page.get_by_role("button", name="Position details").click()
        page.locator(f"#{view} .expand").first.press("Enter")
        page.locator(f"#{view} .instrument canvas").first.wait_for()
        fits()
    assert session.kite.candles.call_count == 3
    page.get_by_role("button", name="Hide amounts").click()
    page.get_by_role("button", name="Show amounts").wait_for()
    assert "₹" not in page.content() and "1234567" not in page.content()
    page.locator("#impact .expand").first.press("Enter")
    page.get_by_text("Maximum drawdown", exact=False).first.wait_for()
    assert not page.locator("canvas").count()
    visit("Risk")
    assert "₹" not in page.content() and "1234567" not in page.content()
    assert not page.locator("#load-risk").count()
    assert session.kite.candles.call_count == 3
    visit("Overview")
    change.get_by_role("link", name="90 days", exact=True).click()
    assert "30 calendar days" in change.inner_text()
    change.get_by_text("See net value changes by holding").press("Enter")
    assert "₹" not in change.inner_text()
    session.kite.holdings.side_effect = SessionRequired("Reconnect by restarting Kite Lens.")
    page.get_by_role("button", name="Refresh", exact=True).click()
    page.get_by_text("Stale balances", exact=False).first.wait_for()
    assert "₹" not in page.content()
    assert change.get_by_role("link", name="90 days", exact=True).get_attribute("aria-current") == "true"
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
