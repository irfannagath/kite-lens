"""Run explicitly with Python. Installs locked dependencies in a fresh temp directory."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]

# Patch only the temporary copy. Never resolve or invoke an installed Kite.
HARNESS = """
from unittest.mock import patch
import subprocess
import threading
import urllib.request

def fake_run(args, **kwargs):
    assert args[0] == 'synthetic'
    result = {
        ('--json', 'user', 'profile'): b'{"user_id":"TEST"}',
        ('--json', 'portfolio', 'holdings'): b'[]',
        ('--json', 'mf', 'holdings'): b'[]',
    }[tuple(args[1:])]
    return subprocess.CompletedProcess(args, 0, result, b'')

opened = []
run_server = uvicorn.Server.run

def serve(server, sockets):
    def check():
        try:
            with urllib.request.urlopen(opened[0], timeout=10) as response:
                assert b'No open holdings' in response.read()
                print('Smoke passed', flush=True)
        finally:
            server.should_exit = True
    threading.Thread(target=check, daemon=True).start()
    run_server(server, sockets=sockets)

with patch('kite_lens.install.locate', return_value='synthetic'), patch(
    'webbrowser.open', opened.append
), patch.object(uvicorn.Server, 'run', serve):
    from kite_lens.__main__ import main
    with patch('kite_lens.cli.subprocess.run', fake_run):
        main()
"""


def smoke():
    with tempfile.TemporaryDirectory(prefix="lens test ") as tmp:
        root = Path(tmp)
        for name in ("start.bat", "start.sh", "bootstrap.py", "requirements.lock"):
            shutil.copy(ROOT / name, root)
        shutil.copytree(ROOT / "kite_lens", root / "kite_lens", ignore=shutil.ignore_patterns("__pycache__"))
        (root / "smoke.py").write_text("import uvicorn\n" + HARNESS)
        bootstrap = root / "bootstrap.py"
        source = bootstrap.read_text()
        assert '"-m", "kite_lens"' in source
        bootstrap.write_text(source.replace('"-m", "kite_lens"', '"smoke.py"'))
        command = ["cmd.exe", "/d", "/c", "start.bat"] if os.name == "nt" else ["sh", "start.sh"]
        for attempt in range(2):
            result = subprocess.run(command, cwd=root, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, timeout=240, check=True)
            assert b"Smoke passed" in result.stdout, result.stdout[-300:]
            marker = (root / ".venv" / ".installed").stat().st_mtime_ns
            if attempt:
                assert marker == first
            first = marker
            print("Repeat launch passed" if attempt else "First launch passed")


if __name__ == "__main__":
    smoke()
