"""E.G.O 이름 -> 그림 (assets/ego). 수감자 번호(0~11)와 egodata 목록 위치가 파일 이름이다."""
from __future__ import annotations

from functools import lru_cache
from typing import Optional

from PIL import Image

from . import egodata
from .stopwatch_assets import asset_path


@lru_cache(maxsize=256)
def load(sinner: str, name: str) -> Optional[Image.Image]:
    from . import identitynames as IN
    try:
        slot = IN.SINNERS.index("로슈" if sinner == "료슈" else sinner)
        k = egodata.all_names(sinner).index(name)
    except ValueError:
        return None
    try:
        with Image.open(asset_path(f"ego/{slot:02d}_{k:02d}.jpg")) as im:
            return im.convert("RGB").copy()
    except OSError:
        return None
