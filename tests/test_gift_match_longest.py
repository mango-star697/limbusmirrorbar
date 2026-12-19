"""글자에 이름이 통째로 들어 있는 기프트가 여럿이면 가장 긴 이름을 고른다 (강화 +/++ 이름이 기본 이름을 품고 있다)."""
import pathlib, sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from geodeonbar.repository import PackRepository


class LongestMatch(unittest.TestCase):
    def test_enhanced_name_wins_over_base(self):
        repo = PackRepository(ROOT / "LimbusOverlay")
        for text, want in (("지옥나비의 꿈", "지옥나비의 꿈"), ("지옥나비의 꿈+", "지옥나비의 꿈+"), ("지옥나비의 꿈++", "지옥나비의 꿈++")):
            g = repo.match_gift_from_ocr(text, general=True)
            self.assertIsNotNone(g, text)
            self.assertEqual(g.name, want, text)


if __name__ == "__main__":
    unittest.main()
