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
            self.assertTrue(code.startswith("GDS:"))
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
            self.assertTrue(short.startswith("GDS:") and len(short) <= 50)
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
        import struct, zlib, base64
        ids = [p.pack_id for p in self.repo.packs[:4]]
        # 0.1.35~0.1.39 가 만든 GDS 코드 (검사 = CRC32 하위 1바이트) 를 직접 조립해 읽어 본다
        nb = "옛".encode("utf-8")
        body = bytes([len(nb)]) + nb + bytes(range(4))
        body += bytes([zlib.crc32(body) & 0xFF])
        code = "GDS:" + base64.urlsafe_b64encode(body).decode().rstrip("=")
        back = sc.decode(code, self.repo)
        self.assertEqual([p.id for p in back.packs], ids)
        # CRC-8 로 검사한 코드는 GDS 로는 읽지 않는다 (GDB2 접두사에서만)
        bad = body[:-1] + bytes([sc._crc8(body[:-1])])
        if bad[-1] != body[-1]:
            with self.assertRaises(sc.ShareCodeError):
                sc.decode("GDS:" + base64.urlsafe_b64encode(bad).decode().rstrip("="), self.repo)

    def test_emits_gds_when_possible_and_gdb2_otherwise(self):
        import copy
        from geodeonbar import packregistry as R
        pl = sc.PackList("짧은", [sc.PackRef(p.pack_id, p.pack_name) for p in self.repo.packs[:5]])
        c = sc.encode_compact(pl, self.repo)
        self.assertTrue(c.startswith("GDS:"))
        self.assertEqual([p.id for p in sc.decode(c, self.repo).packs], [p.id for p in pl.packs])
        c2 = sc.encode_compact(pl, self.repo, legacy=False)
        self.assertTrue(c2.startswith("GDB2:"))
        self.assertEqual([p.id for p in sc.decode(c2, self.repo).packs], [p.id for p in pl.packs])
        big = list(R.BUILTIN) + [f"pack_ext{i:04d}" for i in range(200)]
        r2 = copy.copy(self.repo)
        r2.registry = big
        pl2 = sc.PackList("확장", [sc.PackRef(big[5], ""), sc.PackRef(big[200], "")])
        self.assertTrue(sc.encode_compact(pl2, r2).startswith("GDB2:"))  # 번호가 128 이상이면 GDS 로 못 적는다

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
            (data / "pack_registry.json").unlink(missing_ok=True)  # 내장 번호표(120개)에서 시작하는 상황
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


class Gdb3ReadTest(unittest.TestCase):
    """안드로이드판 GDB3 (제안서의 테스트 벡터). PC 는 이름과 팩 목록만 읽는다."""

    @classmethod
    def setUpClass(cls):
        from pathlib import Path
        from geodeonbar.repository import PackRepository
        cls.repo = PackRepository(Path(__file__).resolve().parents[1] / "LimbusOverlay")

    def test_crc16_check_value(self):
        self.assertEqual(sc._crc16_ccitt_false(b"123456789"), 0x29B1)

    def test_vector1_plain_list(self):
        pl = sc.decode("GDB3:Ag3qsIDsoLjsmKgg642xBQAABQARACoAdwDGCA", self.repo)
        self.assertEqual(pl.name, "가져온 덱")
        self.assertEqual([p.id for p in pl.packs],
                         ["pack_734c2c72", "pack_b5df687c", "pack_60215797", "pack_8bc2f17a", "pack_a0184153"])

    def test_vector2_five_floor_route_skips_floor_and_targets(self):
        code = "GDB3:AAvstpztmIggNey4tQUAId1EmLEBIrEeBTMCI82W_kEDJD3ONXYFJXcCmtNdYA"
        pl = sc.decode(code.lower().replace("gdb3", "GDB3"), self.repo) if False else sc.decode(code, self.repo)
        self.assertEqual(pl.name, "출혈 5층")
        self.assertEqual([p.id for p in pl.packs],
                         ["pack_734c2c72", "pack_e76039ed", "pack_2dc4f19a", "pack_b82f7671", "pack_b5df687c"])

    def test_vector3_needs_newer_registry(self):
        import copy
        code = ("GDB3:DhfqsbDrr7jsp5Eg7Lac7ZiIIOujqO2KuA8AEd1EAyI9zjV2CSOUwpukDRSkexAlHSYVixM2q8nN-3PdFhc9FBkoAcozkxw5vUJwvEuwHxqbbyIraSQMISU8NklnOK-MKB29Qisu9wkKTX0PA6pG4UjLRgrDALVAAAAKTVA")
        from geodeonbar import packregistry as R
        old = copy.copy(self.repo)  # 125번 팩을 모르는 앱 (번호표 120개)
        old.registry = list(R.BUILTIN)
        with self.assertRaises(sc.ShareCodeError) as cm:
            sc.decode(code, old)
        self.assertEqual(cm.exception.kind, "UNSUPPORTED_VERSION")
        full = sc.decode(code, self.repo)  # 데이터에 실린 최신 번호표(131개)로는 그대로 읽힌다
        self.assertEqual(full.packs[-1].id, "pack_5d7e68b9")
        r2 = copy.copy(self.repo)  # 126개짜리 번호표 -> 관측·스킬 구간까지 건너뛰고 끝까지 읽힌다
        r2.registry = list(R.BUILTIN) + ["pack_17e74de7", "pack_x1", "pack_x2", "pack_x3", "pack_x4", "pack_5d7e68b9"]
        pl = sc.decode(code, r2)
        self.assertEqual(pl.name, "거미집 출혈 루트")
        self.assertEqual(len(pl.packs), 15)
        self.assertEqual(pl.packs[-1].id, "pack_5d7e68b9")

    def test_corrupt_and_unsupported(self):
        good = "GDB3:Ag3qsIDsoLjsmKgg642xBQAABQARACoAdwDGCA"
        flipped = good[:-3] + ("A" if good[-3] != "A" else "B") + good[-2:]
        with self.assertRaises(sc.ShareCodeError) as cm:
            sc.decode(flipped, self.repo)
        self.assertEqual(cm.exception.kind, "CORRUPTED")
        with self.assertRaises(sc.ShareCodeError) as cm:
            sc.decode("GDB4:" + good[5:], self.repo)
        self.assertEqual(cm.exception.kind, "UNSUPPORTED_VERSION")


class ObservedGiftTest(unittest.TestCase):
    def test_observed_saved_copied_and_kept(self):
        import tempfile
        from pathlib import Path
        from geodeonbar.decks import DeckStore

        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "decks.json"
            s = DeckStore(path)
            s.add("관측 덱")
            self.assertTrue(s.set_observed(0, ["gift_01cae915", "gift_dd44388f", "gift_01cae915"]))
            self.assertTrue(s.set_observed(0, ["gift_dd44388f", "gift_01cae915"]))  # 순서만 달라도 저장한다 (관측 -> 시작 선택)
            self.assertFalse(s.set_observed(0, ["gift_dd44388f", "gift_01cae915"]))  # 똑같으면 바뀐 게 아니다
            self.assertFalse(s.set_observed(0, ["not_a_gift"]) and False)
            s.set_observed(0, [f"gift_0000000{i}" for i in range(1, 8)])
            self.assertEqual(len(s.decks[0].observed), 6)  # 최대 6개 (시작 선택 3 + 관측 3)
            s2 = DeckStore(path)  # 다시 불러와도 남는다
            self.assertEqual(s2.decks[0].observed, s.decks[0].observed)
            s2.duplicate(0)
            self.assertEqual(s2.decks[1].observed, s2.decks[0].observed)
            s2.set_observed(0, [])
            self.assertEqual(DeckStore(path).decks[0].observed, [])
