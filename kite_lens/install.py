"""Locate Kite or install one verified release without extracting arbitrary paths."""
import hashlib
import io
import os
from pathlib import Path
import platform
import shutil
import tarfile
import tempfile
import urllib.request
import zipfile

VERSION = "0.2.11"
RELEASE = f"https://github.com/zerodha/kite-cli/releases/download/v{VERSION}"
ASSETS = {
    ("Windows", "amd64"): ("x86_64-pc-windows-msvc.zip",
        "18305cbec0601e94958d5934066016b61b10b8d1989de5e97be77109263bbb45"),
    ("Linux", "x86_64"): ("x86_64-unknown-linux-musl.tar.gz",
        "4dbbee359da2383a7515d9d4fe4e1ae0deb3a72c3440f495fba4cf13cfa50374"),
    ("Linux", "aarch64"): ("aarch64-unknown-linux-musl.tar.gz",
        "9fac7085f9929a4f80c3ebd85a74fe5162d423de625e6a4e1ec07f97a7973096"),
    ("Darwin", "x86_64"): ("x86_64-apple-darwin.tar.gz",
        "ac7ea66fee2b5a5c011b19fb53504f25e6d8d6cf8d92af880500f761e424eebb"),
    ("Darwin", "arm64"): ("aarch64-apple-darwin.tar.gz",
        "c088ce508314da0c93ec1b97f85cdee0134560eb1b375b3215b970c70db1bd9d"),
}


def unpack(data, name):
    if name.endswith(".exe"):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for member in archive.namelist():
                if Path(member).name == name:
                    return archive.read(member)
    else:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            for member in archive:
                if member.isfile() and Path(member.name).name == name:
                    return archive.extractfile(member).read()
    raise ValueError("Missing Kite executable")


def locate(root):
    name = "kite.exe" if os.name == "nt" else "kite"
    found = shutil.which(name)
    if found:
        return Path(found).absolute()
    asset = ASSETS.get((platform.system(), platform.machine().lower()))
    if not asset:
        raise ValueError("Unsupported platform")
    suffix, expected = asset
    folder = root / ".runtime" / VERSION / suffix
    folder.mkdir(parents=True, exist_ok=True)
    cache = folder / "archive"
    data = cache.read_bytes() if cache.is_file() else b""
    if hashlib.sha256(data).hexdigest() != expected:
        print(f"Downloading Kite CLI {VERSION} from GitHub...")
        with urllib.request.urlopen(f"{RELEASE}/kite-{VERSION}-{suffix}", timeout=60) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("Checksum mismatch")
        cache.write_bytes(data)
    binary = unpack(data, name)
    target = folder / name
    if not target.is_file() or target.read_bytes() != binary:
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            staged = Path(temp) / name
            staged.write_bytes(binary)
            staged.chmod(0o700)
            staged.replace(target)
    return target
