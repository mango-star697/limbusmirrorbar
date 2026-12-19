"""획득 팝업 그림 비교: 지금 층의 팩에서 나오지 않는 기프트로는 잡지 않는다."""
import pathlib, sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from geodeonbar.repository import PackRepository


class IconHint(unittest.TestCase):
    def test_hint_restricts_candidates(self):
        repo = PackRepository(ROOT / "LimbusOverlay")
        packs = [p for p in repo.packs if p.gifts]
        done = 0
        for a in packs:
            for g in a.gifts:
                icon = repo.load_gift_icon(g)
                if icon is None or repo.match_gift_by_icon(icon) is None:
                    continue
                other = next((p for p in packs if p.pack_id not in repo.gift_packs(g.id)), None)
                if other is None:
                    continue
                got = repo.match_gift_by_icon(icon, pack_hint=other.pack_id)
                self.assertTrue(got is None or other.pack_id in repo.gift_packs(got.id))
                own = repo.match_gift_by_icon(icon, pack_hint=a.pack_id)
                self.assertTrue(own is None or a.pack_id in repo.gift_packs(own.id))
                done += 1
                if done >= 15:
                    return
        self.assertGreater(done, 0)


if __name__ == "__main__":
    unittest.main()
