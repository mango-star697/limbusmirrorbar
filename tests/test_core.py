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
        self.assertEqual(tuple(r.acquire_header), (480, 151, 1440, 335))
        self.assertEqual(tuple(r.map_floor_pack), (0, 22, 702, 497))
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

    def run_script(self, script, frame=None):
        return ScriptedAnalyzer(self.repo, script).analyze_frame(frame or blank())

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
        r = self.run_script({"gift_list_header": "보유 E.G.O 기프트"}, frame)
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
