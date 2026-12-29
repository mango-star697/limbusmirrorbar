from geodeonbar.synthdata import SYNTH
from geodeonbar.synthfind import search


def test_choseong_search():
    names = [r["name"] for r in search(SYNTH, "ㅂㄲ")]
    assert "훔쳐온 불꽃" in names                      # ㅂㄲ -> 불꽃
    assert "훔쳐온 불꽃" in [r["name"] for r in search(SYNTH, "화ㅅ")]  # 글자 + 초성 섞어도 된다
    assert search(SYNTH, "ㅈ")                          # 초성 하나만으로도 찾는다
    assert [r["name"] for r in search(SYNTH, "불꽃")] == ["훔쳐온 불꽃"]  # 보통 검색은 그대로
