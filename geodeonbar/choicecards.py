"""시작 기프트 고르기 화면(카드 3장 + '선택 N/3'): 카드 이름 읽기와 '골라진 카드' 판정.

카드 칸 위치는 PC 화면(1438x848)에서 잰 값을 frame.to_px 로 지금 프레임 크기에 옮긴다 (창 비율이 달라도 맞는다)."""
from __future__ import annotations

from typing import List, Optional, Tuple

import numpy as np
from PIL import Image

from .frame import to_px
from .layout import CAL, Rect

NAMES = [(292, 205, 548, 242), (590, 205, 848, 242), (892, 212, 1142, 248)]   # 카드 이름 줄
TAGS = [(430, 182, 560, 206), (730, 182, 860, 206), (1028, 190, 1150, 214)]   # 카드 위 '획득 E.G.O 기프트' 딱지
EDGES = [(276, 260, 288, 600), (574, 260, 586, 600), (877, 266, 889, 606)]    # 카드 왼쪽 가장자리 (골라지면 주황 테두리가 켜진다)
INNER = [(292, 300, 300, 560), (592, 300, 600, 560), (894, 300, 902, 560)]  # 카드 안쪽 왼쪽 띠
HOVER_RB = 20  # 안쪽 띠의 (빨강 - 파랑) 평균이 이 이상이면 마우스오버 채움
SELECTED_MIN = 0.03  # 가장자리 띠에서 주황 픽셀 비율 (고른 카드 0.08~0.2, 안 고른 카드 0.005 이하)


def _px(box, frame: Image.Image) -> Tuple[int, int, int, int]:
    l, t, r, b = to_px(tuple(float(v) for v in box), frame.width, frame.height, (float(CAL[0]), float(CAL[1])), "C", "C")
    return int(round(l)), int(round(t)), max(int(round(r)), int(round(l)) + 1), max(int(round(b)), int(round(t)) + 1)


def edge_score(frame: Image.Image, edge) -> float:
    """카드 왼쪽 가장자리 띠의 주황 픽셀 비율 (고른 카드뿐 아니라 마우스를 올린 카드도 켜진다)."""
    l, t, r, b = _px(edge, frame)
    a = np.asarray(frame.crop((l, t, r, b)).convert("RGB")).astype(int)
    if a.size == 0:
        return 0.0
    m = (a[..., 0] > 200) & (a[..., 1] > 90) & (a[..., 1] < 190) & (a[..., 2] < 70)
    return float(m.mean())


def is_hover_filled(frame: Image.Image, i: int) -> bool:
    """마우스를 올린 카드는 안쪽이 갈색(주황 기운)으로 채워진다. 고른 카드는 안쪽이 검다."""
    l, t, r, b = _px(INNER[i], frame)
    a = np.asarray(frame.crop((l, t, r, b)).convert("RGB")).astype(int)
    if a.size == 0:
        return False
    m = a.reshape(-1, 3).mean(axis=0)
    return float(m[0] - m[2]) >= HOVER_RB


def tags_ok(an, frame: Image.Image) -> int:
    """카드 딱지 3칸 중 '획득 E.G.O 기프트'로 읽힌 칸 수 (칸마다 따로 읽는다: 한 줄로 크게 잡으면 글자가 잘린다)."""
    n = 0
    for i, box in enumerate(TAGS):
        t = an._recognize(frame, Rect(*_px(box, frame)), f"choice_tag{i}", boost=True)
        if "E" in t and ("프트" in t or "획득" in t):
            n += 1
    return n


def pick_cards(scores: List[float], hover: List[bool], n: int) -> List[int]:
    """골라진 카드 번호. n = 버튼 숫자(알면 0~3, 모르면 -1).
    테두리가 켜진 카드가 n 장을 넘으면 마우스오버 채움이 있는 카드부터 뺀다 (확실한 테두리만 센다)."""
    cand = [i for i, s in enumerate(scores) if s >= SELECTED_MIN]
    if n < 0 or len(cand) <= n:
        return cand
    sure = [i for i in cand if not hover[i]]
    if len(sure) >= n:
        return sure[:n]
    rest = sorted((i for i in cand if hover[i]), key=lambda i: -scores[i])
    return sorted(sure + rest[: n - len(sure)])


def read_cards(an, frame: Image.Image, n: int = -1) -> Tuple[List[str], int]:
    """(골라진 카드에서 읽은 기프트 id (카드 순서), 못 읽은 칸 수). 숫자 n 을 알면 n 장에 못 미친 만큼도 못 읽은 칸으로 센다
    (테두리가 깜빡여 꺼진 카드)."""
    scores = [edge_score(frame, e) for e in EDGES]
    hover = [is_hover_filled(frame, i) for i in range(3)]
    chosen = pick_cards(scores, hover, n)
    ids: List[str] = []
    for i in chosen:
        rect = Rect(*_px(NAMES[i], frame))
        gid = None
        for text in (an._recognize_enlarged(frame, rect, f"choice_name{i}"), an._recognize(frame, rect, f"choice_name{i}_boost", boost=True)):
            first = text.splitlines()[0] if text.strip() else ""
            for general in (True, False):  # 시작 기프트는 일반 기프트가 많다
                g = an.repo.match_gift_from_ocr(first, general=general) or an.repo.match_gift_from_ocr(text, general=general)
                if g is not None:
                    gid = g.id
                    break
            if gid:
                break
        if gid and gid not in ids:
            ids.append(gid)
    expected = max(n, len(chosen)) if n >= 0 else len(chosen)
    return ids, max(0, expected - len(ids))
