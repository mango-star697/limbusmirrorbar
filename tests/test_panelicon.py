import pathlib
import unittest

import numpy as np
from PIL import Image, ImageDraw

from geodeonbar import giftscreens as GS
from geodeonbar.analyzer import ScreenAnalyzer
from geodeonbar.panelicon import PanelIconMatcher
from geodeonbar.repository import PackRepository

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = PackRepository(ROOT / "LimbusOverlay")
W, H = 1467, 802


def fake_panel_icon(repo, name, w=90, h=92, scale=0.62, dx=-0.04, dy=0.06):
    """게임 칸 그림 흉내: 어두운 틀 + 줄무늬 가장자리 + 왼쪽 위 등급 막대 + 안쪽에 기프트 그림."""
    g = next(g for g in [*repo.general, *repo.hidden, *(x for p in repo.packs for x in p.gifts)] if g.name == name)
    art = repo.load_gift_icon(g).convert("RGBA")
    art = art.crop(art.getchannel("A").getbbox())
    im = Image.new("RGB", (w, h), (26, 26, 30))
    d = ImageDraw.Draw(im)
    for k in range(-h, w, 9):
        d.line([(k, 0), (k + h, h)], fill=(70, 55, 20), width=3)
    d.rectangle((int(w * .14), int(h * .12), int(w * .90), int(h * .92)), fill=(24, 24, 28))
    for k in range(3):
        d.rectangle((6 + 7 * k, 6, 10 + 7 * k, 30), fill=(255, 150, 20))
    s = scale * w / max(art.size)
    art = art.resize((max(int(art.width * s), 1), max(int(art.height * s), 1)), Image.LANCZOS)
    im.paste(art, (int((w - art.width) / 2 + dx * w + w * .04), int((h - art.height) / 2 + dy * h)), art)
    return im, g


class HeaderOcr:
    def recognize(self, img):
        return "선택한 E.G.O 기프트 기프트 관측"  # 머리글만 읽히고 기프트 이름은 못 읽는 경우


class WrongNameOcr:
    def __init__(self, text):
        self.text = text

    def recognize(self, img):
        return "선택한 E.G.O 기프트 기프트 관측" if img.height < 120 and img.width > 150 and "H" else self.text


def build_frame(repo, names):
    frame = Image.new("RGB", (W, H), (10, 12, 16))
    _hd, _n, icons, _t = GS.OBS.rects(W, H)
    gifts = []
    for ic, name in zip(icons, names):
        im, g = fake_panel_icon(repo, name, ic.right - ic.left, ic.bottom - ic.top)
        frame.paste(im, (ic.left, ic.top))
        gifts.append(g)
    return frame, gifts


class PanelIconTest(unittest.TestCase):
    NAMES = ["프레스티지 카드", "깨진 안경", "다한 쓸모, 맺힌 증오"]

    def test_icons_alone_find_gifts_when_names_unreadable(self):
        frame, gifts = build_frame(REPO, self.NAMES)
        res = ScreenAnalyzer(REPO, HeaderOcr()).analyze_frame(frame)
        self.assertEqual(res.gift_source, "observe")
        self.assertEqual(sorted(res.observed), sorted(g.id for g in gifts))

    def test_blank_panel_finds_nothing_from_icons(self):
        m = PanelIconMatcher(REPO)
        noise = Image.fromarray(np.random.RandomState(1).randint(0, 255, (92, 90, 3), dtype=np.uint8))
        self.assertIsNone(m.confident(m.rank(noise), m.STRONG))
        flat = Image.new("RGB", (90, 92), (26, 26, 30))
        self.assertIsNone(m.confident(m.rank(flat), m.STRONG))

    def test_icon_beats_a_wrong_name(self):
        frame, gifts = build_frame(REPO, self.NAMES)
        wrong = next(g for g in REPO.general if g.name == "업화 조각")
        an = ScreenAnalyzer(REPO, WrongNameOcr(wrong.name))
        an.ocr = WrongNameOcr(wrong.name)
        res = an.analyze_frame(frame)
        self.assertNotIn(wrong.id, res.observed)


class RealFixtureTest(unittest.TestCase):
    """게임 화면 캡처(tests/fixtures)에서: 이름을 전혀 못 읽어도 그림만으로 찾는다."""

    def ids(self, names):
        pool = [*REPO.general, *REPO.hidden, *(x for p in REPO.packs for x in p.gifts)]
        return {next(g for g in pool if g.name == n).id for n in names}

    def test_observe_fixture_icons_only(self):
        frame = Image.open(ROOT / "tests" / "fixtures" / "giftpanel_obs.jpg").convert("RGB")
        res = ScreenAnalyzer(REPO, HeaderOcr()).analyze_frame(frame)
        self.assertEqual(set(res.observed), self.ids(["프레스티지 카드", "깨진 안경", "슬픈 봉제인형"]))

    def test_start_fixture_top_match_is_right(self):
        frame = Image.open(ROOT / "tests" / "fixtures" / "giftpanel_start.jpg").convert("RGB")
        m = PanelIconMatcher(REPO)
        _h, _n, icons, _t = GS.START.rects(*frame.size)
        for ic, name in zip(icons, ["적색 지령", "녹아내린 시계태엽", "장엄"]):
            top = m.rank(frame.crop(tuple(ic)))[0][0]
            self.assertIn(name, [g.name for g in top])


if __name__ == "__main__":
    unittest.main()


class AcquirePopupIconTest(unittest.TestCase):
    """획득 팝업: 이름이 틀리게/못 읽혀도 그림이 확실하면 그림으로 (연속 두 번 같을 때)."""

    def popup(self, name):
        from geodeonbar.layout import compute_ocr_rois

        frame = Image.new("RGB", (1467, 802), (12, 12, 16))
        rois = compute_ocr_rois(frame.width, frame.height, 0, 0)
        ic = rois.acquire_icon
        im, g = fake_panel_icon(REPO, name, ic.right - ic.left, ic.bottom - ic.top, scale=0.62)
        frame.paste(im, (ic.left, ic.top))
        return frame, g, rois

    def test_unreadable_name_uses_icon_after_two_frames(self):
        frame, g, rois = self.popup("프레스티지 카드")
        an = ScreenAnalyzer(REPO, HeaderOcr())
        an.hint_pack_ids = frozenset()
        first = an._acquire_popup(frame, rois, "기프트를 획득했습니다")
        self.assertIsNone(first)
        second = an._acquire_popup(frame, rois, "기프트를 획득했습니다")
        self.assertIsNotNone(second)
        self.assertEqual(second.route_gifts, {g.id})

    def test_wrong_name_is_overridden_by_icon(self):
        frame, g, rois = self.popup("프레스티지 카드")
        wrong = next(x for x in REPO.general if x.name == "업화 조각")

        class Ocr:
            def recognize(self, img):
                return wrong.name

        an = ScreenAnalyzer(REPO, Ocr())
        an.hint_pack_ids = frozenset()
        an._acquire_popup(frame, rois, "")
        res = an._acquire_popup(frame, rois, "")
        self.assertIsNotNone(res)
        self.assertNotIn(wrong.id, res.route_gifts)
        self.assertEqual(res.route_gifts, {g.id})
