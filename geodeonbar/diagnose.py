"""진단 도구: 인식 영역(ROI)을 그린 이미지와 ROI별 OCR 결과를 저장한다.

실제 게임 화면에서 인식이 잘 안 될 때, 이 결과물(rois.png / ocr.txt)로 영역 비율을 보정할 수 있다.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Dict

from PIL import Image, ImageDraw

from .analyzer import DetectionResult
from .frame import trim_bars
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
    inner, (ox, oy) = trim_bars(img)  # 분석기와 같이 검은 여백을 뺀 화면 기준으로 영역을 구해 원본에 그린다
    for name, rc in compute_ocr_rois(inner.width, inner.height).named():
        rc = rc.translated(ox, oy)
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


def draw_acquire_evidence(frame: Image.Image, ev: dict) -> Image.Image:
    """획득을 확정한 프레임에 이름·아이콘을 읽은 영역을 사각형으로 그리고, 아래에 판정 근거를 글로 붙인다."""
    from PIL import ImageFont

    img = frame.convert("RGB").copy()
    d = ImageDraw.Draw(img)
    colors = {"header": (0, 220, 255), "name": (255, 60, 60), "icon": (80, 255, 80)}
    labels = {"header": "화면 판정", "name": "이름", "icon": "아이콘"}
    for key, rc in (ev.get("rects") or {}).items():
        d.rectangle(tuple(rc), outline=colors.get(key, (255, 255, 0)), width=3)
        d.text((rc[0] + 4, rc[1] + 3), labels.get(key, key), fill=colors.get(key, (255, 255, 0)), font=_font(18))
    lines = caption_lines(ev)
    f = _font(20)
    pad, lh = 10, 28
    band = Image.new("RGB", (img.width, pad * 2 + lh * len(lines)), (18, 18, 18))
    bd = ImageDraw.Draw(band)
    for i, t in enumerate(lines):
        bd.text((pad, pad + i * lh), t, fill=(235, 220, 160), font=f)
    out = Image.new("RGB", (img.width, img.height + band.height))
    out.paste(img, (0, 0))
    out.paste(band, (0, img.height))
    return out


def _font(size: int):
    from PIL import ImageFont

    for name in ("malgun.ttf", "C:/Windows/Fonts/malgun.ttf", "NanumGothic.ttf", "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
                 "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:  # noqa: BLE001
            continue
    return ImageFont.load_default()


def caption_lines(ev: dict) -> list:
    kind = {"exact": "이름이 통째로 읽힘", "fuzzy": "비슷한 글자(두 번 연속 확인)", "icon": "그림 비교(두 번 연속 확인)"}.get(ev.get("kind", ""), ev.get("kind", ""))
    return [
        f"① 판정 화면: {ev.get('screen', '?')}  (머리글 읽은 글자: {ev.get('header_text', '')!r})",
        f"② 읽은 이름 원문: {ev.get('raw', '')!r}  ->  기프트: {ev.get('gift', '?')}",
        f"③ 확정 방법: {ev.get('method', '?')} / {kind}",
        f"④ 당시 인식 중인 층·팩: {ev.get('floor', '?')}층 · {ev.get('pack', '(모름)')}  (이번 판 팩: {ev.get('packs_seen', '')})",
        f"   그 기프트의 소속: {ev.get('belongs', '')}",
    ]


def count_diagnostics(out_dir) -> int:
    """diagnostics 폴더 안(하위 acquire 폴더 포함)의 파일 개수."""
    base = Path(out_dir)
    if not base.is_dir():
        return 0
    return sum(1 for f in base.rglob("*") if f.is_file())


def clear_diagnostics(out_dir) -> int:
    """diagnostics 폴더 안의 파일(하위 acquire 폴더 포함)을 지운다. 폴더 자체는 남긴다. 지운 개수를 돌려준다."""
    base = Path(out_dir)
    n = 0
    if not base.is_dir():
        return 0
    for f in base.rglob("*"):
        if f.is_file():
            try:
                f.unlink()
                n += 1
            except OSError:
                pass
    return n


def save_acquire_evidence(frame: Image.Image, ev: dict, out_dir: Path, keep: int = 80) -> Path:
    """획득 확정 근거를 out_dir/acquire/ 에 PNG 와 글로 남긴다 (오래된 것은 keep 개만 남기고 지운다)."""
    d = Path(out_dir) / "acquire"
    d.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("acq_%Y%m%d_%H%M%S") + f"_{int((time.time() % 1) * 1000):03d}"
    png = d / f"{stamp}.png"
    draw_acquire_evidence(frame, ev).save(png)
    (d / f"{stamp}.txt").write_text("\n".join(caption_lines(ev)), encoding="utf-8")
    olds = sorted(d.glob("acq_*.png"))
    for old in olds[:-keep]:
        for f in (old, old.with_suffix(".txt")):
            try:
                f.unlink()
            except OSError:
                pass
    return png
