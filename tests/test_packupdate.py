import json
import pathlib
import shutil
import tempfile
import unittest
from unittest import mock

from geodeonbar import sync
from geodeonbar.repository import PackRepository

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOCAL = json.loads((ROOT / "LimbusOverlay" / "packs.json").read_text(encoding="utf-8"))


def fake_get(files):
    def _get(url, timeout=8.0, limit=0):
        for suffix, data in files.items():
            if url.endswith(suffix):
                return data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode("utf-8")
        return None
    return _get


def with_new_pack(version, n=1):
    d = json.loads(json.dumps(LOCAL))
    d["version"] = version
    for i in range(n):
        p = json.loads(json.dumps(d["packs"][0]))
        p.update(pack_id=f"pack_new{i}", pack_name=f"새 팩 {i}", aliases=[], gifts=[], pack_image="")
        d["packs"].append(p)
    return d


class PackUpdateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        shutil.copytree(ROOT / "LimbusOverlay", self.tmp / "d")
        self.repo = PackRepository(self.tmp / "d")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def check(self, files):
        with mock.patch.object(sync, "_get", fake_get(files)):
            return sync.check_pack_update(self.repo)

    def test_same_data_no_notice(self):
        self.assertIsNone(self.check({"/packs.json": LOCAL}))

    def test_offline_is_silent(self):
        self.assertIsNone(self.check({}))

    def test_garbage_is_silent(self):
        self.assertIsNone(self.check({"/packs.json": b"not json"}))

    def test_new_pack_detected(self):
        upd = self.check({"/packs.json": with_new_pack(19, 2)})
        self.assertEqual((upd.new_packs, upd.pack_count), (2, len(self.repo.packs) + 2))
        self.assertEqual(upd.names, ["새 팩 0", "새 팩 1"])

    def test_picks_source_with_more_packs(self):
        files = {"limbusmirrorbar/main/LimbusOverlay/packs.json": with_new_pack(19, 1),
                 "dbsyhz/Geodeonbar/main/app/src/main/assets/LimbusOverlay/packs.json": LOCAL}
        self.assertEqual(self.check(files).new_packs, 1)

    def test_sync_applies_new_pack_even_with_same_version(self):
        files = {"/packs.json": with_new_pack(19, 1)}
        with mock.patch.object(sync, "_get", fake_get(files)):
            res = sync.sync_from_github(self.repo)
        self.assertTrue(res.updated)
        self.assertIn("새 팩 0", [p.pack_name for p in self.repo.packs])


if __name__ == "__main__":
    unittest.main()
