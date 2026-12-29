"""정가 계산기의 화면 없는 계산 계층 (저장 값 → 화면에 보일 결과). Tkinter 창과 PySide6 창이 같이 쓴다.
계산은 jeongga.py 그대로이고, 여기서는 '입력 상태 → 보여 줄 글' 만 만든다 (jeonggaui.refresh 와 같은 결과여야 하며 테스트로 맞춰 본다)."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from . import egodata, personarity
from . import identitynames as IN
from . import jeongga as J

SINNERS = ("이상", "파우스트", "돈키호테", "료슈", "뫼르소", "홍루", "히스클리프", "이스마엘", "로쟈", "싱클레어", "오티스", "그레고르")
STAR = {"3성 인격": 3, "2성 인격": 2}


def _int(s, lo=0, hi=10 ** 7, default=0) -> int:
    try:
        return min(hi, max(lo, int(str(s).replace(",", "").strip())))
    except ValueError:
        return default


def personas_of(sinner: str, kind: str = "3성 인격", grade: str = "") -> list:
    if sinner not in SINNERS:
        return []
    if kind == "E.G.O":
        return list(egodata.names(sinner, grade))
    if kind not in STAR:
        return []
    return personarity.names(IN.SINNERS[SINNERS.index(sinner)], STAR[kind])


def default_state() -> dict:
    return {"targets": [{"sinner": SINNERS[0], "kind": J.TARGETS[0], "persona": "", "grade": ""}], "owned": {}, "boxes": 0,
            "level": "", "xp": "", "paid": "", "remain": 3, "mode": J.MODES[0]}


def load_state(path) -> dict:
    """저장된 jeongga.json 을 읽어 쓸 수 있는 값만 남긴다 (Tkinter 창과 같은 파일·같은 모양)."""
    st = default_state()
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return st
    if not isinstance(raw, dict):
        return st
    ts = []
    for t in (raw.get("targets") or [])[:12]:
        if isinstance(t, dict):
            ts.append({"sinner": t.get("sinner") if t.get("sinner") in SINNERS else SINNERS[0],
                       "kind": t.get("kind") if t.get("kind") in J.TARGETS else J.TARGETS[0],
                       "persona": str(t.get("persona", "")), "grade": t.get("grade") if t.get("grade") in egodata.GRADES else ""})
    if ts:
        st["targets"] = ts
    for t in st["targets"]:
        if t["persona"] not in personas_of(t["sinner"], t["kind"], t["grade"]):
            t["persona"] = ""
    if isinstance(raw.get("owned"), dict):
        st["owned"] = {k: str(v) for k, v in raw["owned"].items()}
    for k in ("boxes", "level", "xp", "paid", "remain", "mode"):
        if k in raw:
            st[k] = raw[k]
    return st


def save_state(path, st: dict) -> None:
    try:
        p = Path(path)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
        tmp.replace(p)
    except OSError:
        pass


@dataclass
class OwnedRow:
    sinner: str
    need: int
    have: int
    short: int


@dataclass
class View:
    rows: List[OwnedRow] = field(default_factory=list)
    h_short: str = ""
    h_extra: str = ""
    big: str = ""
    big_is_note: bool = False
    sub: str = ""
    note: str = ""
    box_vars: List[str] = field(default_factory=list)   # 최소 / 평균 / 확정: 추가 필요 상자
    box_totals: List[str] = field(default_factory=list)
    box_note: str = ""
    extra_boxes: tuple = (0, 0, 0)   # 숫자 그대로 (막대 길이용)
    total_boxes: tuple = (0, 0, 0)
    runs: Optional[int] = None
    headline: str = ""
    detail: str = ""


def compute_view(st: dict) -> View:
    v = View()
    owned = {k: _int(x) for k, x in (st.get("owned") or {}).items()}
    rows = J.multi_shortfall([(t["sinner"], t["kind"]) for t in st["targets"]], owned)
    v.rows = [OwnedRow(sn, need, have, short) for sn, (need, have, short) in rows.items()]
    d = sum(r.short for r in v.rows)
    lv, xp, paid, mode = str(st.get("level", "")).strip(), str(st.get("xp", "")).strip(), st.get("paid", ""), st.get("mode", J.MODES[0])
    missing = [n for n, ok in (("패스 레벨", lv.isdigit()), ("경험치", xp.isdigit()), ("유료 여부", bool(paid))) if not ok]
    boxes = _int(st.get("boxes", 0))
    v.h_short = f"{d:,}개"
    note, runs = "", False
    remain = _int(st.get("remain", 3), 0, 3, 3)
    if d == 0 or boxes >= d or boxes * J.BOX_AVG >= d:
        p = J.plan_shortfall(d, boxes, 0, 0, False, mode, 0)
    elif mode == "하드 몰아서" and not J.hard_all_at_once_ok(remain):
        p, note = J.plan_shortfall(d, boxes, 0, 0, False, mode, 0), "하드 몰아서는 남은 보너스가 3회일 때만 고를 수 있습니다."
    elif missing:
        p, note = J.plan_shortfall(d, boxes, 0, 0, False, mode, 0), f"{', '.join(missing)}를 입력하거나 불러와 주세요."
    else:
        p, runs = J.plan_shortfall(d, boxes, int(lv), min(9, int(xp)), paid == "paid", mode, remain), True
    v.headline, v.detail, v.note = p.headline, note or "\n".join(p.lines), note
    if runs and p.runs_expected is not None:
        v.big = f"{p.runs_expected:,} 판"
        pas = "유료" if paid == "paid" else "무료"
        v.sub = f"예상, {pas} 패스 및 주간 보너스 기준" + (f"\n확정 기준 약 {p.runs_confirmed:,}판" if p.runs_confirmed else "")
    else:
        v.big, v.big_is_note = ("-" if note else p.headline), bool(note)
    v.extra_boxes, v.total_boxes = tuple(p.extra_boxes), tuple(p.total_boxes)
    v.runs = p.runs_expected if runs else None
    v.h_extra = f"{p.extra_boxes[1]:,}개"
    v.box_vars = [f"{x:,}개" for x in p.extra_boxes]
    v.box_totals = [f"총 {x:,}개 필요" for x in p.total_boxes]
    v.box_note = f"보유 상자 {boxes:,}개 차감"
    return v


PASS_WRONG = "패스 화면을 확인해 주세요."
BOX_MISS = "선택 상자가 보이도록 스크롤하거나 개수를 입력해 주세요."
NEED = "확인 필요"


def apply_pass(st: dict, rd: dict) -> str:
    """패스 화면 읽기 결과(dict: is_pass_screen, level, xp, paid)를 입력에 반영한다. 못 읽은 값(None)은 기존 값을 그대로 두고 '확인 필요'만 알린다 (Tk 창과 같은 규칙)."""
    if not rd.get("is_pass_screen"):
        return PASS_WRONG
    if rd.get("level") is not None:
        st["level"] = str(rd["level"])
    if rd.get("xp") is not None:
        st["xp"] = str(rd["xp"])
    if rd.get("paid") is not None:
        st["paid"] = "paid" if rd["paid"] else "free"
    lv = f"Lv.{rd['level']}" if rd.get("level") is not None else f"패스 레벨 {NEED}"
    xp = f"경험치 {rd['xp']}/10" if rd.get("xp") is not None else f"경험치 {NEED}"
    pd = ("유료 패스" if rd["paid"] else "무료 패스") if rd.get("paid") is not None else f"유료 패스 {NEED}"
    return f"{lv}　{xp}　{pd}"


def apply_boxes(st: dict, rd: dict) -> str:
    if rd.get("found") and rd.get("count") is not None:
        st["boxes"] = str(rd["count"])
        return f"선택 상자 {rd['count']:,}개를 읽었습니다."
    return BOX_MISS
