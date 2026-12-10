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


class CompactCodeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pathlib import Path
        from geodeonbar.repository import PackRepository
        cls.repo = PackRepository(Path(__file__).resolve().parents[1] / "LimbusOverlay")

    def _pl(self, n, name="내 덱"):
        return sc.PackList(name, [sc.PackRef(p.pack_id, p.pack_name) for p in self.repo.packs[:n]])

    def test_roundtrip_and_short(self):
        for n in (1, 5, 10, 15):
            code = sc.encode_compact(self._pl(n), self.repo)
            self.assertTrue(code.startswith("GDB2:"))
            self.assertLessEqual(len(code), 50, (n, len(code)))
            back = sc.decode(code, self.repo)
            self.assertEqual([p.id for p in back.packs], [p.pack_id for p in self.repo.packs[:n]])
            self.assertEqual(back.name, "내 덱")

    def test_long_name_dropped_to_fit(self):
        code = sc.encode_compact(self._pl(15, "아주아주긴덱이름입니다만"), self.repo)
        self.assertLessEqual(len(code), 50)
        self.assertEqual(sc.decode(code, self.repo).name, "가져온 덱")

    def test_unknown_pack_falls_back(self):
        pl = sc.PackList("x", [sc.PackRef("pack_not_there", "없음")])
        self.assertIsNone(sc.encode_compact(pl, self.repo))

    def test_damage_detected(self):
        code = sc.encode_compact(self._pl(8), self.repo)
        bad = code[:-3] + ("A" if code[-3] != "A" else "B") + code[-2:]
        with self.assertRaises(sc.ShareCodeError):
            sc.decode(bad, self.repo)
        self.assertEqual(len(sc.decode(code, None).packs), 8)  # 번호표는 내장이라 팩 데이터 없이도 읽힌다
        with self.assertRaises(sc.ShareCodeError):
            sc.decode(code[:-4], self.repo)

    def test_store_exports_short_and_old_codes_still_import(self):
        import tempfile
        from pathlib import Path
        from geodeonbar.decks import DeckStore
        with tempfile.TemporaryDirectory() as d:
            s = DeckStore(Path(d) / "decks.json")
            s.decks.append(self._pl(12))
            short = s.export_code(0, self.repo)
            self.assertTrue(short.startswith("GDB2:") and len(short) <= 50)
            s.import_code(short, self.repo)
            s.import_code(sc.encode(self._pl(3)), self.repo)  # 예전 형식도 그대로
            self.assertEqual(len(s.decks), 3)
            self.assertEqual(len(s.decks[1].packs), 12)


class RegistryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pathlib import Path
        from geodeonbar.repository import PackRepository
        cls.repo = PackRepository(Path(__file__).resolve().parents[1] / "LimbusOverlay")

    def test_builtin_matches_current_packs_json(self):
        from geodeonbar import packregistry as R
        self.assertEqual(list(R.BUILTIN), [p.pack_id for p in self.repo.packs[: len(R.BUILTIN)]])
        self.assertEqual(len(R.BUILTIN), len(set(R.BUILTIN)))

    def test_codes_do_not_depend_on_packs_json_order(self):
        import copy
        pl = sc.PackList("순서", [sc.PackRef(p.pack_id, p.pack_name) for p in self.repo.packs[3:9]])
        code = sc.encode_compact(pl, self.repo)
        other = copy.copy(self.repo)
        other.packs = list(reversed(self.repo.packs))  # packs.json 순서가 뒤집혀도
        back = sc.decode(code, other)
        self.assertEqual([p.id for p in back.packs], [p.id for p in pl.packs])
        self.assertEqual(sc.encode_compact(pl, other), code)

    def test_legacy_gds_prefix_still_reads(self):
        pl = sc.PackList("옛", [sc.PackRef(p.pack_id, p.pack_name) for p in self.repo.packs[:4]])
        code = sc.encode_compact(pl, self.repo).replace("GDB2:", "GDS:")
        self.assertEqual([p.id for p in sc.decode(code, self.repo).packs], [p.id for p in pl.packs])

    def test_two_byte_index_and_unknown_index(self):
        import copy
        from geodeonbar import packregistry as R
        big = list(R.BUILTIN) + [f"pack_ext{i:04d}" for i in range(200)]
        r2 = copy.copy(self.repo)
        r2.registry = big
        pl = sc.PackList("확장", [sc.PackRef(big[5], ""), sc.PackRef(big[127], ""), sc.PackRef(big[128], ""), sc.PackRef(big[319], "")])
        code = sc.encode_compact(pl, r2)
        self.assertEqual([p.id for p in sc.decode(code, r2).packs], [p.id for p in pl.packs])
        with self.assertRaises(sc.ShareCodeError) as cm:  # 번호표가 더 짧은 앱
            sc.decode(code, self.repo)
        self.assertEqual(cm.exception.kind, "UNSUPPORTED_VERSION")

    def test_registry_file_must_extend_builtin(self):
        import json, tempfile
        from pathlib import Path
        from geodeonbar import packregistry as R
        with tempfile.TemporaryDirectory() as d:
            ok = list(R.BUILTIN) + ["pack_newone01"]
            (Path(d) / "pack_registry.json").write_text(json.dumps({"order": ok}), encoding="utf-8")
            self.assertEqual(R.load(d), ok)
            bad = ["pack_newone01"] + list(R.BUILTIN)  # 번호를 밀어버린 파일은 무시
            (Path(d) / "pack_registry.json").write_text(json.dumps({"order": bad}), encoding="utf-8")
            self.assertEqual(R.load(d), list(R.BUILTIN))
            (Path(d) / "pack_registry.json").write_text("not json", encoding="utf-8")
            self.assertEqual(R.load(d), list(R.BUILTIN))


class RegistrySyncTest(unittest.TestCase):
    def test_sync_takes_only_appended_registry(self):
        import json, shutil, tempfile
        from pathlib import Path
        from geodeonbar import sync, packregistry as R
        from geodeonbar.repository import PackRepository
        with tempfile.TemporaryDirectory() as d:
            data = Path(d) / "LimbusOverlay"
            shutil.copytree(Path(__file__).resolve().parents[1] / "LimbusOverlay", data)
            repo = PackRepository(data)
            good = list(R.BUILTIN) + ["pack_newone01"]
            orig = sync._get
            try:
                sync._get = lambda url, **k: json.dumps({"order": good}).encode()
                sync._sync_registry(repo, "x")
                self.assertEqual(repo.registry, good)
                self.assertEqual(PackRepository(data).registry, good)  # 다시 켜도 유지
                sync._get = lambda url, **k: json.dumps({"order": ["pack_newone01"] + list(R.BUILTIN)}).encode()
                sync._sync_registry(repo, "x")
                self.assertEqual(repo.registry, good)  # 번호를 민 파일은 무시
                sync._get = lambda url, **k: None
                sync._sync_registry(repo, "x")
                self.assertEqual(repo.registry, good)
            finally:
                sync._get = orig
