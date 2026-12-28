"""A running server is bound to one verified account."""
from datetime import datetime, timedelta
import sqlite3
from threading import Lock

from .cli import Holdings, AccountChanged, KiteError, SessionRequired
from .normalise import daily_closes, normalise
from .risk import concentration
from .storage import IST


class SnapshotChanged(KiteError):
    """The current Risk page no longer describes the saved holdings."""


class Session:
    def __init__(self, kite, store, account):
        self.kite = kite
        self.store = store
        self.account = account
        self.error = None
        self.paused = False
        self.account_changed = False
        self.price_errors = {}
        self.lock = Lock()

    @classmethod
    def start(cls, kite, store):
        for attempt in range(2):
            try:
                account = kite.account()
                session = cls(kite, store, account)
                if not store.preferences(account).sync:
                    session.paused = True
                    return session
                try:
                    session._save(kite.holdings(verified_profile=account))
                except AccountChanged:
                    raise
                except KiteError as exc:
                    if isinstance(exc, SessionRequired) or store.latest(account) is None:
                        raise
                    if kite.account() != account:
                        raise AccountChanged("Account changed during sync.")
                    session.error = str(exc)
                return session
            except SessionRequired:
                if attempt:
                    raise
                kite.login()

    def _save(self, data):
        if data.account != self.account:
            raise AccountChanged("Account changed. Restart Kite Lens.")
        portfolio = normalise(data)
        self.store.save(self.account, portfolio, datetime.now(IST))
        self.price_errors.clear()

    def refresh(self):
        with self.lock:
            if self.account_changed:
                return
            try:
                self._save(self.kite.holdings(expected_account=self.account))
                self.paused = False
                self.error = None
            except AccountChanged:
                self.account_changed = True
                self.error = "Account changed. Restart Kite Lens to reconnect."
            except KiteError as exc:
                self.error = str(exc)
            except sqlite3.Error:
                self.error = "Could not save the update. Check local storage."

    def view(self):
        with self.lock:
            if self.account_changed:
                return None, self.error
            return self.store.latest(self.account), self.error

    def clear(self):
        with self.lock:
            if not self.account_changed:
                self.store.clear(self.account)
                self.price_errors.clear()
                self.error = None

    def prices(self, token, *, risk_snapshot=None):
        with self.lock:
            if self.account_changed:
                raise AccountChanged("Account changed. Restart Kite Lens.")
            if risk_snapshot is None and "prices" not in self.store.preferences(self.account).sections:
                raise KiteError("Price history is disabled.")
            snapshot = self.store.latest(self.account)
            end = datetime.now(IST).date()
            if risk_snapshot is not None:
                if not snapshot or risk_snapshot != (snapshot.checked.isoformat(), end.isoformat()):
                    raise SnapshotChanged("The snapshot or day changed. Reload Risk and try again.")
                if token not in {e.token for e in concentration(snapshot.portfolio)["eligible"]}:
                    raise KiteError("This instrument is outside the risk analysis.")
            if not snapshot or not any(p.token == token and p.kind == "Listed"
                                       for p in snapshot.portfolio.positions):
                raise KiteError("Refresh holdings to check this instrument.")
            start = end - timedelta(days=89)
            points = self.store.prices(self.account, token, start.isoformat(), end.isoformat())
            if not points:
                held = Holdings(self.account, [{"instrument_token": token}], [])
                try:
                    candles = self.kite.candles(held, token, end)
                    if self.kite.account() != self.account:
                        raise AccountChanged("Account changed. Restart Kite Lens.")
                    points = daily_closes(candles, end, IST)
                    if len(points) < 2:
                        raise KiteError("Fewer than two valid closes in the last 90 days.")
                    self.store.cache_prices(self.account, token, end.isoformat(), points)
                except AccountChanged:
                    self.account_changed = True
                    self.error = "Account changed. Restart Kite Lens."
                    raise
                except SessionRequired as exc:
                    self.error = str(exc)
                    raise
                except (KiteError, sqlite3.Error) as exc:
                    message = str(exc) if isinstance(exc, KiteError) else "Could not save prices locally."
                    self.price_errors[token] = (end.isoformat(), message)
                    raise KiteError(message) from None
            self.price_errors.pop(token, None)
            return points
