import unittest

from geodeonbar import schemaocr as O


class ParseTest(unittest.TestCase):
    def test_body_samples(self):
        cases = {
            "방어 레벨 +2": dict(Df=2),
            "공격 레벨 +1": dict(Ak=1),
            "받는 피해량 -5%": dict(tk=5),
            "방어 레벨 +1, 최대 체력\n+2.5%": dict(Df=1, hp=2.5),
            "방어 레벨 +2, 최대 세력\n+5%": dict(Df=2, hp=5),
            "받는 피해량 -7.5%,\n가하는 피해량 +7.5%": dict(tk=7.5, dm=7.5),
            "공격 레벨 +1, 방어 레벨\n+1, 최대 체력 +2.5%": dict(Ak=1, Df=1, hp=2.5),
            "받는 피해량 감소 10%": dict(tk=10),
            "최대 체력 +109": dict(hp=10),
        }
        for raw, want in cases.items():
            p = O.parse_body(raw)
            for k in ("Ak", "Df", "hp", "tk", "dm"):
                self.assertEqual(p[k], want.get(k, 0), (raw, k, p))

    def test_badge(self):
        self.assertEqual(O.parse_badge("+2 |"), 2)
        self.assertEqual(O.parse_badge("| +l |"), 1)
        self.assertEqual(O.parse_badge("| +t |"), 1)
        self.assertEqual(O.parse_badge("| |"), 0)

    def test_layout_scales(self):
        from PIL import Image
        seen = []
        O.read_cards(Image.new("RGB", (1707, 995)), 4, lambda im: seen.append(im.size) or "")
        self.assertGreaterEqual(len(seen), 12)  # 카드 4장 x (배지 + 본문 여러 번 시도)
        self.assertEqual(len(O.card_lefts(3)), 3)


class BadgeDigitTest(unittest.TestCase):
    def test_real_badges(self):
        from pathlib import Path
        from PIL import Image
        img = Image.open(Path(__file__).parent / "fixtures" / "badges_1_2_2_1.webp")
        got = []
        for i in range(4):
            tile = img.crop((78 * i, 0, 78 * (i + 1), 33))
            lv, _ = O.read_badge(tile, (0, 0, 78, 33), lambda im: "")  # 글자 인식 없이도 읽혀야 한다
            got.append(lv)
        self.assertEqual(got, [1, 2, 2, 1])

    def test_no_yellow_means_unread(self):
        from PIL import Image
        lv, _ = O.read_badge(Image.new("RGB", (78, 33)), (0, 0, 78, 33), lambda im: "")
        self.assertEqual(lv, 0)


if __name__ == "__main__":
    unittest.main()
