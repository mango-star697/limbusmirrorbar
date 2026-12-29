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
    k = _key(name.rstrip("+"))  # 강화형(+, ++)도 같은 키워드
    return _by_name.get(k) or _pack_kw().get(k)  # 일반 기프트 -> 없으면 팩에서만 나오는 기프트


ATTACK_TYPES = ("참격", "관통", "타격")
_FILL_TARGET = (232, 200, 160)  # 게임 화면의 공격 유형 아이콘 속살 색 (밝은 살구색)
_FILL_MIX = 0.6


def _brighten_fill(img: Image.Image) -> Image.Image:
    """공격 유형 아이콘(갈색)의 속살만 게임 화면처럼 밝게 한다. 어두운 윤곽선은 그대로 둔다 (파일은 바꾸지 않고 불러올 때만)."""
    import numpy as np

    a = np.asarray(img.convert("RGBA")).astype(np.float32)
    rgb = a[..., :3]
    lum = rgb @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    fill = np.clip((lum - 45.0) / 55.0, 0.0, 1.0)[..., None]  # 윤곽(어두움)은 0, 속살은 1
    target = np.array(_FILL_TARGET, dtype=np.float32)
    # 원래 명암(점무늬)은 남기려고 목표색에 밝기 비율을 곱한다
    shade = np.clip(lum / 120.0, 0.6, 1.15)[..., None]
    rgb2 = rgb + (np.clip(target * shade, 0, 255) - rgb) * (_FILL_MIX * fill)
    a[..., :3] = rgb2
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGBA")


_pack_by_name: Optional[Dict[str, str]] = None


def _pack_kw() -> Dict[str, str]:
    global _pack_by_name
    if _pack_by_name is None:
        from .packgiftkw import PACK_GIFT_KW
        _pack_by_name = {_key(n): kw for n, kw in PACK_GIFT_KW.items() if kw in KEYWORDS}
    return _pack_by_name


def icon(keyword: str) -> Optional[Image.Image]:
    if keyword not in _cache:
        img = None
        try:
            img = Image.open(asset_path(f"keyword_icons/{keyword}.webp")).convert("RGBA")
            if keyword in ATTACK_TYPES:
                img = _brighten_fill(img)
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
