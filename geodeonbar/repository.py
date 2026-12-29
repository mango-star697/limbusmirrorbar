"""packs.json / 아이콘 로딩과 OCR 문자열·아이콘 이미지 매칭. 원본 PackRepository 의 포팅."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

from . import egoicons, packregistry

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
    floors_normal: List[int] = field(default_factory=list)  # 노말에서 나오는 층 (없으면 floors)
    floors_hard: List[int] = field(default_factory=list)  # 하드에서 나오는 층 (없으면 floors)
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


def general_id(num: int) -> str:
    """일반 기프트 id: 게임 번호를 gift_ + 16진수 8자리로 (테마팩 기프트 id 와 겹치지 않는 작은 수)."""
    return f"gift_{int(num):08x}"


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
                floors_normal=list(p.get("floors_normal", [])),
                floors_hard=list(p.get("floors_hard", [])),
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
        self.general: List[Gift] = []  # 테마팩 고유가 아닌 일반 E.G.O 기프트 (이름만 있고 그림은 화면에서 읽을 때 저장)
        self._general_cands: List[Tuple[Gift, List[str]]] = []
        self.user_icon_dir: Optional[Path] = None  # 화면에서 잘라 저장한 일반 기프트 그림 폴더
        self.reload()

    # ---------- 로딩 ----------
    @property
    def json_file(self) -> Path:
        return self.data_dir / "packs.json"

    def reload(self) -> None:
        self._gift_owner = None
        self._icon_cache.clear()
        self._icon_vectors = None
        self._cover_feats = None
        try:
            raw = json.loads(self.json_file.read_text(encoding="utf-8"))
            self.version, self.packs = parse_config(raw)
        except (OSError, ValueError, KeyError):
            self.version, self.packs = 0, []
        self.registry = packregistry.load(self.data_dir)
        from .generalgifts import UNIQUE_TO_GENERAL

        moved = {normalize(n) for n in UNIQUE_TO_GENERAL}
        for p in self.packs:  # 일반 기프트로 바뀐 것은 팩 고유 목록에서 뺀다 (원본 데이터가 아직 팩 고유로 적어 둬도)
            p.gifts = [g for g in p.gifts if normalize(g.name) not in moved]
        self._pack_cands = [
            (p, [c for c in (normalize(x) for x in [p.pack_name, *p.aliases]) if c])
            for p in self.packs
        ]
        self._gift_cands = [
            (g, [c for c in (normalize(x) for x in [g.name, *g.aliases]) if c])
            for p in self.packs
            for g in p.gifts
        ]
        from .generalgifts import EXTRA, GENERAL

        taken = {c for _g, cs in self._gift_cands for c in cs}
        self.general = [Gift(general_id(i), n) for i, n in [*GENERAL, *EXTRA] if normalize(n) not in taken]
        self._general_cands = [(g, [normalize(g.name)]) for g in self.general if normalize(g.name)]
        from .generalgifts import HIDDEN_GIFTS

        self.hidden = [Gift(general_id(int(n)), name, icon=f"icons/egogift_{n}.png") for n, name in HIDDEN_GIFTS]  # 11층부터 어느 팩에서나
        self._hidden_cands = [(g, [normalize(g.name)]) for g in self.hidden]
        self._hidden_vectors = None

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
            # 일반 기프트만: 위키 원본 그림이 있으면 화면에서 잘라 둔 것보다 우선 (팩 기프트의 그림·인식 쪽은 그대로)
            wiki = egoicons.load(gift.name) if re.fullmatch(r"gift_[0-9a-f]{8}", gift.id) else None
            if wiki is not None:
                return wiki
            key = "user:" + gift.id
            if key in self._icon_cache and self._icon_cache[key] is not None:
                return self._icon_cache[key]
            p = self.user_icon_path(gift.id)
            img = None
            if p is not None and p.exists():
                try:
                    img = Image.open(p).convert("RGBA")
                except OSError:
                    img = None
            if img is not None:
                self._icon_cache[key] = img  # 그림이 아직 없는 기프트는 캐시하지 않는다 (나중에 저장되면 바로 보이게)
            return img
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

    # ---------- 카드 그림으로 팩 찾기 ----------
    COVER_MIN_SCORE = 0.65  # 이 점수 이상이고
    COVER_MIN_MARGIN = 0.08  # 2등과 이만큼 차이 날 때만 믿는다 (애매하면 이름 글자로 넘어간다)

    @staticmethod
    def _cover_feature(img: Image.Image):
        import numpy as np

        w, h = img.size
        img = img.crop((int(w * 0.05), int(h * 0.03), int(w * 0.95), int(h * 0.6)))  # 위쪽 그림만 (이름 글자와 아래 표시는 뺀다)
        a = np.asarray(img.convert("RGB").resize((36, 38), Image.Resampling.BOX), dtype=np.float32)
        a[:9, 25:, :] = a.mean()  # 오른쪽 위 돋보기 버튼 자리는 뺀다
        a = a - a.mean()
        return (a / (float(np.linalg.norm(a)) + 1e-6)).ravel()

    def match_pack_by_cover(self, card: Image.Image, floor: Optional[int] = None, difficulty: Optional[str] = None) -> Optional[Pack]:
        """팩 선택 화면의 카드 그림(이름·돋보기·보상 아이콘 자리는 뺀 가운데 그림)을 팩 표지와 견줘서 아주 닮은 팩을 돌려준다 (확실하지 않으면 None).
        층과 난이도를 알면 그 층·난이도에 실제로 나올 수 있는 팩끼리만 견준다 (덱에 넣은 팩으로 좁히지 않는다)."""
        def allowed(p: Pack) -> bool:
            if floor is None:
                return True
            fl = (p.floors_hard if difficulty == "hard" else p.floors_normal if difficulty == "normal" else []) or p.floors
            return not fl or floor in fl

        feats = getattr(self, "_cover_feats", None)
        if feats is None:
            feats = []
            for p in self.packs:
                cover = self.load_pack_cover(p)
                if cover is None:
                    continue
                bg = Image.new("RGBA", cover.size, (36, 29, 26, 255))
                feats.append((p, self._cover_feature(Image.alpha_composite(bg, cover.convert("RGBA")))))
            self._cover_feats = feats
        if not feats:
            return None
        v = self._cover_feature(card.convert("RGB"))
        scored = sorted(
            ((float(v @ f), p) for p, f in feats if allowed(p)),
            key=lambda t: -t[0],
        )
        if not scored or scored[0][0] < self.COVER_MIN_SCORE:
            return None
        if len(scored) > 1 and scored[0][0] - scored[1][0] < self.COVER_MIN_MARGIN:
            return None
        return scored[0][1]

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
        if best is not None:
            return best
        # 팩 이름이 두 줄로 꺾여 읽힌 경우("헬스" / "치킨"): 이웃한 줄을 이어 붙여 다시 찾는다 (세 글자 이상 이름만)
        norm_lines = [n for n in (normalize(l) for l in cleaned.splitlines()) if n]
        joined = [("".join(norm_lines[i : i + n]), n) for n in (2, 3) for i in range(len(norm_lines) - n + 1)]
        for pack, cands in self._pack_cands:
            for cand in cands:
                if len(cand) < 3:
                    continue
                allowed = _max_allowed(cand)
                for text, _n in joined:
                    if cand in text:
                        return pack
                    if abs(len(text) - len(cand)) > allowed:
                        continue
                    dist = levenshtein(text, cand)
                    if dist <= allowed and dist < best_score:
                        best_score = dist
                        best = pack
        return best

    def hidden_pool(self, floor: Optional[int]) -> List[Gift]:
        """이 층에서 히든 기프트 후보. 층을 모르면 없음. 11층 이상: 히든 기프트 4종(어느 팩에서든). 10층까지: 히든 팩(뽕.황)의 고유 기프트뿐."""
        from .generalgifts import HIDDEN_FROM_FLOOR, HIDDEN_PACK

        if floor is None or floor < 1:
            return []
        if floor >= HIDDEN_FROM_FLOOR:
            return list(self.hidden)
        pk = next((p for p in self.packs if normalize(p.pack_name) == normalize(HIDDEN_PACK)), None)
        return list(pk.gifts) if pk else []

    def match_gift_from_ocr(self, ocr_text: str, general: bool = False, floor: Optional[int] = None) -> Optional[Gift]:
        """글자로 기프트를 찾는다. general=True 면 테마팩 고유 기프트를 먼저, 없으면 일반 기프트에서 찾는다."""
        return self.match_gift_from_ocr_detail(ocr_text, general, floor)[0]

    def match_gift_from_ocr_detail(self, ocr_text: str, general: bool = False, floor: Optional[int] = None):
        """(기프트, 근거) 를 돌려준다. 근거: "exact"(글자에 이름이 통째로 들어 있음) / "fuzzy"(비슷한 글자) / "" (못 찾음).
        두 글자짜리 짧은 이름은 한 줄이 그 이름과 똑같을 때만 통째로 친다 (다른 글자 속에 우연히 들어 있는 경우를 막는다)."""
        norm_full = normalize(ocr_text)
        if len(norm_full) < 2:
            return None, ""
        lines = [n for n in (normalize(l) for l in ocr_text.splitlines()) if len(n) >= 2]

        from .generalgifts import HIDDEN_FROM_FLOOR

        hidden = self._hidden_cands if (general and floor is not None and floor >= HIDDEN_FROM_FLOOR) else []  # 10층까지는 후보에서 뺀다
        for pool, is_general in ((self._gift_cands, False), (self._general_cands if general else [], True), (hidden, True)):
            best: Optional[Gift] = None
            best_score = 10**9
            # 글자에 이름이 통째로 들어 있는 기프트가 여럿이면(짧은 이름이 긴 이름 안에 들어 있는 경우 등) 가장 긴 이름이 맞다
            whole: Optional[Gift] = None
            whole_len = 0
            for gift, cands in pool:
                for cand in cands:
                    if cand in norm_full and (len(cand) >= 3 or cand in lines) and len(cand) > whole_len:
                        whole, whole_len = gift, len(cand)
            if whole is not None:
                return whole, "exact"
            for gift, cands in pool:
                for cand in cands:
                    allowed = _max_allowed(cand)
                    for line in lines:
                        if abs(len(line) - len(cand)) > allowed:
                            continue
                        dist = levenshtein(line, cand)
                        if dist <= allowed and dist < best_score:
                            best_score = dist
                            best = gift
            if best is not None:
                return best, "fuzzy"
        return None, ""

    @staticmethod
    def _one_jamo_off(a: str, b: str) -> bool:
        """길이가 같고, 한 글자만 다르고, 그 글자도 초성·중성·종성 중 하나만 다른지 (닳→닮, 뷸→불, 톱→톰)."""
        if len(a) != len(b):
            return False
        diff = [i for i in range(len(a)) if a[i] != b[i]]
        if len(diff) != 1:
            return False
        x, y = ord(a[diff[0]]) - 0xAC00, ord(b[diff[0]]) - 0xAC00
        if not (0 <= x < 11172 and 0 <= y < 11172):
            return False
        return [x // 588 != y // 588, x % 588 // 28 != y % 588 // 28, x % 28 != y % 28].count(True) == 1

    def is_near_exact(self, gift: Gift, ocr_text: str) -> bool:
        """이름과 똑같이 읽은 것이나 다름없는지. 획득 이름판은 이름 하나뿐이라, 다섯 글자 이상에서 한 글자의 자모 하나만 틀리고
        다른 모든 기프트 이름과는 세 글자 이상 다르면 다른 기프트를 잘못 읽은 것일 수 없다. 숫자·영문이 다르면 인정하지 않는다."""
        read = normalize(ocr_text.replace("\n", ""))
        if len(read) < 5 or any(c.isascii() and c.isalnum() for c in read) != any(c.isascii() and c.isalnum() for c in normalize(gift.name)):
            return False
        pools = (self._gift_cands, self._general_cands, self._hidden_cands)
        mine = next((cs for pool in pools for g, cs in pool if g.id == gift.id), [normalize(gift.name)])
        if not any(self._one_jamo_off(c, read) for c in mine):
            return False
        own = normalize(gift.name)
        for pool in pools:
            for g, cs in pool:
                if g.id == gift.id or normalize(g.name) == own:
                    continue
                if any(abs(len(c) - len(read)) < 3 and levenshtein(c, read) < 3 for c in cs):
                    return False
        return True

    def group_gifts(self, pack_name: str) -> List[Gift]:
        """그 팩에서 나오는 일반 기프트 (그룹 + 키워드 기프트). 아무것도 모르는 팩이면 일반 기프트 전부."""
        from .generalgifts import RANDOM
        from .giftgroups import GROUPS, KEYWORD_GIFTS, SIN_GIFTS, SYNTH_GIFTS, groups_of, keywords_of, sin_of

        gs, ks, sin = groups_of(pack_name), keywords_of(pack_name), sin_of(pack_name)
        if sin:
            ks = ["범용"]
        if not gs and not ks:
            return list(self.general)
        by_name = {normalize(g.name): g for g in self.general}
        names = [n for letter in (gs or "") for n in GROUPS[letter]] + [n for k in ks for n in KEYWORD_GIFTS[k]] + (SIN_GIFTS[sin] if sin else []) + RANDOM  # RANDOM 은 어느 팩에서나 확률로 나옴
        synth = {normalize(n) for n in SYNTH_GIFTS}
        out: List[Gift] = []
        for n in names:
            if normalize(n) in synth:
                continue
            g = by_name.get(normalize(n))
            if g is not None and g not in out:
                out.append(g)
        return out

    def gift_packs(self, gid: str) -> set:
        """이 기프트가 나오는 팩의 id 와 이름 (팩 고유 기프트가 아니면 빈 집합)."""
        if getattr(self, "_gift_owner", None) is None:
            m: dict = {}
            for pk in self.packs:
                for g in pk.gifts:
                    m.setdefault(g.id, set()).update({pk.pack_id, pk.pack_name})
            self._gift_owner = m
        return self._gift_owner.get(gid, set())

    def get_gift(self, gift_id: str) -> Optional[Gift]:
        for _p in self.packs:
            for g in _p.gifts:
                if g.id == gift_id:
                    return g
        return next((g for g in [*self.general, *self.hidden] if g.id == gift_id), None)

    def is_general(self, gift_id: str) -> bool:
        return any(g.id == gift_id for g in self.general) or any(g.id == gift_id for g in self.hidden)

    # ---------- 일반 기프트 그림 (화면에서 잘라 저장) ----------
    def user_icon_path(self, gift_id: str) -> Optional[Path]:
        if self.user_icon_dir is None or not re.fullmatch(r"gift_[0-9a-f]{8}", gift_id):
            return None
        return self.user_icon_dir / f"{gift_id}.png"

    def has_user_icon(self, gift_id: str) -> bool:
        p = self.user_icon_path(gift_id)
        return bool(p and p.exists())

    def save_user_icon(self, gift_id: str, img: Image.Image) -> bool:
        p = self.user_icon_path(gift_id)
        if p is None or p.exists():
            return False
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            im = img.convert("RGBA")
            im.thumbnail((96, 96))
            im.save(p)
            self._icon_cache.pop("user:" + gift_id, None)
            return True
        except OSError:
            return False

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

    def _get_hidden_vectors(self):
        if self._hidden_vectors is None:
            gifts, sp, hs = [], [], []
            for g in self.hidden:
                icon = self.load_gift_icon(g)
                feat = self._extract_feature(icon, is_slot=False) if icon is not None else None
                if feat is not None:
                    gifts.append(g); sp.append(feat[0]); hs.append(feat[1])
            self._hidden_vectors = (gifts, np.stack(sp) if sp else np.zeros((0, 192), dtype=np.float32),
                                    np.stack(hs) if hs else np.zeros((0, 64), dtype=np.float32))
        return self._hidden_vectors

    def match_gift_by_icon(self, slot_img: Image.Image, pack_hint=None, margin: float = 0.0, floor: Optional[int] = None) -> Optional[Gift]:
        """그림이 가장 닮은 팩 고유 기프트. pack_hint(지금 층의 팩 id)가 있으면 그 팩에서 나오는 기프트만 후보로 삼고,
        margin 이 있으면 2등과 점수 차이가 그만큼 나야 인정한다. (일반 기프트는 이 후보에 없어서, 못 찾은 일반 기프트가
        엉뚱한 팩 기프트로 잘못 잡히는 걸 막는다)"""
        feat = self._extract_feature(slot_img, is_slot=True)
        if feat is None:
            return None
        gifts, spm, hsm = self._get_icon_vectors()
        from .generalgifts import HIDDEN_FROM_FLOOR

        hg, hsp, hhs = self._get_hidden_vectors() if (floor is not None and floor >= HIDDEN_FROM_FLOOR) else ([], None, None)
        if not gifts and not hg:
            return None
        scores = (spm @ feat[0]) * 0.55 + (hsm @ feat[1]) * 0.45
        if pack_hint:
            hints = {pack_hint} if isinstance(pack_hint, str) else set(pack_hint)  # 팩 id 하나 또는 여러 개
            keep = np.array([bool(hints & self.gift_packs(g.id)) for g in gifts], dtype=bool)
            if not keep.any() and not hg:
                return None
            scores = np.where(keep, scores, -1.0)
        if hg:  # 11층부터는 히든 기프트 4종도 (팩과 상관없이) 후보
            scores = np.concatenate([scores, (hsp @ feat[0]) * 0.55 + (hhs @ feat[1]) * 0.45])
            gifts = [*gifts, *hg]
        i = int(np.argmax(scores))
        if scores[i] <= ICON_MATCH_THRESHOLD:
            return None
        if margin > 0 and len(scores) > 1:
            second = np.partition(scores, -2)[-2]
            if scores[i] - second < margin:
                return None
        return gifts[i]
