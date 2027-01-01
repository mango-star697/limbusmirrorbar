# -*- coding: utf-8 -*-
r"""여러 화면 비율에서의 인식 (특히 1717x1322 같은 비정형 비율) + 큰 카드 3장(가호 보너스) 화면 분리 + 안내 문구.

실제 영상(2554x1492 화면 녹화, 게임 부분 1717x1322)의 프레임은 저장소에 없다: %TEMP%\lmb_video2 에 있을 때만 도는 테스트가 있다."""
import glob
import os
import pathlib
import re
import sys
import unittest

from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import test_start_choice as T  # noqa: E402
from geodeonbar import blessings as BL  # noqa: E402
from geodeonbar.startpick import StartChoiceChain, StartPickConfirm  # noqa: E402
from geodeonbar.startscreen import ScreenDetector, StartScreenDetector, start_roi  # noqa: E402
from geodeonbar.worker import Msg, bonus_step, screen_gift_step  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"
VID = pathlib.Path(os.environ.get("TEMP", ".")) / "lmb_video2"
CROP = (3, 45, 1720, 1367)  # 화면 녹화에서 게임 부분 (1717x1322)
A, B, C = T.A, T.B, T.C

# ---------------- 비율별 시작 화면 감지 ----------------
RATIOS = [(1920, 1080), (1920, 1200), (1717, 1322), (1920, 1294), (1600, 1200), (1280, 1024), (2560, 1080), (3440, 1440), (1280, 720)]


def _game_frame(piece, pos, size):
    """16:9 게임 화면을 창 폭(또는 높이)에 맞춰 키워 창 가운데에 두고 남는 곳은 배경으로 채운 그림 (실제 1717x1322 영상에서 확인한 배치)."""
    w, h = size
    base = Image.new("RGB", (1707, 995), (14, 12, 10))
    base.paste(Image.open(FIX / piece).convert("RGB"), pos)
    k = min(w / 1707.0, h / 995.0)
    gw, gh = max(1, round(1707 * k)), max(1, round(995 * k))
    out = Image.new("RGB", size, (0, 0, 0) if w * 995 > h * 1707 else (20, 18, 16))  # 옆이 남으면 검은 여백(게임이 그린다), 위아래가 남으면 배경
    out.paste(base.resize((gw, gh), Image.LANCZOS), ((w - gw) // 2, (h - gh) // 2))
    return out


class StartDetectorRatioTests(unittest.TestCase):
    def test_start_screen_found_in_every_ratio(self):
        from test_startscreen import ROI_POS
        d = StartScreenDetector()
        for size in RATIOS:
            with self.subTest(size=size):
                self.assertTrue(d.detect(_game_frame("start_roi.webp", ROI_POS, size)), f"{size} 점수 {d.last_score:.2f}")

    def test_not_found_on_empty_or_busy_screens_in_every_ratio(self):
        d = StartScreenDetector()
        for size in RATIOS:
            with self.subTest(size=size):
                self.assertFalse(d.detect(Image.new("RGB", size, (20, 18, 16))))

    def test_roi_is_vertically_centered_in_narrow_windows(self):
        l, t, r, b = tuple(start_roi(1717, 1322))
        self.assertTrue(800 <= t < 900 and 1000 <= b <= 1060, (t, b))   # 실제 영상: 상자 y 875~1008
        self.assertEqual(tuple(start_roi(1920, 1080)), (1574, 745, 1888, 940))  # 16:9 는 그대로


# ---------------- 비율별 가호 제목·버튼 칸 ----------------
class BlessingRatioTests(unittest.TestCase):
    def test_title_and_buttons_inside_frame_and_title_wide_enough(self):
        for w, h in RATIOS:
            with self.subTest(size=(w, h)):
                l, t, r, b = BL.title_rect(w, h)
                self.assertTrue(0 <= l < r <= w and 0 <= t < b <= h)
                self.assertGreater(r - l, 0.12 * w)  # '시지프 별의 가호' 가 들어갈 만큼

    @unittest.skipUnless(VID.is_dir(), "영상 프레임이 없다")
    def test_real_1717x1322_levels(self):
        def lv(t):
            return BL.read_levels(Image.open(VID / f"f{t:06.1f}.png").convert("RGB").crop(CROP))
        self.assertEqual(lv(9.9), [0] * 10)
        self.assertEqual(lv(12.0), [2] * 10)


# ---------------- 큰 카드 3장(가호 보너스) 화면은 시작 선택이 아니다 ----------------
def _res(**kw):
    return T.ReferenceTimeTests._res(None, **kw)


class BonusScreenTests(unittest.TestCase):
    def _run(self, app, c, b, sp, frames):
        out = []
        for cap, kw in frames:
            msgs, hold = screen_gift_step(sp, c, b, _res(**kw), cap)
            for m in msgs:
                out.append(m.kind)
                app._handle(m)
            acq = ((set(kw.get("route_gifts", ())) if kw.get("gift_source") == "acquire" else set())) - hold
            if acq:
                app._handle(Msg("gifts", "acquire", payload=(acq, None)))
        return out

    def test_big_card_round_goes_to_floor_one_not_start_pick(self):
        app, shown = T._ui(); c, b, sp = StartChoiceChain(), StartChoiceChain(), StartPickConfirm()
        # 시작 선택 패널 화면 -> 팝업 3개 -> 전환
        self._run(app, c, b, sp, [(10.0, dict(gift_source="startpick", panel_order=[A, B, C]))]
                  + [(11.0 + i, dict(gift_source="acquire", route_gifts={g})) for i, g in enumerate((A, B, C))] + [(15.0, {})])
        self.assertEqual(app.routes.gifts.get(-1), [A, B, C])
        # 큰 카드 화면: 1라운드(받지 않음) -> 0/3 다시 -> 2라운드
        d1, d2, d3, d4 = "gift_000000d1", "gift_000000d2", "gift_000000d3", "gift_000000d4"
        kinds = self._run(app, c, b, sp, [
            (40.0, dict(gift_source="startchoice", start_choice=0)), (41.0, dict(gift_source="startchoice", start_choice=3)),
            (42.0, dict(gift_source="acquire", route_gifts={d1})), (43.0, dict(gift_source="startchoice", start_choice=3)),
            (44.0, dict(gift_source="startchoice", start_choice=0)),                                   # 다시 시작: 앞 라운드는 받지 않은 것
            (45.0, dict(gift_source="startchoice", start_choice=3)),
            (46.0, dict(gift_source="acquire", route_gifts={d2})), (47.0, dict(gift_source="acquire", route_gifts={d3})),
            (48.0, dict(gift_source="acquire", route_gifts={d4})), (50.0, {}),
        ])
        self.assertEqual(app.routes.gifts.get(-1), [A, B, C])            # 시작 선택은 그대로
        self.assertEqual(app.routes.gifts.get(1), [d2, d3, d4])           # 마지막 라운드 = 1층 앞 획득
        self.assertNotIn(d1, [g for gl in app.routes.gifts.values() for g in gl])  # 1라운드 흔적 없음
        self.assertIn("bonus_reset", kinds)
        self.assertEqual(app.decks.decks[0].observed, [A, B, C])         # 덱 메모도 시작 선택만

    def test_flushed_first_round_is_rolled_back_on_restart(self):
        app, _ = T._ui(); c, b, sp = StartChoiceChain(), StartChoiceChain(), StartPickConfirm()
        d1, d2 = "gift_000000d1", "gift_000000d2"
        self._run(app, c, b, sp, [(40.0, dict(gift_source="startchoice", start_choice=3)), (41.0, dict(gift_source="acquire", route_gifts={d1})),
                                  (60.0, {})])                           # 팝업 뒤 전환 화면: 저장됐다
        self.assertEqual(app.routes.gifts.get(1), [d1])
        self._run(app, c, b, sp, [(70.0, dict(gift_source="startchoice", start_choice=0)), (71.0, dict(gift_source="startchoice", start_choice=3)),
                                  (72.0, dict(gift_source="acquire", route_gifts={d2})), (80.0, {})])
        self.assertEqual(app.routes.gifts.get(1), [d2])

    def test_note_is_not_overwritten_by_per_popup_messages(self):
        app, shown = T._ui(); c, b, sp = StartChoiceChain(), StartChoiceChain(), StartPickConfirm()
        self._run(app, c, b, sp, [(10.0, dict(gift_source="startpick", panel_order=[A, B, C]))]
                  + [(11.0 + i, dict(gift_source="acquire", route_gifts={g})) for i, g in enumerate((A, B, C))]
                  + [(14.5, dict(gift_source="startpick", panel_order=[A, B, C])), (15.0, {})])
        self.assertEqual(app.routes.gifts.get(-1), [A, B, C])
        self.assertTrue(shown[-1].startswith("시작 선택 기프트 3개를 읽었고 새로 기록한 건 3개예요"), shown[-3:])
        self.assertFalse([s for s in shown if "저장하지 않았어요" in s], shown)


class TrimBarsTests(unittest.TestCase):
    def test_one_sided_dark_strip_is_not_a_bar(self):
        """1712x1320 시작 선택 화면: 아래 44px 만 새까맣다. 여백이 아니라 화면 가장자리다 (걷어 내면 영역이 어긋난다)."""
        from geodeonbar.frame import bars
        im = Image.new("RGB", (1712, 1320), (60, 50, 40))
        im.paste((0, 0, 0), (0, 1276, 1712, 1320))
        self.assertEqual(bars(im), (0, 0, 0, 0))

    def test_symmetric_bars_are_still_trimmed(self):
        from geodeonbar.frame import bars
        im = Image.new("RGB", (1920, 1200), (60, 50, 40))
        im.paste((0, 0, 0), (0, 0, 1920, 60)); im.paste((0, 0, 0), (0, 1140, 1920, 1200))
        self.assertEqual(bars(im)[1::2], (60, 60))


class AskSuppressTests(unittest.TestCase):
    def test_no_card_for_a_list_already_saved(self):
        app, shown = T._ui()
        app.routes.gifts[-1] = [A, B, C]
        app._handle(Msg("startpick_ask", payload=([A, B, C], 0, "다른 화면으로 넘어가서 어느 목록인지 확실하지 않아요")))
        self.assertNotIn("카드 표시", shown)
        self.assertIsNone(app._pick_ask)
        app._handle(Msg("startpick_ask", payload=(["gift_000000e9"], 0, "x")))
        self.assertIn("카드 표시", shown)


# ---------------- 실제 영상(1717x1322) 재현 ----------------
@unittest.skipUnless(VID.is_dir(), "영상 프레임이 없다 (%TEMP%\\lmb_video2)")
class RealVideo1717Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from geodeonbar.analyzer import ScreenAnalyzer
        from geodeonbar.ocr import OcrUnavailable, create_ocr
        from geodeonbar.repository import PackRepository
        try:
            cls.an = ScreenAnalyzer(PackRepository(ROOT / "LimbusOverlay"), create_ocr())
        except OcrUnavailable as e:
            raise unittest.SkipTest(str(e))

    def test_start_screen_detected_in_real_frames(self):
        d = StartScreenDetector()
        for t in (3.9, 4.5, 5.1):
            im = Image.open(VID / f"f{t:06.1f}.png").convert("RGB").crop(CROP)
            self.assertTrue(d.detect(im), f"{t}초 점수 {d.last_score:.2f}")
        for t in (9.0, 21.0, 60.0, 92.1):
            im = Image.open(VID / f"f{t:06.1f}.png").convert("RGB").crop(CROP)
            self.assertFalse(d.detect(im), f"{t}초 오탐 {d.last_score:.2f}")

    def test_start_pick_then_bonus_rounds(self):
        app, shown = T._ui(); c, b, sp = StartChoiceChain(), StartChoiceChain(), StartPickConfirm()
        for p in sorted(glob.glob(str(VID / "f*.png"))):
            t = float(re.search(r"f0*(\d+\.\d)", os.path.basename(p)).group(1))
            if not (14.1 <= t <= 24.0 or 80.7 <= t <= 93.0):
                continue
            res = self.an.analyze_frame(Image.open(p).convert("RGB").crop(CROP))
            msgs, hold = screen_gift_step(sp, c, b, res, t)
            for m in msgs:
                app._handle(m)
            acq = ((set(res.newly_acquired) | set(res.route_gifts)) if res.gift_source == "acquire" else set()) - hold
            if acq:
                app._handle(Msg("gifts", "acquire", payload=(acq, res.floor)))
        picks = ["gift_00002353", "gift_0000235c", "gift_000023ae"]  # 사원증, 휴대용 전지 소켓, 순찰용 손전등
        self.assertEqual(app.routes.gifts.get(-1), picks)            # 큰 카드 화면 때문에 지워지지 않는다
        self.assertEqual(app.decks.decks[0].observed, picks)
        floor1 = app.routes.gifts.get(1, [])
        self.assertFalse(set(picks) & set(floor1))                    # 1층에 중복 없음
        last = {"gift_00002330", "gift_00002339", "gift_0000238d"}     # 마지막 라운드 (0.3초 간격 표본이라 짧게 뜬 팝업 하나는 못 잡을 수 있다)
        self.assertTrue({"gift_00002330", "gift_0000238d"} <= set(floor1) <= last, floor1)
        self.assertFalse(set(floor1) & {"gift_0000238b", "gift_000023af"})            # 1라운드(받지 않은 것) 흔적 없음


if __name__ == "__main__":
    unittest.main()
