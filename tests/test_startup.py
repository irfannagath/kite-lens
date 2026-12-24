import asyncio
import io
from unittest.mock import Mock, patch

import httpx
import pytest

from bootstrap import prepare
from kite_lens.install import locate
from kite_lens.cli import Holdings
from kite_lens.session import Session
from kite_lens.storage import Store
from kite_lens.web import create_app


def test_bad_download(tmp_path):
    with patch("kite_lens.install.shutil.which", return_value=None), patch(
        "kite_lens.install.urllib.request.urlopen", return_value=io.BytesIO(b"bad")
    ), pytest.raises(ValueError, match="Checksum"):
        locate(tmp_path)
    assert not list(tmp_path.rglob("kite.exe"))
    assert not list(tmp_path.rglob("kite"))


def test_dependency_change(tmp_path):
    lock = tmp_path / "requirements.lock"
    lock.write_text("")
    with patch("bootstrap.subprocess.run") as run:
        with patch("bootstrap.venv.create") as create:
            create.side_effect = lambda env, **kw: env.mkdir()
            python = prepare(tmp_path)
        python.parent.mkdir()
        python.touch()
        (tmp_path / ".venv" / "pyvenv.cfg").touch()
        prepare(tmp_path)
        assert run.call_count == 1
        lock.write_text("new")
        prepare(tmp_path)
        assert run.call_count == 2


def test_overview_page(tmp_path):
    async def check():
        url = "http://127.0.0.1:49152"
        kite = Mock()
        kite.account.return_value = "TEST"
        kite.holdings.return_value = Holdings("TEST", [], [])
        app = create_app(url, Session.start(kite, Store(tmp_path / "db")))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=url) as client:
            result = await client.get("/")
            assert " IST" in result.text
            assert "No open holdings" in result.text
            for page in (result, await client.get("/holdings")):
                assert 'rel="icon" type="image/svg+xml" href="/static/favicon.svg"' in page.text
                assert "img-src 'self'" in page.headers["content-security-policy"]
            icon = await client.get("/static/favicon.svg")
            assert icon.status_code == 200
            assert icon.headers["content-type"].startswith("image/svg+xml")
            assert result.headers["cache-control"] == "no-store"
            assert (await client.get("/", headers={"Host": "foreign.invalid"})).status_code == 403
            assert (await client.get("/", headers={"Origin": "null"})).status_code == 403
            assert (await client.post("/refresh")).status_code == 403
            assert (await client.post("/refresh", headers={"Origin": url})).status_code == 403
            kite.holdings.assert_called_once()

    asyncio.run(check())
