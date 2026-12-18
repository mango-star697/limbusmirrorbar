from PIL import Image

from geodeonbar import keywordicons as K
from geodeonbar.giftgroups import KEYWORD_GIFTS


def test_keyword_lookup():
    assert K.keyword_of("지옥나비의 꿈") == "화상"
    assert K.keyword_of("지옥나비의 꿈+") == "화상"  # 강화형도 같은 키워드
    assert K.keyword_of("도착증") is None  # 범용
    assert K.keyword_of("없는 기프트") is None
    for kw in K.KEYWORDS:
        assert K.icon(kw) is not None and KEYWORD_GIFTS[kw]


def test_badge_bottom_right_only_for_keyword_general_gifts():
    base = Image.new("RGBA", (40, 40), (10, 10, 10, 255))
    gid = "gift_00002329"
    out = K.with_badge(base, gid, "지옥나비의 꿈")
    assert out is not base
    assert set(base.getdata()) == {(10, 10, 10, 255)}  # 원본은 그대로
    changed = {(x, y) for x in range(40) for y in range(40) if out.getpixel((x, y)) != (10, 10, 10, 255)}
    assert changed and all(x >= 20 and y >= 20 for x, y in changed)  # 바뀐 곳은 모두 우측 하단 네모 안
    assert K.with_badge(base, gid, "도착증") is base  # 범용은 그대로
    assert K.with_badge(base, "pack_abc", "지옥나비의 꿈") is base  # 팩 기프트는 건드리지 않음


def test_badge_for_keyword_only():
    base = Image.new("RGBA", (40, 40), (10, 10, 10, 255))
    assert K.badge_for(base, None) is base
    assert K.badge_for(base, "참격") is not base  # 공격 유형도 붙는다
    assert K.badge_for(base, "범용") is base  # 그림이 없는 분류는 그대로
    assert K.badge_for(base, "화상") is not base


def test_attack_type_gifts_get_badge():
    from geodeonbar.giftgroups import KEYWORD_GIFTS
    for kw in ("참격", "관통", "타격"):
        n = KEYWORD_GIFTS[kw][0]
        assert K.keyword_of(n) == kw
