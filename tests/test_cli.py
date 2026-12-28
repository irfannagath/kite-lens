from datetime import date
from decimal import Decimal
import subprocess
from unittest.mock import patch

import pytest

from kite_lens.cli import Kite, KiteError, SessionRequired
from kite_lens.analytics import overview
from kite_lens.session import Session
from kite_lens.storage import Store

PROFILE = b'{"user_id":"TEST","email":"discard"}'
LISTED = b'[{"tradingsymbol":"ABC","isin":"IN001","quantity":2,"instrument_token":42}]'
FUNDS = b'[{"tradingsymbol":"IN002","fund":"Fund","quantity":1.55555555555555555}]'


def responses(*items):
    return patch("kite_lens.cli.subprocess.run", side_effect=[
        subprocess.CompletedProcess([], 0, item, b"") if isinstance(item, bytes) else item
        for item in items
    ])


def test_load():
    with responses(PROFILE, LISTED, FUNDS, PROFILE) as run:
        data = Kite("kite").holdings()
    assert data.account == "TEST"
    assert data.funds[0]["quantity"] == Decimal("1.55555555555555555")
    assert "discard" not in repr(data)
    assert [call.args[0] for call in run.call_args_list] == [
        ["kite", "--json", "user", "profile"],
        ["kite", "--json", "portfolio", "holdings"],
        ["kite", "--json", "mf", "holdings"],
        ["kite", "--json", "user", "profile"],
    ]
    for call in run.call_args_list:
        assert call.kwargs["timeout"] == 30
        assert not call.kwargs.get("shell")


def test_full_sync_and_account_switch(tmp_path):
    listed = b'[{"tradingsymbol":"ABC","isin":"IN001","quantity":2,"t1_quantity":0,' \
             b'"collateral_quantity":0,"average_price":100,"last_price":120}]'
    funds = b'[{"tradingsymbol":"IN002","fund":"Fund","quantity":1.5,' \
            b'"average_price":40,"last_price":44,"pnl":0}]'
    with responses(PROFILE, listed, funds, PROFILE, b'{"user_id":"OTHER"}') as run:
        session = Session.start(Kite("kite"), Store(tmp_path / "db"))
        snapshot, error = session.view()
        assert error is None and overview(snapshot.portfolio).gain == 46
        session.refresh()
        assert session.view()[0] is None
        assert run.call_count == 5


@pytest.mark.parametrize("items", [
    [b'{"user_id":" "}'], [PROFILE, b'{}'], [PROFILE, b'[null]'],
    [PROFILE, LISTED, b'[{}]'], [PROFILE, LISTED, b'private'],
    [PROFILE, LISTED, FUNDS.replace(b'1.55555555555555555', b'NaN')],
    [PROFILE, LISTED, FUNDS, b'{"user_id":"OTHER"}'],
    [PROFILE, LISTED, subprocess.CompletedProcess([], 1, b"", b"private")],
    [subprocess.TimeoutExpired("private", 30)], [OSError("private")],
])
def test_reject_incomplete_or_mixed_data(items, tmp_path):
    # A failed holdings request can trigger an identity check for cached data.
    with responses(*items, PROFILE), pytest.raises(KiteError) as exc:
        Session.start(Kite("kite"), Store(tmp_path / "db"))
    assert "private" not in str(exc.value)


@pytest.mark.parametrize("failure", [
    subprocess.CompletedProcess([], 1, b"", b"session expired; run `kite auth login`"),
    subprocess.CompletedProcess([], 1, b'{"message":"Access token expired"}', b""),
    subprocess.CompletedProcess([], 1, b"", b"run `kite` or `kite auth login` interactively to log in"),
])
def test_startup_prompts_for_login_and_rechecks_profile(tmp_path, failure):
    with responses(failure, b"", PROFILE, b"[]", b"[]", PROFILE) as run:
        session = Session.start(Kite("kite"), Store(tmp_path / "db"))
    assert session.account == "TEST"
    assert run.call_args_list[1].args[0] == ["kite", "auth", "login"]
    assert run.call_args_list[2].args[0] == ["kite", "--json", "user", "profile"]


def test_non_login_failure_identifies_request_without_leaking_output(tmp_path):
    failure = subprocess.CompletedProcess([], 1, b"", b"private")
    with responses(failure) as run, pytest.raises(KiteError) as exc:
        Session.start(Kite("kite"), Store(tmp_path / "db"))
    assert run.call_count == 1
    assert "user profile" in str(exc.value) and "private" not in str(exc.value)


def test_expiry_restarts_full_read_and_accepts_empty_accounts(tmp_path):
    expired = subprocess.CompletedProcess([], 1, b"", b"TokenException private")
    with responses(PROFILE, LISTED, expired, b"", PROFILE, b"[]", b"[]", PROFILE) as run:
        result = Session.start(Kite("kite"), Store(tmp_path / "db"))
    assert result.view()[0].portfolio.positions == []
    run.assert_any_call(["kite", "auth", "login"])
    with responses(expired, b"", expired), pytest.raises(SessionRequired):
        Session.start(Kite("kite"), Store(tmp_path / "db"))


def test_only_request_held_token_on_demand():
    kite = Kite("kite")
    with responses(PROFILE, LISTED, FUNDS, PROFILE, PROFILE, b'{"candles":[]}') as run:
        data = kite.holdings()
        with pytest.raises(KiteError):
            kite.candles(data, 43, date(2026, 3, 31))
        assert run.call_count == 4
        assert kite.candles(data, 42, date(2026, 3, 31)) == []
        assert run.call_args.args[0] == [
            "kite", "--json", "historical", "candles", "--instrument-token", "42",
            "--interval", "day", "--from", "2026-01-01 00:00:00", "--to", "2026-03-31 23:59:59",
        ]
