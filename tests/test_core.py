import json
import sys
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from geodeonbar.analyzer import DetectionResult, ScreenAnalyzer  # noqa: E402
from geodeonbar.layout import compute_ocr_rois  # noqa: E402
from geodeonbar.repository import PackRepository, normalize  # noqa: E402
from geodeonbar.tracker import RunTracker  # noqa: E402

DATA = ROOT / "LimbusOverlay"


class ScriptedAnalyzer(ScreenAnalyzer):
    """OCR 엔진 대신 ROI 이름 -> 텍스트 사전으로 응답."""

    def __init__(self, repo, script):
        super().__init__(repo, ocr=None)
        self.script = script

    def _recognize(self, frame, rect, name, boost=False):
        text = self.script.get(name, "")
        self.trace[name] = text
        return text


def blank(w=1920, h=1080):
    return Image.new("RGB", (w, h), (20, 20, 20))


class LayoutTest(unittest.TestCase):
    def test_1080p_values(self):
        r = compute_ocr_rois(1920, 1080)
        # cx=960, refW=1920 -> 960-480=480 .. 1440 / y 0.14*1080=151.2->151, 0.31*1080=334.8->335
        # (기준 화면에서 구한 값을 옮기는 방식이라 반올림으로 1~2픽셀 다를 수 있다. 자세한 비교는 test_ratio_rois.py)
        for got, want in ((r.acquire_header, (480, 151, 1440, 335)), (r.map_floor_pack, (0, 22, 702, 497))):
            self.assertLessEqual(max(abs(a - b) for a, b in zip(tuple(got), want)), 2, (tuple(got), want))
        self.assertEqual(len(r.theme_gift_slots), 10)
        self.assertEqual(len(r.obs_slots), 3)

    def test_other_aspect_ratios_stay_inside(self):
        for w, h in [(1280, 720), (2560, 1440), (3440, 1440), (1600, 900), (800, 600)]:
            for _, rc in compute_ocr_rois(w, h).named():
                self.assertTrue(0 <= rc.left < rc.right <= w, (w, h, rc))
                self.assertTrue(0 <= rc.top < rc.bottom <= h, (w, h, rc))


class MatchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = PackRepository(DATA)

    def test_loaded(self):
        self.assertGreater(len(self.repo.packs), 10)

    def test_gift_exact_and_typo(self):
        self.assertEqual(self.repo.match_gift_from_ocr("흑단 브로치").name, "흑단 브로치")
        self.assertEqual(self.repo.match_gift_from_ocr("흑단 브로지").name, "흑단 브로치")  # 1글자 오인식
        self.assertEqual(self.repo.match_gift_from_ocr("[획득] 갇힌구더기\n").name, "갇힌 구더기")
        self.assertIsNone(self.repo.match_gift_from_ocr("완전히 다른 글자들 abc"))
        self.assertIsNone(self.repo.match_gift_from_ocr(""))

    def test_pack_match(self):
        p = self.repo.match_pack_from_ocr("3층 탐사 중\n공장 자동화")
        self.assertEqual(p.pack_name, "공장 자동화")
        p = self.repo.match_pack_from_ocr("12층 탐사 중\n공장자동화")
        self.assertEqual(p.pack_name, "공장 자동화")
        self.assertIsNone(self.repo.match_pack_from_ocr("3층 탐사 중"))

    def test_pack_match_by_cover(self):
        """카드 그림이 팩 표지와 같으면 그림만으로 팩을 찾는다 (크기가 달라도)."""
        from PIL import Image
        pk = next(p for p in self.repo.packs if p.pack_name == "헬스치킨")
        cover = self.repo.load_pack_cover(pk).convert("RGB")
        card = cover.resize((218, 397), Image.Resampling.BILINEAR)
        self.assertEqual(self.repo.match_pack_by_cover(card, 2).pack_name, "헬스치킨")
        self.assertIsNone(self.repo.match_pack_by_cover(Image.new("RGB", (218, 397), (30, 30, 30)), 2))

    def test_pack_match_wrapped_name(self):
        """팩 이름이 두 줄로 꺾여 읽혀도(헬스 / 치킨) 찾는다."""
        for t in ("헬스\n치킨", "2층 탐사 중\n헬스\n치킨", "헬스 치킨", "헬스치킨"):
            self.assertEqual(self.repo.match_pack_from_ocr(t).pack_name, "헬스치킨", t)

    def test_icon_matching_accuracy(self):
        """아이콘(비율 유지)을 슬롯 안에 80% 크기로 넣었을 때: 오답은 거의 없고 대부분 맞혀야 한다.

        애매하면 None 을 돌려주는 보수적인 매처라 recall 은 100% 가 아니다 (원본 동일).
        """
        ok = none = wrong = 0
        seen = set()
        for pack in self.repo.packs:
            for g in pack.gifts:
                if g.id in seen:
                    continue
                seen.add(g.id)
                icon = self.repo.load_gift_icon(g)
                if icon is None:
                    continue
                s = 128 / max(icon.size)
                small = icon.resize((round(icon.width * s), round(icon.height * s)), Image.Resampling.LANCZOS)
                slot = Image.new("RGBA", (160, 160), (36, 29, 26, 255))
                slot.alpha_composite(small, ((160 - small.width) // 2, (160 - small.height) // 2))
                got = self.repo.match_gift_by_icon(slot.convert("RGB"))
                if got is None:
                    none += 1
                elif got.id == g.id:
                    ok += 1
                else:
                    wrong += 1
        total = ok + none + wrong
        print(f"\n[icon match] ok={ok} none={none} wrong={wrong} / {total}")
        self.assertGreater(total, 100)
        self.assertGreater(ok / total, 0.8)
        self.assertLess(wrong / total, 0.03)

    def test_empty_slot_not_matched(self):
        slot = Image.new("RGB", (160, 160), (36, 29, 26))
        self.assertIsNone(self.repo.match_gift_by_icon(slot))


class WindowMatchTest(unittest.TestCase):
    def test_match_by_process_or_title(self):
        from geodeonbar.capture import matches_game

        titles, exes = ["limbuscompany"], ["limbuscompany.exe"]
        # 제목이 달라도 프로세스 이름이면 매칭
        self.assertIn("프로세스", matches_game("림버스 컴퍼니", "LimbusCompany.exe", titles, exes))
        self.assertIn("창 제목", matches_game("Limbus Company", "unknown.exe", titles, exes))
        # 브라우저 탭 제목(부분 일치)은 오탐하지 않음
        self.assertIsNone(matches_game("Limbus Company - 나무위키 - Chrome", "chrome.exe", titles, exes))
        self.assertIsNone(matches_game("메모장", "notepad.exe", titles, exes))


class SecurityTest(unittest.TestCase):
    def test_icon_path_traversal_blocked(self):
        repo = PackRepository(DATA)
        self.assertIsNotNone(repo.safe_icon_path("icons/흑단 브로치.png"))
        for bad in ["../packs.json", "icons/../../etc/passwd", "/etc/passwd", "C:/Windows/win.ini", "icons/../packs.json"]:
            self.assertIsNone(repo.safe_icon_path(bad), bad)


class AnalyzerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = PackRepository(DATA)

    def run_script(self, script, frame=None, packs=()):
        an = ScriptedAnalyzer(self.repo, script)
        an.hint_pack_ids = frozenset(packs)  # 이번 판에서 고른 팩 (추적기가 알려 주는 값)
        return an.analyze_frame(frame or blank())

    def test_acquire_popup(self):
        r = self.run_script({"acquire_header": "E.G.O 기프트를 획득했습니다.", "acquire_name": "흑단 브로치"})
        self.assertEqual(len(r.newly_acquired), 1)
        self.assertFalse(r.is_dungeon_map)

    def test_observation_screen(self):
        r = self.run_script(
            {
                "obs_header": "선택한 E.G.O 기프트",
                "obs_slot0": "흑단 브로치\n설명",
                "obs_slot1": "갇힌 구더기",
                "obs_slot2": "알 수 없음",
            }
        )
        self.assertEqual(len(r.newly_acquired), 2)

    def test_map(self):
        r = self.run_script({"map_floor_pack": "5층 탐사 중\n공장 자동화"})
        self.assertTrue(r.is_dungeon_map)
        self.assertEqual(r.floor, 5)
        self.assertEqual(self.repo.get_pack_by_id(r.pack_id).pack_name, "공장 자동화")

    def test_floor_out_of_range_ignored(self):
        r = self.run_script({"map_floor_pack": "99층 탐사 중"})
        self.assertIsNone(r.floor)

    def test_shop(self):
        r = self.run_script({"map_floor_pack": "상점"})
        self.assertTrue(r.is_shop_or_rest)

    def test_nothing(self):
        r = self.run_script({})
        self.assertFalse(r.is_dungeon_map or r.is_shop_or_rest or r.newly_acquired)

    def test_owned_list_icons(self):
        """보유 목록 모달: 주황 탭 + 슬롯 아이콘 이미지 매칭."""
        frame = blank()
        rois = compute_ocr_rois(frame.width, frame.height)
        tab = rois.owned_tab_box
        frame.paste((230, 130, 20), tuple(tab))
        gifts = [g for p in self.repo.packs for g in p.gifts]
        picks = []
        seen = set()
        for g in gifts:
            if g.id not in seen and self.repo.load_gift_icon(g) is not None:
                seen.add(g.id)
                picks.append(g)
            if len(picks) == 3:
                break
        for slot, g in zip(rois.theme_gift_slots, picks):
            sz = slot.width
            bg = Image.new("RGBA", (sz, sz), (36, 29, 26, 255))
            ic = self.repo.load_gift_icon(g).resize((int(sz * 0.72),) * 2, Image.Resampling.LANCZOS)
            off = int(sz * 0.14)
            bg.alpha_composite(ic, (off, off))
            frame.paste(bg.convert("RGB"), (slot.left, slot.top))
        r = self.run_script({"gift_list_header": "보유 E.G.O 기프트"}, frame, packs={pid for g in picks for pid in self.repo.gift_packs(g.id)})
        self.assertTrue(r.is_shop_or_rest)
        self.assertTrue({g.id for g in picks} <= r.newly_acquired, (picks, r))


class TrackerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = PackRepository(DATA)
        cls.pack = next(p for p in cls.repo.packs if p.gifts)

    def map_result(self, floor=1, pack=None):
        return DetectionResult(floor=floor, pack_id=pack.pack_id if pack else None, is_dungeon_map=True)

    def test_show_update_hide(self):
        t = RunTracker(self.repo)
        a = t.step(self.map_result(1, self.pack))
        self.assertEqual(a.kind, "show")
        self.assertEqual(a.pack.pack_id, self.pack.pack_id)
        self.assertIsNone(t.step(self.map_result(1, self.pack)))  # 변화 없음
        # 획득 팝업(맵 아님) 1프레임 -> 아직 숨기지 않음, 상태만 누적
        g = self.pack.gifts[0]
        self.assertIsNone(t.step(DetectionResult(newly_acquired={g.id})))
        # 다음 맵 프레임에서 획득 표시가 반영돼 갱신
        a = t.step(self.map_result(1, self.pack))
        self.assertIn(g.id, a.acquired)
        # 비맵 2프레임 -> 숨김
        self.assertIsNone(t.step(DetectionResult()))
        self.assertEqual(t.step(DetectionResult()).kind, "hide")
        # 다시 맵 -> 다시 표시
        self.assertEqual(t.step(self.map_result(1, self.pack)).kind, "show")

    def test_no_pack_shows_empty_message(self):
        t = RunTracker(self.repo)
        a = t.step(self.map_result(3, None))
        self.assertEqual(a.kind, "show")
        self.assertTrue(a.empty_message)

    def test_floor_change_updates(self):
        t = RunTracker(self.repo)
        t.step(self.map_result(1, self.pack))
        t.step(self.map_result(2, self.pack))  # 팩이 그대로인 층 변화는 오독일 수 있어 연속 3번 읽혀야 받아들인다
        t.step(self.map_result(2, self.pack))
        self.assertEqual(t.state.floor, 1)
        a = t.step(self.map_result(2, self.pack))
        self.assertEqual(a.kind, "show")
        self.assertEqual(t.state.floor, 2)

    def test_reset_clears_run(self):
        t = RunTracker(self.repo)
        t.step(DetectionResult(newly_acquired={"x"}))
        self.assertEqual(t.reset().kind, "hide")
        self.assertEqual(len(t.state.acquired), 0)


class AcquireRoiTest(unittest.TestCase):
    def test_header_covers_popup_title(self):
        # 실제 1678x977 화면에서 '기프트를 획득했습니다' 글자는 높이의 26% 근처에 있다
        from geodeonbar.layout import compute_ocr_rois
        r = compute_ocr_rois(1678, 977).acquire_header
        self.assertLess(r.top, 977 * 0.245)
        self.assertGreater(r.bottom, 977 * 0.29)
        self.assertLess(r.left, 605)
        self.assertGreater(r.right, 1085)


class AcquireNameVariantTest(unittest.TestCase):
    def test_falls_back_to_other_variants(self):
        from PIL import Image
        from geodeonbar.analyzer import ScreenAnalyzer
        from geodeonbar.repository import PackRepository

        repo = PackRepository(ROOT / "LimbusOverlay") if "ROOT" in globals() else None
        if repo is None:
            self.skipTest("repo path unknown")
        calls = []

        class Ocr:
            def recognize(self, img):
                calls.append(img.size)
                if len(calls) == 1:
                    return "E.G.O 기프트를 획득했습니다."  # 헤더
                return "" if len(calls) < 4 else "흑단 브로치"  # 앞 변형은 실패, 뒤 변형에서 성공

        r = ScreenAnalyzer(repo, Ocr()).analyze_frame(Image.new("RGB", (1339, 778)))
        self.assertEqual(len(r.newly_acquired), 1)
        self.assertGreaterEqual(len(calls), 4)


class FloorReadTest(unittest.TestCase):
    def test_floor_regex_tolerates_misread_char(self):
        from geodeonbar.analyzer import _floor_from
        self.assertEqual(_floor_from("6층 탐사 중"), 6)
        self.assertEqual(_floor_from("6증 탐사 중"), 6)  # 깜빡일 때 층 -> 증
        self.assertEqual(_floor_from("10 충탐사"), 10)
        self.assertIsNone(_floor_from("47 247 66 41"))  # 재화 숫자는 층이 아니다
        self.assertIsNone(_floor_from("99층"))

    def test_second_pass_reads_dim_label(self):
        from PIL import Image
        from geodeonbar.analyzer import ScreenAnalyzer
        import numpy as np

        repo = PackRepository(ROOT / "LimbusOverlay")
        pack = repo.packs[0]

        class Ocr:
            n = 0

            def recognize(self, img):
                Ocr.n += 1
                if img.height <= 150:  # 층 글자 한 줄만 잘라 낸 그림
                    return "7증 탐사 중"
                return "탐사 중\n" + pack.pack_name  # 넓은 영역에서는 층 숫자는 못 읽고 팩 이름만 읽힘

        arr = np.zeros((777, 1337, 3), dtype=np.uint8)
        arr[100:140, 40:260] = 70  # 어두운 회색 글자 자리
        r = ScreenAnalyzer(repo, Ocr()).analyze_frame(Image.fromarray(arr))
        self.assertTrue(r.is_dungeon_map)
        self.assertEqual(r.floor, 7)
        self.assertEqual(r.pack_id, pack.pack_id)

    def test_tracker_guesses_next_floor_on_new_pack(self):
        repo = PackRepository(ROOT / "LimbusOverlay")
        a, b, c = repo.packs[0], repo.packs[1], repo.packs[2]
        t = RunTracker(repo)
        mk = lambda p, f=None: DetectionResult(floor=f, pack_id=p.pack_id, is_dungeon_map=True)
        t.step(mk(a, 5))
        self.assertEqual(t.state.floor, 5)
        t.step(mk(b))  # 같은 맵 화면에서 팩 이름만 바뀐 것은 층이 올라간 게 아니다 (1층인데 3층으로 들어가던 문제)
        self.assertEqual(t.state.floor, 5)
        off = DetectionResult(floor=None, pack_id=None, is_dungeon_map=False)
        t.step(off)
        t.step(off)  # 전투·이벤트로 맵을 벗어났다 돌아오면
        t.step(mk(c))  # 새 팩인데 층을 못 읽음 -> 6층으로 짐작
        self.assertEqual(t.state.floor, 6)
        t.step(mk(a))  # 이미 본 팩으로 잠깐 되돌아가도 늘리지 않는다
        self.assertEqual(t.state.floor, 6)
        t.step(mk(c, 9))  # 읽히면 읽은 값이 우선
        self.assertEqual(t.state.floor, 9)

    def test_tracker_no_guess_without_previous_floor(self):
        repo = PackRepository(ROOT / "LimbusOverlay")
        a, b = repo.packs[0], repo.packs[1]
        t = RunTracker(repo)
        mk = lambda p, f=None: DetectionResult(floor=f, pack_id=p.pack_id, is_dungeon_map=True)
        t.step(mk(a))
        t.step(mk(b))
        self.assertIsNone(t.state.floor)


class PackLockTest(unittest.TestCase):
    def _frame(self):
        from PIL import Image
        import numpy as np
        arr = np.zeros((777, 1337, 3), dtype=np.uint8)
        arr[100:140, 40:260] = 70
        return Image.fromarray(arr)

    def test_pack_name_not_reread_while_on_same_map(self):
        repo = PackRepository(ROOT / "LimbusOverlay")
        pack = repo.packs[0]
        calls = {"wide": 0}
        state = {"floor": "7층"}

        class Ocr:
            def recognize(self, img):
                if img.height <= 150:  # 층 줄만
                    return state["floor"] + " 탐사 중"
                calls["wide"] += 1
                return state["floor"] + " 탐사 중\n" + pack.pack_name

        an = ScreenAnalyzer(repo, Ocr())
        fr = self._frame()
        r1 = an.analyze_frame(fr)
        self.assertEqual((r1.floor, r1.pack_id), (7, pack.pack_id))
        wide_after_first = calls["wide"]
        for _ in range(3):
            r = an.analyze_frame(fr)
            self.assertEqual((r.floor, r.pack_id, r.is_dungeon_map), (7, pack.pack_id, True))
        self.assertEqual(calls["wide"], wide_after_first)  # 팩 이름은 다시 읽지 않음
        state["floor"] = "8층"  # 층이 바뀌면 새 맵 -> 다시 읽는다
        r = an.analyze_frame(fr)
        self.assertEqual(r.floor, 8)
        self.assertGreater(calls["wide"], wide_after_first)

    def test_lock_released_when_leaving_map(self):
        repo = PackRepository(ROOT / "LimbusOverlay")
        pack = repo.packs[0]
        seq = {"map": True}

        class Ocr:
            def recognize(self, img):
                if not seq["map"]:
                    return ""
                if img.height <= 150:
                    return "7층 탐사 중"
                return "7층 탐사 중\n" + pack.pack_name

        an = ScreenAnalyzer(repo, Ocr())
        fr = self._frame()
        an.analyze_frame(fr)
        self.assertIsNotNone(an._lock)
        seq["map"] = False
        an.analyze_frame(fr)
        self.assertIsNone(an._lock)


class RecommendRenderTest(unittest.TestCase):
    def test_recommend_adds_tag_and_border(self):
        from geodeonbar.overlay_render import RECO, render_overlay
        repo = PackRepository(ROOT / "LimbusOverlay")
        pack = repo.packs[0]
        plain = render_overlay(repo, pack, frozenset(), 48)
        rec = render_overlay(repo, pack, frozenset(), 48, False, True)
        self.assertGreater(rec.height, plain.height)
        px = rec.convert("RGB").getdata()
        self.assertIn(RECO, set(px))
        self.assertNotIn(RECO, set(plain.convert("RGB").getdata()))

    def test_action_carries_floor(self):
        repo = PackRepository(ROOT / "LimbusOverlay")
        t = RunTracker(repo)
        a = t.step(DetectionResult(floor=4, pack_id=repo.packs[0].pack_id, is_dungeon_map=True))
        self.assertEqual(a.floor, 4)


class PackSelectTest(unittest.TestCase):
    def _frame(self):
        from PIL import Image
        return Image.new("RGB", (1333, 772), (70, 70, 80))  # 카드 5장이 있는 밝기

    def test_reads_title_floor_and_card_packs(self):
        from geodeonbar.layout import pack_select_slots, pack_select_title
        repo = PackRepository(ROOT / "LimbusOverlay")
        names = [repo.packs[i].pack_name for i in (3, 5, 7, 9, 11)]
        title = pack_select_title(1333, 772)
        slots = pack_select_slots(1333, 772)
        texts = {"pack_select_name0": names[0], "pack_select_name1": names[1],
                 "pack_select_name3": names[3], "pack_select_name4": names[4]}

        class Scripted(ScreenAnalyzer):
            def _read_pack_select_title(self, frame):
                return "3층비마의선택"  # 제목이 많이 틀리게 읽혀도 숫자와 '선택'만 있으면 된다

            def _recognize(self, frame, rect, name, boost=False):
                self.trace[name] = texts.get(name, "")
                return self.trace[name]

        r = Scripted(repo, None).analyze_frame(self._frame())
        self.assertFalse(r.is_dungeon_map)
        floor, entries = r.pack_select
        self.assertEqual(floor, 3)
        self.assertEqual([pid for _c, pid in entries],
                         [repo.packs[3].pack_id, repo.packs[5].pack_id, None, repo.packs[9].pack_id, repo.packs[11].pack_id])
        self.assertEqual([tuple(c) for c, _p in entries], [tuple(c) for c, _n in slots])
        self.assertEqual(len(slots), 5)
        self.assertTrue(title.width > 0)

    def test_not_select_screen_is_ignored(self):
        repo = PackRepository(ROOT / "LimbusOverlay")

        class Ocr:
            def recognize(self, img):
                return "전투 승리"

        r = ScreenAnalyzer(repo, Ocr()).analyze_frame(self._frame())
        self.assertIsNone(r.pack_select)

    def test_three_card_layout_detected_from_dark_ends(self):
        from PIL import Image, ImageDraw
        from geodeonbar.layout import pack_select_slots
        five = pack_select_slots(1337, 777, 5)
        three = pack_select_slots(1337, 777, 3)
        self.assertEqual(len(three), 3)
        self.assertGreater(three[1][0].left, five[2][0].left)  # 가운데 카드가 조금 오른쪽
        img = Image.new("RGB", (1337, 777), (5, 5, 10))
        d = ImageDraw.Draw(img)
        for card, _n in three:
            d.rectangle(tuple(card), fill=(90, 90, 100))
        self.assertEqual(ScreenAnalyzer._pack_select_count(img), 3)
        for card, _n in five:
            d.rectangle(tuple(card), fill=(90, 90, 100))
        self.assertEqual(ScreenAnalyzer._pack_select_count(img), 5)

class PackSelectTitleTest(unittest.TestCase):
    def test_title_tries_variants_until_selection_word_found(self):
        from PIL import Image
        repo = PackRepository(ROOT / "LimbusOverlay")
        calls = []

        class Ocr:
            def recognize(self, img):
                calls.append(img.size)
                return "" if len(calls) < 3 else "1층 테마팩 선택"  # 앞의 두 방식은 통째로 비어 돌아옴

        an = ScreenAnalyzer(repo, Ocr())
        t = an._read_pack_select_title(Image.new("RGB", (1337, 777), (20, 20, 30)))
        self.assertEqual(t, "1층테마팩선택")
        self.assertEqual(len(calls), 3)

    def test_selection_word_without_pack_names_is_not_select_screen(self):
        from PIL import Image
        repo = PackRepository(ROOT / "LimbusOverlay")

        class Ocr:
            def recognize(self, img):
                return "기프트 선택"

        r = ScreenAnalyzer(repo, Ocr()).analyze_frame(Image.new("RGB", (1337, 777), (70, 70, 80)))
        self.assertIsNone(r.pack_select)


class PackSelectClearTest(unittest.TestCase):
    def _worker(self):
        import queue
        from geodeonbar.worker import Worker
        q = queue.Queue()
        return Worker(None, lambda: None, lambda: None, q), q

    def test_cleared_right_after_screen_ends(self):
        w, q = self._worker()
        repo = PackRepository(ROOT / "LimbusOverlay")
        tr = RunTracker(repo)
        sel = DetectionResult(pack_select=(1, []))
        w._post_pack_select(sel, tr, (0, 0, 10, 10))
        w._post_pack_select(DetectionResult(), tr, (0, 0, 10, 10))
        kinds = [(m.kind, m.payload is None) for m in [q.get_nowait() for _ in range(q.qsize())]]
        self.assertEqual(kinds, [("pack_select", False), ("pack_select", True)])

    def test_cleared_when_game_window_gone(self):
        w, q = self._worker()
        repo = PackRepository(ROOT / "LimbusOverlay")
        w._post_pack_select(DetectionResult(pack_select=(1, [])), RunTracker(repo), (0, 0, 10, 10))
        w._clear_pack_select()
        w._clear_pack_select()  # 두 번 불러도 한 번만 보낸다
        msgs = [q.get_nowait() for _ in range(q.qsize())]
        self.assertEqual([m.payload is None for m in msgs], [False, True])


if __name__ == "__main__":
    unittest.main(verbosity=2)


class ProgressPanelTest(unittest.TestCase):
    """판 도중에 앱을 켰을 때 던전 입구 화면 우측 '탐사 현황' 패널에서 층과 팩을 읽는다."""

    @classmethod
    def setUpClass(cls):
        from pathlib import Path
        from geodeonbar.repository import PackRepository
        cls.repo = PackRepository(Path(__file__).resolve().parents[1] / "LimbusOverlay")

    def _analyze(self, head, pack, size=(1339, 778)):
        from PIL import Image
        from geodeonbar.analyzer import ScreenAnalyzer
        from geodeonbar.layout import compute_ocr_rois
        rois = compute_ocr_rois(*size)
        sizes = {(rois.progress_head.width, rois.progress_head.height): head}
        sizes.update({(rois.progress_pack.width, rois.progress_pack.height): pack,
                      (rois.progress_pack.width * 2, rois.progress_pack.height * 2): pack})

        class Ocr:
            def recognize(self, img):
                return sizes.get(img.size, "")

        an = ScreenAnalyzer(self.repo, Ocr())
        return an.analyze_frame(Image.new("RGB", size, (10, 10, 12)))

    def test_reads_floor_and_pack_without_mode_tag(self):
        pk = self.repo.packs[7]
        r = self._analyze("탐사 현황   시지프의 거울 3층", f"{pk.pack_name} [HARD]")
        self.assertEqual((r.floor, r.pack_id, r.is_dungeon_map), (3, pk.pack_id, True))

    def test_other_screens_are_not_mistaken(self):
        r = self._analyze("", "사랑할 수 없는 [HARD]")  # 헤더가 안 읽히면 패널이 아니다
        self.assertFalse(r.is_dungeon_map)
        r = self._analyze("탐사 현황   시지프의 거울", "사랑할 수 없는 [HARD]")  # 층이 없으면 건너뜀
        self.assertFalse(r.is_dungeon_map)

    def test_unknown_pack_keeps_floor(self):
        r = self._analyze("탐사 현황   시지프의 거울 9층", "없는이름 [NORMAL]")
        self.assertEqual((r.floor, r.pack_id, r.is_dungeon_map), (9, None, True))


class AcquireIconFallbackTest(unittest.TestCase):
    """E.G.O 합성 화면의 획득 팝업: 이름 글자를 못 읽어도 아이콘 그림으로 기프트를 찾는다."""

    @classmethod
    def setUpClass(cls):
        cls.repo = PackRepository(ROOT / "LimbusOverlay")
        cls.frame = Image.open(ROOT / "tests" / "fixtures" / "fusion_acquire.jpg").convert("RGB")

    def test_icon_rescues_unreadable_name(self):
        class Ocr:
            def recognize(self, img):
                return "E.G.O 기프트를 획득했습니다." if img.height > 100 else ""  # 이름 배지는 읽지 못함

        an = ScreenAnalyzer(self.repo, Ocr())
        pk = next(p for p in self.repo.packs if any(g.name == "뜨거운 육즙 다리살" for g in p.gifts))
        an.hint_pack_ids = frozenset({pk.pack_id}); an.hint_pack_id = pk.pack_id  # 지금 진행 중인 팩
        r = an.analyze_frame(self.frame)
        self.assertFalse(r.newly_acquired)  # 그림만으로는 한 프레임에 확정하지 않는다 (연속 두 번 같아야 함)
        r = an.analyze_frame(self.frame)
        names = {g.name for p in self.repo.packs for g in p.gifts if g.id in r.newly_acquired}
        self.assertEqual(names, {"뜨거운 육즙 다리살"})

    def test_icon_not_used_when_run_packs_unknown(self):
        class Ocr:
            def recognize(self, img):
                return "E.G.O 기프트를 획득했습니다." if img.height > 100 else ""

        an = ScreenAnalyzer(self.repo, Ocr())
        r = an.analyze_frame(self.frame)  # 고른 팩을 몰라도 그림이 아주 확실하면 팩 기프트로 보되, 연속 두 번 같게 나와야 확정
        self.assertFalse(r.newly_acquired)
        r = an.analyze_frame(self.frame)
        self.assertEqual({g.name for p in self.repo.packs for g in p.gifts if g.id in r.newly_acquired}, {"뜨거운 육즙 다리살"})

    def test_icon_not_used_while_pack_changing(self):
        class Ocr:
            def recognize(self, img):
                return "E.G.O 기프트를 획득했습니다." if img.height > 100 else ""

        an = ScreenAnalyzer(self.repo, Ocr())
        an.hint_pack_ids = frozenset(p.pack_id for p in self.repo.packs)  # 팩을 골랐어도 지금 진행 팩을 모르면(바뀌는 중) 그림으로 확정 안 함
        self.assertFalse(an.analyze_frame(self.frame).newly_acquired)  # 첫 프레임은 보류
        r = an.analyze_frame(self.frame)  # 그림이 아주 확실하면 두 번째 프레임에서 확정
        self.assertEqual({g.name for p in self.repo.packs for g in p.gifts if g.id in r.newly_acquired}, {"뜨거운 육즙 다리살"})
        self.assertTrue(an.popup_seen)

    def test_icon_not_used_for_other_pack_gift(self):
        class Ocr:
            def recognize(self, img):
                return "E.G.O 기프트를 획득했습니다." if img.height > 100 else ""

        an = ScreenAnalyzer(self.repo, Ocr())
        other = next(p for p in self.repo.packs if not any(g.name == "뜨거운 육즙 다리살" for g in p.gifts))
        an.hint_pack_ids = frozenset({other.pack_id}); an.hint_pack_id = other.pack_id  # 다른 팩을 진행 중이면 그 팩 기프트만 후보
        an.analyze_frame(self.frame)  # 다른 팩을 진행 중이어도 그림이 아주 확실하면 (연속 두 번 같을 때) 그 기프트로 본다
        r = an.analyze_frame(self.frame)
        names = {g.name for p in self.repo.packs for g in p.gifts if g.id in r.newly_acquired}
        self.assertEqual(names, {"뜨거운 육즙 다리살"})

    def test_icon_not_used_without_acquire_header(self):
        class Ocr:
            def recognize(self, img):
                return ""

        r = ScreenAnalyzer(self.repo, Ocr()).analyze_frame(self.frame)
        self.assertFalse(r.newly_acquired)


class FastWatchTest(unittest.TestCase):
    """빨리 닫히는 창을 놓치지 않으려는 화면 변화 감지."""

    def test_popup_change_is_detected_but_noise_is_not(self):
        from geodeonbar.worker import CHANGE_LEVEL, frame_signature, signature_distance

        base = Image.new("RGB", (1600, 900), (28, 24, 20))
        same = base.copy()
        noisy = base.copy()
        noisy.paste((40, 34, 28), (100, 100, 160, 140))  # 작은 움직임
        popup = base.copy()
        popup.paste((8, 6, 5), (0, 0, 1600, 900))  # 화면 전체가 어두워지고
        popup.paste((200, 170, 90), (480, 200, 1120, 700))  # 팝업 창이 뜬다
        sig = frame_signature(base)
        self.assertLess(signature_distance(sig, frame_signature(same)), 0.5)
        self.assertLess(signature_distance(sig, frame_signature(noisy)), CHANGE_LEVEL)
        self.assertGreaterEqual(signature_distance(sig, frame_signature(popup)), CHANGE_LEVEL)


class BlessingScreenTest(unittest.TestCase):
    """시작 가호 화면: + / ++ 버튼 색으로 10개 가호의 단계를 읽는다."""

    @classmethod
    def setUpClass(cls):
        cls.repo = PackRepository(ROOT / "LimbusOverlay")
        cls.frames = [Image.open(ROOT / "tests" / "fixtures" / f"bless_{k}.jpg").convert("RGB") for k in range(3)]

    def test_levels(self):
        from geodeonbar import blessings as BL

        for k, img in enumerate(self.frames):
            self.assertEqual(BL.read_levels(img), [k] * 10)
            small = img.resize((1280, 700))
            self.assertEqual(BL.read_levels(small), [k] * 10)
        mixed = self.frames[1].copy()
        mixed.paste(self.frames[2].crop((0, 0, 700, 802)), (0, 0))  # 왼쪽 두 줄만 ++ 화면으로 바꿔 섞는다
        lv = BL.read_levels(mixed)
        self.assertEqual(lv[0], 2)
        self.assertEqual(lv[4], 1)
        self.assertEqual(BL.label([0, 1, 2] + [0] * 7), "쌓여가는 별무리+, 성간여행++")
        self.assertEqual(BL.label([0] * 10), "고른 가호 없음")
        self.assertEqual(BL.display([0, 0, 0, 1] + [0] * 6), "쏟아지는 유성우 1강, 나머지 노강")
        self.assertEqual(BL.display([2, 1] + [0] * 8), "시작의 별 2강, 쌓여가는 별무리 1강, 나머지 노강")
        self.assertEqual(BL.display([1] * 10).count("나머지"), 0)

    def test_analyzer_branch(self):
        from geodeonbar import blessings as BL

        class Ocr:
            def recognize(self, img):
                return "시지프 별의 가호" if img.width > 200 and img.height < 200 else ""

        r = ScreenAnalyzer(self.repo, Ocr()).analyze_frame(self.frames[2])
        self.assertEqual(r.blessings, [2] * 10)
        self.assertTrue(r.hot)

        class Blank:
            def recognize(self, img):
                return ""

        self.assertIsNone(ScreenAnalyzer(self.repo, Blank()).analyze_frame(self.frames[2]).blessings)

    def test_title_words(self):
        from geodeonbar import blessings as BL

        self.assertTrue(BL.is_title("시지프 멸의 가호"))
        self.assertFalse(BL.is_title("E.G.O 기프트를 획득했습니다."))


class GiftPanelTest(unittest.TestCase):
    """기프트 관측 / 시작 선택 화면 (오른쪽 '선택한 E.G.O 기프트' 3칸) 과 일반 기프트."""

    @classmethod
    def setUpClass(cls):
        cls.repo = PackRepository(ROOT / "LimbusOverlay")
        cls.obs = Image.open(ROOT / "tests" / "fixtures" / "giftpanel_obs.jpg").convert("RGB")
        cls.start = Image.open(ROOT / "tests" / "fixtures" / "giftpanel_start.jpg").convert("RGB")

    def _analyzer(self, texts):
        class A(ScreenAnalyzer):
            def _recognize(inner, frame, rect, name, boost=False):  # noqa: N805
                inner.trace[name] = texts.get(name, "")
                return texts.get(name, "")

            def _read_panel_gift(inner, frame, rect, key, icon_rect=None):  # noqa: N805
                return inner.repo.match_gift_from_ocr(texts.get(key, ""), general=True)

        return A(self.repo, None)

    def test_general_gift_data(self):
        self.assertGreater(len(self.repo.general), 300)
        g = self.repo.match_gift_from_ocr("프레스티지 카드", general=True)
        self.assertIsNotNone(g)
        self.assertTrue(self.repo.is_general(g.id))
        self.assertIsNone(self.repo.match_gift_from_ocr("프레스티지 카드"))  # 기본은 테마팩 고유 기프트만
        pack = self.repo.match_gift_from_ocr("깨진 안경", general=True)
        self.assertFalse(self.repo.is_general(pack.id))  # 테마팩 고유가 먼저

    def test_observe_screen(self):
        a = self._analyzer({"gp_obs_header": "선택한 E.G.O 기프트", "obs_title": "E.G.O 기프트 관측",
                            "observe_name0": "프레스티지 카드", "observe_name1": "깨진 안경", "observe_name2": "슬픈 봉제인형"})
        r = a.analyze_frame(self.obs)
        self.assertEqual(r.gift_source, "observe")
        self.assertEqual(len(r.observed), 3)
        self.assertEqual(len(r.route_gifts), 1)  # 프레스티지 카드 = 일반 기프트
        self.assertEqual(len(r.newly_acquired), 2)  # 나머지 둘은 테마팩 고유 기프트
        gid = next(iter(r.route_gifts))
        self.assertIn(gid, r.icons)
        self.assertGreater(r.icons[gid].width, 60)
        self.assertTrue(r.hot)

    def test_start_pick_screen(self):
        a = self._analyzer({"gp_start_header": "선택한 E.G.O 기프트",
                            "start_pick_name0": "적색 지령", "start_pick_name1": "녹아내린 시계태엽", "start_pick_name2": "장엄"})
        r = a.analyze_frame(self.start)
        self.assertEqual(r.gift_source, "startpick")
        self.assertEqual(len(r.route_gifts), 3)
        self.assertFalse(r.newly_acquired)  # 오버레이 추적에는 안 넣는다
        self.assertEqual(len(r.icons), 3)

    def test_other_screens_untouched(self):
        a = self._analyzer({})
        self.assertIsNone(a._read_gift_panel(self.obs))
        # 관측 화면 머리글이 시작 선택 자리에서도 읽히는 경우 제목으로 가른다
        b = self._analyzer({"gp_obs_header": "선택한 기프트", "gp_start_header": "선택한 기프트", "obs_title": "E.G.O 기프트 관측"})
        self.assertEqual(b._read_gift_panel(self.obs).gift_source, "observe")
        c = self._analyzer({"gp_obs_header": "선택한 기프트", "gp_start_header": "선택한 기프트", "obs_title": ""})
        self.assertEqual(c._read_gift_panel(self.start).gift_source, "startpick")


class FingerGiftsGeneralTest(unittest.TestCase):
    def test_finger_gifts_are_general(self):
        from pathlib import Path
        from geodeonbar.repository import PackRepository
        repo = PackRepository(Path(__file__).resolve().parent.parent / "LimbusOverlay")
        names = {g.name for g in repo.general}
        for n in ("불완전한 예지안", "남겨진 신탁", "앙갚음 장부 : 번외", "작품이 된 마에스트로 링"):
            self.assertIn(n, names)
            self.assertFalse(any(g.name == n for p in repo.packs for g in p.gifts), n)
        self.assertEqual(len(repo.packs), 131)


class FloorMisreadTest(unittest.TestCase):
    def test_same_pack_floor_flicker_is_ignored(self):
        """진단: 1층 '베어낼 것'을 2·6·3층으로 읽어 기프트가 3층으로 기록되던 문제. 팩이 그대로면 층 숫자 오독은 3번 연속일 때만 받아들인다."""
        repo = PackRepository(ROOT / "LimbusOverlay")
        a = repo.packs[0]
        t = RunTracker(repo)
        mk = lambda f: DetectionResult(floor=f, pack_id=a.pack_id, is_dungeon_map=True)
        t.step(mk(1))
        for f in (2, 6, 3, 1, 3, 3):  # 오독이 섞여 나옴
            t.step(mk(f))
            self.assertEqual(t.state.floor, 1)
        t.step(mk(3))  # 3 이 연속 세 번째
        self.assertEqual(t.state.floor, 3)


class AcquireNameWinsTest(unittest.TestCase):
    def test_exact_name_beats_conflicting_icon(self):
        """진단: 이름은 '피뢰침'으로 정확히 읽혔는데 그림 비교가 네뷸라이저를 가리켜 네뷸라이저로 기록되던 문제."""
        import numpy as np
        repo = PackRepository(ROOT / "LimbusOverlay")
        want = repo.match_gift_from_ocr_detail("피뢰침", general=True, floor=None)[0]
        other = repo.match_gift_from_ocr_detail("네뷸라이저", general=True, floor=None)[0]
        self.assertIsNotNone(want)
        self.assertIsNotNone(other)

        class Ocr:
            def recognize(self, img):
                return "피뢰침"

        a = ScreenAnalyzer(repo, Ocr())

        class Icons:
            def rank(self, crop):
                return [([other], 0.67), ([want], 0.58)]

        a._icons = lambda: Icons()
        frame = Image.fromarray(np.zeros((959, 1417, 3), dtype=np.uint8))
        rois = compute_ocr_rois(frame.width, frame.height, 0, 0)
        got = a._acquire_popup(frame, rois, "E.G.O 기프트를 획득했습니다")
        self.assertIsNotNone(got)
        self.assertEqual(got.route_gifts | got.newly_acquired, {want.id})
        self.assertFalse(got.icons)  # 그림이 엉뚱하게 묶이지 않도록 저장하지 않는다
