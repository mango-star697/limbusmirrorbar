"""한 프레임을 보고 화면 종류/층/팩/획득 기프트를 판정. 원본 ScreenAnalyzer 의 포팅.

OCR 엔진은 `recognize(PIL.Image) -> str` 만 구현하면 교체할 수 있다.
"""
from __future__ import annotations

import time

import re
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Protocol, Set

import numpy as np
from PIL import Image, ImageOps

from . import popupart, popupplaque
from .layout import PACK_SELECT_SLOTS, pack_select_slots, pack_select_title, Rect, compute_ocr_rois
from .frame import trim_bars
from .repository import PackRepository

# '층' 은 흐릿하게 깜빡일 때 증/충/흥 으로 읽히는 일이 잦아서 비슷한 글자도 받아 준다
_FLOOR_RE = re.compile(r"(\d{1,2})\s*[층충증흥칭](?![가-힣])|(\d{1,2})\s*[층충증흥칭]?\s*탐\s*[사시]")


class OcrBackend(Protocol):
    def recognize(self, img: Image.Image) -> str: ...


@dataclass
class DetectionResult:
    floor: Optional[int] = None
    pack_id: Optional[str] = None
    is_dungeon_map: bool = False
    is_shop_or_rest: bool = False
    newly_acquired: Set[str] = field(default_factory=set)
    observed: Set[str] = field(default_factory=set)  # 시작 기프트 관측 화면에서 읽은 기프트 (덱 메모에 붙일 것)
    summary: str = ""
    blessings: Optional[list] = None  # 시작 가호 화면이면 가호 10개의 단계 (0 없음 / 1 + / 2 ++)
    hot: bool = False  # 금방 바뀌는 화면(시작 기프트 관측·획득 팝업): 한동안 더 자주 본다
    gift_source: str = ""  # 기프트의 출처: "acquire"(획득 팝업) / "owned"(보유 목록 한꺼번에) / "observe"(기프트 관측) / "startpick"(시작 선택)
    panel_order: list = field(default_factory=list)  # 시작 선택·관측 화면에서 읽은 기프트를 칸 순서대로 (route_gifts/observed 는 집합이라 순서가 없다)
    start_choice: Optional[int] = None  # 시작 기프트 고르기 카드 화면이면 '선택 N/3' 의 N (0~3, 숫자를 못 믿으면 -1). 아니면 None
    panel_missed: int = 0  # 그 화면 3칸 중 못 읽은 칸 수
    route_gifts: Set[str] = field(default_factory=set)  # 기록에만 적는 기프트 (일반 기프트, 시작 선택). 오버레이 추적에는 안 넣는다
    icons: dict = field(default_factory=dict)  # 일반 기프트 id -> 화면에서 잘라 낸 그림 (처음 볼 때 한 번 저장)
    # 테마팩 선택 화면이면 (층, [(카드 Rect, 읽은 팩 id 또는 None), ...])
    pack_select: Optional[tuple] = None
    acquire_evidence: Optional[dict] = None  # 획득을 확정한 프레임의 근거 (어떤 화면 / 읽은 글자 / 방법 / 읽은 영역) -> 진단 그림으로 남긴다
    difficulty: Optional[str] = None  # 테마팩 선택 화면 상단 표시에서 읽은 난이도: "hard" / "normal" (못 읽으면 None)


def _hue_median(img: Image.Image) -> Optional[float]:
    """선명하고 밝은 픽셀들의 색상(0~360) 중앙값. 그런 픽셀이 너무 적으면 None."""
    a = np.asarray(img.convert("RGB"), dtype=np.float32).reshape(-1, 3)
    mx, mn = a.max(axis=1), a.min(axis=1)
    sel = a[(mx > 90) & (mx - mn > 60)]
    if len(sel) < 60:
        return None
    r, g, b = sel[:, 0], sel[:, 1], sel[:, 2]
    mxs, d = sel.max(axis=1), (sel.max(axis=1) - sel.min(axis=1))
    h = np.where(mxs == r, ((g - b) / d) % 6, np.where(mxs == g, (b - r) / d + 2, (r - g) / d + 4)) * 60.0
    return float(np.median(h))


def read_difficulty(frame: Image.Image) -> Optional[str]:
    """테마팩 선택 화면 위쪽의 난이도 표시로 판단한다: HARD 는 제목이 금색 + 아래 막대가 주황, NORMAL 은 제목이 파랑 + 막대가 노랑.
    제목 글자색(크고 또렷함)을 먼저 보고, 애매하면 그 아래 막대 색을 본다. 못 정하면 None."""
    from .layout import pack_select_title

    rect = pack_select_title(frame.width, frame.height)
    h = _hue_median(frame.crop(tuple(rect)))
    if h is not None:
        if 170 <= h <= 270:
            return "normal"
        if 25 <= h <= 75:
            hard = True
        else:
            hard = None
    else:
        hard = None
    # 제목 아래 막대 ('H A R D' 주황 / 'N O R M A L' 노랑)
    H, cx = float(frame.height), frame.width / 2.0
    bar = frame.crop((round(cx - 0.155 * H), round(0.214 * H), round(cx + 0.155 * H), round(0.236 * H)))
    hb = _hue_median(bar)
    if hb is not None:
        if hb <= 31:
            return "hard"
        if 40 <= hb <= 70:
            return "normal"
    return "hard" if hard else None


def enhance_for_ocr(src: Image.Image) -> Image.Image:
    """원본 enhanceForOcr: 대비 1.75 / 밝기 +24, 높이 220px 미만이면 2배 확대."""
    arr = np.asarray(src.convert("RGB"), dtype=np.float32)
    arr = np.clip(arr * 1.75 + 24.0, 0, 255).astype(np.uint8)
    out = Image.fromarray(arr, "RGB")
    if src.height < 220:
        out = out.resize((max(src.width * 2, 1), max(src.height * 2, 1)), Image.Resampling.LANCZOS)
    return out


def _name_line_variant(crop: Image.Image, binary: bool = False) -> Image.Image:
    """팩 이름 칸에서 위쪽(영문 로고)을 잘라 내고 아래쪽 한글 줄만 키운다. binary=True 면 가장 밝은 글자색만 남겨
    검은 글씨 흰 바탕으로 바꾼다 (불꽃·붉은 그림 위의 주황/빨강 이름처럼 대비가 약할 때)."""
    top = int(crop.height * 0.25)
    line = crop.crop((0, top, crop.width, crop.height)).convert("RGB")
    line = line.resize((line.width * 3, line.height * 3), Image.Resampling.LANCZOS)
    arr = np.asarray(line, dtype=np.float32)
    v = arr.max(axis=2)
    if binary:
        thr = np.percentile(v, 72)
        out = np.where(v >= max(thr, 90.0), 0, 255).astype(np.uint8)
        return ImageOps.expand(Image.fromarray(out, "L").convert("RGB"), border=12, fill=(255, 255, 255))
    lo, hi = np.percentile(v, 5), np.percentile(v, 98)
    out = np.clip((v - lo) / max(hi - lo, 1.0) * 255.0, 0, 255).astype(np.uint8)
    return ImageOps.expand(Image.fromarray(out, "L").convert("RGB"), border=12, fill=(0, 0, 0))


def _floor_from(text: str) -> Optional[int]:
    m = _FLOOR_RE.search(text)
    if not m:
        return None
    floor = int(m.group(1) or m.group(2))
    return floor if 1 <= floor <= 15 else None


_CHOICE_COUNT_RE = re.compile(r"([0-3])\s*/\s*3")


def choice_counter(text: str) -> Optional[int]:
    """'선택 N/3' 버튼 글자에서 N. '/3' 꼴 숫자와 '선' 글자가 같이 있을 때만 (다른 버튼 글자를 시작 선택으로 오해하지 않게)."""
    t = text or ""
    m = _CHOICE_COUNT_RE.search(t)
    if m and "선" in t:
        return int(m.group(1))
    if "선" in t and re.search(r"[0-3]", t) and not re.search(r"[4-9]", t):  # '선택|3' 처럼 '/' 가 안 읽힌 경우: 카드 화면인 건 맞지만 숫자는 못 믿는다 (-1)
        return -1
    return None


def _looks_like_choice_tags(text: str) -> bool:
    """카드 위 '획득 E.G.O 기프트' 딱지 줄인지. 글자가 일부 깨져도 되도록 느슨하게 본다
    (딱지가 둘 이상 읽히거나, 하나라도 '획득 E' 꼴이거나 '프트'가 같이 읽히면 맞다.
    획득 팝업의 'E.G.O 기프트를 획득했습니다'와 관측 화면 머리글은 제외)."""
    t = text or ""
    if "했" in t or "관측" in t:
        return False
    n = len(re.findall(r"E\.?\s?G\.?\s?[O0]", t))
    if n >= 2 or re.search(r"획득\s*E", t):
        return True
    return n >= 1 and "프트" in t


_ACQ_MISREAD = re.compile(r"기프트를\s*획[특둑뜩]\s*했습니다")
# 작은 창 재시도(확대·대비)는 프레임 높이가 아니라 읽을 머리글 칸의 높이로 가른다. 같은 높이 1000이라도 1.48:1과 1.83:1은 글자 크기가 달라서,
# 프레임 높이로 가르면 창 크기를 조금만 바꿔도(999 -> 1000) 재시도가 갑자기 켜지고 꺼진다. 아래 값은 높이 1000인 16:9 창에서의 칸 높이다.
_SMALL_HEAD_PX = 45        # 관측·시작 선택 머리글 칸 (1467x802 기준 36px)
_SMALL_ACQ_HEAD_PX = 170   # 획득 팝업 머리글 칸


def is_acquire_header(head: str, frame: Optional[Image.Image] = None) -> bool:
    """획득 팝업 머리글('E.G.O 기프트를 획득했습니다')인지. 팝업 직전 기프트 선택 화면의 카드 딱지('획득 E.G.O 기프트')만
    읽힌 것은 아니다: 딱지 꼴인데 '를'·'했' 같은 문장 끝 글자가 하나도 없으면 팝업이 아니다."""
    t = head or ""
    if "획득" in t and "기프트" in t and ("를" in t or not _looks_like_choice_tags(t)):
        return True
    # 오독으로 보이는 문장은 실제 팝업 머리판 모양까지 일치해야 통과한다.
    return frame is not None and bool(_ACQ_MISREAD.search(t)) and popupplaque.has_popup(frame)


class ScreenAnalyzer:
    def __init__(self, repo: PackRepository, ocr: OcrBackend):
        self.repo = repo
        self.ocr = ocr
        self.trace: Dict[str, str] = {}  # 디버그용: ROI 이름 -> OCR 결과
        # 팩 이름은 한 번 읽으면 그 맵이 끝날 때까지 다시 읽지 않는다: (pack_id, 팩 이름, 층)
        self._lock: Optional[tuple] = None
        self._label_seen = False
        self.hint_pack_ids: frozenset = frozenset()  # 이번 판에서 고른 팩들 (보유 목록에는 이 팩들의 고유 기프트만 있을 수 있다)
        self.hint_floor: Optional[int] = None  # 지금 층 (추적기가 알려 준다). 11층부터 히든 기프트가 후보에 들어간다
        self.hint_pack_id: Optional[str] = None  # 지금 층의 팩 (추적기가 알려 준다). 획득 팝업 그림 비교의 후보를 이 팩으로 좁힌다
        self.popup_seen = False
        self._acq_pending = None  # 근거가 약한 획득을 한 번 본 기록 (gift_id, 시각)

    def _recognize(self, frame: Image.Image, rect: Rect, name: str, boost: bool = False) -> str:
        crop = frame.crop(tuple(rect))
        return self._ocr_text(enhance_for_ocr(crop) if boost else crop, name)

    def _recognize_enlarged(self, frame: Image.Image, rect: Rect, name: str) -> str:
        crop = frame.crop(tuple(rect))
        enlarged = crop.resize((crop.width * 2, crop.height * 2), Image.Resampling.LANCZOS)
        return self._ocr_text(enlarged, name)

    def _ocr_text(self, target: Image.Image, name: str) -> str:
        try:
            text = self.ocr.recognize(target) or ""
        except Exception as e:  # OCR 한 번 실패해도 루프는 계속
            text = ""
            self.trace[name + "!error"] = repr(e)
        self.trace[name] = text
        return text

    def read_party_names(self, frame: Image.Image) -> list:
        """편성 화면의 인격 카드 12장 이름을 읽어 목록(수감자 순서)에서 맞춘다. 못 맞춘 칸은 ''."""
        from . import identities as ID, identitynames as IN

        frame, _ = trim_bars(frame)
        out = []
        for i in range(ID.PARTY_SLOTS):
            rc = ID.name_rect(i, frame.width, frame.height)
            name = ""
            if rc is not None:
                text = self._recognize(frame, Rect(*rc) if not hasattr(rc, "left") else rc, f"party_name{i}", boost=True)
                name = IN.match(i, text) or ""
            out.append(name)
        return out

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

    def _read_gift_panel(self, frame: Image.Image) -> Optional["DetectionResult"]:
        """기프트 관측 화면과 시작 선택 화면: 제목/머리글로 어느 화면인지 정하고 오른쪽 3칸의 기프트 이름을 읽는다."""
        from . import giftscreens as GS

        w, h = frame.size
        hd_o, names_o, icons_o, title_o = GS.OBS.rects(w, h)
        hd_s, names_s, icons_s, _t = GS.START.rects(w, h)

        def head_ok(t: str) -> bool:
            return "선택한" in t and "기프트" in t

        def has_head(rect, key) -> bool:
            if head_ok(self._recognize(frame, rect, key)):
                return True
            if rect.height >= _SMALL_HEAD_PX:
                return False
            return (head_ok(self._recognize_enlarged(frame, rect, key + "_enlarged"))
                    or head_ok(self._recognize(frame, rect, key + "_boost", boost=True)))

        head_obs = has_head(hd_o, "gp_obs_header")
        head_start = has_head(hd_s, "gp_start_header")
        if not head_obs and not head_start:
            return None
        title_obs = "관측" in self._recognize(frame, title_o, "obs_title", boost=True)
        if title_obs and head_obs or (head_obs and not head_start):
            scr, names, icons, source = GS.OBS, names_o, icons_o, "observe"
        elif head_start and not title_obs:
            scr, names, icons, source = GS.START, names_s, icons_s, "startpick"
        else:
            return None
        found: List[str] = []
        pack_ids: Set[str] = set()
        general_ids: Set[str] = set()
        icon_imgs: dict = {}
        for i, (nr, ir) in enumerate(zip(names, icons)):
            gift = self._read_panel_gift(frame, nr, f"{scr.name}_name{i}", ir)
            if gift is None or gift.id in found:
                continue
            found.append(gift.id)
            if self.repo.is_general(gift.id):
                general_ids.add(gift.id)
                if not self.repo.has_user_icon(gift.id):
                    icon_imgs[gift.id] = frame.crop(tuple(ir))
            else:
                pack_ids.add(gift.id)
        label = "기프트 관측" if source == "observe" else "시작 선택"
        if source == "startpick":  # 시작 선택은 오버레이 추적이 아니라 기록에만 적는다
            return DetectionResult(route_gifts=set(found), observed=set(found), icons=icon_imgs, gift_source=source, hot=True,
                                   panel_order=list(found), panel_missed=max(0, len(names) - len(found)),
                                   summary=f"{label} 기프트 {len(found)}개")
        return DetectionResult(newly_acquired=pack_ids, route_gifts=general_ids, observed=set(found), icons=icon_imgs,
                               gift_source=source, hot=True, panel_order=list(found), panel_missed=max(0, len(names) - len(found)),
                               summary=f"{label} 기프트 {len(found)}개")

    def _read_panel_gift(self, frame: Image.Image, rect: Rect, key: str, icon_rect: Optional[Rect] = None):
        """칸 하나의 기프트. 그림 일치를 먼저 보고(확실하면 그대로), 애매하면 이름 글자와 맞춰 본다.
        - 그림이 확실하면 그림, 아니면 이름 글자를 읽되 그 기프트의 그림이 칸 그림과 어느 정도 닮아야 믿는다.
        - 이름을 못 읽었고 그림이 어느 정도 맞으면 그림, 그림 기준이 없는 기프트는 이름만으로 정한다."""
        ranked = []
        if icon_rect is not None:
            try:
                ranked = self._icons().rank(frame.crop(tuple(icon_rect)))
            except Exception:  # noqa: BLE001
                ranked = []
        from .panelicon import PanelIconMatcher as PM

        strong = PM.confident(ranked, PM.STRONG)
        if strong:
            self.trace[key + "_icon"] = f"{strong[0].name} {ranked[0][1]:.2f}"
            return strong[0]
        named = self._read_panel_name(frame, rect, key)
        weak = PM.confident(ranked, PM.WEAK)
        if weak:
            top = ranked[0][1]
            sc = PM.score_of(ranked, named.id) if named is not None else None
            if named is not None and (any(g.id == named.id for g in weak) or (sc is not None and sc >= top - 0.08)):
                return named  # 이름과 그림이 같은 기프트를 가리킨다 (또는 그림 점수가 거의 같다)
            self.trace[key + "_icon"] = f"{weak[0].name} {top:.2f}"
            return weak[0]  # 이름이 그림과 다르거나 못 읽었으면 그림
        if named is not None:
            sc = PM.score_of(ranked, named.id)
            if not ranked or sc is None or sc >= PM.PLAUSIBLE:
                return named  # 그림 기준이 없는 기프트이거나 그림도 비슷하다
        return None

    def _icons(self):
        from .panelicon import PanelIconMatcher

        sig = (self.repo.version, len(self.repo.packs), len(self.repo.general))
        if getattr(self, "_panel_icons", None) is None or self._panel_icons_sig != sig:
            self._panel_icons, self._panel_icons_sig = PanelIconMatcher(self.repo), sig
        return self._panel_icons

    def _read_panel_name(self, frame: Image.Image, rect: Rect, key: str):
        """기프트 이름 글자는 색이 칸마다 달라(보라·하늘·빨강·노랑) 한 가지 방식으로 못 읽을 때가 있다.
        원본 -> 밝기 보정 -> 흑백 확대 -> 흑백 반전 -> 가장 밝은 색 채널 순서로 이름이 맞을 때까지 시도한다."""
        crop = frame.crop(tuple(rect))
        gray = ImageOps.autocontrast(crop.convert("L"), cutoff=2)
        big = gray.resize((max(gray.width * 3, 1), max(gray.height * 3, 1)), Image.Resampling.LANCZOS)
        arr = np.asarray(crop.convert("RGB")).astype(np.int32)
        chan = Image.fromarray(np.clip((arr.max(axis=2) - 60) * 2, 0, 255).astype(np.uint8)).resize(big.size, Image.Resampling.LANCZOS)
        variants = [
            (key, enhance_for_ocr(crop)),
            (key + "_gray", big),
            (key + "_inv", ImageOps.invert(big)),
            (key + "_chan", chan),
        ]
        for name, img in variants:
            try:
                text = self.ocr.recognize(img) or ""
            except Exception:  # noqa: BLE001
                text = ""
            self.trace[name] = text
            gift = self.repo.match_gift_from_ocr(text, general=True, floor=self.hint_floor)
            if gift is not None:
                return gift
        return None

    def _read_acquired_name(self, frame: Image.Image, rect: Rect):
        """기프트 이름 배지는 배경색(초록, 보라 …)이 제각각이라 한 가지 방식으로는 못 읽을 때가 있다.
        원본 -> 밝기 보정 -> 흑백 확대 -> 흑백 반전 순서로 바꿔 가며 이름이 맞을 때까지 시도한다.
        (기프트, 방법, 근거 "exact"/"fuzzy", 그때 읽은 원문) 을 돌려준다. 못 찾으면 (None, "", "", 처음 읽은 글자)."""
        first = self._recognize(frame, rect, "acquire_name")
        gift, kind = self.repo.match_gift_from_ocr_detail(first, general=True, floor=self.hint_floor)
        if gift is not None:
            return gift, "OCR 원본", kind, first
        crop = frame.crop(tuple(rect))
        gray = ImageOps.autocontrast(crop.convert("L"), cutoff=2)
        big = gray.resize((gray.width * 3, gray.height * 3), Image.Resampling.LANCZOS)
        rgb_a = np.asarray(crop.convert("RGB")).astype(np.int32)
        # 이름 배지 글자는 흰색이고 배경은 노랑·보라·빨강처럼 색이 진하다. 세 색 중 가장 낮은 값(min)을 쓰면 흰 글자만 밝게 남는다
        low = Image.fromarray(np.clip((rgb_a.min(axis=2) - 40) * 3, 0, 255).astype(np.uint8))
        low_big = low.resize((low.width * 3, low.height * 3), Image.Resampling.LANCZOS)
        variants = [
            ("acquire_name_boost", "OCR 밝기 보정", enhance_for_ocr(crop)),
            ("acquire_name_min", "OCR 흰 글자만", ImageOps.expand(low_big, border=20, fill=0)),
            ("acquire_name_min_inv", "OCR 흰 글자만 반전", ImageOps.expand(ImageOps.invert(low_big), border=20, fill=255)),
            ("acquire_name_gray", "OCR 흑백 확대", ImageOps.expand(big, border=20, fill=int(np.asarray(big)[0, 0]))),
            ("acquire_name_inv", "OCR 흑백 반전", ImageOps.expand(ImageOps.invert(big), border=20, fill=255 - int(np.asarray(big)[0, 0]))),
        ]
        for key, label, img in variants:
            try:
                text = self.ocr.recognize(img) or ""
            except Exception:  # noqa: BLE001
                text = ""
            self.trace[key] = text
            gift, kind = self.repo.match_gift_from_ocr_detail(text, general=True, floor=self.hint_floor)
            if gift is not None:
                return gift, label, kind, text
        return None, "", "", first

    def _confirm_twice(self, gid: str) -> bool:
        """근거가 약할 때: 같은 기프트가 연속으로 두 번 읽혀야 확정한다 (한 프레임만 스친 엉뚱한 글자·그림을 걸러 낸다)."""
        now = time.time()
        p = self._acq_pending
        if p is not None and p[0] == gid and now - p[1] < 3.0:
            self._acq_pending = None
            return True
        self._acq_pending = (gid, now)
        return False

    def _popup_art(self, frame: Image.Image, rois, gift) -> Optional[float]:
        """팝업 그림이 이 기프트 아이콘 파일과 같은 정도(0~1). 아이콘이 없으면 None."""
        try:
            icon = self.repo.load_gift_icon(gift)
            if icon is None:
                return None
            sc = popupart.score(frame, popupart.art_rect(frame.width, frame.height), icon)
        except Exception:  # noqa: BLE001
            return None
        self.trace["acquire_art"] = f"{gift.name} {sc:.2f}"
        return sc

    def _acquire_popup(self, frame: Image.Image, rois, head: str):
        """획득 팝업에서 기프트를 확정한다. 확정하지 못하면(근거가 약하면) None = 보류.
        - 이름이 통째로 읽히면(exact) 실제 기프트로 기록한다. 이번 판의 팩이 아닌 팩 고유 기프트면 연속 두 번 읽혀야 한다.
        - 비슷한 글자(fuzzy)나 그림만으로 찾은 건 연속 두 번 같게 나와야 한다.
        - 그림은 지금 진행 중인 팩의 기프트로만 좁히고, 팩이 바뀌는 중(진행 팩을 모를 때)에는 그림으로 확정하지 않는다."""
        gift, method, kind, raw = self._read_acquired_name(frame, rois.acquire_name)
        icon_conflict = False
        # 그림 일치가 확실하면 그 그림을 1순위로 본다: 이름도 같은 기프트를 가리키면 그대로, 다르거나 못 읽었으면 그림 쪽으로 하되 연속 두 번 같게 나와야 확정
        try:
            from .panelicon import PanelIconMatcher as PM

            ranked = self._icons().rank(frame.crop(tuple(rois.acquire_icon)))
            strong = PM.confident(ranked, PM.STRONG)
            if not strong:  # 일반 기프트는 위키 그림이 다 있어서 조금 낮은 기준(0.50 / 차이 0.09)도 그림으로 정한다
                fast = PM.confident(ranked, (0.50, 0.09))
                if fast and all(self.repo.is_general(g.id) for g in fast):
                    strong = fast
            if strong:  # 팩 고유 기프트는 지금 진행 중인 팩의 것이거나, 그림이 아주 확실할 때만 (진행 팩을 모를 때가 많다)
                cur = getattr(self, "hint_pack_id", None)
                if not (self.repo.is_general(strong[0].id) or (cur and cur in self.repo.gift_packs(strong[0].id))
                        or PM.confident(ranked, PM.VERY_STRONG)):
                    strong = None
        except Exception:  # noqa: BLE001
            ranked, strong = [], None
        if strong:
            self.trace["acquire_icon_strong"] = f"{strong[0].name} {ranked[0][1]:.2f}"
            if (gift is not None and kind == "exact" and not any(g.id == gift.id for g in strong)
                    and not PM.confident(ranked, PM.STRONG)):
                # 이름이 통째로 정확히 읽혔는데 그림 비교(아주 확실하지는 않은 점수)가 다른 기프트를 가리킨다 (진단: 피뢰침을 네뷸라이저로 기록). 이름을 따르고,
                # 그림이 엉뚱하게 묶이지 않도록 이 팝업 그림은 저장하지 않는다.
                self.trace["acquire_icon_conflict"] = f"이름 {gift.name}(정확) / 그림 {strong[0].name}: 이름을 따름"
                icon_conflict = True
            elif gift is None or not any(g.id == gift.id for g in strong):
                g0 = strong[0]
                if not self.repo.is_general(g0.id) and not self._confirm_twice(g0.id):
                    self.trace["acquire_hold"] = f"그림이 확실한 {g0.name}: 이름({raw.strip()!r})과 다르거나 못 읽어서 한 번 더 같게 나와야 확정"
                    return None
                gift, method, kind = g0, "아이콘 그림", "icon"
                raw = raw or ""
            elif kind != "exact":
                kind = "exact"  # 이름이 비슷하게만 읽혔어도 그림이 같은 기프트를 가리키면 확실하다
        if gift is None:
            # 이름 글자를 못 읽어도 아이콘 그림이 거의 같으면 그 기프트로 본다 (E.G.O 합성 화면 등)
            cur = getattr(self, "hint_pack_id", None)
            if cur:
                g = self.repo.match_gift_by_icon(frame.crop(tuple(rois.acquire_icon)), pack_hint=cur, margin=0.02, floor=self.hint_floor)
                if g is not None:
                    self.trace["acquire_icon"] = g.name
                    if not self._confirm_twice(g.id):
                        self.trace["acquire_hold"] = f"그림만으로 찾은 {g.name}: 한 번 더 같게 나와야 확정"
                        return None
                    gift, method, kind = g, "아이콘", "icon"
            elif self.hint_pack_ids:
                self.trace["acquire_hold"] = "진행 팩을 몰라서(팩이 바뀌는 중) 그림으로는 확정하지 않음"
            if gift is None:
                return None
        elif kind != "icon":  # 그림으로 이미 확정한 것(연속 두 번 확인 끝)은 다시 묻지 않는다
            if kind != "exact":
                # 닫히기 쉬운 팝업이라 두 번째 장을 기다리면 놓친다: 근거가 하나 더 있으면 이 한 장으로 확정한다
                if self.repo.is_near_exact(gift, raw):
                    kind, method = "exact", method + "·한 글자 차이 확정"
                else:
                    art = self._popup_art(frame, rois, gift)
                    if art is not None and art >= popupart.ART_MIN:
                        kind, method = "exact", method + "·그림 확정"
            weak = kind != "exact"
            if not self.repo.is_general(gift.id):
                known = self.hint_pack_ids
                if known and not (self.repo.gift_packs(gift.id) & set(known)):
                    weak = True  # 이번 판에서 고른 적 없는 팩의 고유 기프트
            if weak and not self._confirm_twice(gift.id):
                self.trace["acquire_hold"] = f"{gift.name}: 근거가 약해 한 번 더 같게 나와야 확정 ({kind}, 원문 {raw.strip()!r})"
                return None
        evidence = {
            "screen": "기프트 획득 팝업",
            "gift": gift.name, "gift_id": gift.id,
            "raw": raw.strip(), "method": method, "kind": kind,
            "rects": {"header": tuple(rois.acquire_header), "name": tuple(rois.acquire_name), "icon": tuple(rois.acquire_icon)},
            "header_text": head.strip(),
        }
        if self.repo.is_general(gift.id):  # 일반 기프트: 기록에만 적고 그림도 한 번 저장
            icons = {}
            if not gift.icon and not icon_conflict and not self.repo.has_user_icon(gift.id):  # 그림이 따로 있는 히든 기프트는 저장하지 않는다
                icons[gift.id] = frame.crop(tuple(rois.acquire_icon))
            return DetectionResult(route_gifts={gift.id}, icons=icons, gift_source="acquire", hot=True,
                                   summary=f"획득 감지: {gift.name}", acquire_evidence=evidence)
        return DetectionResult(newly_acquired={gift.id}, gift_source="acquire", hot=True,
                               summary=f"획득 감지: {gift.name}", acquire_evidence=evidence)

    def _read_floor_label(self, frame: Image.Image, rect: Rect) -> Optional[int]:
        """'N층 탐사 중' 글자는 어둡고 깜빡여서 한 번에 못 읽을 때가 많다. 그 줄만 잘라 대비를 확 키워서 다시 읽는다."""
        rgb = frame.crop(tuple(rect)).convert("RGB")
        crop = rgb.convert("L")
        a = np.asarray(crop).astype(np.float32)
        lo, hi = np.percentile(a, [2, 99.5])
        if hi - lo < 8:
            return None  # 글자가 거의 안 보이는 순간 (깜빡임의 어두운 쪽)
        st = Image.fromarray(np.clip((a - lo) / (hi - lo) * 255, 0, 255).astype(np.uint8))
        big = st.resize((st.width * 3, st.height * 3), Image.Resampling.LANCZOS)
        bright = Image.fromarray(np.clip(np.asarray(rgb, dtype=np.float32) * 3.0, 0, 255).astype(np.uint8), "RGB")
        # 원본 -> 밝게 -> 대비 최대로 -> 반전 순서 (어떤 방식이 읽힐지는 깜빡이는 밝기에 따라 다르다)
        variants = [
            ("floor_label_raw", rgb),
            ("floor_label_bright", bright),
            ("floor_label", ImageOps.expand(big, border=20, fill=0)),
            ("floor_label_inv", ImageOps.expand(ImageOps.invert(big), border=20, fill=255)),
        ]
        for key, img in variants:
            try:
                text = self.ocr.recognize(img) or ""
            except Exception:  # noqa: BLE001
                text = ""
            self.trace[key] = text
            if "탐사" in text:
                self._label_seen = True
            floor = _floor_from(text)
            if floor is not None:
                self._label_seen = True
                return floor
        return None

    @staticmethod
    def _pack_select_count(frame: Image.Image) -> int:
        """양 끝 카드 자리가 어두운 빈 배경이면 3장짜리 화면 (가운데 세 장만 있다)."""
        gray = np.asarray(frame.convert("L"), dtype=np.float32)
        slots = pack_select_slots(frame.width, frame.height, PACK_SELECT_SLOTS)
        ends = [slots[0][0], slots[-1][0]]
        means = [float(gray[c.top:c.bottom, c.left:c.right].mean()) for c in ends]
        return 3 if max(means) < 25.0 else PACK_SELECT_SLOTS

    def _read_pack_select_title(self, frame: Image.Image) -> Optional[str]:
        """'N층 테마팩 선택' 제목 줄 글자. 노란 글씨에 주황 테두리라 읽는 방식에 따라 통째로 비는 일이 있어서
        원본 -> 2배 확대 -> 대비를 올린 그림 순서로 읽고, '선택' 이 들어 있는 첫 결과를 쓴다."""
        rect = pack_select_title(frame.width, frame.height)
        crop = frame.crop(tuple(rect))
        variants = [
            ("pack_select_title", crop),
            ("pack_select_title_x2", crop.resize((crop.width * 2, crop.height * 2), Image.Resampling.LANCZOS)),
            ("pack_select_title_boost", enhance_for_ocr(crop)),
        ]
        best = None
        for key, img in variants:
            try:
                text = self.ocr.recognize(img) or ""
            except Exception:  # noqa: BLE001
                text = ""
            self.trace[key] = text
            t = re.sub(r"\s+", "", text)
            if "선택" in t or "선턱" in t:
                return t
            if best is None and t:
                best = t
        return None

    def _read_pack_select(self, frame: Image.Image) -> Optional[DetectionResult]:
        t = self._read_pack_select_title(frame)
        if t is None:
            return None
        # 제목 글자는 많이 틀리게 읽혀도('테마팩' -> '비마의') 숫자만 있으면 층은 알 수 있다. 진짜 팩 선택 화면인지는 카드 이름으로 확인한다
        m = re.search(r"(\d{1,2})(?=[층충증흥칭])", t) or re.search(r"(\d{1,2})", t)
        floor = int(m.group(1)) if m else None
        if floor is not None and not (1 <= floor <= 15):
            floor = None
        entries = []
        difficulty = read_difficulty(frame)
        count = self._pack_select_count(frame)
        for i, (card, name_rect) in enumerate(pack_select_slots(frame.width, frame.height, count)):
            text = self._recognize(frame, name_rect, f"pack_select_name{i}", boost=True)
            pack = self.repo.match_pack_from_ocr(text) if len(re.sub(r"\s+", "", text)) >= 2 else None
            if pack is None:  # 대비를 올린 읽기가 실패하면 원본 그대로, 그다음 가로로 늘린 그림으로 한 번씩 더 읽는다
                for variant in ("raw", "wide", "line", "line_bin"):
                    crop = frame.crop(tuple(name_rect))
                    if variant == "wide":
                        crop = crop.resize((crop.width * 2, crop.height * 2), Image.Resampling.LANCZOS)
                    elif variant in ("line", "line_bin"):
                        crop = _name_line_variant(crop, binary=variant == "line_bin")
                    try:
                        text = self.ocr.recognize(crop) or ""
                    except Exception:  # noqa: BLE001
                        text = ""
                    self.trace[f"pack_select_name{i}_{variant}"] = text
                    if len(re.sub(r"\s+", "", text)) >= 2:
                        pack = self.repo.match_pack_from_ocr(text)
                    if pack is not None:
                        break
            if pack is None:  # 이름 글자가 끝내 안 읽힌 칸만: 카드 가운데 그림을 팩 표지와 견준다 (그 층·난이도에 나올 수 있는 팩끼리, 아주 닮을 때만)
                try:
                    pack = self.repo.match_pack_by_cover(frame.crop(tuple(card)), floor, difficulty)
                except Exception:  # noqa: BLE001
                    pack = None
                if pack is not None:
                    self.trace[f"pack_select_name{i}_cover"] = pack.pack_name
            entries.append((card, pack.pack_id if pack else None))
        known = sum(1 for _c, pid in entries if pid)
        if known == 0:
            return None  # '선택' 글자만 있고 팩 이름이 하나도 안 읽히면 다른 화면
        return DetectionResult(
            pack_select=(floor, entries),
            difficulty=difficulty,
            summary=f"{floor if floor is not None else '?'}층 테마팩 선택 ({known}개 인식)",
        )

    _MODE_TAG_RE = re.compile(r"[\[\(［【][^\]\)］】]*[\]\)］】]?|\b(?:HARD|NORMAL)\b|하드|노말", re.I)

    def _read_progress_panel(self, frame: Image.Image, rois) -> Optional[DetectionResult]:
        """던전 입구 화면 우측 '탐사 현황' 패널: '○○의 거울 N층' 과 그 아래 팩 이름. (판 도중에 켠 경우)"""
        head = self._recognize(frame, rois.progress_head, "progress_head")
        if "현황" not in head and "탐사" not in head:
            return None
        floor = _floor_from(head)
        if floor is None:
            return None
        name = ""
        pack = None
        for boost in (False, True):
            name = self._recognize(frame, rois.progress_pack, "progress_pack" + ("_boost" if boost else ""), boost=boost)
            line = self._MODE_TAG_RE.sub(" ", name).strip()  # '[HARD]' 같은 난이도 표시는 뺀다
            pack = self.repo.match_pack_from_ocr(line) if len(line) >= 2 else None
            if pack is not None:
                break
        return DetectionResult(
            floor=floor,
            pack_id=pack.pack_id if pack else None,
            is_dungeon_map=True,
            summary=f"{floor}층 · {pack.pack_name if pack else '고유 기프트 없음'} (탐사 현황)",
        )

    def reset_lock(self) -> None:
        self._lock = None

    def analyze_frame(self, frame: Image.Image, safe_left: int = 0, safe_right: int = 0) -> DetectionResult:
        frame, (ox, oy) = trim_bars(frame)  # 캡처에 검은 여백이 있으면 걷어 낸 게임 화면만 본다 (frame.py)
        result = self._analyze(frame, safe_left, safe_right)
        # 워커는 원본 프레임을 저장하므로 근거 영역을 원본 좌표로 돌려놓는다.
        for ev in (result.acquire_evidence, self.unconfirmed):
            if ev and (ox or oy):
                ev["rects"] = {name: tuple(Rect(*box).translated(ox, oy)) for name, box in ev["rects"].items()}
        if not result.is_dungeon_map and not result.newly_acquired:
            self._lock = None  # 맵을 벗어났다 -> 다음 맵에서는 팩 이름을 새로 읽는다
        return result

    def _locked_map(self, frame: Image.Image, rois) -> Optional[DetectionResult]:
        """팩 이름을 이미 읽은 맵이면 '탐사 중' 줄만 확인하고 이름은 다시 읽지 않는다."""
        pack_id, pack_name, floor = self._lock
        self._label_seen = False
        now = self._read_floor_label(frame, rois.floor_label)
        if not self._label_seen:
            return None  # 줄이 안 보인다 -> 일반 경로로 확인 (맵을 벗어난 걸 수도 있음)
        if now is not None and floor is not None and now != floor:
            self._lock = None  # 층이 바뀌었다 = 새 맵
            return None
        if now is not None and floor is None:
            self._lock = (pack_id, pack_name, now)
            floor = now
        return DetectionResult(
            floor=floor if now is None else now,
            pack_id=pack_id,
            is_dungeon_map=True,
            summary=f"{floor if floor is not None else '?'}층 · {pack_name}",
        )

    def _analyze(self, frame: Image.Image, safe_left: int = 0, safe_right: int = 0) -> DetectionResult:
        self.trace = {}
        self.unconfirmed = None  # 팝업은 떴는데 기프트를 정하지 못한(보류) 프레임의 근거 -> 진단으로 남긴다
        self.popup_seen = False  # 획득 팝업 머리글이 보였는가 (이름을 못 읽어도 팝업이 떠 있으니 빠르게 다시 본다)
        frame = frame.convert("RGB")
        rois = compute_ocr_rois(frame.width, frame.height, safe_left, safe_right)
        repo = self.repo

        # 1) 기프트 획득 팝업
        head = self._recognize(frame, rois.acquire_header, "acquire_header")
        if (rois.acquire_header.height < _SMALL_ACQ_HEAD_PX and "획" in head and "기프트" in head
                and not is_acquire_header(head)):
            enlarged_head = self._recognize_enlarged(frame, rois.acquire_header, "acquire_header_enlarged")
            if is_acquire_header(enlarged_head) or not _ACQ_MISREAD.search(head):
                head = enlarged_head
        if is_acquire_header(head, frame):
            self.popup_seen = True
            got = self._acquire_popup(frame, rois, head)
            if got is not None:
                return got
            self.unconfirmed = {
                "screen": "기프트 획득 팝업 (기프트를 정하지 못함)", "gift": self.trace.get("acquire_icon_strong") or "(못 정함)", "gift_id": "unconfirmed",
                "raw": (self.trace.get("acquire_name") or "").strip(), "method": "보류", "kind": self.trace.get("acquire_hold") or "이름도 그림도 맞는 기프트를 못 찾음",
                "rects": {"header": tuple(rois.acquire_header), "name": tuple(rois.acquire_name), "icon": tuple(rois.acquire_icon)},
                "header_text": head.strip(),
            }

        # 1.5) 시작 가호 화면 ('시지프 별의 가호'): 카드 아래 + / ++ 버튼 색으로 단계를 읽는다
        from . import blessings as BL

        bt = self._recognize(frame, Rect(*BL.title_rect(frame.width, frame.height)), "bless_title", boost=True)
        if BL.is_title(bt):
            lv = BL.read_levels(frame)
            if lv:
                return DetectionResult(blessings=lv, hot=True, summary="시작 가호 " + BL.label(lv))

        # 1.8) 기프트 관측 / 시작 선택 화면 (오른쪽 '선택한 E.G.O 기프트' 3칸)
        panel = self._read_gift_panel(frame)
        if panel is not None:
            return panel

        # 1.9) E.G.O 기프트 선택 화면 (카드 3장): 고르고 바로 획득 팝업이 뜬다 -> 이 화면에 있는 동안 촘촘히 본다
        if rois.choice_count is not None:  # 시작 기프트 고르기: 카드 3장 + '선택 N/3' 버튼 (카드 딱지 글자가 안 읽혀도 숫자 버튼으로 알아본다)
            n = choice_counter(self._recognize(frame, rois.choice_count, "choice_count"))
            if n is not None and getattr(self, "hint_floor", None) is None:  # 층에 들어간 뒤의 선택 화면은 시작 선택이 아니다
                from . import choicecards as CC

                order, missed = CC.read_cards(self, frame, n)
                return DetectionResult(hot=True, start_choice=n, gift_source="startchoice", panel_order=order, panel_missed=missed,
                                       summary=f"E.G.O 기프트 선택 화면 (시작 {n if n >= 0 else '?'}/3, {len(order)}개 읽음, 못 읽음 {missed})")
        tags = self._recognize(frame, rois.choice_tags, "choice_tags") if rois.choice_tags is not None else ""
        from . import choicecards as CC

        if _looks_like_choice_tags(tags) or CC.tags_ok(self, frame) >= 2:  # 딱지: 한 줄로 안 읽히면 카드 칸마다 따로 읽어 본다
            if getattr(self, "hint_floor", None) is None:
                # 아직 어느 층에도 들어가기 전: 숫자 버튼이 가려졌거나 안 읽혀도 시작 기프트 고르기 화면으로 본다 (숫자는 모른다: -1)
                order, missed = CC.read_cards(self, frame, -1)
                return DetectionResult(hot=True, start_choice=-1, gift_source="startchoice", panel_order=order, panel_missed=missed,
                                       summary=f"E.G.O 기프트 선택 화면 (시작, 숫자 못 읽음, {len(order)}개 읽음)")
            return DetectionResult(hot=True, summary="E.G.O 기프트 선택 화면")

        # 2) 시작 기프트 관측 화면 (예전 위치 기준. 위에서 못 찾았을 때만)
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
                return DetectionResult(newly_acquired=found, observed=set(found), gift_source="observe", hot=True, summary=f"시작 관측 기프트 {len(found)}개 등록")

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
                    # 일반 기프트는 이 비교 후보에 없어서, 그냥 가장 닮은 걸 고르면 일반 기프트가 팩 기프트로 잘못 잡힌다 -> 이번 판의 팩으로 좁히고 2등과 차이가 날 때만
                    # 이번 판에서 고른 팩을 아직 모르면(판 시작 직후 등) 팩 고유 기프트가 있을 수 없으니 그림 비교를 하지 않는다
                    # (일반 기프트의 그림도 팩 기프트와 0.8 넘게 닮을 수 있어서, 점수만으로는 구분이 안 된다)
                    gift = repo.match_gift_by_icon(frame.crop(tuple(slot)), pack_hint=self.hint_pack_ids, margin=0.03) if self.hint_pack_ids else None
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
                        gift_source="owned",
                        is_shop_or_rest=True,
                        summary=f"보유 기프트 {len(found)}개 자동 동기화",
                    )

        # 3.5) 테마팩 선택 화면 ('N층 테마팩 선택'): 카드 아래 팩 이름을 읽어 둔다
        sel = self._read_pack_select(frame)
        if sel is not None:
            return sel

        # 4) 던전 맵/상점 좌측 상단
        if self._lock is not None:
            locked = self._locked_map(frame, rois)
            if locked is not None:
                return locked
        map_text = self._recognize(frame, rois.map_floor_pack, "map_floor_pack", boost=True)
        if "탐사" in map_text or _FLOOR_RE.search(map_text):
            floor = _floor_from(map_text)
            if floor is None:
                floor = self._read_floor_label(frame, rois.floor_label)
            pack = repo.match_pack_from_ocr(map_text)
            if pack is not None:
                self._lock = (pack.pack_id, pack.pack_name, floor)
            return DetectionResult(
                floor=floor,
                pack_id=pack.pack_id if pack else None,
                is_dungeon_map=True,
                summary=f"{floor if floor is not None else '?'}층 · {pack.pack_name if pack else '고유 기프트 없음'}",
            )
        if "상점" in map_text or "쉼터" in map_text or "합성" in map_text:
            return DetectionResult(is_shop_or_rest=True, summary="상점/쉼터 화면")

        # 5) 던전 입구 화면의 '탐사 현황' 패널
        panel = self._read_progress_panel(frame, rois)
        if panel is not None:
            return panel

        return DetectionResult()
