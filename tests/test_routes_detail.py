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


class StartGiftTest(unittest.TestCase):
    def test_pick_and_observe_keys(self):
        import tempfile
        from pathlib import Path
        from geodeonbar.routes import PICK_KEY, START_KEY, RouteLog

        with tempfile.TemporaryDirectory() as d:
            r = RouteLog(Path(d) / "routes.json")
            a, b, c = "gift_000023e7", "gift_00002421", "gift_00002431"
            self.assertTrue(r.see_start_gifts(PICK_KEY, [a, b, c]))
            self.assertFalse(r.see_start_gifts(PICK_KEY, [a, b, c]))
            self.assertFalse(r.see_start_gifts(PICK_KEY, [a]))  # 한 번만 적게 읽힘 → 반영 안 함
            self.assertEqual(r.gifts[PICK_KEY], [a, b, c])
            self.assertTrue(r.see_start_gifts(PICK_KEY, [a]))  # 연속 두 번 같으면 반영 (고른 걸 풀었을 때)
            self.assertEqual(r.gifts[PICK_KEY], [a])
            self.assertTrue(r.see_start_gifts(START_KEY, [b, c]))
            self.assertEqual(r.gifts[START_KEY], [b, c])
            self.assertFalse(r.see_start_gifts(7, [a]))
            r2 = RouteLog(Path(d) / "routes.json")  # 저장·불러오기
            self.assertEqual(r2.gifts.get(PICK_KEY), [a])
            self.assertEqual(r2.gifts.get(START_KEY), [b, c])

    def test_start_group_merges_pick_and_observe(self):
        import tempfile
        from pathlib import Path
        from geodeonbar.routes import PICK_KEY, START_KEY, RouteLog

        with tempfile.TemporaryDirectory() as d:
            r = RouteLog(Path(d) / "routes.json")
            a, b, c, e = "gift_000023e7", "gift_00002421", "gift_00002431", "gift_00002432"
            r.see_start_gifts(PICK_KEY, [a])
            r.see_start_gifts(START_KEY, [b, c])
            self.assertEqual(r.start_group(), [b, c, a])  # 관측 -> 시작 선택 순서로 한 줄
            r.set_start_group([c, a, e])  # b 를 지우고 e 를 더함
            self.assertEqual(r.gifts[START_KEY], [c])  # 원래 관측이던 것은 관측에 남는다
            self.assertEqual(sorted(r.gifts[PICK_KEY]), sorted([a, e]))
            self.assertEqual(sorted(r.start_group()), sorted([a, c, e]))
            r.set_start_group([])
            self.assertEqual(r.start_group(), [])


class UnknownInferTest(unittest.TestCase):
    def test_unknown_goes_to_floor_of_its_pack(self):
        import tempfile
        from pathlib import Path
        from geodeonbar.routes import RouteLog
        owners = {"gift_00000001": {"P1", "팩하나"}, "gift_00000002": {"P2", "팩둘"}, "gift_00000003": {"P1", "P2"}}
        r = RouteLog(Path(tempfile.mkdtemp()) / "r.json")
        r.owner_lookup = lambda g: owners.get(g, set())
        r.note_owned(["gift_00000001", "gift_00000002", "gift_00000003"])
        self.assertEqual(sorted(r.unknown), ["gift_00000001", "gift_00000002", "gift_00000003"])
        r.set_floor_pack(1, PackRef("P1", "팩하나"))
        self.assertEqual(r.gifts.get(1), ["gift_00000001", "gift_00000003"])  # 그 팩이 적힌 층이 하나뿐이면 옮긴다
        r.set_floor_pack(3, PackRef("P2", "팩둘"))
        self.assertEqual(r.gifts.get(3), ["gift_00000002"])
        self.assertEqual(r.unknown, [])
        r.owner_lookup = lambda g: {"P1", "P2"}  # 두 팩이 다 적힌 뒤라 어느 층인지 모르는 기프트는 그대로 둔다
        r.note_owned(["gift_00000009"])
        self.assertEqual(r.unknown, ["gift_00000009"])


class PartyManualTest(unittest.TestCase):
    def test_manual_slot_is_kept_and_saved(self):
        d = Path(tempfile.mkdtemp())
        r = RouteLog(d / "r.json")
        r.set_party_names(["a", "b"] + [""] * 10)
        r.set_party_names(["a", "B2"] + [""] * 10, manual=1)
        r.set_party_names(["x", "y", "z"] + [""] * 9)  # 화면에서 자동으로 읽은 이름은 직접 고른 칸을 덮어쓰지 않는다
        self.assertEqual(r.party_names[:3], ["x", "B2", "z"])
        self.assertEqual(r.party_manual, [1])
        r2 = RouteLog(d / "r.json")
        self.assertEqual((r2.party_manual, r2.party_names[1]), ([1], "B2"))
        self.assertEqual(r2.detail(0)["pm"], [1])


class IdentityImagesTest(unittest.TestCase):
    def test_every_name_has_an_image(self):
        from geodeonbar import identityimgs as II, identitynames as IN
        for slot, s in enumerate(IN.SINNERS):
            for name in [IN.BASE, *IN.NAMES[s]]:
                im = II.load(slot, name)
                self.assertIsNotNone(im, (s, name))
                self.assertGreaterEqual(im.height, 96)  # 편성 화면에서 자르는 그림과 같은 비율, 더 큰 원본은 허용
                self.assertAlmostEqual(im.width / im.height, 77 / 96, delta=0.02, msg=im.size)
        self.assertIsNone(II.load(0, "없는 이름"))


class GiftGroupTest(unittest.TestCase):
    def test_groups(self):
        from pathlib import Path
        from geodeonbar import giftgroups as GG
        from geodeonbar.repository import PackRepository, normalize
        self.assertEqual(GG.groups_of("워프특급 살인사건 BokGak"), "ACDE")
        self.assertEqual(GG.groups_of("속하지 못하는"), "AB")
        self.assertEqual(GG.groups_of("4호선 - 제 3 구간"), "I")
        self.assertEqual(GG.groups_of("끝나지 않는 행렬"), "GIJ")
        self.assertEqual(GG.groups_of("마음이 어긋나는"), "AFH")
        self.assertIsNone(GG.groups_of("LCB 정기검진"))  # 키워드 기프트 팩은 그룹 표기가 없다
        self.assertEqual(GG.keywords_of("심야청소 BokGak"), ["파열"])
        repo = PackRepository(Path(__file__).resolve().parent.parent / "LimbusOverlay")
        have = {normalize(g.name) for g in repo.general} | {normalize(g.name) for p in repo.packs for g in p.gifts}  # 팩 고유 기프트가 된 이름도 인정
        for letter, names in GG.GROUPS.items():  # 그룹 목록의 이름이 전부 일반 기프트 데이터에 있어야 한다
            for n in names:
                self.assertIn(normalize(n), have, (letter, n))
        ab = {g.name for g in repo.group_gifts("속하지 못하는")}
        self.assertIn("도착증", ab)
        self.assertNotIn("특별 계약", ab)  # 그룹 D 는 AB 팩에 안 나온다
        lcb = {g.name for g in repo.group_gifts("LCB 정기검진 BokGak")}
        self.assertIn("융해된 파라핀", lcb)  # 화상 키워드
        self.assertIn("부서진 리볼버", lcb)  # 파열 키워드
        self.assertNotIn("훔쳐온 불꽃", lcb)  # 합성 기프트 제외
        self.assertNotIn("극독성 외피", lcb)  # 진동은 안 나온다
        night = {g.name for g in repo.group_gifts("심야청소")}
        self.assertIn("부서진 리볼버", night)
        self.assertNotIn("융해된 파라핀", night)
        for pack in ("속하지 못하는", "LCB 정기검진", "베어낼 것", "1호선"):  # 확률로 뜨는 기프트는 모든 팩에
            self.assertIn("신검합일", {g.name for g in repo.group_gifts(pack)})
        from geodeonbar.generalgifts import RANDOM
        for ns in GG.SIN_GIFTS.values():  # 죄악 속성 기프트 이름도 전부 일반 기프트 데이터에 있어야 한다
            for n in ns:
                self.assertIn(normalize(n), have, n)
        self.assertEqual(GG.sin_of("해방된 분노 BokGak"), "분노")
        for pack in ("억눌린 분노", "해방된 분노", "감정에 짓눌리는 것"):
            wr = {g.name for g in repo.group_gifts(pack)}
            self.assertTrue({"지옥나비의 꿈", "적색 지령", "도착증", "수술용 메스"} <= wr, pack)  # 분노 속성 + 범용
            self.assertNotIn("작열우모", wr)  # 색욕 속성은 안 나온다
            self.assertNotIn("훔쳐온 불꽃", wr)  # 합성 기프트는 드롭되지 않는다
            self.assertNotIn("황홀경", wr)
            self.assertTrue(set(RANDOM) <= wr)
        slash = {g.name for g in repo.group_gifts("베어낼 것")}
        self.assertTrue({"결의", "수술용 메스", "도착증"} <= slash)  # 참격 + 범용
        self.assertNotIn("동티", slash)  # 타격 기프트
        self.assertIn("동티", {g.name for g in repo.group_gifts("바스라질 것")})
        self.assertEqual(len(repo.group_gifts("화왕지절")), len(repo.general))  # 모르는 팩은 전부
