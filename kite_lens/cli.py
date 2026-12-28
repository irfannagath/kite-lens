"""The complete set of portfolio commands available to the application."""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import subprocess


class KiteError(Exception):
    """Only fixed, safe messages may cross the CLI boundary."""


class SessionRequired(KiteError):
    pass


class AccountChanged(KiteError):
    pass


LOGIN_ERRORS = (
    b"missingsession", b"tokenexception", b"not logged in",
    b"session expired", b"access token expired", b"auth expired",
    b"run `kite auth login`", b"`kite auth login` interactively to log in",
)


@dataclass(frozen=True, repr=False)
class Holdings:
    account: str
    listed: list[dict]
    funds: list[dict]


def invalid_number(_):
    raise ValueError


def validate_rows(rows, identity):
    if not isinstance(rows, list):
        raise KiteError("Unexpected holdings format.")
    for row in rows:
        if not isinstance(row, dict):
            raise KiteError("Invalid holding.")
        for key in ("tradingsymbol", identity):
            if not isinstance(row.get(key), str) or not row[key].strip():
                raise KiteError("Missing instrument identity.")
        quantity = row.get("quantity")
        if type(quantity) not in (int, Decimal) or quantity < 0:
            raise KiteError("Invalid holding quantity.")
    return rows


class Kite:
    def __init__(self, executable: Path):
        self.executable = str(executable)

    def login(self):
        # Interactive by design. Only the launcher calls this.
        try:
            result = subprocess.run([self.executable, "auth", "login"])
        except OSError:
            raise KiteError("Could not start Kite login.") from None
        if result.returncode:
            raise SessionRequired("Kite login did not complete.")

    def _read(self, *args):
        try:
            result = subprocess.run([self.executable, "--json", *args],
                                    capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        except subprocess.TimeoutExpired:
            raise KiteError("Kite timed out.") from None
        except OSError:
            raise KiteError("Could not start Kite.") from None
        if result.returncode:
            error = (result.stderr + b"\n" + result.stdout).lower()
            if any(tag in error for tag in LOGIN_ERRORS):
                raise SessionRequired("Reconnect by restarting Kite Lens.")
            # Only the first two arguments are fixed command names.
            raise KiteError(f"Kite request failed ({args[0]} {args[1]}, exit {result.returncode}).")
        try:
            return json.loads(result.stdout, parse_float=Decimal, parse_constant=invalid_number)
        except (ValueError, RecursionError, InvalidOperation):
            raise KiteError("Invalid JSON from Kite.") from None

    def account(self):
        profile = self._read("user", "profile")
        uid = profile.get("user_id") if isinstance(profile, dict) else None
        if not isinstance(uid, str) or not uid.strip():
            raise KiteError("Missing account identity.")
        return uid.strip()

    def holdings(self, expected_account=None, *, verified_profile=None):
        uid = verified_profile or self.account()
        if expected_account is not None and uid != expected_account:
            raise AccountChanged("Account changed. Restart Kite Lens.")
        listed = validate_rows(self._read("portfolio", "holdings"), "isin")
        funds = validate_rows(self._read("mf", "holdings"), "fund")
        if uid != self.account():
            raise AccountChanged("Account changed during sync.")
        return Holdings(uid, listed, funds)

    def candles(self, holdings: Holdings, token: int, end: date):
        if type(token) is not int or token <= 0 or not any(
            row.get("instrument_token") == token for row in holdings.listed
        ):
            raise KiteError("Expected a held instrument.")
        if self.account() != holdings.account:
            raise AccountChanged("Account changed.")
        start = end - timedelta(days=89)
        result = self._read("historical", "candles", "--instrument-token", str(token),
                            "--interval", "day", "--from", f"{start} 00:00:00",
                            "--to", f"{end} 23:59:59")
        if not isinstance(result, dict) or not isinstance(result.get("candles"), list):
            raise KiteError("Unexpected candle format.")
        return result["candles"]
