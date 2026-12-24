

def test_search_by_grade_numeral():
    from geodeonbar.synthdata import SYNTH
    from geodeonbar.synthfind import search
    assert search(SYNTH, "IV") and all(r["grade"] == 4 for r in search(SYNTH, "IV"))
    assert {r["name"] for r in search(SYNTH, "Ⅲ")} == {r["name"] for r in SYNTH if r["grade"] == 3}
    assert all(r["grade"] == 3 and r["keyword"] == "화상" for r in search(SYNTH, "iii 화상"))
    assert len(search(SYNTH, "4등급")) == len(search(SYNTH, "IV"))


def test_recipe_text_expands_nested():
    from geodeonbar.synthdata import SYNTH
    from geodeonbar.synthfind import recipe_text
    r = next(x for x in SYNTH if x["name"].startswith("생강꽃"))
    assert recipe_text(r) == "생강꽃 가지 + 부치지 못한 편지(해진 우산 + 깨진 안경)"
    r = next(x for x in SYNTH if x["name"] == "진혼")
    assert recipe_text(r) == "재에서 재로 + 먼지에서 먼지로 + 요리 비법 전서(만년 동안 끓는 솥 + 융해된 파라핀)"
    r = next(x for x in SYNTH if x["recipe"] and not any(i in {y["name"] for y in SYNTH} for i in x["recipe"]))
    assert recipe_text(r) == " + ".join(r["recipe"])


def _catalog():
    from pathlib import Path

    from geodeonbar import giftcatalog
    from geodeonbar.repository import PackRepository

    return giftcatalog.from_repo(PackRepository(Path(__file__).resolve().parent.parent / "LimbusOverlay"))


def test_catalog_has_all_kinds_and_ex():
    rows = _catalog()
    kinds = {r["kind"] for r in rows}
    assert kinds == {"합성", "일반", "특수팩", "EX", "히든"}
    assert {r["name"] for r in rows if r["kind"] == "EX"} == {"부", "어떤 철학"}
    assert len({r["name"] for r in rows}) == len(rows)  # 이름이 겹치지 않는다


def test_search_ranks_exact_name_first_and_finds_all_kinds():
    from geodeonbar.synthfind import search

    rows = _catalog()
    assert search(rows, "부")[0]["name"] == "부"  # 설명에 '부' 가 들어간 합성 기프트보다 이름이 같은 EX 가 먼저
    assert [r["name"] for r in search(rows, "ex")] == ["부", "어떤 철학"]
    assert [r["name"] for r in search(rows, "거미줄")] == ["거미줄"]
    res = search(rows, "생강꽃 가지")  # 이름 일치 > 이 기프트를 재료로 쓰는 합성 기프트
    assert res[0]["name"] == "생강꽃 가지" and res[1]["kind"] == "합성"
    assert all(r["kind"] == "합성" for r in search(rows, "합성 화상"))
    assert all(r["kind"] == "특수팩" for r in search(rows, "특수팩"))
    assert all(r["grade"] == 4 and r["keyword"] == "화상" for r in search(rows, "IV 화상"))
    assert {r["kind"] for r in search(rows, "IV 화상")} >= {"합성", "일반"}  # 키워드·등급만 적어도 일반 기프트까지 나온다
    assert all(r["kind"] == "일반" for r in search(rows, "x", "일반"))  # 분류 목록에서 고르기
