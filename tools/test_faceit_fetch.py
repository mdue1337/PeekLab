import gzip
import tempfile
import unittest
from pathlib import Path

import faceit_fetch

ID = "1-56a0204c-ee33-4305-9016-04926acf025a"


class Fetch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_name_sorts_by_date(self):
        match = {"match_id": ID, "started_at": 1797354719, "voting": {"map": {"pick": ["de_ancient"]}}}
        self.assertEqual(faceit_fetch.demo_name(match), f"2026-12-15_de_ancient_{ID}.dem")
        self.assertEqual(faceit_fetch.demo_name({"match_id": ID}), f"1970-01-01_unknown_{ID}.dem")

    def test_find_prefers_packed_and_ignores_folders(self):
        (self.dir / f"{ID}-1-1.dem").mkdir()
        self.assertIsNone(faceit_fetch.find_download(self.dir, ID))
        (self.dir / f"{ID}-1-1.dem.gz").write_bytes(b"x")
        (self.dir / f"other-{ID[:-1]}x-1-1.dem.zst").write_bytes(b"x")
        self.assertEqual(faceit_fetch.find_download(self.dir, ID).name, f"{ID}-1-1.dem.gz")

    def test_find_skips_unfinished_downloads(self):
        zst = self.dir / f"{ID}-1-1.dem.zst"
        zst.write_bytes(b"")  # Firefox: the empty placeholder
        self.assertIsNone(faceit_fetch.find_download(self.dir, ID))
        zst.write_bytes(b"x")
        part = self.dir / f"{ID}-1-1.dem.zst.part"
        part.write_bytes(b"x")
        self.assertIsNone(faceit_fetch.find_download(self.dir, ID))
        part.unlink()
        self.assertEqual(faceit_fetch.find_download(self.dir, ID), zst)

    def test_unpack_truncated_leaves_nothing(self):
        src = self.dir / "a.dem.gz"
        with gzip.open(src, "wb") as f:
            f.write(b"PBDEMS2\0data" * 1000)
        src.write_bytes(src.read_bytes()[:20])
        with self.assertRaises(EOFError):
            faceit_fetch.unpack(src, self.dir / "a.dem")
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["a.dem.gz"])

    def test_read_env(self):
        env = self.dir / ".env"
        self.assertEqual(faceit_fetch.read_env(env), {})
        env.write_text('# key\nFACEIT_API_KEY = "abc-1"\nOTHER=x=y\n', encoding="utf-8")
        self.assertEqual(faceit_fetch.read_env(env), {"FACEIT_API_KEY": "abc-1", "OTHER": "x=y"})

    def test_unpack_gz(self):
        src = self.dir / "a.dem.gz"
        with gzip.open(src, "wb") as f:
            f.write(b"PBDEMS2\0data")
        dest = self.dir / "a.dem"
        faceit_fetch.unpack(src, dest)
        self.assertEqual(dest.read_bytes(), b"PBDEMS2\0data")
        self.assertTrue(src.exists())

    def test_unpack_zst(self):
        try:
            from compression import zstd
        except ImportError:
            self.skipTest("needs Python 3.14")
        src = self.dir / "a.dem.zst"
        src.write_bytes(zstd.compress(b"PBDEMS2\0data"))
        dest = self.dir / "a.dem"
        faceit_fetch.unpack(src, dest)
        self.assertEqual(dest.read_bytes(), b"PBDEMS2\0data")


if __name__ == "__main__":
    unittest.main()
