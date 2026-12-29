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
from .theme import FONT, apply_titlebar
from .widgets import PillSelect

SINNERS = ("이상", "파우스트", "돈키호테", "료슈", "뫼르소", "홍루", "히스클리프", "이스마엘", "로쟈", "싱클레어", "오티스", "그레고르")
PASS_HINT = "게임에서 패스 화면을 연 뒤 눌러 주세요."
PASS_WRONG = "패스 화면을 확인해 주세요."
BOX_HINT = "게임에서 인벤토리 → 소모품을 연 뒤 눌러 주세요."
BOX_MISS = "선택 상자가 보이도록 스크롤하거나 개수를 입력해 주세요."
NEED = "확인 필요"
STAR = {"3성 인격": 3, "2성 인격": 2}
HERO = "#221c12"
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
        self.f, self.fb, self.fh = (FONT, fs), (FONT, fs, "bold"), (FONT, fs + 1, "bold")
        self.fs = (FONT, max(8, fs - 1))
        win = tk.Toplevel(parent)
        self.win = win
        win.title("정가 계산기")
        apply_titlebar(win)
        win.configure(bg=WIN_BG)
        w, h = screenfit.clamp_size(win, round(1040 * s), round(860 * s))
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
            if t["persona"] not in self.personas_of(t["sinner"], t["kind"], t.get("grade", "")):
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
        self.pass_fix_btn = None
        self._photos: list = []
        self.portraits: List[tk.Canvas] = []
        self._layout_wide: Optional[bool] = None

        self.sc = CalcScroll(win)
        self.sc.on_width = self._on_width
        root = self.sc.root
        root.columnconfigure(0, weight=1)

        # 머리글: 장식 아이콘 없이 제목과 보조 제목만
        hd = tk.Frame(root, bg=WIN_BG)
        hd.grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 0))
        tf = tk.Frame(hd, bg=WIN_BG)
        tf.pack(side="left")
        tk.Label(tf, text="정가 계산기", fg=TXT, bg=WIN_BG, font=(FONT, fs + 3, "bold")).pack(anchor="w")
        tk.Label(tf, text="E.G.O SHARD EXCHANGE PLANNER", fg=SUB, bg=WIN_BG, font=(FONT, max(7, fs - 3))).pack(anchor="w")
        rs = tk.Label(hd, text="↺", fg=SUB, bg=WIN_BG, font=(FONT, fs + 4), cursor="hand2")
        rs.pack(side="right")
        rs.bind("<Button-1>", lambda _e: self.reset())
        rs.bind("<Enter>", lambda _e: rs.configure(fg=GOLD))
        rs.bind("<Leave>", lambda _e: rs.configure(fg=SUB))
        tk.Frame(root, bg=GOLD_LINE, height=1).grid(row=1, column=0, sticky="ew", padx=18, pady=(12, 0))

        self.body = tk.Frame(root, bg=WIN_BG)
        self.body.grid(row=2, column=0, sticky="nsew", padx=18, pady=(8, 18))
        self.left = tk.Frame(self.body, bg=WIN_BG)
        self.right = tk.Frame(self.body, bg=WIN_BG)
        for fr in (self.left, self.right):
            fr.columnconfigure(0, weight=1)
        self._build_left()
        self._build_right()
        self._on_width(w)
        self._read_boxes_val: Optional[str] = None
        self._read_pass_val: Optional[tuple] = None
        for v in (self.boxes, self.level, self.xp, self.paid):
            v.trace_add("write", lambda *_: self._edited())
        self.refresh()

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
        self.left.grid_forget()
        self.right.grid_forget()
        if wide:
            self.body.columnconfigure(0, weight=6, uniform="col")
            self.body.columnconfigure(1, weight=5, uniform="col")
            self.left.grid(row=0, column=0, sticky="new", padx=(0, 12))
            self.right.grid(row=0, column=1, sticky="new")
        else:
            self.body.columnconfigure(0, weight=1, uniform="col")
            self.body.columnconfigure(1, weight=0, uniform="")
            self.left.grid(row=0, column=0, sticky="new")
            self.right.grid(row=1, column=0, sticky="new", pady=(8, 0))

    # ---- 공통 만들기 ----
    def _lbl(self, master, text="", fg=TXT, font=None, var=None, bg=None, **kw) -> tk.Label:
        return tk.Label(master, text=text, textvariable=var, fg=fg, bg=bg or master.cget("bg"), font=font or self.f, **kw)

    def _title(self, master, text: str) -> None:
        self._lbl(master, text, GOLD, self.fh, anchor="w").pack(fill="x", pady=(16, 6))

    def _card(self, master, **kw) -> RoundCard:
        c = RoundCard(master, **kw)
        c.pack(fill="x", pady=4)
        return c

    def _entry(self, master, var, width=8, font=None, fg=TXT, bg=CARD, justify="right") -> tk.Entry:
        e = tk.Entry(master, textvariable=var, width=width, bg=bg, fg=fg, insertbackground=GOLD, relief="flat", bd=0,
                     highlightthickness=0, font=font or self.fb, justify=justify)
        return e

    # ---- 왼쪽: 입력 ----
    def _build_left(self) -> None:
        L = self.left
        self._title(L, "정가 대상")
        self.tbox = tk.Frame(L, bg=WIN_BG)
        self.tbox.pack(fill="x")
        ActionButton(L, "+ 정가 대상 추가", self.add_target, self.f, bg=WIN_BG).pack(fill="x", pady=(6, 0))

        self._title(L, "보유 자원")
        self.obox = tk.Frame(L, bg=WIN_BG)
        self.obox.pack(fill="x")
        bc = self._card(L)
        b = bc.body
        tr = tk.Frame(b, bg=CARD)
        tr.pack(fill="x")
        self._lbl(tr, "자아 파편 선택 상자", TXT, self.fb).pack(side="left")
        self._entry(tr, self.boxes, 8).pack(side="right")
        self._lbl(b, f"상자당 파편 {J.BOX_MIN}~{J.BOX_MAX}개", SUB, self.fs, anchor="w").pack(fill="x", pady=(2, 8))
        ActionButton(b, "화면에서 읽기", self._read_boxes, self.f).pack(fill="x")
        self._lbl(b, var=self.box_msg, fg=SUB, font=self.fs, anchor="w", justify="left", wraplength=round(430 * self.s)).pack(fill="x", pady=(8, 0))

        self._title(L, "림버스 패스")
        pc = self._card(L)
        b = pc.body
        self._lbl(b, "현재 패스 레벨", SUB, anchor="w").pack(fill="x")
        row = tk.Frame(b, bg=CARD)
        row.pack(fill="x", pady=(2, 4))
        self._lbl(row, "Lv.", TXT, (FONT, self.f[1] + 6, "bold")).pack(side="left")
        self.level_entry = self._entry(row, self.level, 6, (FONT, self.f[1] + 6, "bold"), justify="left")
        self.level_entry.pack(side="left", padx=(4, 0))
        self.badge = self._lbl(row, "", GOLD, self.fs)
        self.badge.pack(side="right")
        self.xp_bar = Bar(b, bg=CARD)
        self.xp_bar.pack(fill="x", pady=(2, 6))
        xr = tk.Frame(b, bg=CARD)
        xr.pack(fill="x")
        self._lbl(xr, "패스 경험치", SUB).pack(side="left")
        self._lbl(xr, "/10", SUB).pack(side="right")
        self._entry(xr, self.xp, 3).pack(side="right")
        ChoiceRow(b, [("무료 패스", "free"), ("유료 패스", "paid")], self.paid, self.refresh, self.f, bg=CARD, pad=7).pack(fill="x", pady=(10, 8))
        ActionButton(b, "게임 화면에서 불러오기", self._read_pass, self.f, accent=True).pack(fill="x")
        mr = tk.Frame(b, bg=CARD)
        mr.pack(fill="x", pady=(8, 0))
        self._lbl(mr, var=self.pass_msg, fg=SUB, font=self.fs, anchor="w", justify="left", wraplength=round(360 * self.s)).pack(side="left")
        self.pass_link = self._lbl(mr, var=self.pass_link_txt, fg=GOLD, font=self.fs, cursor="hand2")
        self.pass_link.pack(side="left", padx=(6, 0))
        self.pass_link.bind("<Button-1>", lambda _e: self._link_click())

        self._title(L, "거울 던전 주간 보너스")
        bn = self._card(L)
        b = bn.body
        self._lbl(b, "남은 보너스 횟수", SUB, anchor="w").pack(fill="x", pady=(0, 4))
        ChoiceRow(b, [(str(i), str(i)) for i in range(4)], self.remain, self.refresh, self.f, bg=CARD, pad=7).pack(fill="x")
        self._lbl(b, "보너스 수령 방식", SUB, anchor="w").pack(fill="x", pady=(12, 4))
        ChoiceRow(b, [(m, m) for m in J.MODES], self.mode, self.refresh, self.f, bg=CARD, pad=7).pack(fill="x")
        self._build_targets()

    # ---- 오른쪽: 결과 ----
    def _build_right(self) -> None:
        R = self.right
        self._title(R, "정가 계산 결과")
        hero = self._card(R, fill=HERO, line=GOLD_LINE, radius=14)
        b = hero.body
        self._lbl(b, "추가 거울 던전 예상 횟수", TXT, anchor="w", bg=HERO).pack(fill="x")
        self.big = tk.StringVar()
        self._lbl(b, var=self.big, fg=GOLD, font=(FONT, self.f[1] + 14, "bold"), bg=HERO, anchor="w").pack(fill="x", pady=(8, 2))
        self.sub = tk.StringVar()
        self._lbl(b, var=self.sub, fg=SUB, font=self.fs, bg=HERO, anchor="w", justify="left", wraplength=round(420 * self.s)).pack(fill="x")
        tk.Frame(b, bg=GOLD_LINE, height=1).pack(fill="x", pady=10)
        cols = tk.Frame(b, bg=HERO)
        cols.pack(fill="x")
        cols.columnconfigure((0, 1), weight=1, uniform="h")
        self.h_short, self.h_extra = tk.StringVar(), tk.StringVar()
        for col, (t, v) in enumerate((("부족한 파편", self.h_short), ("추가 필요 상자 (평균)", self.h_extra))):
            f = tk.Frame(cols, bg=HERO)
            f.grid(row=0, column=col, sticky="w")
            self._lbl(f, t, SUB, self.fs, bg=HERO).pack(anchor="w")
            self._lbl(f, var=v, fg=TXT, font=(FONT, self.f[1] + 4, "bold"), bg=HERO).pack(anchor="w", pady=(2, 0))
        self._lbl(R, var=self.detail, fg=SUB, font=self.fs, anchor="w", justify="left", wraplength=round(430 * self.s)).pack(fill="x", pady=(6, 0))
        self._title(R, "상자 개봉 결과별 추가 필요 상자")
        g = tk.Frame(R, bg=WIN_BG)
        g.pack(fill="x")
        g.columnconfigure((0, 1, 2), weight=1, uniform="bx")
        self.box_vars = []
        for col, (name, per) in enumerate((("최소", J.BOX_MAX), ("평균", J.BOX_AVG), ("확정", J.BOX_MIN))):
            c = RoundCard(g, radius=10, pad=10, bg=WIN_BG)
            c.grid(row=0, column=col, sticky="ew", padx=(0, 5) if col < 2 else 0)
            self._lbl(c.body, name, SUB, self.fs).pack()
            v, t = tk.StringVar(), tk.StringVar()
            self._lbl(c.body, var=v, fg=TXT, font=(FONT, self.f[1] + 3, "bold")).pack(pady=(2, 0))
            self._lbl(c.body, f"{per}개/상자", SUB, self.fs).pack()
            self._lbl(c.body, var=t, fg=SUB, font=(FONT, max(7, self.f[1] - 2))).pack()
            self.box_vars.append((v, t))
        self.box_note = tk.StringVar()
        self._lbl(R, var=self.box_note, fg=SUB, font=self.fs, anchor="w", justify="left", wraplength=round(430 * self.s)).pack(fill="x", pady=(6, 0))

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
            card = RoundCard(self.tbox, radius=14)
            card.pack(fill="x", pady=4)
            b = card.body
            b.columnconfigure(1, weight=1)
            pv = tk.Canvas(b, width=round(88 * self.s), height=round(88 * self.s), bg=INNER, highlightthickness=1, highlightbackground=CARD_LINE, bd=0)
            pv.grid(row=0, column=0, rowspan=3, sticky="n", padx=(0, 12))
            self.portraits.append(pv)
            top = tk.Frame(b, bg=CARD)
            top.grid(row=0, column=1, sticky="ew")
            top.columnconfigure(0, weight=1)
            sv = tk.StringVar(value=t["sinner"])
            sp = PillSelect(top, sv, SINNERS, lambda v: v, width=150, height=round(36 * self.s), font=self.fb, bg=CARD, fill=INNER, line=CARD_LINE,
                            fg=TXT, accent=GOLD, editable=False, on_change=lambda i=i, sv=sv: self._set(i, "sinner", sv.get()))
            sp.grid(row=0, column=0, sticky="w")
            if len(self.targets) > 1:
                x = self._lbl(top, "×", SUB, (FONT, self.f[1] + 4), cursor="hand2")
                x.grid(row=0, column=1, sticky="e")
                x.bind("<Button-1>", lambda _e, i=i: self.remove_target(i))
                x.bind("<Enter>", lambda _e, x=x: x.configure(fg=BAD))
                x.bind("<Leave>", lambda _e, x=x: x.configure(fg=SUB))
            kv = tk.StringVar(value=t["kind"])
            ChoiceRow(b, [(k, k) for k in J.TARGETS], kv, lambda i=i, kv=kv: self._set(i, "kind", kv.get()), self.fs, bg=CARD, pad=6).grid(
                row=1, column=1, sticky="ew", pady=(8, 8))
            if t["kind"] == "E.G.O":
                gv = tk.StringVar(value=t.get("grade", ""))
                ChoiceRow(b, [("전체", "")] + [(g, g) for g in egodata.grades_of(t["sinner"])], gv, lambda i=i, gv=gv: self._set(i, "grade", gv.get()),
                          (FONT, max(7, self.fs[1] - 1)), bg=CARD, pad=5, colors=egodata.RISK_COLOR).grid(row=2, column=1, sticky="ew", pady=(0, 8))
            if True:
                pv_var = tk.StringVar(value=t["persona"])
                pp = PillSelect(b, pv_var, [""] + [n for n in self.personas_of(t["sinner"], t["kind"], t.get("grade", ""))
                                                    if n == t["persona"] or n not in self._taken(i)], lambda v: v or "선택 안 함", width=220,
                                height=round(36 * self.s), font=self.f, bg=CARD, fill=INNER, line=CARD_LINE, fg=TXT, accent=GOLD,
                                editable=False, placeholder="E.G.O 선택" if t["kind"] == "E.G.O" else "인격 선택", on_change=lambda i=i, v=pv_var: self._set(i, "persona", v.get(), rebuild=False))
                pp.grid(row=3 if t["kind"] == "E.G.O" else 2, column=1, sticky="ew")
            if t["kind"] == "E.G.O" and t["persona"]:
                g = egodata.grade_of(t["sinner"], t["persona"])
                gr = tk.Frame(b, bg=CARD)
                gr.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(10, 0))
                self._lbl(gr, "위험 등급", SUB).pack(side="left")
                self._lbl(gr, g, egodata.RISK_COLOR.get(g, GOLD), self.fb).pack(side="right")
            rr = tk.Frame(b, bg=CARD)
            rr.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(10, 0))
            self._lbl(rr, "필요 자아 파편", SUB).pack(side="left")
            self._lbl(rr, f"{J.required_fragments(t['kind'])}", GOLD, (FONT, self.f[1] + 3, "bold")).pack(side="right")
            self._paint_portrait(i)
        self._build_owned()

    def _paint_portrait(self, i: int) -> None:
        """선택한 인격의 그림. 고르지 않았거나 그림이 없으면 기본 사람 모양."""
        cv = self.portraits[i]
        t = self.targets[i]
        cv.delete("all")
        size = round(88 * self.s)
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
                k = max(size / im.width, size / im.height)  # 비율은 그대로 두고 덮은 뒤 가운데를 자른다
                im = im.resize((max(size, round(im.width * k)), max(size, round(im.height * k))), Image.LANCZOS)
                l, tp = (im.width - size) // 2, (im.height - size) // 2
                ph = ImageTk.PhotoImage(im.crop((l, tp, l + size, tp + size)))
                self._photos.append(ph)
                cv.create_image(0, 0, image=ph, anchor="nw")
                return
            except Exception:  # noqa: BLE001
                pass
        c = size / 2
        cv.create_oval(c - size * 0.16, size * 0.2, c + size * 0.16, size * 0.52, fill="#3a3326", outline="")
        cv.create_polygon(_round_pts(size * 0.62, size * 0.34, size * 0.17), fill="#3a3326", outline="")
        cv.move(cv.find_all()[-1], size * 0.19, size * 0.58)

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
        for sinner in dict.fromkeys(t["sinner"] for t in self.targets):
            c = RoundCard(self.obox)
            c.pack(fill="x", pady=4)
            b = c.body
            v = tk.StringVar(value=self.owned_by.get(sinner, "0"))
            v.trace_add("write", lambda *_a, sn=sinner, v=v: (self.owned_by.__setitem__(sn, v.get()), self.refresh()))
            self.owned_vars[sinner] = v
            top = tk.Frame(b, bg=CARD)
            top.pack(fill="x")
            self._lbl(top, f"{sinner} 자아 파편", TXT, self.fb).pack(side="left")
            need = tk.StringVar()
            self.o_need[sinner] = need
            self._lbl(top, var=need, fg=SUB).pack(side="right")
            self._entry(top, v, 7).pack(side="right")
            bar = Bar(b, bg=CARD)
            bar.pack(fill="x", pady=(8, 4))
            self.o_bar[sinner] = bar
            lack = tk.StringVar()
            self.o_lack[sinner] = lack
            self.o_lackl[sinner] = self._lbl(b, var=lack, fg=BAD, anchor="e")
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
        self.xp_bar.set((min(9, int(xp)) / 10) if xp.isdigit() else 0)
        paid = self.paid.get()
        self.badge.configure(text={"paid": "유료 패스", "free": "무료 패스"}.get(paid, NEED), fg=GOLD if paid else BAD)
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
        if runs and p.runs_expected is not None:
            self.big.set(f"{p.runs_expected:,} 판")
            pas = "유료" if self.paid.get() == "paid" else "무료"
            self.sub.set(f"예상 · 현재 주간 보너스 및 {pas} 패스 기준".replace(" · ", ", ") + (f"\n확정 기준 약 {p.runs_confirmed:,}판" if p.runs_confirmed else ""))
        elif note:
            self.big.set("-")
        else:
            self.big.set(p.headline)
        self.h_extra.set(f"{p.extra_boxes[1]:,}개")
        tot = p.total_boxes
        for k, (v, t) in enumerate(self.box_vars):
            v.set(f"{p.extra_boxes[k]:,}개")
            t.set(f"총 {tot[k]:,}개 필요")
        self.box_note.set(f"보유 상자 {_int(self.boxes.get()):,}개를 뺀 값입니다. 상자당 평균 {J.BOX_AVG}개 가정에는 예상을 붙입니다.")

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
