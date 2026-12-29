"""인격 이름 -> 그림. 보유 인격 목록 화면에서 잘라 둔 그림(assets/identities)을 쓴다.
수감자 번호(0~11)와 이름 목록 순서(identitynames.NAMES)가 파일 이름이 된다. 기본 인격(LCB 수감자)은 `NN_base.jpg`."""
from __future__ import annotations

from functools import lru_cache
from typing import Optional

from PIL import Image

from . import identitycrop
from . import identitynames as IN
from .stopwatch_assets import asset_path


def file_name(slot: int, name: str) -> Optional[str]:
    if not 0 <= slot < len(IN.SINNERS):
        return None
    if name == IN.BASE:
        return f"{slot:02d}_base.jpg"
    try:
        return f"{slot:02d}_{IN.NAMES[IN.SINNERS[slot]].index(name):02d}.jpg"
    except ValueError:
        return None


def _flat(im: Image.Image) -> Image.Image:
    im = im.convert("RGBA")
    bg = Image.new("RGBA", im.size, (25, 23, 19, 255))  # 투명한 곳은 카드 안쪽 색으로 깐다
    bg.alpha_composite(im)
    return bg.convert("RGB")


@lru_cache(maxsize=256)
def load(slot: int, name: str) -> Optional[Image.Image]:
    """그 수감자의 그 인격 그림. 목록에 없는 이름이거나 파일이 없으면 None."""
    fn = file_name(slot, name)
    if fn is None:
        return None
    key = fn[:-4]
    e = identitycrop.entry(key)  # 원본이 있고 크롭 값이 적힌 인격은 원본에서 잘라 그린다
    if e:
        try:
            with Image.open(asset_path(e["src"])) as src:
                return identitycrop.render(_flat(src), e)
        except (OSError, KeyError):
            pass
    for name in (fn[:-4] + ".webp", fn):  # 새 webp 를 먼저, 없으면 예전 jpg
        try:
            with Image.open(asset_path(f"identities/{name}")) as im:
                return _flat(im)
        except OSError:
            continue
    return None
