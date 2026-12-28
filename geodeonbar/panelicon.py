"""관측 / 시작 선택 화면 오른쪽 '선택한 E.G.O 기프트' 칸의 그림으로 기프트를 찾는다 (이름 글자 읽기보다 먼저 쓴다).

칸 그림은 육각 틀 안에 기프트 그림이 들어 있는 모양이다. 틀과 배경은 모든 기프트가 같으니, 안쪽 그림 부분만 잘라
기준 그림(위키 원본 · 팩 기프트 그림)을 몇 가지 크기로 줄여 둔 것과 위치를 조금씩 밀어 가며 비교한다 (밝기 상관 계수).
1등 점수가 충분히 높고 2등과 차이가 클 때만 인정하고, 애매하면 None 을 돌려줘서 이름 읽기로 넘어간다."""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

N = 48  # 비교하는 그림 한 변
WIN = 32  # 그 안에서 비교하는 창
SHIFT = tuple(range(0, 17, 2))  # 창을 미는 간격 (가로·세로 81가지)
SCALES = (0.50, 0.60, 0.70, 0.80, 0.90)  # 기준 그림이 칸에서 차지하는 비율 후보
BG = (22, 22, 26)  # 틀 안쪽 어두운 바탕
STRONG = (0.60, 0.10)  # 이 정도면 그림만으로 정한다 (점수, 2등과의 차이)
VERY_STRONG = (0.75, 0.15)  # 진행 중인 팩을 몰라도 팩 기프트를 그림만으로 정할 수 있는 정도
WEAK = (0.50, 0.06)  # 이름을 못 읽었을 때만 이 정도로 정한다
PLAUSIBLE = 0.45  # 이름으로 읽은 기프트의 그림 점수가 이 정도는 돼야 이름을 믿는다


def _norm_rows(a: np.ndarray) -> np.ndarray:
    a = a - a.mean(axis=-1, keepdims=True)
    return a / (np.linalg.norm(a, axis=-1, keepdims=True) + 1e-6)


def _base(name: str) -> str:
    return name.rstrip("+")


class PanelIconMatcher:
    STRONG, VERY_STRONG, WEAK, PLAUSIBLE = STRONG, VERY_STRONG, WEAK, PLAUSIBLE

    def __init__(self, repo) -> None:
        self.repo = repo
        self._refs: Optional[np.ndarray] = None  # (기프트 x 크기, WIN*WIN)
        self._owner: List[int] = []  # 행 -> 그림 묶음 번호
        self._groups: List[List] = []  # 그림 묶음(같은 그림을 쓰는 + 기프트) -> 기프트들

    def _build(self) -> None:
        rows: List[np.ndarray] = []
        owner: List[int] = []
        groups: Dict[str, int] = {}
        glist: List[List] = []
        seen = set()
        cands = [*self.repo.general, *self.repo.hidden]
        for p in self.repo.packs:
            cands.extend(p.gifts)
        o = (N - WIN) // 2
        for g in cands:
            if g.id in seen:
                continue
            seen.add(g.id)
            icon = self.repo.load_gift_icon(g)
            if icon is None:
                continue
            img = icon.convert("RGBA")
            key = _base(g.name)
            gi = groups.get(key)
            if gi is None:
                gi = groups[key] = len(glist)
                glist.append([])
                first = True
            else:
                first = False
            glist[gi].append(g)
            if not first:
                continue  # ++ 처럼 같은 그림은 한 번만 기준으로 둔다
            bb = img.getchannel("A").getbbox() or (0, 0, *img.size)
            art = img.crop(bb)
            for s in SCALES:
                side = max(int(max(art.size) / s), 1)
                can = Image.new("RGBA", (side, side), BG + (255,))
                can.alpha_composite(art, ((side - art.width) // 2, (side - art.height) // 2))
                lum = np.asarray(can.convert("L").resize((N, N), Image.LANCZOS), dtype=np.float32)
                rows.append(lum[o:o + WIN, o:o + WIN].reshape(-1))
                owner.append(gi)
        self._refs = _norm_rows(np.stack(rows)) if rows else np.zeros((0, WIN * WIN), dtype=np.float32)
        self._owner = owner
        self._groups = glist

    @staticmethod
    def _query(crop: Image.Image) -> np.ndarray:
        w, h = crop.size
        inner = crop.crop((int(w * .10), int(h * .12), int(w * .95), int(h * .95))).resize((N, N), Image.LANCZOS)
        lum = np.asarray(inner.convert("L"), dtype=np.float32)
        wins = [lum[y:y + WIN, x:x + WIN].reshape(-1) for y in SHIFT for x in SHIFT]
        return _norm_rows(np.stack(wins))  # (25, WIN*WIN)

    def rank(self, crop: Image.Image) -> List[Tuple[List, float]]:
        """그림이 닮은 순서대로 (같은 그림을 쓰는 기프트들, 점수). 기준 그림이 없으면 빈 목록."""
        if self._refs is None:
            self._build()
        if not len(self._refs):
            return []
        sims = (self._refs @ self._query(crop).T).max(axis=1)  # 기준 행마다 가장 잘 맞는 위치
        best = np.full(len(self._groups), -1.0, dtype=np.float32)
        for row, gi in enumerate(self._owner):
            if sims[row] > best[gi]:
                best[gi] = sims[row]
        order = np.argsort(-best)[:8]
        return [(self._groups[int(i)], float(best[i])) for i in order]

    @staticmethod
    def confident(ranked: List[Tuple[List, float]], rule: Tuple[float, float]) -> Optional[List]:
        """1등 점수와 2등과의 차이가 rule(점수, 차이) 이상이면 1등 기프트들, 아니면 None."""
        if not ranked:
            return None
        top = ranked[0][1]
        second = ranked[1][1] if len(ranked) > 1 else -1.0
        return ranked[0][0] if top >= rule[0] and top - second >= rule[1] else None

    @staticmethod
    def score_of(ranked: List[Tuple[List, float]], gift_id: str) -> Optional[float]:
        for grp, sc in ranked:
            if any(g.id == gift_id for g in grp):
                return sc
        return None
