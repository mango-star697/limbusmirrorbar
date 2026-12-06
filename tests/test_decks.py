import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from geodeonbar import decks as D
from geodeonbar.decks import DeckError, DeckStore
from geodeonbar.repository import PackRepository
from geodeonbar.sharecode import PackList, PackRef, ShareCodeError, encode


def refs(n, start=0):
    return [PackRef(f"pack_{i:08x}", f"팩{i}") for i in range(start, start + n)]


class SectionRules(unittest.TestCase):
    """1~4층(순서) / 5~10층(6개) / 11층 이후(5개)."""

    def test_mid_needs_four_and_caps_at_six(self):
        pl = PackList("덱", refs(3))
        with self.assertRaisesRegex(DeckError, "1~4층을 먼저"):
            D.set_mid(pl, refs(2, 10))
        pl = PackList("덱", refs(4))
        D.set_mid(pl, refs(8, 10))  # 6개까지만
        self.assertEqual(len(D.mid(pl)), 6)
        self.assertEqual(len(pl.packs), 10)
        self.assertEqual(D.late(pl), [])

    def test_late_needs_ten_and_caps_at_five(self):
        pl = PackList("덱", refs(4))
        D.set_mid(pl, refs(5, 10))  # 6개가 안 참
        with self.assertRaisesRegex(DeckError, "5~10층 팩 6개를 먼저"):
            D.set_late(pl, refs(2, 30))
        D.set_mid(pl, refs(6, 10))
        D.set_late(pl, refs(9, 30) + refs(1, 10))  # 앞 10개에 있는 팩은 빠지고, 5개까지
        self.assertEqual([r.id for r in D.late(pl)], [r.id for r in refs(5, 30)])
        self.assertEqual(len(pl.packs), 15)

    def test_shrinking_mid_clears_late(self):
        pl = PackList("덱", refs(4))
        D.set_mid(pl, refs(6, 10))
        D.set_late(pl, refs(3, 30))
        self.assertEqual(D.set_mid(pl, refs(6, 10)), 0)  # 그대로면 11층 이후 유지
        self.assertEqual(len(D.late(pl)), 3)
        self.assertEqual(D.set_mid(pl, refs(5, 10)), 3)  # 5개로 줄이면 11층 이후는 비워짐
        self.assertEqual(D.late(pl), [])
        self.assertEqual(len(pl.packs), 9)

    def test_no_duplicates_across_sections(self):
        pl = PackList("덱", refs(4))
        D.set_mid(pl, refs(6, 10))
        D.set_late(pl, refs(2, 20))
        D.set_mid(pl, refs(5, 10) + refs(1, 20))  # 11층 이후에 있는 팩은 5~10층에 못 들어옴
        self.assertEqual(len(D.mid(pl)), 5)


class SlotRules(unittest.TestCase):
    def test_fill_in_order_and_replace(self):
        pl = PackList("덱", [])
        for i, r in enumerate(refs(4)):
            D.set_slot(pl, i, r)
        self.assertEqual([r.name for r in pl.packs], ["팩0", "팩1", "팩2", "팩3"])
        D.set_slot(pl, 1, PackRef("pack_99", "교체"))  # 바꾸기
        self.assertEqual(pl.packs[1].name, "교체")
        self.assertEqual(len(pl.packs), 4)

    def test_cannot_skip_slots(self):
        pl = PackList("덱", [])
        with self.assertRaisesRegex(DeckError, "1층부터"):
            D.set_slot(pl, 1, refs(1)[0])

    def test_no_duplicate_pack(self):
        pl = PackList("덱", refs(2))
        with self.assertRaisesRegex(DeckError, "이미"):
            D.set_slot(pl, 2, refs(1)[0])
        D.set_slot(pl, 0, refs(1)[0])  # 자기 자리를 같은 팩으로 바꾸는 건 허용

    def test_clear_only_last(self):
        pl = PackList("덱", refs(3))
        with self.assertRaises(DeckError):
            D.clear_slot(pl, 0)
        D.clear_slot(pl, 2)
        self.assertEqual(len(pl.packs), 2)

    def test_mid_dedupes_and_blocks_clear(self):
        pl = PackList("덱", refs(4))
        D.set_mid(pl, refs(3, 10) + refs(1, 10) + refs(1, 0))  # 중복/1~4층에 있는 팩은 빠진다
        self.assertEqual([r.id for r in D.mid(pl)], [r.id for r in refs(3, 10)])
        with self.assertRaisesRegex(DeckError, "5층 이후"):
            D.clear_slot(pl, 3)
        D.set_mid(pl, [])
        D.clear_slot(pl, 3)
        self.assertEqual(len(pl.packs), 3)


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = pathlib.Path(self.tmp.name) / "decks.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_persist_roundtrip(self):
        s = DeckStore(self.path)
        i = s.add("내 덱")
        D.set_slot(s.decks[i], 0, refs(1)[0])
        s.save()
        s2 = DeckStore(self.path)
        self.assertEqual(s2.decks[0].name, "내 덱")
        self.assertEqual(s2.decks[0].packs, refs(1))

    def test_limit_15(self):
        s = DeckStore(self.path)
        for _ in range(D.MAX_DECKS):
            s.add()
        with self.assertRaisesRegex(DeckError, "15개"):
            s.add()
        with self.assertRaises(DeckError):
            s.duplicate(0)
        with self.assertRaises(DeckError):
            s.import_code(encode(PackList("x", refs(1))))

    def test_duplicate_and_delete(self):
        s = DeckStore(self.path)
        s.add("A")
        s.decks[0].packs = refs(2)
        j = s.duplicate(0)
        self.assertEqual((j, s.decks[1].name), (1, "A 복사"))
        s.decks[1].packs.append(refs(1, 9)[0])
        self.assertEqual(len(s.decks[0].packs), 2)  # 복제본을 고쳐도 원본은 그대로
        s.delete(0)
        self.assertEqual([d.name for d in s.decks], ["A 복사"])

    def test_export_import_roundtrip(self):
        s = DeckStore(self.path)
        s.add("공유 덱")
        s.decks[0].packs = refs(6)
        code = s.export_code(0)
        self.assertTrue(code.startswith("GDB1:"))
        s.import_code("  " + code + "\n")
        self.assertEqual(s.decks[1].name, "공유 덱")
        self.assertEqual(s.decks[1].packs, refs(6))  # 순서 유지

    def test_export_empty_and_bad_codes(self):
        s = DeckStore(self.path)
        s.add("빈 덱")
        with self.assertRaises(DeckError):
            s.export_code(0)
        for raw, kind in (("hello", "NOT_A_CODE"), ("GDB9:abc", "UNSUPPORTED_VERSION"), ("GDB1:@@@", "CORRUPTED")):
            with self.assertRaises(ShareCodeError) as cm:
                s.import_code(raw)
            self.assertEqual(cm.exception.kind, kind)
        self.assertEqual(len(s.decks), 1)  # 실패한 가져오기는 아무것도 추가하지 않는다

    def test_import_maps_to_my_data_by_id_then_name(self):
        repo = PackRepository(ROOT / "LimbusOverlay")
        a, b = repo.packs[0], repo.packs[1]
        pl = PackList("다른 id", [PackRef("pack_zzzzzzzz", b.pack_name), PackRef(a.pack_id, "엉뚱한 이름"), PackRef("pack_unknown", "없는 팩")])
        s = DeckStore(self.path)
        s.import_code(encode(pl), repo)
        got = s.decks[0].packs
        self.assertEqual(got[0].id, b.pack_id)  # id 가 달라도 이름으로 연결
        self.assertEqual(got[1], D.ref_of(a))
        self.assertEqual(got[2].id, "pack_unknown")  # 못 찾은 팩은 그대로 유지

    def test_corrupt_file_is_ignored(self):
        self.path.write_text("{ not json", encoding="utf-8")
        self.assertEqual(DeckStore(self.path).decks, [])
        self.path.write_text(json.dumps({"decks": [{"n": "ok", "p": [{"i": "../x", "t": "bad"}, {"i": "pack_1", "t": "good"}]}, 5]}), encoding="utf-8")
        s = DeckStore(self.path)
        self.assertEqual([r.id for r in s.decks[0].packs], ["pack_1"])  # 이상한 id 는 버린다


if __name__ == "__main__":
    unittest.main()


class RecommendTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "decks.json"
        self.s = DeckStore(self.path)
        refs = [PackRef(f"pack_{i:08x}", f"팩{i}") for i in range(16)]
        self.refs = refs
        self.s.decks.append(PackList("추천덱", refs[:15]))

    def tearDown(self):
        self.tmp.cleanup()

    def test_off_by_default(self):
        self.assertFalse(self.s.recommends(1, self.refs[0].id))

    def test_floor_slots_and_groups(self):
        self.s.set_reco(0)
        r = self.refs
        self.assertTrue(self.s.recommends(1, r[0].id))
        self.assertFalse(self.s.recommends(1, r[1].id))  # 다른 층에 고른 팩
        self.assertTrue(self.s.recommends(3, r[2].id))
        self.assertTrue(self.s.recommends(7, r[8].id))  # 5~10층 묶음 안
        self.assertFalse(self.s.recommends(7, r[12].id))  # 11층 이후 묶음이라 아님
        self.assertTrue(self.s.recommends(12, r[12].id))
        self.assertFalse(self.s.recommends(1, r[15].id))  # 덱에 없음
        self.assertTrue(self.s.recommends(None, r[5].id))  # 층을 모르면 덱 어디든
        self.assertFalse(self.s.recommends(2, None))

    def test_saved_and_follows_deck_changes(self):
        self.s.set_reco(0)
        self.assertEqual(DeckStore(self.path).reco, 0)
        self.s.duplicate(0)  # 뒤에 끼워 넣어도 추천 덱은 그대로
        self.assertEqual(self.s.reco, 0)
        self.s.delete(0)
        self.assertIsNone(self.s.reco)

    def test_import_sets_reco(self):
        i = self.s.import_code(encode(PackList("받은 덱", self.refs[:5])))
        self.assertEqual(self.s.reco, i)
