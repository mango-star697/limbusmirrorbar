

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
