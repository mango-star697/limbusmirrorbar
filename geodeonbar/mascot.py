"""헤더의 단테 상반신: 몸은 가만히 있고 시계 머리 위 불꽃만 기존 대기 애니메이션(dante_idle.webp, 4장)대로 탄다.

대기 시트의 네 장은 불꽃 말고는 같은 그림이다. 그래서 몸(어깨 아래)은 첫 장에서 가져와 모든 장에서 똑같이 쓰고,
불꽃이 있는 위쪽만 각 장에서 가져와 붙인다 -> 어깨가 들썩이지 않는다. 불꽃 끝이 잘리지 않게 위·옆에 투명 여백을 조금 둔다."""
from __future__ import annotations

from typing import List

from PIL import Image

from .stopwatch_assets import asset_path

FRAMES = 4  # dante_idle.webp 의 장 수
FLAME_ROWS = 44  # 이 줄 위쪽만 장마다 다르다 (불꽃 + 시계 머리). 아래(어깨·몸)는 첫 장 그대로
BUST_BOTTOM = 60  # 상반신: 이 줄까지 (어깨와 팔 위쪽)
PAD_TOP, PAD_SIDE = 3, 3  # 불꽃 끝이 잘리지 않게 두는 투명 여백
FRAME_MS = 260  # 기존 대기 애니메이션 프레임 간격


def bust_frames() -> List[Image.Image]:
    """모든 장이 같은 크기인 RGBA 상반신 그림 4장. 시트가 없으면 빈 목록."""
    try:
        sheet = Image.open(asset_path("dante_idle.webp")).convert("RGBA")
    except (OSError, ValueError):
        return []
    fw = sheet.width // FRAMES
    raw = [sheet.crop((i * fw, 0, (i + 1) * fw, sheet.height)) for i in range(FRAMES)]
    out = []
    for f in raw:
        img = raw[0].copy()
        img.paste(f.crop((0, 0, fw, FLAME_ROWS)), (0, 0))
        img = img.crop((0, 0, fw, BUST_BOTTOM))
        canvas = Image.new("RGBA", (fw + 2 * PAD_SIDE, BUST_BOTTOM + PAD_TOP), (0, 0, 0, 0))
        canvas.paste(img, (PAD_SIDE, PAD_TOP))
        out.append(canvas)
    return out
