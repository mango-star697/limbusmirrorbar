"""packs.json / 아이콘 로딩과 OCR 문자열·아이콘 이미지 매칭. 원본 PackRepository 의 포팅."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

from . import packregistry

_NORM_RE = re.compile(r"""[\s·•.,:;'"!?()\[\]\-]""")
_FLOOR_PACK_RE = re.compile(r"\d{1,2}\s*층\s*탐사\s*중?")

# 투명 픽셀을 합성할 인게임 슬롯 배경(어두운 갈색 #241D1A)
_SLOT_BG = (36.0, 29.0, 26.0)
ICON_MATCH_THRESHOLD = 0.62


@dataclass
class Gift:
    id: str
    name: str
    aliases: List[str] = field(default_factory=list)
    tier: int = 2
    icon: str = ""


@dataclass
class Pack:
    pack_id: str
    pack_name: str
    aliases: List[str] = field(default_factory=list)
    floors: List[int] = field(default_factory=list)
    gifts: List[Gift] = field(default_factory=list)
    pack_image: str = ""  # 예: "pack_icons/속하지 못하는.png" (팩 표지)


def normalize(text: str) -> str:
    return _NORM_RE.sub("", text).lower()


def levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        curr = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            curr[j] = min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[len(b)]


def _max_allowed(cand: str) -> int:
    return 1 if len(cand) <= 4 else 2


def parse_config(raw: dict) -> Tuple[int, List[Pack]]:
    packs: List[Pack] = []
    for p in raw.get("packs", []):
        gifts = [
            Gift(
                id=g["id"],
                name=g["name"],
                aliases=list(g.get("aliases", [])),
                tier=int(g.get("tier", 2)),
                icon=g.get("icon", ""),
            )
            for g in p.get("gifts", [])
        ]
        packs.append(
            Pack(
                pack_id=p["pack_id"],
                pack_name=p["pack_name"],
                aliases=list(p.get("aliases", [])),
                floors=list(p.get("floors", [])),
                gifts=gifts,
                pack_image=str(p.get("pack_image", "") or ""),
            )
        )
    return int(raw.get("version", 1)), packs


class PackRepository:
    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.version = 0
        self.packs: List[Pack] = []
        self.registry: List[str] = []  # 공유 코드(GDB2)용 고정 팩 번호표
        self._icon_cache: Dict[str, Optional[Image.Image]] = {}
        self._icon_vectors: Optional[Tuple[List[Gift], np.ndarray, np.ndarray]] = None
        self._pack_cands: List[Tuple[Pack, List[str]]] = []
        self._gift_cands: List[Tuple[Gift, List[str]]] = []
        self.reload()

    # ---------- 로딩 ----------
    @property
    def json_file(self) -> Path:
        return self.data_dir / "packs.json"

    def reload(self) -> None:
        self._icon_cache.clear()
        self._icon_vectors = None
        try:
            raw = json.loads(self.json_file.read_text(encoding="utf-8"))
            self.version, self.packs = parse_config(raw)
        except (OSError, ValueError, KeyError):
            self.version, self.packs = 0, []
        self.registry = packregistry.load(self.data_dir)
        self._pack_cands = [
            (p, [c for c in (normalize(x) for x in [p.pack_name, *p.aliases]) if c])
            for p in self.packs
        ]
        self._gift_cands = [
            (g, [c for c in (normalize(x) for x in [g.name, *g.aliases]) if c])
            for p in self.packs
            for g in p.gifts
        ]

    def get_pack_by_id(self, pack_id: Optional[str]) -> Optional[Pack]:
        if pack_id is None:
            return None
        return next((p for p in self.packs if p.pack_id == pack_id), None)

    def safe_icon_path(self, rel: str) -> Optional[Path]:
        """아이콘 경로는 반드시 데이터 폴더/icons 안쪽이어야 한다 (../ 경로 이탈 방지)."""
        if not rel:
            return None
        base = (self.data_dir / "icons").resolve()
        try:
            f = (self.data_dir / rel).resolve()
            f.relative_to(base)
        except (ValueError, OSError):
            return None
        return f

    def safe_cover_path(self, rel: str) -> Optional[Path]:
        """팩 표지 경로는 반드시 데이터 폴더/pack_icons 안쪽이어야 한다."""
        if not rel:
            return None
        base = (self.data_dir / "pack_icons").resolve()
        try:
            f = (self.data_dir / rel).resolve()
            f.relative_to(base)
        except (ValueError, OSError):
            return None
        return f

    def load_pack_cover(self, pack: Pack) -> Optional[Image.Image]:
        """팩 표지 이미지(없으면 None)."""
        if not pack.pack_image:
            return None
        key = "cover:" + pack.pack_image
        if key in self._icon_cache:
            return self._icon_cache[key]
        img: Optional[Image.Image] = None
        f = self.safe_cover_path(pack.pack_image)
        if f is not None and f.exists():
            try:
                img = Image.open(f).convert("RGBA")
            except OSError:
                img = None
        self._icon_cache[key] = img
        return img

    def load_gift_icon(self, gift: Gift) -> Optional[Image.Image]:
        if not gift.icon:
            return None
        if gift.icon in self._icon_cache:
            return self._icon_cache[gift.icon]
        img: Optional[Image.Image] = None
        f = self.safe_icon_path(gift.icon)
        if f is not None and f.exists():
            try:
                img = Image.open(f).convert("RGBA")
            except OSError:
                img = None
        self._icon_cache[gift.icon] = img
        return img

    # ---------- 문자열 매칭 ----------
    def match_pack_from_ocr(self, ocr_text: str) -> Optional[Pack]:
        cleaned = _FLOOR_PACK_RE.sub("", ocr_text)
        raw_lines = ocr_text.splitlines() + cleaned.splitlines()
        lines = list(dict.fromkeys(n for n in (normalize(l) for l in raw_lines) if len(n) >= 2))
        if not lines:
            return None

        best: Optional[Pack] = None
        best_score = 10**9
        for pack, cands in self._pack_cands:
            for cand in cands:
                allowed = _max_allowed(cand)
                for line in lines:
                    if cand in line or (line in cand and len(line) >= len(cand) - 1):
                        return pack
                    if abs(len(line) - len(cand)) > allowed:
                        continue
                    dist = levenshtein(line, cand)
                    if dist <= allowed and dist < best_score:
                        best_score = dist
                        best = pack
        return best

    def match_gift_from_ocr(self, ocr_text: str) -> Optional[Gift]:
        norm_full = normalize(ocr_text)
        if len(norm_full) < 2:
            return None
        lines = [n for n in (normalize(l) for l in ocr_text.splitlines()) if len(n) >= 2]

        best: Optional[Gift] = None
        best_score = 10**9
        for gift, cands in self._gift_cands:
            for cand in cands:
                if cand in norm_full:
                    return gift
                allowed = _max_allowed(cand)
                for line in lines:
                    if abs(len(line) - len(cand)) > allowed:
                        continue
                    dist = levenshtein(line, cand)
                    if dist <= allowed and dist < best_score:
                        best_score = dist
                        best = gift
        return best

    # ---------- 아이콘 이미지 매칭 ----------
    @staticmethod
    def _extract_feature(src: Image.Image, is_slot: bool) -> Optional[Tuple[np.ndarray, np.ndarray]]:
        w, h = src.size
        if w < 8 or h < 8:
            return None
        left = int(w * (0.22 if is_slot else 0.10))
        top = int(h * (0.22 if is_slot else 0.10))
        cw = max(int(w * (0.58 if is_slot else 0.80)), 4)
        ch = max(int(h * (0.58 if is_slot else 0.80)), 4)
        if left + cw > w or top + ch > h:
            return None

        rgba = src.convert("RGBA").crop((left, top, left + cw, top + ch))
        arr = np.asarray(rgba, dtype=np.float32)
        a = arr[..., 3:4] / 255.0
        bg = np.array(_SLOT_BG, dtype=np.float32)
        comp = arr[..., :3] * a + bg * (1.0 - a)  # 투명 픽셀은 슬롯 배경색으로 합성
        small = Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), "RGB").resize(
            (8, 8), Image.Resampling.BOX
        )
        px = np.asarray(small, dtype=np.float32).reshape(64, 3)

        spatial = px.reshape(-1).copy()  # 64*3
        hist = np.zeros(64, dtype=np.float32)
        for r, g, b in px:
            if max(r, g, b) > 40.0:
                rb = min(max(int(r) // 64, 0), 3)
                gb = min(max(int(g) // 64, 0), 3)
                bb = min(max(int(b) // 64, 0), 3)
                hist[rb * 16 + gb * 4 + bb] += 1.0

        mean = spatial.mean()
        spatial -= mean
        sq = float((spatial**2).sum())
        std = (sq / spatial.size) ** 0.5
        if is_slot and std < 12.0:
            return None
        s_norm = sq**0.5
        if s_norm < 1e-3:
            return None
        spatial /= s_norm
        h_norm = float((hist**2).sum()) ** 0.5
        if h_norm > 1e-3:
            hist /= h_norm
        return spatial, hist

    def _get_icon_vectors(self):
        if self._icon_vectors is not None:
            return self._icon_vectors
        gifts: List[Gift] = []
        sp: List[np.ndarray] = []
        hs: List[np.ndarray] = []
        seen = set()
        for pack in self.packs:
            for gift in pack.gifts:
                if gift.id in seen:
                    continue
                seen.add(gift.id)
                icon = self.load_gift_icon(gift)
                if icon is None:
                    continue
                feat = self._extract_feature(icon, is_slot=False)
                if feat is None:
                    continue
                gifts.append(gift)
                sp.append(feat[0])
                hs.append(feat[1])
        spm = np.stack(sp) if sp else np.zeros((0, 192), dtype=np.float32)
        hsm = np.stack(hs) if hs else np.zeros((0, 64), dtype=np.float32)
        self._icon_vectors = (gifts, spm, hsm)
        return self._icon_vectors

    def match_gift_by_icon(self, slot_img: Image.Image) -> Optional[Gift]:
        feat = self._extract_feature(slot_img, is_slot=True)
        if feat is None:
            return None
        gifts, spm, hsm = self._get_icon_vectors()
        if not gifts:
            return None
        scores = (spm @ feat[0]) * 0.55 + (hsm @ feat[1]) * 0.45
        i = int(np.argmax(scores))
        return gifts[i] if scores[i] > ICON_MATCH_THRESHOLD else None
