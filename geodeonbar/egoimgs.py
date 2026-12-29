"""E.G.O 이름 -> 그림 (assets/ego). 수감자 번호(0~11)와 egodata 목록 위치가 파일 이름이다."""
from __future__ import annotations

from functools import lru_cache
from typing import Optional

from PIL import Image

from . import egodata
from .stopwatch_assets import asset_path


BG = (25, 23, 19, 255)  # calcui.INNER 와 같은 색


@lru_cache(maxsize=256)
def load(sinner: str, name: str) -> Optional[Image.Image]:
    from . import identitynames as IN
    try:
        slot = IN.SINNERS.index("로슈" if sinner == "료슈" else sinner)
        k = egodata.all_names(sinner).index(name)
    except ValueError:
        return None
    for ext in ("webp", "jpg"):  # 원형 각성 일러스트(webp, 바깥은 투명)를 먼저, 없으면 예전 jpg
        try:
            with Image.open(asset_path(f"ego/{slot:02d}_{k:02d}.{ext}")) as im:
                im = im.convert("RGBA")
                bg = Image.new("RGBA", im.size, BG)  # 투명한 바깥은 카드 안쪽 색으로 깐다 (예전 그림의 검은 모서리 대신)
                bg.alpha_composite(im)
                return bg.convert("RGB")
        except OSError:
            continue
    return None
