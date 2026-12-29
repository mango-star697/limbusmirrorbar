"""인격 레벨링 계산기 창 (지피티 시안: 각진 단색 카드, 레벨 설정 / 보유 학습 티켓 / 최적화 방식, 오른쪽에 육성 비용 분석).
계산은 levelup.py. 입력이 바뀌면 잠깐(0.15초) 기다렸다가 다시 계산한다 (계산 자체는 아주 빠르다)."""
from __future__ import annotations

import tkinter as tk
from typing import Callable, List, Optional

from . import levelup as L
from . import screenfit
from .theme import FONT, apply_titlebar
from .widgets import PillSelect

from .calcui import ActionButton, BAD, CARD, CARD_LINE, GOLD, INNER, MODE_SHORT, OK, SUB, TXT, WIN_BG, Bar, CalcScroll, ChoiceRow, RoundCard, _num


class LevelUpWindow:
    def __init__(self, parent: tk.Misc, scale: float = 1.0, on_close: Optional[Callable[[], None]] = None,
                 state: Optional[dict] = None, on_save: Optional[Callable[[dict], None]] = None):
        self.on_close = on_close
        self.on_save = on_save
        self._gain: Optional[int] = None  # 지금 추천 조합으로 얻는 경험치
        self._undo: Optional[dict] = None  # 레벨링 완료 직전 값 (실행 취소용)
        self._busy = False
        self._left: Optional[List[int]] = None  # 지금 추천 조합을 쓰고 남는 티켓 수량 (레벨링 완료용)
        s = max(0.8, float(scale))
        self.s = s
        fs = max(9, round(10 * s))
        self.f = (FONT, fs)
        self.fb = (FONT, fs, "bold")
        self.fh = (FONT, fs + 1, "bold")
        win = tk.Toplevel(parent)
        self.win = win
        win.title("인격 레벨링 계산기")
        apply_titlebar(win)
        win.configure(bg=WIN_BG)
        w, h = screenfit.clamp_size(win, round(1120 * s), round(860 * s))
        win.geometry(f"{w}x{h}")
        win.minsize(round(420 * s), 360)
        win.protocol("WM_DELETE_WINDOW", self.close)
        self._job = None
        self.pills: list = []
        self.cur = tk.StringVar(value="1")
        self.tgt = tk.StringVar(value="65")
        self.exp = tk.StringVar(value="0")
        self.mode = tk.StringVar(value="waste")
        self.own = [tk.StringVar(value="0") for _ in L.TICKETS]
        self.head = tk.StringVar()   # 요약 (달성 가능 여부)
        self.lines = tk.StringVar()  # 요약 (글로 된 전체 결과 / 오류 안내)

        self._restore(state or {})
        self.sc = CalcScroll(win)
        self.sc.on_width = self._on_width
        self.root = self.sc.root
        self.root.columnconfigure(0, weight=1)
        self._layout_wide: Optional[bool] = None
        self._build()
        if self._undo is not None:
            self.undo_btn.pack(side="right", padx=(0, 8))
        for v in (self.cur, self.tgt, self.exp, *self.own):
            v.trace_add("write", lambda *_: self.schedule())
        self.compute()

    def _restore(self, st: dict) -> None:
        """마지막으로 입력한 값을 되살린다 (값이 이상하면 그 항목만 기본값 그대로)."""
        for var, key in ((self.cur, "cur"), (self.tgt, "tgt"), (self.exp, "exp")):
            v = st.get(key)
            if isinstance(v, str) and v.isdigit():
                var.set(v)
        own = st.get("own")
        if isinstance(own, list) and len(own) == len(self.own):
            for var, v in zip(self.own, own):
                if isinstance(v, str) and v.isdigit():
                    var.set(v)
        if st.get("mode") in {m for m, _ in L.MODES}:
            self.mode.set(st["mode"])
        u = st.get("undo")  # 창을 닫았다 다시 열어도 실행 취소가 되도록 직전 값도 저장해 둔다
        if (isinstance(u, dict) and all(isinstance(u.get(k), str) and u[k].isdigit() for k in ("cur", "tgt", "exp"))
                and isinstance(u.get("own"), list) and len(u["own"]) == len(self.own) and all(isinstance(v, str) and v.isdigit() for v in u["own"])
                and u.get("mode") in {m for m, _ in L.MODES}):
            self._undo = {k: u[k] for k in ("cur", "tgt", "exp", "own", "mode")}

    def _save(self) -> None:
        if self.on_save is None:
            return
        try:
            self.on_save({"cur": self.cur.get(), "tgt": self.tgt.get(), "exp": self.exp.get(),
                          "own": [v.get() for v in self.own], "mode": self.mode.get(), "undo": self._undo})
        except Exception:  # noqa: BLE001
            pass

    def _snapshot(self) -> dict:
        return {"cur": self.cur.get(), "tgt": self.tgt.get(), "exp": self.exp.get(), "own": [v.get() for v in self.own], "mode": self.mode.get()}

    def _put(self, st: dict) -> None:
        self.cur.set(st["cur"]), self.tgt.set(st["tgt"]), self.exp.set(st["exp"])
        for v, n in zip(self.own, st["own"]):
            v.set(n)
        self.mode.set(st["mode"])

    def finish_leveling(self) -> None:
        """레벨링 완료: 고른 최적화 방식의 추천 조합을 쓴 만큼 보유 티켓에서 빼고, 현재 레벨·경험치를 얻은 경험치만큼 올려 한꺼번에 저장한다.
        남는 경험치는 게임처럼 다음 레벨로 이월한다. 이미 처리한 입력으로는 다시 할 수 없다 (처리하면 현재 레벨이 올라가 추천 조합이 비기 때문)."""
        if self._left is None or self._gain is None or self._busy:
            return
        self._busy = True
        try:
            before = self._snapshot()
            cur, exp = _num(self.cur.get(), 999), _num(self.exp.get())
            lv, xp = L.apply_exp(cur, exp, self._gain)
            self._undo = before  # 실행 취소용: 처리 직전 값 전부
            for v, n in zip(self.own, self._left):
                v.set(str(n))
            self.cur.set(str(lv)), self.exp.set(str(xp))
            if _num(self.tgt.get(), 999) < lv:  # 목표를 넘겨 올랐으면 목표도 현재 레벨로 맞춘다
                self.tgt.set(str(lv))
            self.done_msg.set(f"완료: 티켓을 뺐고 Lv.{lv} (경험치 {xp:,})로 바꿨습니다.")
            self.undo_btn.pack(side="right", padx=(0, 8))
            self.compute()
        finally:
            self._busy = False

    def undo_leveling(self) -> None:
        """레벨링 완료 실행 취소: 처리 직전의 레벨·경험치·보유 티켓·최적화 방식으로 되돌리고 저장한다."""
        if self._undo is None:
            return
        self._put(self._undo)
        self._undo = None
        self.undo_btn.pack_forget()
        self.done_msg.set("레벨링 완료를 취소하고 이전 값으로 되돌렸습니다.")
        self.compute()

    def _on_width(self, width: int) -> None:
        wide = width >= round(900 * min(1.0, self.s))
        if wide == self._layout_wide:
            return
        self._layout_wide = wide
        self.left.grid_forget()
        self.rightf.grid_forget()
        if wide:
            self.body.columnconfigure(0, weight=6, uniform="col")
            self.body.columnconfigure(1, weight=5, uniform="col")
            self.left.grid(row=0, column=0, sticky="new", padx=(0, 18))
            self.rightf.grid(row=0, column=1, sticky="new")
        else:
            self.body.columnconfigure(0, weight=1, uniform="col")
            self.body.columnconfigure(1, weight=0, uniform="")
            self.left.grid(row=0, column=0, sticky="new")
            self.rightf.grid(row=1, column=0, sticky="new", pady=(8, 0))

    # ---- 화면 만들기 ----
    def _label(self, master, text="", fg=TXT, font=None, var=None, bg=None, **kw) -> tk.Label:
        return tk.Label(master, text=text, textvariable=var, fg=fg, bg=bg or master.cget("bg"), font=font or self.f, **{"anchor": "w", **kw})

    def _title(self, master, text: str) -> None:
        self._label(master, text, GOLD, (FONT, self.f[1] + 2, "bold")).pack(fill="x", pady=(14, 8))

    def _card(self, master) -> tk.Frame:
        c = RoundCard(master, pad=12)
        c.pack(fill="x", pady=(0, 10))
        return c.body

    def _row(self, master, pady=4) -> tk.Frame:
        r = tk.Frame(master, bg=CARD)
        r.pack(fill="x", pady=pady)
        return r

    def _entry(self, master, var, width=8) -> tk.Entry:
        return tk.Entry(master, textvariable=var, width=width, bg=INNER, fg=TXT, insertbackground=TXT, relief="flat", bd=0,
                        highlightthickness=0, justify="right", font=(FONT, self.f[1] + 2))

    def _build(self) -> None:
        s = self.s
        hd = tk.Frame(self.root, bg=WIN_BG)
        hd.grid(row=0, column=0, sticky="ew", padx=26, pady=(18, 0))
        tf = tk.Frame(hd, bg=WIN_BG)
        tf.pack(side="left")
        self._label(tf, "인격 레벨링 계산기", TXT, (FONT, self.f[1] + 12, "bold")).pack(anchor="w")
        self._label(tf, "IDENTITY EXPERIENCE CALCULATOR", SUB, (FONT, max(8, self.f[1] - 1))).pack(anchor="w", pady=(0, 4))
        rs = self._label(hd, "초기화", SUB, self.f, cursor="hand2")
        rs.pack(side="right", anchor="n")
        rs.bind("<Button-1>", lambda _e: self.reset())
        rs.bind("<Enter>", lambda _e: rs.configure(fg=GOLD))
        rs.bind("<Leave>", lambda _e: rs.configure(fg=SUB))
        self.body = tk.Frame(self.root, bg=WIN_BG)
        self.body.grid(row=1, column=0, sticky="nsew", padx=26, pady=(0, 18))
        self.left = tk.Frame(self.body, bg=WIN_BG)
        self.rightf = tk.Frame(self.body, bg=WIN_BG)
        for fr in (self.left, self.rightf):
            fr.columnconfigure(0, weight=1)
        Lf, R = self.left, self.rightf

        # 01 레벨 설정
        self._title(Lf, "01  레벨 설정")
        b = self._card(Lf)
        r = self._row(b)
        levels = [str(i) for i in range(1, L.MAX_LEVEL + 1)]
        for col, (label, var) in enumerate((("현재 레벨", self.cur), ("목표 레벨", self.tgt))):
            q = tk.Frame(r, bg=CARD)
            q.pack(side="left", expand=True, fill="x", padx=(0, 8) if col == 0 else 0)
            self._label(q, label, SUB).pack(anchor="w")
            p = PillSelect(q, var, levels, lambda v: str(v), width=200, height=round(34 * s), font=self.f, on_change=self.compute,
                           bg=CARD, fill=INNER, line=CARD_LINE, fg=TXT, accent=GOLD, flat=True)
            p.pack(fill="x", pady=(3, 0))
            self.pills.append(p)
        er = self._row(b, pady=(10, 4))
        self._label(er, "현재 레벨 경험치", TXT, (FONT, self.f[1] + 1, "bold")).pack(side="left")
        self.exp_max = tk.StringVar(value="/ 0 EXP")
        self._label(er, var=self.exp_max, fg=SUB, font=(FONT, max(8, self.f[1] - 1))).pack(side="right", padx=(6, 0))
        self.exp_entry = self._entry(er, self.exp, 7)
        self.exp_entry.pack(side="right", ipady=5)
        self.exp_bar = Bar(b, bg=CARD)
        self.exp_bar.pack(fill="x", pady=(2, 4))

        # 02 보유 학습 티켓 (IV III II I)
        self._title(Lf, "02  보유 학습 티켓")
        b = self._card(Lf)
        for i in reversed(range(len(L.TICKETS))):
            name, exp = L.TICKETS[i]
            r = self._row(b, pady=5)
            self._label(r, name, GOLD, (FONT, self.f[1] + 7, "bold"), width=4).pack(side="left")
            self._label(r, f"학습 티켓   {exp:,} EXP", SUB).pack(side="left", padx=8)
            e = self._entry(r, self.own[i], 8)
            e.pack(side="right", ipady=5)
            e.bind("<MouseWheel>", lambda ev, i=i: (self._bump(i, 1 if ev.delta > 0 else -1), "break")[1])

        # 03 최적화 방식
        self._title(Lf, "03  최적화 방식")
        b = self._card(Lf)
        ChoiceRow(b, [(MODE_SHORT[k], k) for k, _l in L.MODES], self.mode, self.compute, self.f, bg=CARD, pad=8).pack(fill="x", pady=4)

        # 육성 비용 분석
        self._title(R, "육성 비용 분석")
        b = self._card(R)
        self._label(b, "목표 레벨까지 필요한 경험치", SUB).pack(fill="x")
        self.need_var = tk.StringVar()
        nr = tk.Frame(b, bg=CARD)
        nr.pack(fill="x")
        big = (FONT, self.f[1] + 18, "bold")
        self._label(nr, var=self.need_var, fg=GOLD, font=big).pack(side="left")
        self._label(nr, " EXP", GOLD, big).pack(side="left")
        self.status = tk.StringVar()
        self.status_lb = self._label(b, var=self.status, fg=SUB, font=(FONT, max(8, self.f[1] - 1)))
        self.status_lb.pack(fill="x", pady=(0, 8))
        self.need_bar = Bar(b, bg=CARD)
        self.need_bar.pack(fill="x")
        fr = self._row(b, pady=(10, 0))
        self.own_var, self.pct_var = tk.StringVar(), tk.StringVar()
        self._label(fr, var=self.own_var, fg=SUB, font=(FONT, max(8, self.f[1] - 1))).pack(side="left")
        self.pct_lb = self._label(fr, var=self.pct_var, fg=OK, font=(FONT, max(8, self.f[1] - 1)))
        self.pct_lb.pack(side="right")

        self._title(R, "추천 티켓 조합")
        self.combo_box = self._card(R)
        b = self._card(R)
        self.sum_vars = [tk.StringVar() for _ in range(3)]
        self.sum_labels = []
        self.sum_titles = [tk.StringVar(value=t) for t in ("사용 티켓", "투입 경험치", "초과 경험치")]
        for k in range(3):
            r = self._row(b, pady=6)
            self._label(r, var=self.sum_titles[k], fg=SUB).pack(side="left")
            lb = self._label(r, var=self.sum_vars[k], fg=TXT, font=(FONT, self.f[1] + 4, "bold"))
            lb.pack(side="right")
            self.sum_labels.append(lb)
        self.done_msg = tk.StringVar()
        dr = tk.Frame(R, bg=WIN_BG)
        dr.pack(fill="x", pady=(8, 0))
        ActionButton(dr, "레벨링 완료", self.finish_leveling, self.f, accent=True, bg=WIN_BG).pack(side="right")
        self.undo_btn = ActionButton(dr, "실행 취소", self.undo_leveling, self.f, bg=WIN_BG)  # 완료한 뒤에만 보인다
        self._label(dr, var=self.done_msg, fg=SUB, font=(FONT, max(8, self.f[1] - 1)), bg=WIN_BG).pack(side="left")
        self.err = tk.StringVar()
        self.err_before = self.sum_labels[0].master.master.master
        self.err_lb = self._label(R, var=self.err, fg=BAD, justify="left", wraplength=round(430 * s))
        self.err_lb.pack_forget()

        self._title(R, "단일 등급 사용 시")
        b = self._card(R)
        sg = tk.Frame(b, bg=CARD)
        sg.pack(fill="x", pady=2)
        sg.columnconfigure(tuple(range(len(L.TICKETS))), weight=1, uniform="sg")
        self.single_vars = []
        for col, (name, _e) in enumerate(L.TICKETS):
            c = tk.Frame(sg, bg=CARD)
            c.grid(row=0, column=col)
            self._label(c, name, SUB, anchor="center").pack()
            v = tk.StringVar()
            self._label(c, var=v, fg=GOLD, font=(FONT, self.f[1] + 2, "bold"), anchor="center").pack()
            self.single_vars.append(v)

    def _bump(self, i: int, d: int) -> None:
        n = _num(self.own[i].get())
        self.own[i].set(str(max(0, (n or 0) + d)))

    # ---- 계산 ----
    def schedule(self) -> None:
        if self._job is not None:
            self.win.after_cancel(self._job)
        self._job = self.win.after(150, self.compute)

    def reset(self) -> None:
        for v, d in ((self.cur, "1"), (self.tgt, "65"), (self.exp, "0"), *((o, "0") for o in self.own)):
            v.set(d)
        self.mode.set("waste")
        self._undo = None
        self.undo_btn.pack_forget()
        self.done_msg.set("")
        self.compute()

    def _fail(self, msg: str) -> None:
        self._left = self._gain = None
        self.head.set("")
        self.lines.set(msg)
        self.err.set(msg)
        self.err_lb.pack(fill="x", after=self.err_before)
        self.status.set("")
        self.need_var.set("-")
        self.own_var.set("")
        self.pct_var.set("")
        self.need_bar.set(0)
        self._fill_combo([])
        for v in self.sum_vars + self.single_vars:
            v.set("")

    def _fill_combo(self, items) -> None:
        for w in self.combo_box.winfo_children():
            w.destroy()
        for name, use, left in items:
            r = tk.Frame(self.combo_box, bg=CARD)
            r.pack(fill="x", pady=6)
            self._label(r, f"티켓 {name}", TXT, (FONT, self.f[1] + 2, "bold")).pack(side="left")
            self._label(r, f"잔여 {left:,}장", SUB).pack(side="left", padx=12)
            self._label(r, f"{use:,}장", GOLD, (FONT, self.f[1] + 7, "bold")).pack(side="right")

    def compute(self) -> None:
        self._job = None
        cur, tgt, exp = _num(self.cur.get(), 999), _num(self.tgt.get(), 999), _num(self.exp.get())
        own = [_num(v.get()) for v in self.own]
        mx = L.EXP_PER_LEVEL.get(cur or 0)
        self.exp_max.set(f"/ {mx:,} EXP" if mx else "/ - EXP")
        self.exp_bar.set((exp or 0) / mx if mx else 0)
        if None in own or None in (cur, tgt, exp):
            self._fail("레벨, 경험치, 티켓 수량은 0 이상의 정수로 입력해 주세요.")
            return
        try:
            need = L.required_exp(cur, tgt, exp)
        except L.InputError as e:
            self._fail(str(e))
            return
        self.err.set("")
        self.err_lb.pack_forget()
        c = L.best_combo(need, own, self.mode.get())
        self._left = list(c.left) if (c.ok and c.total_used) else None
        self._gain = c.gained if self._left is not None else None
        self._save()
        frac = (c.owned_exp / need) if need else 1.0
        self.need_var.set(f"{need:,}")
        self.need_bar.set(frac)
        self.own_var.set(f"보유 EXP {c.owned_exp:,}")
        self.pct_var.set(f"{c.owned_exp * 100 / need:,.1f}%" if need else "")
        self.head.set("목표 레벨 달성 가능" if c.ok else "보유 티켓으로는 부족합니다")
        self.status.set(f"목표 달성 가능, Lv. {cur} → {tgt}" if c.ok else f"보유 티켓 부족, Lv. {cur} → {tgt}")
        self.status_lb.configure(fg=SUB if c.ok else BAD)
        used = [(n, u, left) for (n, _e), u, left in zip(L.TICKETS, c.use, c.left) if u]
        self._fill_combo(list(reversed(used)))
        self.sum_vars[0].set(f"{c.total_used:,}장")
        self.sum_vars[1].set(f"{c.gained:,}")
        if c.ok:
            self.sum_titles[2].set("초과 경험치")
            self.sum_vars[2].set(f"+{c.excess:,}")
            self.sum_labels[2].configure(fg=GOLD)
        else:
            self.sum_titles[2].set("부족한 경험치")
            self.sum_vars[2].set(f"{c.shortage:,}")
            self.sum_labels[2].configure(fg=BAD)
        singles = L.single_tier_counts(need)
        for v, sg in zip(self.single_vars, singles):
            v.set(f"{sg.count:,}장" if need else "0장")
        out = [f"{cur}레벨 → {tgt}레벨, 필요 경험치 {need:,}", f"보유 티켓 총 경험치 {c.owned_exp:,}"]
        if c.total_used:
            out.append("추천 사용: " + "  ".join(f"{n} {u:,}장" for n, u, _l in reversed(used)))
            out.append("사용 후 남은 수량: " + "  ".join(f"{n} {r:,}장" for (n, _e), r in reversed(list(zip(L.TICKETS, c.left)))))
        out.append(f"사용 티켓 {c.total_used:,}장, 투입 경험치 {c.gained:,}")
        out.append(f"초과 경험치 {c.excess:,}" if c.ok else f"부족한 경험치 {c.shortage:,}")
        self.lines.set("\n".join(out))

    def alive(self) -> bool:
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def close(self) -> None:
        if self._job is not None:
            try:
                self.win.after_cancel(self._job)
            except tk.TclError:
                pass
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        if self.on_close:
            self.on_close()
