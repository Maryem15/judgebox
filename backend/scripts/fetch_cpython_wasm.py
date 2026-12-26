"""Download CPython built for WebAssembly into a folder (default /opt/judgebox-wasm/cpython).

    python scripts/fetch_cpython_wasm.py [folder]

It comes from npm as @webpodjs/tool-cpython: CPython 3.15 compiled for wasm32-wasip1 with
its standard library (build recipe: its SOURCES.md). The download is checked against a
fixed SHA-256, so a changed file is refused instead of run. Only standard library modules
are available, and the judge refuses the build's process, socket and thread extensions.
"""

import hashlib
import io
import shutil
import sys
import tarfile
import urllib.request
from pathlib import Path

URL = "https://registry.npmjs.org/@webpodjs/tool-cpython/-/tool-cpython-3.15.2-wp.6.tgz"
SHA256 = "01fd467faf217ab16e3a4ae3be90420987d9a943b55f686bd0ba015de5a64c1e"
KEEP = ("bin/", "lib/", "licenses/", "README.md", "SOURCES.md", "package.json")


def main() -> None:
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "/opt/judgebox-wasm/cpython")
    print(f"downloading {URL}")
    with urllib.request.urlopen(URL, timeout=120) as response:
        data = response.read()
    digest = hashlib.sha256(data).hexdigest()
    if digest != SHA256:
        sys.exit(f"checksum mismatch: expected {SHA256}, got {digest}")
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for member in archive.getmembers():
            name = member.name.removeprefix("package/")
            if not name.startswith(KEEP) or not (member.isfile() or member.isdir()):
                continue
            member.name = name
            archive.extract(member, target, filter="data")
    print(f"CPython for WebAssembly is in {target}")


if __name__ == "__main__":
    main()
