"""인격 카드 그림 크롭. 원본 그림(assets/identities_src)은 그대로 두고, 인격마다 assets/identity_crops.json 에 적힌
crop_x, crop_y, zoom 으로 카드 그림(가로 4 : 세로 5)을 그릴 때 잘라 쓴다.

- crop_x, crop_y : 자를 창의 가운데 위치. 원본 가로·세로 길이에 대한 비율(0~1).
- zoom : 1.0 이면 원본 세로 전체를 쓰고, 1.3 이면 세로의 1/1.3 만 써서 그만큼 확대한다.
창은 항상 가로 4 : 세로 5 이고 원본 밖으로 나가지 않게 안쪽으로 밀어 넣는다. 원본 비율은 바꾸지 않는다."""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Dict, Optional, Tuple

from PIL import Image

from .stopwatch_assets import asset_path

CARD_SIZE = (450, 562)  # 가로 4 : 세로 5 에 가깝게 (원본 그림 높이 562 에 맞춤)
ASPECT = 4 / 5


@lru_cache(maxsize=1)
def table() -> Dict[str, dict]:
    try:
        with open(asset_path("identity_crops.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def entry(key: str) -> Optional[dict]:
    return table().get(key)


def window(width: int, height: int, crop_x: float, crop_y: float, zoom: float) -> Tuple[int, int, int, int]:
    """원본 (width x height) 안에서 자를 창 (left, top, right, bottom)."""
    zoom = max(1.0, float(zoom))
    h = height / zoom
    w = h * ASPECT
    if w > width:  # 원본이 너무 좁으면 가로 기준으로 맞춘다
        w = float(width)
        h = w / ASPECT
    left = min(max(crop_x * width - w / 2, 0.0), width - w)
    top = min(max(crop_y * height - h / 2, 0.0), height - h)
    return round(left), round(top), round(left + w), round(top + h)


def render(src: Image.Image, e: dict, size: Tuple[int, int] = CARD_SIZE) -> Image.Image:
    box = window(src.width, src.height, e.get("crop_x", 0.5), e.get("crop_y", 0.5), e.get("zoom", 1.0))
    im = src.crop(box)
    return im if im.size == size else im.resize(size, Image.LANCZOS)
