"""정가 계산기 창 (지피티 시안: 공통 카드 부품, 정가 대상 카드, 자원 카드, 패스 카드, 결과 대시보드).
계산은 jeongga.py, 화면 읽기는 passscreen.py / inventoryscreen.py (읽기는 게임 창 캡처가 필요해서 호출한 쪽이 맡는다).
인격 그림은 앱이 이미 쓰는 잘라 둔 그림(identityimgs)을 그대로 쓰고, 인격 목록과 성급은 identitynames / personarity 를 쓴다."""
from __future__ import annotations

import json
import tkinter as tk
from pathlib import Path
from typing import Callable, Dict, List, Optional

from PIL import Image, ImageTk

from . import identitynames as IN
from . import egodata, egoimgs, identityimgs
from . import jeongga as J
from . import personarity
from . import screenfit
from .calcui import (BAD, CARD, CARD_LINE, GOLD, GOLD_LINE, INNER, OK, SUB, TXT, WIN_BG, ActionButton, Bar, CalcScroll, ChoiceRow,
                     RoundCard, _round_pts)
from .theme import FONT, VScroll, apply_titlebar
from .widgets import PillSelect

SINNERS = ("이상", "파우스트", "돈키호테", "료슈", "뫼르소", "홍루", "히스클리프", "이스마엘", "로쟈", "싱클레어", "오티스", "그레고르")
PASS_HINT = "게임에서 패스 화면을 연 뒤 눌러 주세요."
PASS_WRONG = "패스 화면을 확인해 주세요."
BOX_HINT = "게임에서 인벤토리 → 소모품을 연 뒤 눌러 주세요."
BOX_MISS = "선택 상자가 보이도록 스크롤하거나 개수를 입력해 주세요."
NEED = "확인 필요"
STAR = {"3성 인격": 3, "2성 인격": 2}
WIDE = 900  # 이 너비 이상이면 입력은 왼쪽, 결과는 오른쪽


def _int(s, lo=0, hi=10 ** 7, default=0) -> int:
    try:
        return min(hi, max(lo, int(str(s).replace(",", "").strip())))
    except ValueError:
        return default


class JeonggaWindow:
    def __init__(self, parent: tk.Misc, path, scale: float = 1.0, on_read_pass: Optional[Callable[[], None]] = None,
                 on_read_boxes: Optional[Callable[[], None]] = None, on_close: Optional[Callable[[], None]] = None):
        self.path = Path(path)
        self.on_read_pass, self.on_read_boxes, self.on_close = on_read_pass, on_read_boxes, on_close
        s = max(0.8, float(scale))
        self.s = s
        fs = max(9, round(10 * s))
        self.f, self.fb, self.fh = (FONT, fs), (FONT, fs, "bold"), (FONT, fs + 2, "bold")
        self.fs = (FONT, max(8, fs - 1))
        win = tk.Toplevel(parent)
        self.win = win
        win.title("정가 계산기")
        apply_titlebar(win)
        win.configure(bg=WIN_BG)
        w, h = screenfit.clamp_size(win, round(1120 * s), round(700 * s))
        win.geometry(f"{w}x{h}")
        win.minsize(round(420 * s), 360)
        win.protocol("WM_DELETE_WINDOW", self.close)

        st = self._load()
        raw = st.get("targets")
        if not isinstance(raw, list) or not raw:
            raw = [{"sinner": st.get("sinner", SINNERS[0]), "kind": st.get("target", J.TARGETS[0]), "persona": ""}]
        self.targets: List[dict] = []
        for t in raw[:12]:
            if isinstance(t, dict):
                self.targets.append({"sinner": t.get("sinner") if t.get("sinner") in SINNERS else SINNERS[0],
                                     "kind": t.get("kind") if t.get("kind") in J.TARGETS else J.TARGETS[0],
                                     "persona": str(t.get("persona", "")), "grade": t.get("grade") if t.get("grade") in egodata.GRADES else ""})
        self.targets = self.targets or [{"sinner": SINNERS[0], "kind": J.TARGETS[0], "persona": "", "grade": ""}]
        for t in self.targets:
            if t["persona"] not in self.personas_of(t["sinner"], t["kind"], t["grade"]):
                t["persona"] = ""
        saved = st.get("owned")
        self.owned_by = {k: str(v) for k, v in saved.items()} if isinstance(saved, dict) else {}
        self.owned_vars: Dict[str, tk.StringVar] = {}
        self.boxes = tk.StringVar(value=str(st.get("boxes", 0)))
        self.level = tk.StringVar(value=str(st.get("level", "")))
        self.xp = tk.StringVar(value=str(st.get("xp", "")))
        self.paid = tk.StringVar(value=st.get("paid", ""))  # "" = 아직 모름 (무료로 치지 않는다)
        self.remain = tk.StringVar(value=str(st.get("remain", 3)))
        self.mode = tk.StringVar(value=st.get("mode", J.MODES[0]))
        self.need_txt = tk.StringVar()
        self.pass_msg = tk.StringVar(value=PASS_HINT)
        self.pass_link_txt = tk.StringVar()
        self._link_mode = ""
        self.box_msg = tk.StringVar(value=BOX_HINT)
        self.head = tk.StringVar()
        self.detail = tk.StringVar()
        self.note = tk.StringVar()
        self._photos: list = []
        self.portraits: List[tk.Canvas] = []
        self._layout_wide: Optional[bool] = None

        self.compact = False  # 화면이 낮으면 글자는 그대로 두고 카드 안쪽 여백과 구역 사이 간격만 줄인다
        self._w = w
        self.sc = CalcScroll(win)
        self.sc.on_width = self._on_width
        self.sc.root.columnconfigure(0, weight=1)
        self._construct()
        win.update()
        if self._natural_h() > screenfit.work_area(win)[1] - screenfit.TITLE_MARGIN:
            self.compact = True
            self._construct()
            win.update()
        w2, h2 = screenfit.clamp_size(win, w, self.sc.root.winfo_reqheight() + 4)  # 내용만큼만 열고, 화면 쓸 수 있는 영역을 넘지 않는다
        win.geometry(f"{w2}x{max(360, h2)}")
        win.bind("<Configure>", lambda e: self.win.after_idle(self._sync_scrolls) if e.widget is self.win else None, add="+")
        self._read_boxes_val: Optional[str] = None
        self._read_pass_val: Optional[tuple] = None
        for v in (self.boxes, self.level, self.xp, self.paid):
            v.trace_add("write", lambda *_: self._edited())
        self.refresh()

    def _px(self, n: int) -> int:
        """여백 값: 낮은 화면(compact)에서는 절반으로 줄인다. 글자 크기는 건드리지 않는다."""
        return max(2, round(n * (0.5 if self.compact else 1.0)))

    def _natural_h(self) -> int:
        """두 칸이 스크롤 없이 다 보이려면 필요한 높이 (머리글 포함)."""
        left = self.left.winfo_reqheight()
        right = self.right.winfo_reqheight() - self.rwrap.cv.winfo_reqheight() + self.rwrap.inner.winfo_reqheight()
        return max(left, right) + self._hd.winfo_reqheight() + 24

    def _construct(self) -> None:
        root = self.sc.root
        for c in root.winfo_children():
            c.destroy()
        self.sc.nested.clear()
        self.owned_vars = {}
        self._layout_wide = None
        fs = self.f[1]

        # 머리글: 제목과 보조 제목 (장식 아이콘 없음)
        hd = tk.Frame(root, bg=WIN_BG)
        self._hd = hd
        hd.grid(row=0, column=0, sticky="ew", padx=20, pady=(8, 0))
        tf = tk.Frame(hd, bg=WIN_BG)
        tf.pack(side="left")
        tk.Label(tf, text="정가 계산기", fg=TXT, bg=WIN_BG, font=(FONT, fs + 10, "bold")).pack(side="left")
        tk.Label(tf, text="E.G.O SHARD EXCHANGE PLANNER", fg=SUB, bg=WIN_BG, font=(FONT, max(8, fs - 1))).pack(side="left", padx=(12, 0), anchor="s", pady=(0, 6))
        rs = tk.Label(hd, text="초기화", fg=SUB, bg=WIN_BG, font=self.f, cursor="hand2")
        rs.pack(side="right", anchor="n")
        rs.bind("<Button-1>", lambda _e: self.reset())
        rs.bind("<Enter>", lambda _e: rs.configure(fg=GOLD))
        rs.bind("<Leave>", lambda _e: rs.configure(fg=SUB))

        self.body = tk.Frame(root, bg=WIN_BG)
        self.body.grid(row=1, column=0, sticky="nsew", padx=20, pady=(0, 4))
        # 두 칸 모두 창보다 길어지면 그 칸만 따로 스크롤된다 (계산 결과는 오른쪽 위에 고정)
        self.lwrap = VScroll(self.body, WIN_BG, max_height=self._left_cap, inner_bg=WIN_BG)
        self.left = self.lwrap.inner
        self.right = tk.Frame(self.body, bg=WIN_BG)
        self.sc.nested.append(self.lwrap)
        self.left.columnconfigure(0, weight=1)
        self.right.columnconfigure(0, weight=1)
        self._build_left()
        self._build_right()
        self._on_width(self._w)

    def _edited(self) -> None:
        """읽기 뒤에 직접 고쳤으면, 이전 읽기 결과를 지금 입력값인 것처럼 보여 주지 않는다."""
        if self._read_boxes_val is not None and self.boxes.get() != self._read_boxes_val:
            self._read_boxes_val = None
            self.box_msg.set(BOX_HINT)
        if self._read_pass_val is not None and (self.level.get(), self.xp.get(), self.paid.get()) != self._read_pass_val:
            self._read_pass_val = None
            self.pass_msg.set(PASS_HINT)
            self._set_link("")
        self.refresh()

    # ---- 반응형 ----
    def _on_width(self, width: int) -> None:
        wide = width >= round(WIDE * min(1.0, self.s))
        if wide == self._layout_wide:
            return
        self._layout_wide = wide
        self.lwrap.grid_forget()
        self.right.grid_forget()
        if wide:
            self.body.columnconfigure(0, weight=6, uniform="col")
            self.body.columnconfigure(1, weight=5, uniform="col")
            self.lwrap.grid(row=0, column=0, sticky="new", padx=(0, 18))
            self.right.grid(row=0, column=1, sticky="new")
        else:
            self.body.columnconfigure(0, weight=1, uniform="col")
            self.body.columnconfigure(1, weight=0, uniform="")
            self.lwrap.grid(row=0, column=0, sticky="new")
            self.right.grid(row=1, column=0, sticky="new", pady=(8, 0))

    # ---- 공통 만들기 ----
    def _lbl(self, master, text="", fg=TXT, font=None, var=None, bg=None, **kw) -> tk.Label:
        return tk.Label(master, text=text, textvariable=var, fg=fg, bg=bg or master.cget("bg"), font=font or self.f, **{"anchor": "w", **kw})

    def _title(self, master, text: str, first: bool = False) -> tk.Frame:
        """구역 제목 줄 (오른쪽에 단추를 둘 수 있다). 구역 사이 여백 12."""
        fr = tk.Frame(master, bg=WIN_BG)
        fr.pack(fill="x", pady=(0 if first else self._px(12), self._px(6)))
        self._lbl(fr, text, GOLD, (FONT, self.f[1] + 2, "bold")).pack(side="left")
        return fr

    def _card(self, master, top: int = 0) -> RoundCard:
        c = RoundCard(master, pad=self._px(10))
        c.pack(fill="x", pady=(top, 0))
        return c

    def _hint(self, master, var, btn_text: str, cmd, link: bool = False) -> tk.Label:
        """안내 글(왼쪽, 줄이 길면 접힘)과 단추(오른쪽) 한 줄. 글의 접힘 너비를 단추 자리를 뺀 만큼으로 맞춰 서로 겹치지 않는다."""
        r = tk.Frame(master, bg=CARD)
        r.pack(fill="x", pady=(self._px(6), 0))
        b = ActionButton(r, btn_text, cmd, self.f, bg=CARD, height=round(28 * self.s))
        b.pack(side="right", padx=(10, 0))
        if link:
            self.pass_link = self._lbl(r, var=self.pass_link_txt, fg=GOLD, font=self.fs, cursor="hand2")
            self.pass_link.pack(side="right", padx=(6, 0))
            self.pass_link.bind("<Button-1>", lambda _e: self._link_click())
        lb = self._lbl(r, var=var, fg=SUB, font=self.fs, justify="left", wraplength=200)
        lb.pack(side="left", fill="x", expand=True)

        def fit(_e=None) -> None:
            extra = (self.pass_link.winfo_reqwidth() + 6) if link else 0
            lb.configure(wraplength=max(80, r.winfo_width() - b.winfo_reqwidth() - extra - 24))
        r.bind("<Configure>", fit)
        return lb

    def _row(self, master, pady=4) -> tk.Frame:
        r = tk.Frame(master, bg=CARD)
        r.pack(fill="x", pady=pady)
        return r

    def _entry(self, master, var, width=8, font=None, fg=TXT) -> tk.Entry:
        return tk.Entry(master, textvariable=var, width=width, bg=INNER, fg=fg, insertbackground=TXT, relief="flat", bd=0,
                        highlightthickness=0, justify="right", font=font or (FONT, self.f[1] + 2))

    # ---- 왼쪽: 정가 대상 · 보유 자원 · 림버스 패스 ----
    def _avail_h(self) -> int:
        h = self.win.winfo_height()
        if h < 100:  # 아직 창이 안 열렸으면 쓸 수 있는 화면 높이로 본다
            h = screenfit.work_area(self.win)[1] - screenfit.TITLE_MARGIN
        return h - self._hd.winfo_reqheight() - 24

    def _left_cap(self) -> int:
        """왼쪽 칸이 커질 수 있는 가장 큰 높이. 좁은 한 줄 배치일 때는 제한 없이 바깥 창이 스크롤한다."""
        try:
            return max(200, self._avail_h()) if self._layout_wide else 10 ** 6
        except tk.TclError:
            return 10 ** 6

    def _sync_scrolls(self) -> None:
        self.ls.sync()
        self.lwrap.sync()
        self.rwrap.sync()

    def _right_cap(self) -> int:
        """오른쪽 아래 칸(상자 개봉 결과·주간 보너스)이 커질 수 있는 높이: 고정된 계산 결과 칸을 뺀 나머지."""
        try:
            if not self._layout_wide:
                return 10 ** 6
            return max(120, self._avail_h() - (self.right.winfo_reqheight() - self.rwrap.cv.winfo_reqheight()))
        except tk.TclError:
            return 10 ** 6

    def _targets_cap(self) -> int:
        """정가 대상 목록이 커질 수 있는 가장 큰 높이: 창에서 머리글과 그 아래 다른 칸을 뺀 만큼 (넘치면 목록만 따로 스크롤)."""
        try:
            avail = self._avail_h()
            other = self.left.winfo_reqheight() - self.ls.cv.winfo_reqheight()
            return max(200, avail - other)
        except tk.TclError:
            return 10 ** 6

    def _build_left(self) -> None:
        L = self.left
        hd = self._title(L, "01  정가 대상", first=True)
        ActionButton(hd, "+  정가 대상 추가", self.add_target, self.f, bg=WIN_BG, height=round(28 * self.s)).pack(side="right")
        self.ls = VScroll(L, WIN_BG, max_height=self._targets_cap, inner_bg=WIN_BG)
        self.ls.pack(fill="x")
        self.sc.nested.append(self.ls)
        self.lwrap.child_scrolls.append(self.ls)
        self.tbox = self.ls.inner

        self._title(L, "02  보유 자원")
        b = self._card(L).body  # 수감자별 자아 파편과 선택 상자를 한 카드에
        self.obox = tk.Frame(b, bg=CARD)
        self.obox.pack(fill="x")
        tk.Frame(b, bg=CARD_LINE, height=1).pack(fill="x", pady=(8, 6))
        r = self._row(b, pady=0)
        self._lbl(r, "자아 파편 선택 상자").pack(side="left")
        self._entry(r, self.boxes, 8).pack(side="right", ipady=self._px(4))
        self._hint(b, self.box_msg, "화면에서 읽기", self._read_boxes)

        self._title(L, "03  림버스 패스")
        b = self._card(L).body
        r = self._row(b, pady=0)  # 레벨 · 경험치 · 무료/유료 한 줄
        self._lbl(r, "Lv.").pack(side="left")
        self.level_entry = self._entry(r, self.level, 5)
        self.level_entry.pack(side="left", ipady=self._px(4), padx=(4, 0))
        self._lbl(r, "   EXP").pack(side="left")
        self._entry(r, self.xp, 3).pack(side="left", ipady=self._px(4), padx=(4, 0))
        self._lbl(r, " / 10").pack(side="left")
        ChoiceRow(r, [("무료", "free"), ("유료", "paid")], self.paid, self.refresh, self.f, bg=CARD, pad=5).pack(side="left", fill="x", expand=True, padx=(14, 0))
        self._hint(b, self.pass_msg, "화면에서 읽기", self._read_pass, link=True)
        self._build_targets()

    # ---- 오른쪽: 결과 · 상자 개봉 결과별 필요량 · 주간 보너스 ----
    def _build_right(self) -> None:
        R = self.right
        self._title(R, "정가 계산 결과", first=True)
        b = self._card(R).body
        b.columnconfigure(0, weight=1)
        left = tk.Frame(b, bg=CARD)  # 예상 횟수(왼쪽)와 안내 글(오른쪽)을 가로로 놓아 세로를 아낀다
        left.grid(row=0, column=0, sticky="nw")
        self._lbl(left, "추가 거울 던전 예상 횟수", SUB).pack(fill="x")
        self.big = tk.StringVar()
        self.big_lb = self._lbl(left, var=self.big, fg=GOLD, font=(FONT, self.f[1] + 14, "bold"))
        self.big_lb.pack(fill="x", pady=(0, 2))
        side = tk.Frame(b, bg=CARD)
        side.grid(row=0, column=1, sticky="ne", padx=(12, 0))
        self.sub = tk.StringVar()
        self._lbl(side, var=self.sub, fg=SUB, font=self.fs, justify="left", wraplength=round(190 * self.s)).pack(fill="x")
        self._lbl(side, var=self.note, fg=BAD, font=self.fs, justify="left", wraplength=round(190 * self.s)).pack(fill="x")
        b = self._card(R, top=self._px(6)).body  # 부족한 파편 / 추가 필요 상자: 두 칸 가로
        self.h_short, self.h_extra = tk.StringVar(), tk.StringVar()
        for c, (t, v, fg) in enumerate((("부족한 파편", self.h_short, TXT), ("추가 필요 상자 (평균)", self.h_extra, GOLD))):
            b.columnconfigure(c, weight=1, uniform="stat")
            cell = tk.Frame(b, bg=CARD)
            cell.grid(row=0, column=c, sticky="w", padx=(0 if c == 0 else 10, 0))
            self._lbl(cell, t, SUB).pack(fill="x")
            self._lbl(cell, var=v, fg=fg, font=(FONT, self.f[1] + 6, "bold")).pack(fill="x")
        self.rwrap = VScroll(R, WIN_BG, max_height=self._right_cap, inner_bg=WIN_BG)
        self.rwrap.pack(fill="x")
        self.sc.nested.append(self.rwrap)
        R = self.rwrap.inner
        R.columnconfigure(0, weight=1)
        th = self._title(R, "상자 개봉 결과별 추가 필요량")
        self.box_note = tk.StringVar()
        self._lbl(th, var=self.box_note, fg=SUB, font=self.fs).pack(side="right")  # 보유 상자 차감 안내는 제목 줄 오른쪽에
        b = self._card(R).body
        self.box_vars = []
        for name, per in (("최소", J.BOX_MAX), ("평균", J.BOX_AVG), ("확정", J.BOX_MIN)):
            r = self._row(b, pady=self._px(1))
            self._lbl(r, name, TXT, (FONT, self.f[1] + 1, "bold")).pack(side="left")
            self._lbl(r, f"{per}개 / 상자", SUB, self.fs).pack(side="left", padx=12)
            v, t = tk.StringVar(), tk.StringVar()
            self._lbl(r, var=v, fg=GOLD, font=(FONT, self.f[1] + 5, "bold")).pack(side="right")
            self.box_vars.append((v, t))
        self._title(R, "04  주간 보너스")
        b = self._card(R).body
        r = self._row(b, pady=(0, 3))
        self._lbl(r, "남은 횟수").pack(side="left", padx=(0, 10))
        ChoiceRow(r, [(str(i), str(i)) for i in range(4)], self.remain, self.refresh, self.f, bg=CARD, pad=4).pack(side="left", fill="x", expand=True)
        r = self._row(b, pady=(3, 0))
        ChoiceRow(r, [(m, m) for m in J.MODES], self.mode, self.refresh, self.f, bg=CARD, pad=4).pack(fill="x")

    # ---- 정가 대상 카드 ----
    @staticmethod
    def personas_of(sinner: str, kind: str = "3성 인격", grade: str = "") -> list:
        """그 수감자의 그 성급 인격 이름 (보유 인격 목록 순서). E.G.O 는 정가로 얻을 수 있는 E.G.O 이름."""
        if sinner not in SINNERS:
            return []
        if kind == "E.G.O":
            return list(egodata.names(sinner, grade))
        if kind not in STAR:
            return []
        return personarity.names(IN.SINNERS[SINNERS.index(sinner)], STAR[kind])

    def _taken(self, i: int) -> set:
        """같은 수감자의 다른 대상이 이미 고른 이름 (같은 E.G.O/인격을 두 번 고르지 않게)."""
        me = self.targets[i]
        return {t["persona"] for j, t in enumerate(self.targets)
                if j != i and t["sinner"] == me["sinner"] and (t["kind"] == "E.G.O") == (me["kind"] == "E.G.O") and t["persona"]}

    def add_target(self) -> None:
        if len(self.targets) < 12:
            last = self.targets[-1]
            self.targets.append({"sinner": last["sinner"], "kind": last["kind"], "persona": "", "grade": ""})
            self._build_targets()
            self.refresh()

    def remove_target(self, i: int) -> None:
        if len(self.targets) > 1:
            del self.targets[i]
            self._build_targets()
            self.refresh()

    def _build_targets(self) -> None:
        for w in self.tbox.winfo_children():
            w.destroy()
        self.portraits = []
        self._photos = []
        for i, t in enumerate(self.targets):
            card = RoundCard(self.tbox, pad=self._px(10))
            card.pack(fill="x", pady=(0, self._px(8)) if i < len(self.targets) - 1 else (0, 0))
            row = tk.Frame(card.body, bg=CARD)
            row.pack(fill="x")
            # 그림은 원본 크기(77x96) 칸에 비율을 지켜 가운데 둔다 (늘리거나 자르지 않는다)
            pv = tk.Canvas(row, width=77, height=96, bg=INNER, highlightthickness=0, bd=0)
            pv.pack(side="left", anchor="n", padx=(0, 12))
            self.portraits.append(pv)
            info = tk.Frame(row, bg=CARD)
            info.pack(side="left", fill="x", expand=True)
            top = tk.Frame(info, bg=CARD)
            top.pack(fill="x")
            sv = tk.StringVar(value=t["sinner"])
            PillSelect(top, sv, SINNERS, lambda v: v, width=round(130 * self.s), height=round(32 * self.s), font=self.f, bg=CARD, fill=INNER,
                       line=CARD_LINE, fg=TXT, accent=GOLD, editable=False, flat=True,
                       on_change=lambda i=i, sv=sv: self._set(i, "sinner", sv.get())).pack(side="left")
            if len(self.targets) > 1:
                x = tk.Label(top, text="×", fg=SUB, bg=INNER, font=(FONT, self.f[1] + 2), width=3, cursor="hand2")
                x.pack(side="right", ipady=2, padx=(8, 0))
                x.bind("<Button-1>", lambda _e, i=i: self.remove_target(i))
                x.bind("<Enter>", lambda _e, x=x: x.configure(fg=BAD))
                x.bind("<Leave>", lambda _e, x=x: x.configure(fg=SUB))
            self._lbl(top, f"{J.required_fragments(t['kind'])}", GOLD, self.fb).pack(side="right")  # 필요 파편은 윗줄 오른쪽에
            self._lbl(top, "필요 파편  ", GOLD, self.fb).pack(side="right")
            kv = tk.StringVar(value=t["kind"])
            ChoiceRow(info, [("E.G.O" if k == "E.G.O" else k.replace(" 인격", ""), k) for k in J.TARGETS], kv,
                      lambda i=i, kv=kv: self._set(i, "kind", kv.get()), self.f, bg=CARD, pad=4).pack(fill="x", pady=4)
            if t["kind"] == "E.G.O":
                gv = tk.StringVar(value=t.get("grade", ""))
                ChoiceRow(info, [("전체", "")] + [(g, g) for g in egodata.grades_of(t["sinner"])], gv,
                          lambda i=i, gv=gv: self._set(i, "grade", gv.get()), self.f, bg=CARD, pad=3).pack(fill="x", pady=(0, 4))
            pv_var = tk.StringVar(value=t["persona"])
            PillSelect(info, pv_var, [""] + [n for n in self.personas_of(t["sinner"], t["kind"], t.get("grade", "")) if n == t["persona"] or n not in self._taken(i)],
                       lambda v: v or "선택 안 함", width=220, height=round(32 * self.s), font=self.f, bg=CARD, fill=INNER, line=CARD_LINE, fg=TXT,
                       accent=GOLD, editable=False, flat=True, placeholder="E.G.O 선택" if t["kind"] == "E.G.O" else "인격 선택",
                       on_change=lambda i=i, v=pv_var: self._set(i, "persona", v.get())).pack(fill="x")
            self._paint_portrait(i)
        self._build_owned()

    def _paint_portrait(self, i: int) -> None:
        """선택한 인격/E.G.O 의 그림 (원본 크기 안에서 비율 유지). 고르지 않았거나 그림이 없으면 빈 칸."""
        cv = self.portraits[i]
        t = self.targets[i]
        cv.delete("all")
        img: Optional[Image.Image] = None
        if t["persona"]:
            try:
                img = (egoimgs.load(t["sinner"], t["persona"]) if t["kind"] == "E.G.O"
                       else identityimgs.load(SINNERS.index(t["sinner"]), t["persona"]))
            except Exception:  # noqa: BLE001
                img = None
        if img is not None:
            try:
                im = img.convert("RGB")
                im.thumbnail((77, 96), Image.Resampling.LANCZOS)  # 줄이기만 한다
                ph = ImageTk.PhotoImage(im)
                self._photos.append(ph)
                cv.create_image(39, 48, image=ph, anchor="center")
            except Exception:  # noqa: BLE001
                pass

    def _set(self, i: int, key: str, val: str, rebuild: bool = True, persona=None) -> None:
        self.targets[i][key] = val
        if key in ("sinner", "kind", "grade"):
            self.targets[i]["persona"] = persona if persona is not None else ""
        if key in ("sinner", "kind"):
            self.targets[i]["grade"] = ""
        if rebuild:
            self._build_targets()
        else:
            self._paint_portrait(i)
        self.refresh()

    # ---- 수감자별 자원 카드 ----
    def _build_owned(self) -> None:
        for w in self.obox.winfo_children():
            w.destroy()
        self.owned_vars, self.o_need, self.o_lack, self.o_bar, self.o_lackl = {}, {}, {}, {}, {}
        for n, sinner in enumerate(dict.fromkeys(t["sinner"] for t in self.targets)):
            b = tk.Frame(self.obox, bg=CARD)
            b.pack(fill="x", pady=(0 if n == 0 else 8, 0))
            v = tk.StringVar(value=self.owned_by.get(sinner, "0"))
            v.trace_add("write", lambda *_a, sn=sinner, v=v: (self.owned_by.__setitem__(sn, v.get()), self.refresh()))
            self.owned_vars[sinner] = v
            top = tk.Frame(b, bg=CARD)
            top.pack(fill="x")
            self._lbl(top, f"{sinner} 자아 파편", TXT, (FONT, self.f[1] + 1, "bold")).pack(side="left")
            need = tk.StringVar()
            self.o_need[sinner] = need
            self._lbl(top, var=need, fg=SUB, font=self.fs).pack(side="right", padx=(6, 0))
            self._entry(top, v, 7).pack(side="right", ipady=self._px(4))
            bar = Bar(b, bg=CARD)
            bar.pack(fill="x", pady=(6, 1))
            self.o_bar[sinner] = bar
            lack = tk.StringVar()
            self.o_lack[sinner] = lack
            self.o_lackl[sinner] = self._lbl(b, var=lack, fg=BAD, font=self.fs, anchor="e")
            self.o_lackl[sinner].pack(fill="x")

    # ---- 저장 ----
    def _load(self) -> dict:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            return raw if isinstance(raw, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self) -> None:
        data = {"targets": self.targets, "owned": self.owned_by}
        data.update({k: v.get() for k, v in (("boxes", self.boxes), ("level", self.level), ("xp", self.xp), ("paid", self.paid),
                                               ("remain", self.remain), ("mode", self.mode))})
        try:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            pass

    def reset(self) -> None:
        self.targets = [{"sinner": SINNERS[0], "kind": J.TARGETS[0], "persona": "", "grade": ""}]
        self.owned_by = {}
        for v, d in ((self.boxes, "0"), (self.level, ""), (self.xp, ""), (self.paid, ""), (self.remain, "3"), (self.mode, J.MODES[0])):
            v.set(d)
        self.pass_msg.set(PASS_HINT)
        self.box_msg.set(BOX_HINT)
        self._set_link("")
        self._build_targets()
        self.refresh()

    # ---- 계산 ----
    def refresh(self) -> None:
        owned = {k: _int(v) for k, v in self.owned_by.items()}
        rows = J.multi_shortfall([(t["sinner"], t["kind"]) for t in self.targets], owned)
        lines = []
        for sn, (need, have, short) in rows.items():
            names = [(t["persona"] or t["kind"]) if t["kind"] != "E.G.O" else "E.G.O" for t in self.targets if t["sinner"] == sn]
            lines.append(f"{sn} ({' / '.join(names)})  필요 {need}, 보유 {have}, 부족 {short}")
            if sn in getattr(self, "o_need", {}):
                self.o_need[sn].set(f"/ {need:,}")
                self.o_bar[sn].set(have / need if need else 1.0)
                self.o_lack[sn].set(f"{short:,}개 부족" if short else "충분합니다")
                self.o_lackl[sn].configure(fg=BAD if short else OK)
        self.need_txt.set("\n".join(lines))
        self._save()
        d = sum(short for _n, _h, short in rows.values())
        lv, xp = self.level.get().strip(), self.xp.get().strip()
        paid = self.paid.get()
        missing = [n for n, ok in (("패스 레벨", lv.isdigit()), ("경험치", xp.isdigit()), ("유료 여부", bool(paid))) if not ok]
        boxes = _int(self.boxes.get())
        self.h_short.set(f"{d:,}개")
        self.sub.set("")
        if d == 0 or boxes >= d or boxes * J.BOX_AVG >= d:
            p = J.plan_shortfall(d, boxes, 0, 0, False, self.mode.get(), 0)
            self._show(p, runs=False)
            return
        remain = _int(self.remain.get(), 0, 3, 3)
        if self.mode.get() == "하드 몰아서" and not J.hard_all_at_once_ok(remain):
            p = J.plan_shortfall(d, boxes, 0, 0, False, self.mode.get(), 0)
            self._show(p, runs=False, note="하드 몰아서는 남은 보너스가 3회일 때만 고를 수 있습니다.")
            return
        if missing:
            p = J.plan_shortfall(d, boxes, 0, 0, False, self.mode.get(), 0)
            self._show(p, runs=False, note=f"{', '.join(missing)}를 입력하거나 불러와 주세요.")
            return
        p = J.plan_shortfall(d, boxes, int(lv), min(9, int(xp)), paid == "paid", self.mode.get(), remain)
        self._show(p, runs=True)

    def _show(self, p, runs: bool, note: str = "") -> None:
        self.head.set(p.headline)
        self.detail.set(note or "\n".join(p.lines))
        self.note.set(note)
        self.sub.set("")
        if runs and p.runs_expected is not None:
            self.big.set(f"{p.runs_expected:,} 판")
            self.big_lb.configure(font=(FONT, self.f[1] + 14, "bold"))
            pas = "유료" if self.paid.get() == "paid" else "무료"
            self.sub.set(f"예상, {pas} 패스 및 주간 보너스 기준" + (f"\n확정 기준 약 {p.runs_confirmed:,}판" if p.runs_confirmed else ""))
        else:
            self.big.set("-" if note else p.headline)
            self.big_lb.configure(font=(FONT, self.f[1] + (18 if note else 6), "bold"))
        self.h_extra.set(f"{p.extra_boxes[1]:,}개")
        tot = p.total_boxes
        for k, (v, t) in enumerate(self.box_vars):
            v.set(f"{p.extra_boxes[k]:,}개")
            t.set(f"총 {tot[k]:,}개 필요")
        self.box_note.set(f"보유 상자 {_int(self.boxes.get()):,}개 차감")

    # ---- 화면 읽기 ----
    def _read_pass(self) -> None:
        if self.on_read_pass:
            self.on_read_pass()

    def _read_boxes(self) -> None:
        if self.on_read_boxes:
            self.on_read_boxes()

    def apply_pass(self, rd) -> None:
        """패스 화면 읽기 결과. 읽은 값만 채우고, 못 읽은 값은 그대로 둔 채 '확인 필요'를 띄운다."""
        if not rd.is_pass_screen:
            self.pass_msg.set(PASS_WRONG)
            self._set_link("retry")
            return
        if rd.level is not None:
            self.level.set(str(rd.level))
        if rd.xp is not None:
            self.xp.set(str(rd.xp))
        if rd.paid is not None:
            self.paid.set("paid" if rd.paid else "free")
        lv = f"Lv.{rd.level}" if rd.level is not None else f"패스 레벨 {NEED}"
        xp = f"경험치 {rd.xp}/10" if rd.xp is not None else f"경험치 {NEED}"
        pd = ("유료 패스" if rd.paid else "무료 패스") if rd.paid is not None else f"유료 패스 {NEED}"
        self.pass_msg.set(f"{lv}　{xp}　{pd}")
        self._set_link("edit")
        self._read_pass_val = (self.level.get(), self.xp.get(), self.paid.get())
        self.refresh()

    def apply_boxes(self, rd) -> None:
        if rd.found and rd.count is not None:
            self.boxes.set(str(rd.count))
            self.box_msg.set(f"선택 상자 {rd.count:,}개를 읽었습니다.")
            self._read_boxes_val = self.boxes.get()
            self.refresh()
        else:
            self.box_msg.set(BOX_MISS)

    def _set_link(self, mode: str) -> None:
        self._link_mode = mode
        self.pass_link_txt.set({"edit": "[수정]", "retry": "[다시 읽기]"}.get(mode, ""))

    def _link_click(self) -> None:
        if self._link_mode == "retry":
            self._read_pass()
        elif self._link_mode == "edit":
            self.level_entry.focus_set()
            self.level_entry.select_range(0, "end")

    def alive(self) -> bool:
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def close(self) -> None:
        self._save()
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        if self.on_close:
            self.on_close()
