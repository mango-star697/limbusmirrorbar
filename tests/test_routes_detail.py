import json
import tempfile
import time
import unittest
from pathlib import Path

from geodeonbar.routes import PackRef, RouteLog

G1, G2, G3 = "gift_aaaaaaaa", "gift_bbbbbbbb", "gift_cccccccc"


def make():
    d = tempfile.mkdtemp()
    return RouteLog(Path(d) / "routes.json"), Path(d) / "routes.json"


def feed(r, floor, pid, name):
    for _ in range(3):
        r.observe(floor, pid, name)


class RouteDetailTest(unittest.TestCase):
    def test_times_and_durations(self):
        r, _ = make()
        feed(r, 1, "p1", "하나")
        r.times[1] -= 100
        feed(r, 2, "p2", "둘")
        r.times[2] = r.times[1] + 60
        sec = r.floor_seconds(0)
        self.assertAlmostEqual(sec[1], 60, delta=1)
        self.assertGreaterEqual(sec[2], 0)

    def test_mid_run_start_has_no_time_for_first_floor(self):
        r, _ = make()
        feed(r, 4, "p4", "넷")
        self.assertNotIn(4, r.times)
        self.assertIsNone(r.floor_seconds(0)[4])
        feed(r, 5, "p5", "다섯")
        self.assertIn(5, r.times)

    def test_gifts_attribution(self):
        r, _ = make()
        feed(r, 1, "p1", "하나")
        r.add_gifts(1, {G1})
        r.add_gifts(None, {G2}, start=True)
        r.note_owned({G1, G3})
        self.assertEqual(r.gifts[1], [G1])
        self.assertEqual(r.gifts[0], [G2])
        self.assertEqual(r.unknown, [G3])
        r.add_gifts(2, {G3})  # 층 미상에서 층으로 옮겨진다
        self.assertEqual(r.unknown, [])
        self.assertEqual(r.gifts[2], [G3])

    def test_edit_and_persist(self):
        r, path = make()
        feed(r, 1, "p1", "하나")
        r.set_floor_pack(3, PackRef("p3", "셋"))
        r.set_blessing(1, "가호 A")
        r.set_floor_gifts(1, [G1, G2])
        r.set_floor_gifts(2, [G2])  # G2 는 2층으로 이동
        self.assertEqual(r.gifts[1], [G1])
        r2 = RouteLog(path)
        self.assertEqual(r2.current[3].name, "셋")
        self.assertEqual(r2.blessings[1], "가호 A")
        self.assertEqual(r2.gifts[2], [G2])

    def test_archive_keeps_detail(self):
        r, path = make()
        feed(r, 1, "p1", "하나")
        r.add_gifts(1, {G1})
        r.set_blessing(1, "x")
        self.assertTrue(r.archive())
        self.assertEqual(r.gifts, {})
        d = RouteLog(path).detail(1)
        self.assertEqual(d["gifts"][1], [G1])
        self.assertEqual(d["blessings"][1], "x")
        self.assertTrue(d["end"] > 0)

    def test_bad_file_is_ignored(self):
        r, path = make()
        path.write_text(json.dumps({"v": 2, "current": [], "detail": {"gifts": {"1": ["bad", G1], "x": 1}, "times": {"1": "z"},
                                                                       "blessings": {"1": "a\x00b"}}}), encoding="utf-8")
        r2 = RouteLog(path)
        self.assertEqual(r2.gifts, {1: [G1]})
        self.assertEqual(r2.blessings, {})

    def test_set_seconds(self):
        r, _ = make()
        feed(r, 1, "p1", "하나")
        feed(r, 2, "p2", "둘")
        r.set_floor_seconds(1, 90)
        self.assertAlmostEqual(r.floor_seconds(0)[1], 90, delta=1)


if __name__ == "__main__":
    unittest.main()


class PartyTest(unittest.TestCase):
    def test_crop_and_save(self):
        from PIL import Image
        from geodeonbar import identities as I

        img = Image.new("RGB", (1920, 1080), (90, 80, 70))
        crops = I.crop_party(img)
        self.assertEqual(len(crops), 12)
        self.assertTrue(all(c.height == I.THUMB_H for c in crops))
        for w, h in ((1280, 720), (2560, 1440), (1600, 1000)):
            self.assertEqual(len(I.crop_party(Image.new("RGB", (w, h), (50, 50, 50)))), 12)
        r, path = make()
        feed(r, 1, "p1", "하나")
        self.assertTrue(r.save_party(crops))
        self.assertEqual(len(r.party), 12)
        self.assertTrue((r.party_dir / r.party[0]).exists())
        old = list(r.party)
        feed(r, 1, "p1", "하나")
        self.assertTrue(r.save_party(crops))  # 앞 판은 지난 판으로 넘어가고 파일은 남는다
        self.assertEqual(RouteLog(path).detail(1)["party"], old)
        self.assertTrue((r.party_dir / old[0]).exists())
        r.clear_current()
        self.assertEqual(len(list(r.party_dir.glob("party_*.png"))), 12)  # 지난 판 것만 남는다


class IdentityNameTest(unittest.TestCase):
    def test_match_and_persist(self):
        from geodeonbar import identitynames as IN

        self.assertEqual(IN.match(1, "Lv 65 LCE E.G.O:: 홍염 살"), "LCE E.G.O:: 홍염살")
        self.assertEqual(IN.match(2, "동부 섕크 협회 3과"), "동부 섕크 협회 3과")
        self.assertEqual(IN.match(2, "남부 섕그 협회 5과 부잠"), "남부 섕크 협회 5과 부장")
        self.assertIsNone(IN.match(0, "ㅁㄴ"))
        self.assertEqual(len(IN.SINNERS), 12)
        self.assertTrue(all(IN.NAMES[s] for s in IN.SINNERS))
        r, path = make()
        feed(r, 1, "p1", "하나")
        from PIL import Image
        r.save_party([Image.new("RGB", (60, 60))] * 12)
        r.set_party_names(["a"] + [""] * 11)
        self.assertEqual(RouteLog(path).party_names[0], "a")
        feed(r, 1, "p1", "하나")
        r.save_party([Image.new("RGB", (60, 60))] * 12)  # 새 판이면 이름은 비워진다
        self.assertEqual(r.party_names, [])
        self.assertEqual(RouteLog(path).detail(1)["pnames"][0], "a")


class RunBlessingTest(unittest.TestCase):
    def test_store(self):
        r, path = make()
        r.set_run_blessings([0, 1, 2] + [0] * 7)
        self.assertEqual(RouteLog(path).run_blessings, [0, 1, 2] + [0] * 7)
        feed(r, 1, "p1", "하나")
        r.set_run_blessings([2] * 10, new_run=True)  # 앞 판은 지난 판으로 넘어간다
        self.assertEqual(r.detail(1)["bl"], [0, 1, 2] + [0] * 7)
        self.assertEqual(r.run_blessings, [2] * 10)
        r.set_run_blessings([1] * 3)  # 10개가 아니면 무시
        self.assertEqual(r.run_blessings, [2] * 10)
