

def test_search_by_grade_numeral():
    from geodeonbar.synthdata import SYNTH
    from geodeonbar.synthfind import search
    assert search(SYNTH, "IV") and all(r["grade"] == 4 for r in search(SYNTH, "IV"))
    assert {r["name"] for r in search(SYNTH, "Ⅲ")} == {r["name"] for r in SYNTH if r["grade"] == 3}
    assert all(r["grade"] == 3 and r["keyword"] == "화상" for r in search(SYNTH, "iii 화상"))
    assert len(search(SYNTH, "4등급")) == len(search(SYNTH, "IV"))
