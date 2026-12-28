"""One account-scoped observation per observed IST day."""
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
import json
import sqlite3

from .normalise import Portfolio, Position
from .preferences import Preferences

IST = timezone(timedelta(hours=5, minutes=30))


@dataclass(frozen=True)
class Snapshot:
    checked: datetime
    portfolio: Portfolio


def account_key(account):
    return sha256(account.encode()).hexdigest()


class Store:
    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS snapshots (
                account TEXT NOT NULL, day TEXT NOT NULL, checked TEXT NOT NULL,
                portfolio TEXT NOT NULL, PRIMARY KEY(account, day))""")
            db.execute("CREATE TABLE IF NOT EXISTS preferences (account TEXT PRIMARY KEY, settings TEXT NOT NULL)")
            db.execute("""CREATE TABLE IF NOT EXISTS prices (
                account TEXT, token INTEGER, day TEXT, close TEXT, fetched TEXT,
                PRIMARY KEY(account, token, day))""")

    def preferences(self, account):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT settings FROM preferences WHERE account=?",
                             (account_key(account),)).fetchone()
        if row is None:
            return Preferences()
        settings = json.loads(row[0])
        settings["sections"] = tuple(settings["sections"])
        return Preferences(**settings)

    def configure(self, account, prefs):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT OR REPLACE INTO preferences VALUES (?,?)",
                       (account_key(account), json.dumps(asdict(prefs))))

    def clear(self, account):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DELETE FROM snapshots WHERE account=?", (account_key(account),))
            db.execute("DELETE FROM prices WHERE account=?", (account_key(account),))

    def prices(self, account, token, start, end):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("""SELECT day, close FROM prices WHERE account=? AND token=?
                AND day BETWEEN ? AND ? AND fetched=? ORDER BY day""",
                (account_key(account), token, start, end, end)).fetchall()
        return [(day, Decimal(price)) for day, price in rows]

    def price_window(self, account, start, end):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("""SELECT token, day, close FROM prices WHERE account=?
                AND day BETWEEN ? AND ? AND fetched=? ORDER BY token, day""",
                (account_key(account), start, end, end)).fetchall()
        histories = {}
        for token, day, price in rows:
            histories.setdefault(token, []).append((day, Decimal(price)))
        return histories

    def cache_prices(self, account, token, end, points):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executemany("INSERT OR REPLACE INTO prices VALUES (?,?,?,?,?)",
                [(account_key(account), token, day, str(price), end) for day, price in points])

    def save(self, account, portfolio, checked):
        if checked.tzinfo is None:
            raise ValueError("Timestamp must include timezone")
        local = checked.astimezone(IST)
        payload = json.dumps(asdict(portfolio), default=str)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""INSERT INTO snapshots VALUES (?, ?, ?, ?)
                ON CONFLICT(account, day) DO UPDATE SET
                checked=excluded.checked, portfolio=excluded.portfolio
                WHERE excluded.checked >= snapshots.checked""",
                (account_key(account), local.date().isoformat(),
                 local.isoformat(timespec="microseconds"), payload))

    def history(self, account, limit=-1):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("""SELECT checked, portfolio FROM snapshots
                WHERE account=? ORDER BY day DESC LIMIT ?""", (account_key(account), limit)).fetchall()
        return [self._decode(row) for row in reversed(rows)]

    def latest(self, account):
        return next(iter(self.history(account, 1)), None)

    @staticmethod
    def _decode(row):
        data = json.loads(row[1])
        for p in data["positions"]:
            for field in ("units", "average", "price", "close"):
                if p.get(field) is not None:
                    p[field] = Decimal(p[field])
        return Snapshot(datetime.fromisoformat(row[0]), Portfolio(
            [Position(**p) for p in data["positions"]], data["warnings"]))
