"""인격 레벨링 계산기의 화면 없는 계산 계층 (입력 상태 → 보여 줄 결과, 레벨링 완료, 실행 취소). Tkinter 창과 QML 창이 같이 쓴다.
계산은 levelup.py 그대로이고, 여기서는 '입력 → 보여 줄 값'과 '완료 / 취소로 상태 바꾸기'만 한다 (levelupui 와 같은 결과여야 한다)."""
from __future__ import annotations

from typing import Dict, List, Optional

from . import levelup as L

KEYS = ("cur", "tgt", "exp", "own", "mode")


def default_state() -> dict:
    return {"cur": "1", "tgt": "65", "exp": "0", "own": ["0"] * len(L.TICKETS), "mode": "waste", "undo": None}


def _num(s, default=None, hi=10 ** 9):
    try:
        v = int(str(s).replace(",", "").strip())
    except ValueError:
        return default
    return v if 0 <= v <= hi else default


def sanitize(st: Optional[dict]) -> dict:
    out = default_state()
    st = st or {}
    for k in ("cur", "tgt", "exp"):
        if isinstance(st.get(k), str) and st[k].isdigit():
            out[k] = st[k]
    own = st.get("own")
    if isinstance(own, list) and len(own) == len(out["own"]) and all(isinstance(v, str) and v.isdigit() for v in own):
        out["own"] = list(own)
    if st.get("mode") in {m for m, _ in L.MODES}:
        out["mode"] = st["mode"]
    u = st.get("undo")
    if isinstance(u, dict) and all(isinstance(u.get(k), str) and u[k].isdigit() for k in ("cur", "tgt", "exp")) and isinstance(u.get("own"), list) \
            and len(u["own"]) == len(out["own"]) and all(isinstance(v, str) and v.isdigit() for v in u["own"]) and u.get("mode") in {m for m, _ in L.MODES}:
        out["undo"] = {k: u[k] for k in KEYS}
    return out


def snapshot(st: dict) -> dict:
    return {k: (list(st[k]) if k == "own" else st[k]) for k in KEYS}


def compute(st: dict) -> dict:
    """보여 줄 값 한 묶음. error 가 있으면 나머지는 비어 있다. left/gain 은 레벨링 완료에 쓴다."""
    cur, tgt, exp = _num(st["cur"], 999), _num(st["tgt"], 999), _num(st["exp"])
    own = [_num(v) for v in st["own"]]
    mx = L.EXP_PER_LEVEL.get(cur or 0)
    v: Dict = {"expMax": mx or 0, "expFrac": ((exp or 0) / mx) if mx else 0.0, "error": "", "need": 0, "ok": False, "status": "", "ownedExp": 0,
               "frac": 0.0, "combo": [], "used": 0, "gained": 0, "excessTitle": "초과 경험치", "excess": 0, "singles": ["0장"] * len(L.TICKETS),
               "left": None, "gain": None, "mode": st["mode"]}
    if None in own or None in (cur, tgt, exp):
        v["error"] = "레벨, 경험치, 티켓 수량은 0 이상의 정수로 입력해 주세요."
        return v
    try:
        need = L.required_exp(cur, tgt, exp)
    except L.InputError as e:
        v["error"] = str(e)
        return v
    c = L.best_combo(need, own, st["mode"])
    v.update(need=need, ok=c.ok, ownedExp=c.owned_exp, frac=(c.owned_exp / need) if need else 1.0, used=c.total_used, gained=c.gained)
    v["status"] = f"목표 달성 가능, Lv. {cur} → {tgt}" if c.ok else f"보유 티켓 부족, Lv. {cur} → {tgt}"
    v["combo"] = [{"name": n, "use": u, "left": left} for (n, _e), u, left in reversed(list(zip(L.TICKETS, c.use, c.left))) if u]
    v["excessTitle"], v["excess"] = ("초과 경험치", c.excess) if c.ok else ("부족한 경험치", c.shortage)
    v["singles"] = [f"{sg.count:,}장" if need else "0장" for sg in L.single_tier_counts(need)]
    if c.ok and c.total_used:
        v["left"], v["gain"] = list(c.left), c.gained
    return v


def finish(st: dict) -> Optional[str]:
    """레벨링 완료: 추천 조합을 쓴 만큼 티켓을 빼고 레벨·경험치를 올린다 (남는 경험치는 다음 레벨로 이월). 할 수 없으면 None, 했으면 안내 글.
    처리 뒤에는 현재 레벨이 올라 추천 조합이 비므로 같은 입력으로 두 번 차감되지 않는다."""
    v = compute(st)
    if v["left"] is None or v["gain"] is None:
        return None
    before = snapshot(st)
    lv, xp = L.apply_exp(int(st["cur"]), int(st["exp"]), v["gain"])
    st["undo"] = before
    st["own"] = [str(n) for n in v["left"]]
    st["cur"], st["exp"] = str(lv), str(xp)
    if int(st["tgt"]) < lv:
        st["tgt"] = str(lv)
    return f"완료: 티켓을 뺐고 Lv.{lv} (경험치 {xp:,})로 바꿨습니다."


def undo(st: dict) -> bool:
    u = st.get("undo")
    if not u:
        return False
    for k in KEYS:
        st[k] = list(u[k]) if k == "own" else u[k]
    st["undo"] = None
    return True
