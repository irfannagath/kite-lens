from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP, localcontext
from pathlib import Path
import secrets
from urllib.parse import parse_qs, urlencode

from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse, Response, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .analytics import holdings, overview
from .normalise import Portfolio
from .cli import AccountChanged, KiteError, SessionRequired
from .preferences import Preferences, SECTIONS, REVIEW
from .review import analyse, balances, movement, price_metrics
from .risk import history_risk
from .session import SnapshotChanged
from .storage import IST

ROOT = Path(__file__).parent
templates = Jinja2Templates(directory=ROOT / "templates")
COLUMNS = ("Name", "Units", "Avg. cost", "Price / NAV", "Value", "Weight", "Gain / loss", "Return")
IMPACT_COLUMNS = ("Name", "Weight", "Weight shift", "Return", "Gain / loss", "Impact")
CHANGE_PERIODS = ("7", "30", "90")


def ranked_rows(rows, impact=False):
    # Send only ordinal sort keys, never raw rupee amounts in HTML attributes.
    if impact:
        keys = [(r.name.casefold(), r.weight, r.shift, r.change, r.gain, r.impact) for r in rows]
    else:
        keys = [(r.position.name.casefold(), r.position.units, r.position.average, r.position.price,
                 r.value, r.weight, r.gain, r.change) for r in rows]
    ranks = [{v: i for i, v in enumerate(sorted(set(column) - {None}))} for column in zip(*keys)]
    return [(row, [rank.get(v) for rank, v in zip(ranks, key)]) for row, key in zip(rows, keys)]


def grouped(whole):
    groups = [whole[-3:]]
    whole = whole[:-3]
    while whole:
        groups.append(whole[-2:])
        whole = whole[:-2]
    return ",".join(reversed(groups))


def units(amount):
    whole, _, fraction = format(amount, "f").partition(".")
    fraction = fraction.rstrip("0")
    return grouped(whole) + ("." + fraction if fraction else "")


def money(amount, signed=False):
    if amount is None:
        return "Unavailable"
    with localcontext() as ctx:
        ctx.prec = 100
        rounded = Decimal(amount).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
    whole, fraction = format(rounded.copy_abs(), "f").split(".")
    sign = "−" if rounded < 0 else "+" if signed and rounded else ""
    return sign + "₹" + grouped(whole) + "." + fraction


def percent(ratio, signed=False):
    if ratio is None:
        return "Unavailable"
    with localcontext() as ctx:
        ctx.prec = 100
        rounded = (Decimal(ratio) * 100).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
    sign = "−" if rounded < 0 else "+" if signed and rounded else ""
    return f"{sign}{rounded.copy_abs()}%"


def points(ratio):
    return percent(ratio, True).replace("%", " pp")


def group_notes(warnings):
    """Group repeated notes, including those from earlier saved snapshots."""
    groups = {}
    for warning in warnings:
        name, _, reason = warning.rpartition(" · ")
        groups.setdefault(reason, []).append(name)
    return groups


def hundredths(value):
    return int(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) * 100)


def correlation_label(value):
    units = hundredths(value)
    return f"{Decimal(units) / 100:+.2f}" if units else "0.00"


def correlation_cells(risk):
    """Send one triangle in signed hundredths. The browser only lays out visible columns."""
    if not risk or not risk["model"]:
        return []
    return [[hundredths(v) if v is not None else None
             for v in row[:i + 1]] for i, row in enumerate(risk["model"]["matrix"])]


def create_app(url, session):
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
    app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
    token = secrets.token_hex(32)

    @app.middleware("http")
    async def local_only(request, call_next):
        origins = request.headers.getlist("origin")
        if (request.headers.getlist("host") != [url.removeprefix("http://")]
                or origins not in ([], [url])):
            return Response(status_code=403)
        if request.method == "POST":
            try:
                fields = parse_qs((await request.body()).decode(), max_num_fields=24)
            except ValueError:
                return Response(status_code=400)
            if origins != [url] or not secrets.compare_digest(
                fields.get("csrf", [""])[0].encode(), token.encode()
            ):
                return Response(status_code=403)
            if session.account_changed:
                return Response(status_code=409)
            request.state.fields = fields
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; "
            "img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'self'"
        )
        return response

    store, account = session.store, session.account

    @app.post("/settings")
    def configure(request: Request):
        try:
            prefs = Preferences.from_form(request.state.fields)
        except ValueError:
            return Response(status_code=400)
        store.configure(account, prefs)
        return RedirectResponse("/settings?saved=1", status_code=303)

    @app.post("/clear")
    def clear(request: Request):
        if request.state.fields.get("confirm") != ["yes"]:
            return Response(status_code=400)
        session.clear()
        return RedirectResponse("/settings?cleared=1", status_code=303)

    @app.post("/visibility")
    def visibility(request: Request, period: str = ""):
        fields = request.state.fields
        path = fields.get("path", ["/"])[0]
        if path not in ("/", "/holdings", "/risk", "/settings"):
            return Response(status_code=400)
        store.configure(account, replace(store.preferences(account), hidden=fields.get("hide") == ["yes"]))
        if path == "/" and period in CHANGE_PERIODS:
            path += f"?period={period}"
        return RedirectResponse(path, status_code=303)

    @app.post("/prices/{instrument}")
    def prices(instrument: int, hidden: bool = False):
        try:
            series = session.prices(instrument)
        except KiteError as exc:
            return {"error": str(exc), "reload": isinstance(exc, (SessionRequired, AccountChanged))}
        change, decline = price_metrics(series)
        masked = hidden or store.preferences(account).hidden
        return {"change": percent(change, True), "decline": percent(decline, True),
                "start": series[0][0], "end": series[-1][0],
                "series": [] if masked else [(day, str(price)) for day, price in series]}

    @app.post("/risk/load/{instrument}")
    def load_risk(request: Request, instrument: int):
        fields = request.state.fields
        revision = (fields.get("snapshot", [""])[0], fields.get("day", [""])[0])
        try:
            session.prices(instrument, risk_snapshot=revision)
        except KiteError as exc:
            return {"error": str(exc), "reload": isinstance(exc, (SessionRequired, AccountChanged, SnapshotChanged))}
        return {"loaded": True}

    @app.post("/refresh")
    @app.post("/settings/refresh")
    @app.post("/holdings/refresh")
    @app.post("/risk/refresh")
    def refresh(request: Request, hidden: bool = False, period: str = ""):
        session.refresh()
        path = request.url.path.removesuffix("/refresh") or "/"
        query = {"hidden": 1} if hidden else {}
        if path == "/" and period in CHANGE_PERIODS:
            query["period"] = period
        return RedirectResponse(path + ("?" + urlencode(query) if query else ""), status_code=303)

    @app.get("/")
    @app.get("/holdings")
    @app.get("/risk")
    @app.get("/settings")
    def index(request: Request, hidden: bool = False, period: str = CHANGE_PERIODS[0]):
        page = request.url.path.strip("/") or "overview"
        prefs = store.preferences(account)
        enabled = prefs.sections
        hidden = hidden or prefs.hidden
        chart = page == "overview" and "balances" in enabled and not hidden
        compare = page == "overview" and "movement" in enabled
        period = period if period in CHANGE_PERIODS else CHANGE_PERIODS[0]
        window_days = int(period)
        today = datetime.now(IST).date()
        failures = {}
        with session.lock:
            if session.account_changed:
                return PlainTextResponse(session.error, status_code=409)
            # Storage keeps at most one snapshot per IST day, so the window needs at most N + 1 rows.
            history = store.history(account, -1 if chart else window_days + 1 if compare else 1)
            error = session.error
            if page == "risk" and history:
                histories = store.price_window(account, (today - timedelta(days=89)).isoformat(),
                                               today.isoformat())
                failures = {k: msg for k, (day, msg) in session.price_errors.items()
                            if day == today.isoformat() and k not in histories}
        snapshot = history[-1] if history else None
        portfolio = snapshot.portfolio if snapshot else Portfolio([], [])
        stats = overview(portfolio)
        review = analyse(portfolio, stats)
        risk = history_risk(review["book"], histories, today.isoformat()) if page == "risk" and history else None
        rows = holdings(portfolio, stats.value) if page == "holdings" else []
        previous = None
        span_days = None
        if compare and snapshot:
            latest_day = snapshot.checked.date()
            cutoff = latest_day - timedelta(days=window_days)
            previous = next((saved for saved in history
                             if cutoff <= saved.checked.date() < latest_day), None)
            if previous:
                span_days = (latest_day - previous.checked.date()).days
        series = balances(history) if chart else []
        return templates.TemplateResponse(request=request, name=f"{page}.html", context={
            "stats": stats, "notes": group_notes(portfolio.warnings), "page": page,
            "rows": ranked_rows(rows), "review": review,
            "risk": risk, "today": today.isoformat(),
            "correlations": correlation_cells(risk),
            "correlation_label": correlation_label,
            "failures": failures,
            "revision": snapshot.checked.isoformat() if snapshot else None,
            "impact_rows": ranked_rows(review["items"], True) if rows else [],
            "impact_columns": IMPACT_COLUMNS, "columns": COLUMNS, "units": units,
            "checked": snapshot.checked.strftime("%d %b %Y, %H:%M:%S IST") if snapshot else None,
            "previous": previous.checked.strftime("%d %b %Y") if previous else None,
            "comparison_day": snapshot.checked.strftime("%d %b %Y") if compare and snapshot else None,
            "change_periods": CHANGE_PERIODS, "change_period": period if compare else None,
            "span_days": span_days,
            "movement": movement(previous.portfolio, portfolio) if previous else None,
            "series": [(d, str(v) if v is not None else None, str(c) if c is not None else None)
                       for d, v, c in series],
            "prefs": prefs, "sections": SECTIONS, "enabled": enabled, "defaults": REVIEW,
            "paused": session.paused, "points": points,
            "error": error, "csrf": token, "hidden": hidden, "percent": percent,
            "money": (lambda amount, signed=False: "••••" if amount is not None else "Unavailable")
                     if hidden else money,
        })

    return app
