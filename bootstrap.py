"""Shared launcher. Only the standard library is available before setup."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parent


def prepare(root):
    env = root / ".venv"
    python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    lock = root / "requirements.lock"
    marker = env / ".installed"
    digest = hashlib.sha256(lock.read_bytes()).hexdigest()
    if not python.exists() or not (env / "pyvenv.cfg").exists():
        venv.create(env, with_pip=True)
        marker.unlink(missing_ok=True)
    if not marker.exists() or marker.read_text() != digest:
        subprocess.run([str(python), "-m", "pip", "install", "--disable-pip-version-check",
                        "--no-deps", "-r", str(lock)], check=True)
        marker.write_text(digest)
    return python


if __name__ == "__main__":
    if sys.version_info < (3, 11):
        sys.exit("Kite Lens requires Python 3.11 or later.")
    try:
        python = prepare(ROOT)
        # Windows execv splits argv[0] at spaces. subprocess quotes paths and
        # keeps the terminal attached until the server exits.
        sys.exit(subprocess.call([str(python), "-m", "kite_lens"], cwd=ROOT))
    except KeyboardInterrupt:
        sys.exit(0)
    except (OSError, subprocess.CalledProcessError):
        sys.exit("Setup failed. Check write permissions, Python venv support and internet access.")
