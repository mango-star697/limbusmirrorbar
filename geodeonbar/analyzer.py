"""한 프레임을 보고 화면 종류/층/팩/획득 기프트를 판정. 원본 ScreenAnalyzer 의 포팅.

OCR 엔진은 `recognize(PIL.Image) -> str` 만 구현하면 교체할 수 있다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, Optional, Protocol, Set

import numpy as np
from PIL import Image, ImageOps

from .layout import Rect, compute_ocr_rois
from .repository import PackRepository

_FLOOR_RE = re.compile(r"(\d{1,2})\s*층")


class OcrBackend(Protocol):
    def recognize(self, img: Image.Image) -> str: ...


@dataclass
class DetectionResult:
    floor: Optional[int] = None
    pack_id: Optional[str] = None
    is_dungeon_map: bool = False
    is_shop_or_rest: bool = False
    newly_acquired: Set[str] = field(default_factory=set)
    summary: str = ""


def enhance_for_ocr(src: Image.Image) -> Image.Image:
    """원본 enhanceForOcr: 대비 1.75 / 밝기 +24, 높이 220px 미만이면 2배 확대."""
    arr = np.asarray(src.convert("RGB"), dtype=np.float32)
    arr = np.clip(arr * 1.75 + 24.0, 0, 255).astype(np.uint8)
    out = Image.fromarray(arr, "RGB")
    if src.height < 220:
        out = out.resize((max(src.width * 2, 1), max(src.height * 2, 1)), Image.Resampling.LANCZOS)
    return out


class ScreenAnalyzer:
    def __init__(self, repo: PackRepository, ocr: OcrBackend):
        self.repo = repo
        self.ocr = ocr
        self.trace: Dict[str, str] = {}  # 디버그용: ROI 이름 -> OCR 결과

    def _recognize(self, frame: Image.Image, rect: Rect, name: str, boost: bool = False) -> str:
        crop = frame.crop(tuple(rect))
        target = enhance_for_ocr(crop) if boost else crop
        try:
            text = self.ocr.recognize(target) or ""
        except Exception as e:  # OCR 한 번 실패해도 루프는 계속
            text = ""
            self.trace[name + "!error"] = repr(e)
        self.trace[name] = text
        return text

    @staticmethod
    def _is_owned_tab_active(arr: np.ndarray, rect: Rect) -> bool:
        w, h = rect.width, rect.height
        if w <= 0 or h <= 0:
            return False
        step_x = max(w // 24, 1)
        step_y = max(h // 12, 1)
        sub = arr[rect.top : rect.bottom : step_y, rect.left : rect.right : step_x]
        r, g, b = sub[..., 0], sub[..., 1], sub[..., 2]
        return int(((r > 180) & (g > 90) & (b < 60)).sum()) >= 12

    def _read_acquired_name(self, frame: Image.Image, rect: Rect):
        """기프트 이름 배지는 배경색(초록, 보라 …)이 제각각이라 한 가지 방식으로는 못 읽을 때가 있다.
        원본 -> 밝기 보정 -> 흑백 확대 -> 흑백 반전 순서로 바꿔 가며 이름이 맞을 때까지 시도한다."""
        first = self._recognize(frame, rect, "acquire_name")
        gift = self.repo.match_gift_from_ocr(first)
        if gift is not None:
            return gift
        crop = frame.crop(tuple(rect))
        gray = ImageOps.autocontrast(crop.convert("L"), cutoff=2)
        big = gray.resize((gray.width * 3, gray.height * 3), Image.Resampling.LANCZOS)
        variants = [
            ("acquire_name_boost", enhance_for_ocr(crop)),
            ("acquire_name_gray", ImageOps.expand(big, border=20, fill=int(np.asarray(big)[0, 0]))),
            ("acquire_name_inv", ImageOps.expand(ImageOps.invert(big), border=20, fill=255 - int(np.asarray(big)[0, 0]))),
        ]
        for key, img in variants:
            try:
                text = self.ocr.recognize(img) or ""
            except Exception:  # noqa: BLE001
                text = ""
            self.trace[key] = text
            gift = self.repo.match_gift_from_ocr(text)
            if gift is not None:
                return gift
        return None

    def analyze_frame(self, frame: Image.Image, safe_left: int = 0, safe_right: int = 0) -> DetectionResult:
        self.trace = {}
        frame = frame.convert("RGB")
        rois = compute_ocr_rois(frame.width, frame.height, safe_left, safe_right)
        repo = self.repo

        # 1) 기프트 획득 팝업
        head = self._recognize(frame, rois.acquire_header, "acquire_header")
        if "획득" in head and "기프트" in head:
            gift = self._read_acquired_name(frame, rois.acquire_name)
            if gift is not None:
                return DetectionResult(newly_acquired={gift.id}, summary=f"획득 감지: {gift.name}")

        # 2) 시작 기프트 관측 화면
        obs = self._recognize(frame, rois.obs_header, "obs_header")
        if "선택한" in obs and "기프트" in obs:
            found: Set[str] = set()
            for i, slot in enumerate(rois.obs_slots):
                text = self._recognize(frame, slot, f"obs_slot{i}")
                first = text.splitlines()[0] if text.strip() else ""
                gift = repo.match_gift_from_ocr(first) or repo.match_gift_from_ocr(text)
                if gift is not None:
                    found.add(gift.id)
            if found:
                return DetectionResult(newly_acquired=found, summary=f"시작 관측 기프트 {len(found)}개 등록")

        # 3) 보유 E.G.O 기프트 목록 모달
        arr = np.asarray(frame)
        if self._is_owned_tab_active(arr, rois.owned_tab_box):
            lh = self._recognize(frame, rois.gift_list_header, "gift_list_header")
            if "기프트" in lh or "보유" in lh:
                found = set()
                row0 = 0
                for idx, slot in enumerate(rois.theme_gift_slots):
                    if idx >= 5 and row0 < 4:
                        break
                    gift = repo.match_gift_by_icon(frame.crop(tuple(slot)))
                    if gift is not None:
                        found.add(gift.id)
                        if idx < 5:
                            row0 += 1
                body = self._recognize(frame, rois.gift_list_body, "gift_list_body", boost=True)
                gift = repo.match_gift_from_ocr(body)
                if gift is not None:
                    found.add(gift.id)
                if found:
                    return DetectionResult(
                        newly_acquired=found,
                        is_shop_or_rest=True,
                        summary=f"보유 기프트 {len(found)}개 자동 동기화",
                    )

        # 4) 던전 맵/상점 좌측 상단
        map_text = self._recognize(frame, rois.map_floor_pack, "map_floor_pack", boost=True)
        if "탐사" in map_text or _FLOOR_RE.search(map_text):
            m = _FLOOR_RE.search(map_text)
            floor = int(m.group(1)) if m else None
            if floor is not None and not (1 <= floor <= 15):
                floor = None
            pack = repo.match_pack_from_ocr(map_text)
            return DetectionResult(
                floor=floor,
                pack_id=pack.pack_id if pack else None,
                is_dungeon_map=True,
                summary=f"{floor if floor is not None else '?'}층 · {pack.pack_name if pack else '고유에깊 없음'}",
            )
        if "상점" in map_text or "쉼터" in map_text or "합성" in map_text:
            return DetectionResult(is_shop_or_rest=True, summary="상점/쉼터 화면")

        return DetectionResult()
