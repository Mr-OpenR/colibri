"""Offline tests for the release-runtime packager."""
import hashlib
import io
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from package_python import TARGETS, extract_archive, verify_archive


class PackageTest(unittest.TestCase):
    def test_manifest(self):
        self.assertEqual(len(TARGETS), 4)
        for _, digest in TARGETS.values():
            self.assertEqual(len(bytes.fromhex(digest)), 32)

    def test_reject_bad_digest(self):
        with tempfile.TemporaryDirectory() as d:
            archive = Path(d) / "file"
            archive.write_bytes(b"test")
            verify_archive(archive, hashlib.sha256(b"test").hexdigest())
            with self.assertRaises(ValueError):
                verify_archive(archive, "0" * 64)

    def test_safe_extraction(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            archive = root / "file.tar.gz"
            with tarfile.open(archive, "w:gz") as tar:
                item = tarfile.TarInfo("python/LICENSE")
                item.size = 4
                tar.addfile(item, io.BytesIO(b"test"))
            path = extract_archive(archive, root / "out")
            self.assertEqual((path / "LICENSE").read_bytes(), b"test")

    def test_reject_traversal(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            archive = root / "file.tar.gz"
            with tarfile.open(archive, "w:gz") as tar:
                item = tarfile.TarInfo("../escaped")
                item.size = 4
                tar.addfile(item, io.BytesIO(b"test"))
            with self.assertRaises(tarfile.FilterError):
                extract_archive(archive, root / "out")
            self.assertFalse((root / "escaped").exists())


if __name__ == "__main__":
    unittest.main()
