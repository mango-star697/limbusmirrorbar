"""키워드 표시 (화상·출혈·진동·파열·침잠·호흡·충전, 공격 유형 참격·관통·타격). 일반 기프트 그림 우측 하단(게임 화면과 같은 자리)에 작게 붙여서 '키워드 기프트'와 '범용 기프트'를 구분한다.
범용 기프트에는 붙이지 않는다. 그림은 보여 줄 때만 합성하고 원본 파일은 그대로 둔다."""
from __future__ import annotations

import re
from typing import Dict, Optional

from PIL import Image

from .giftgroups import KEYWORD_GIFTS
from .stopwatch_assets import asset_path

KEYWORDS = ("화상", "출혈", "진동", "파열", "침잠", "호흡", "충전", "참격", "관통", "타격")  # 7키워드 + 공격 유형
BADGE_RATIO = 0.38  # 기프트 그림 한 변 대비 키워드 그림 크기
_GENERAL_ID = re.compile(r"gift_[0-9a-f]{8}")
_by_name: Optional[Dict[str, str]] = None
_cache: Dict[str, Optional[Image.Image]] = {}


def _key(name: str) -> str:
    return "".join(ch for ch in (name or "").lower() if ch not in " \t·.,:;：'\"!?()[]-")


def keyword_of(name: str) -> Optional[str]:
    """일반 기프트 이름 -> 키워드(7키워드·공격 유형) 중 하나 (아니면 None)."""
    global _by_name
    if _by_name is None:
        _by_name = {}
        for kw in KEYWORDS:
            for n in KEYWORD_GIFTS.get(kw, []):
                _by_name.setdefault(_key(n), kw)
    return _by_name.get(_key(name.rstrip("+")))  # 강화형(+, ++)도 같은 키워드


def icon(keyword: str) -> Optional[Image.Image]:
    if keyword not in _cache:
        img = None
        try:
            img = Image.open(asset_path(f"keyword_icons/{keyword}.png")).convert("RGBA")
        except OSError:
            img = None
        _cache[keyword] = img
    return _cache[keyword]


def badge_for(img: Image.Image, keyword: Optional[str]) -> Image.Image:
    """키워드 그림을 우측 하단에 얹은 새 그림 (원본 img 는 바꾸지 않는다). 키워드가 없거나 그림이 없는 분류면 img 그대로."""
    badge = icon(keyword) if keyword else None
    if badge is None:
        return img
    out = img.convert("RGBA").copy()
    s = max(8, round(min(out.size) * BADGE_RATIO))
    b = badge.resize((s, s), Image.LANCZOS)
    out.alpha_composite(b, (out.width - s, out.height - s))
    return out


def with_badge(img: Image.Image, gift_id: str, name: str) -> Image.Image:
    """일반 기프트 그림에 키워드 그림을 우측 하단에 얹은 새 그림. 일반 기프트가 아니거나 키워드가 없으면 img 그대로."""
    if not _GENERAL_ID.fullmatch(gift_id):
        return img
    return badge_for(img, keyword_of(name))
