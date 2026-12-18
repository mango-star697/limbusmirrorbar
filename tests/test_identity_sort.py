from geodeonbar import identitynames as IN


def test_sorted_options_keep_base_first_and_hangul_order():
    for slot in range(12):
        got = IN.sorted_options(slot)
        assert got[0] == IN.BASE and sorted(got) == sorted(IN.options(slot))
        hangul = [n for n in got[1:] if "가" <= n[:1] <= "힣"]
        assert hangul == sorted(hangul)
        # 한글로 시작하는 이름이 모두 영문·숫자로 시작하는 이름보다 앞
        flags = [("가" <= n[:1] <= "힣") for n in got[1:]]
        assert flags == sorted(flags, reverse=True)
