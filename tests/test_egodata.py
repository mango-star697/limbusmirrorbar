from pathlib import Path

from geodeonbar import egodata, egoimgs, personarity, identitynames as IN

ROOT = Path(__file__).resolve().parent.parent


def test_ego_lists_and_images():
    assert len(egodata.NAMES) == 12
    assert {k: len(v) for k, v in egodata.NAMES.items()}["이상"] == 9
    for sn, ns in egodata.NAMES.items():
        assert len(set(ns)) == len(ns)
        k = IN.SINNERS.index("로슈" if sn == "료슈" else sn)
        for i, n in enumerate(egodata.all_names(sn)):
            f = ROOT / "assets" / "ego" / f"{k:02d}_{i:02d}.jpg"
            if not f.exists():
                f = f.with_suffix(".webp")
            # 선택 표시에 가려진 첫 칸 (파우스트·료슈·뫼르소의 첫 E.G.O) 만 그림이 없다
            assert f.exists() , (sn, n)


def test_collab_ego_left_out():
    assert "명령 : 용해" not in egodata.names("파우스트")
    assert "영작오 [宁作吾]" not in egodata.names("홍루")
    assert "파도의 만가" not in egodata.names("이스마엘")
    assert "눈부시지 않은 영광" not in egodata.names("그레고르")


def test_ego_image_load():
    assert egoimgs.load("이상", "지난 날") is not None
    assert egoimgs.load("이상", "없는 이름") is None


def test_rarity_table():
    for s in IN.SINNERS:
        assert len(personarity.RARITY[s]) == len(IN.NAMES[s])
    assert len(personarity.names("이상", 3)) == 11 and len(personarity.names("이상", 2)) == 5
    assert personarity.RARITY["이스마엘"][-1] == 3 and all(0 not in r for r in personarity.RARITY.values())


def test_grades():
    assert egodata.names("이상", "ZAYIN") == ("지난 날",)
    assert sum(len(v) for v in egodata.NAMES.values()) == 115
    assert sum(len(egodata.names(s)) for s in egodata.NAMES) == 103  # 기본 지급 12종 제외
    from collections import Counter
    assert Counter(g for v in egodata.DATA.values() for _n, g in v) == {"ZAYIN": 22, "TETH": 34, "HE": 39, "WAW": 20}  # 콜라보 4종(HE 3, WAW 1) 제외
    assert egodata.grades_of("이상") == ("ZAYIN", "TETH", "HE", "WAW") and egodata.grades_of("파우스트") == ("TETH", "HE", "WAW")
    assert egodata.grade_of("이상", "여우비") == "WAW" and egodata.grade_of("오티스", "여우비") == "TETH"
    for sn, v in egodata.DATA.items():
        assert all(g in egodata.GRADES for _n, g in v)
