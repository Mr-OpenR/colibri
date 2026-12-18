#!/usr/bin/env python3
"""Package a pinned, relocatable CPython interpreter for Colibri Desktop.

CI downloads from the Python Build Standalone project. Never execute an
unverified download. Keep the distribution intact, including its licenses.
"""
import argparse
import hashlib
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
from pathlib import Path

RELEASE = "20261215"
VERSION = "3.12.16"
TARGETS = {
    "linux-x86_64": ("x86_64-unknown-linux-gnu", "bcf13b51a5db1de95ae4e72498c0d46f14dd79a7fee55b58cb7f4166687b9093"),
    "linux-aarch64": ("aarch64-unknown-linux-gnu", "71bdb4f0109369e12e46517eaf12b0b665164afa7742845e7bca9344ae66e7ae"),
    "macos-arm64": ("aarch64-apple-darwin", "8f49cf65aeaf5f9e412ba809c8fd298bdd062e51995dcbe68fc566d70495ead4"),
    "windows-x86_64": ("x86_64-pc-windows-msvc", "b5bd28026facbca690b9bd546d98e638a1fa9351298de0896f0d31073c4e7a81"),
}


def verify_archive(archive: Path, expected: str) -> None:
    with archive.open("rb") as f:
        actual = hashlib.file_digest(f, "sha256").hexdigest()
    if actual != expected:
        raise ValueError(f"Python runtime SHA-256 mismatch: {actual}")


def extract_archive(archive: Path, dest: Path) -> Path:
    with tarfile.open(archive, "r:gz") as tar:
        # Reject escaping links, absolute paths outside the destination and
        # device files. No unrestricted extractall fallback.
        tar.extractall(dest, filter="data")
    root = dest / "python"
    if not root.is_dir():
        raise ValueError("Unexpected Python distribution layout")
    return root


def package(platform: str, destination: Path) -> None:
    target, digest = TARGETS[platform]
    url = (
        "https://github.com/astral-sh/python-build-standalone/releases/download/"
        f"{RELEASE}/cpython-{VERSION}%2B{RELEASE}-{target}-install_only.tar.gz"
    )
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temporary:
        work = Path(temporary)
        archive = work / "runtime.tar.gz"
        with urllib.request.urlopen(url, timeout=120) as source, archive.open("wb") as out:
            shutil.copyfileobj(source, out)
        verify_archive(archive, digest)
        root = extract_archive(archive, work / "extract")
        executable = root / ("python.exe" if platform.startswith("windows") else "bin/python3")
        subprocess.run([str(executable), "-I", "-c",
                        f"import sys, ssl, ctypes, sqlite3; assert sys.version.split()[0] == '{VERSION}'"],
                       check=True)
        shutil.move(str(root), destination)
    print(f"Bundled CPython {VERSION}: {destination}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("platform", choices=TARGETS)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    package(args.platform, args.destination)
