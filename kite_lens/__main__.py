from pathlib import Path
import socket
import sqlite3
import sys
import webbrowser

import uvicorn

from .cli import Kite, KiteError
from .install import locate
from .session import Session
from .storage import Store
from .web import create_app


def main():
    try:
        path = locate(Path(__file__).resolve().parents[1])
    except (OSError, ValueError):
        sys.exit("Could not install verified Kite CLI. Check connectivity or install Kite on PATH.")
    try:
        kite = Kite(path)
        store = Store(Path(__file__).resolve().parents[1] / "data" / "portfolio.sqlite3")
        session = Session.start(kite, store)
    except KiteError as error:
        sys.exit(str(error))
    except (OSError, sqlite3.Error):
        sys.exit("Could not open local portfolio storage. Check data folder permissions.")

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        app = create_app(url, session)
        print(f"Open {url} in your browser. Press Ctrl+C to stop.", flush=True)
        webbrowser.open(url)
        uvicorn.Server(uvicorn.Config(app, proxy_headers=False, access_log=False,
                                      log_level="warning")).run(sockets=[sock])


if __name__ == "__main__":
    main()
