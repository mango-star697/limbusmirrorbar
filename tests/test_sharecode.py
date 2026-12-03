import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from geodeonbar import sharecode as sc  # noqa: E402
from geodeonbar.repository import PackRepository  # noqa: E402

VECTORS = ROOT / "tests" / "sharecode_vectors.json"


def to_dict(pl):
    return {"name": pl.name, "packs": [{"id": p.id, "name": p.name} for p in pl.packs]}


class VectorTest(unittest.TestCase):
    def test_all_vectors(self):
        data = json.loads(VECTORS.read_text(encoding="utf-8"))
        self.assertGreater(len(data["vectors"]), 20)
        for v in data["vectors"]:
            with self.subTest(v["name"]):
                if v["expect"]["ok"]:
                    self.assertEqual(to_dict(sc.decode(v["code"])), v["expect"]["list"])
                else:
                    with self.assertRaises(sc.ShareCodeError) as cm:
                        sc.decode(v["code"])
                    self.assertEqual(cm.exception.kind, v["expect"]["kind"])


class RoundTripTest(unittest.TestCase):
    def test_roundtrip_and_length(self):
        repo = PackRepository(ROOT / "LimbusOverlay")
        packs = [sc.PackRef(p.pack_id, p.pack_name) for p in repo.packs[:15]]
        code = sc.encode(sc.PackList("내 덱", packs))
        print(f"\n[share code] 팩 15개 -> {len(code)}자")
        self.assertTrue(code.startswith("GDB1:"))
        back = sc.decode(code)
        self.assertEqual([p.id for p in back.packs], [p.id for p in packs])
        self.assertEqual(back.name, "내 덱")

    def test_all_packs_fit_limits(self):
        repo = PackRepository(ROOT / "LimbusOverlay")
        # 덱은 15개까지지만, 한도(100개)까지 꽉 채워도 코드 길이 한도 안에 들어와야 한다
        packs = [sc.PackRef(p.pack_id, p.pack_name) for p in repo.packs][: sc.MAX_PACKS]
        code = sc.encode(sc.PackList("전부", packs))
        print(f"[share code] 팩 {len(packs)}개 전부 -> {len(code)}자")
        self.assertLessEqual(len(code), sc.MAX_CODE_CHARS)
        self.assertEqual(len(sc.decode(code).packs), len(packs))

    def test_encode_rejects_bad_input(self):
        with self.assertRaises(sc.ShareCodeError):
            sc.encode(sc.PackList("", [sc.PackRef("pack_a")]))
        with self.assertRaises(sc.ShareCodeError):
            sc.encode(sc.PackList("x", []))
        with self.assertRaises(sc.ShareCodeError):
            sc.encode(sc.PackList("x", [sc.PackRef("../etc")]))


class ResolveTest(unittest.TestCase):
    def test_resolve_by_id_then_name(self):
        repo = PackRepository(ROOT / "LimbusOverlay")
        a, b = repo.packs[0], repo.packs[1]
        pl = sc.PackList("t", [sc.PackRef(a.pack_id, ""), sc.PackRef("pack_changed", b.pack_name.replace(" ", "")), sc.PackRef("pack_none", "없는 팩")])
        found, missing = sc.resolve_packs(repo, pl)
        self.assertEqual([p.pack_id for p in found], [a.pack_id, b.pack_id])  # id 불일치여도 이름으로 연결
        self.assertEqual([m.id for m in missing], ["pack_none"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
