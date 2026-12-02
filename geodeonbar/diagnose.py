"""진단 도구: 인식 영역(ROI)을 그린 이미지와 ROI별 OCR 결과를 저장한다.

실제 게임 화면에서 인식이 잘 안 될 때, 이 결과물(rois.png / ocr.txt)로 영역 비율을 보정할 수 있다.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Dict

from PIL import Image, ImageDraw

from .analyzer import DetectionResult
from .layout import compute_ocr_rois

_COLORS = {
    "map_floor_pack": (255, 200, 0),
    "acquire_header": (0, 220, 255),
    "acquire_name": (0, 160, 255),
    "obs_header": (255, 0, 200),
    "gift_list_header": (120, 255, 120),
    "gift_list_body": (60, 200, 60),
    "owned_tab_box": (255, 120, 0),
}


def draw_rois(frame: Image.Image) -> Image.Image:
    img = frame.convert("RGB").copy()
    d = ImageDraw.Draw(img)
    for name, rc in compute_ocr_rois(img.width, img.height).named():
        color = _COLORS.get(name)
        if color is None:
            color = (255, 0, 120) if name.startswith("obs_slot") else (200, 200, 255)
        d.rectangle(tuple(rc), outline=color, width=2)
        d.text((rc.left + 3, rc.top + 2), name, fill=color)
    return img


def format_report(result: DetectionResult, trace: Dict[str, str], size) -> str:
    lines = [f"frame size: {size[0]}x{size[1]}", f"result: {result.summary or '(인식된 화면 없음)'}"]
    lines.append(
        f"floor={result.floor} pack_id={result.pack_id} map={result.is_dungeon_map} "
        f"shop={result.is_shop_or_rest} acquired={sorted(result.newly_acquired)}"
    )
    lines.append("")
    for name, text in trace.items():
        lines.append(f"[{name}]")
        lines.append(text.strip() or "(빈 결과)")
        lines.append("")
    return "\n".join(lines)


def save_diagnostics(frame: Image.Image, result: DetectionResult, trace: Dict[str, str], out_dir: Path, prefix: str = "") -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = prefix or time.strftime("diag_%Y%m%d_%H%M%S")
    frame.convert("RGB").save(out_dir / f"{stamp}_frame.png")
    draw_rois(frame).save(out_dir / f"{stamp}_rois.png")
    (out_dir / f"{stamp}_ocr.txt").write_text(format_report(result, trace, frame.size), encoding="utf-8")
    return out_dir / f"{stamp}_ocr.txt"
