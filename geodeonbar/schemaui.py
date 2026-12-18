"""고난(제약) 카드 비교 화면. 덱 메모처럼 새 창이 아니라 메인 창 안에서 모양이 바뀌며 나타난다.

계산은 schema.py (namelessslime 님의 '거울던전 제약 비교' 계산식)를 쓰고, 여기서는 입력칸과 결과만 그린다.
"""
from __future__ import annotations

import tkinter as tk
import webbrowser
from tkinter import ttk
from typing import Callable, List, Optional

from . import schema as S
from . import screenfit
from .theme import BG, EDGE, FONT, GOLD, MUTED, PANEL, PANEL2, TAN, TEXT, LimButton
from .widgets import Segmented, fit_wrap

RED = "#c9715b"
SECOND = "#b8a172"


def _fmt(v: float) -> str:
    return ("+" if v >= 0 else "−") + f"{abs(v):.1f}%"


def _parse(s: str) -> float:
    try:
        return float(s.strip().replace(",", ".")) if s.strip() not in ("", "-", "+", ".") else 0.0
    except ValueError:
        return 0.0


class SchemaView:
    FIELD_LABELS = [("L", "Lv +"), ("Ak", "공격 +"), ("Df", "방어 +"), ("hp", "체력 %"), ("tk", "받는피해 −%"), ("dm", "가하는피해 +%")]
    LEVEL_LABELS = ["내 공격", "내 방어", "적 공격", "적 방어"]

    def __init__(self, parent: tk.Tk, controls: tk.Misc, path, scale: float,
                 on_close: Optional[Callable[[], None]] = None, on_read: Optional[Callable[..., None]] = None,
                 last_rows: Optional[Callable[[], Optional[list]]] = None):
        self.parent, self.controls, self.path, self.scale, self.on_close = parent, controls, path, scale, on_close
        self.on_read = on_read
        self.last_rows = last_rows
        self.state = S.load(path)
        self._save_job = None
        self._building = False
        self.card_ui: List[dict] = []

        controls.grid_remove()
        view = tk.Frame(parent, bg=BG)
        self.view = view
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)
        view.grid(row=0, column=0, sticky="nsew")
        view.columnconfigure(0, weight=1)

        top = ttk.Frame(view, padding=(12, 10, 12, 0))
        top.grid(row=0, column=0, sticky="ew")
        LimButton(top, "← 돌아가기", self.close).pack(side="left")
        ttk.Label(top, text="고난 카드 비교", style="Section.TLabel").pack(side="left", padx=14)
        LimButton(top, "원본 사이트", lambda: webbrowser.open(S.SOURCE_URL)).pack(side="right")

        body = ttk.Frame(view, padding=(12, 8, 12, 12))
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        self.body = body

        self.mode_var = tk.StringVar(value=self.state.mode)
        self.mode_seg = Segmented(body, [(m.name, m.key) for m in S.MODES], self.mode_var, command=self._on_mode)
        self.mode_seg.grid(row=0, column=0, sticky="ew")
        self.page_holder = tk.Frame(body, bg=BG)
        self.page_holder.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        self.page_holder.columnconfigure(0, weight=1)
        self.page_var = tk.StringVar()
        self.page_seg: Optional[Segmented] = None

        lv = tk.Frame(body, bg=BG)
        lv.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        self.lv_vars: List[tk.StringVar] = []
        for i, name in enumerate(self.LEVEL_LABELS):
            ttk.Label(lv, text=name, style="Muted.TLabel").grid(row=0, column=i * 2, sticky="e", padx=(0 if i == 0 else 10, 4))
            v = tk.StringVar()
            e = self._entry(lv, v, 4)
            e.grid(row=0, column=i * 2 + 1)
            v.trace_add("write", lambda *_a, k=i: self._on_level(k))
            self.lv_vars.append(v)

        self.cards_frame = tk.Frame(body, bg=BG)
        self.cards_frame.grid(row=4, column=0, sticky="ew", pady=(10, 0))
        self.cards_frame.columnconfigure(0, weight=1)

        rd = ttk.Frame(body)
        rd.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        rd.columnconfigure(0, weight=1)
        rd.columnconfigure(1, weight=1)
        self.read_btn = LimButton(rd, "현재 화면에서 읽기", self._read_screen, accent=True)
        self.read_btn.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.refit_btn = LimButton(rd, "방금 읽은 값 입력", self._refit_last)
        self.refit_btn.grid(row=0, column=1, sticky="ew", padx=(4, 0))
        # 비우기 버튼은 읽기 버튼 바로 아래에 둔다 (카드 목록 맨 아래까지 내려가지 않아도 되게)
        self.clear_page_btn = LimButton(rd, "이 층 비우기", self._clear_page)
        self.clear_page_btn.grid(row=1, column=0, sticky="ew", padx=(0, 4), pady=(6, 0))
        self.clear_mode_btn = LimButton(rd, "모드 전체 비우기", self._clear_mode)
        self.clear_mode_btn.grid(row=1, column=1, sticky="ew", padx=(4, 0), pady=(6, 0))
        self.read_msg = tk.StringVar(value="게임에서 고난 선택 화면을 띄운 채로 눌러 주세요. (이 창이 게임을 가리지 않게 해 주세요)")
        self.read_lb = fit_wrap(ttk.Label(rd, textvariable=self.read_msg, style="Muted.TLabel", justify="left"))
        self.read_lb.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0))

        self.sum_var = tk.StringVar(value="")
        self.sum_lb = fit_wrap(ttk.Label(body, textvariable=self.sum_var, justify="left"))
        self.sum_lb.grid(row=5, column=0, sticky="ew", pady=(10, 0))
        note = ("필요 피해량 증가는 작을수록 좋아요. 하이라이트는 값이 입력된 카드끼리만 비교해요.\n"
                "저항·치명타 등 다른 보정은 계산에 넣지 않았어요.\n"
                "계산 방식: namelessslime 님의 '거울던전 제약 비교' (제작자 허락을 받아 사용)")
        fit_wrap(ttk.Label(body, text=note, style="Muted.TLabel", justify="left")).grid(
            row=6, column=0, sticky="ew", pady=(10, 0))

        self._rebuild_pages()
        self._rebuild_cards()
        self._fit_window()

    def _fit_window(self) -> None:
        """내용에 맞게 창 크기를 잡고, 화면 아래로 삐져나가면 위로 올린다."""
        import re

        w = self.parent
        w.update_idletasks()
        w.geometry("")
        w.update_idletasks()
        m = re.match(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", w.geometry())
        if m:
            gw, gh, gx, gy = (int(v) for v in m.groups())
            _cw, ch = screenfit.clamp_size(w, gw, gh)
            if gh > ch:  # 화면보다 크면 높이를 줄인다 (안쪽 목록은 스크롤된다)
                gh = ch
                w.geometry(f"{gw}x{gh}")
            limit = screenfit.work_area(w)[1] - 8
            if gy + gh > limit:
                w.geometry(f"+{gx}+{max(0, limit - gh)}")

    # ---------- 공통 ----------
    def _entry(self, master, var, width) -> tk.Entry:
        return tk.Entry(master, textvariable=var, width=width, justify="center", bg=PANEL2, fg=TEXT, insertbackground=TEXT,
                        relief="flat", highlightthickness=1, highlightbackground=TAN, highlightcolor=GOLD, bd=0)

    def alive(self) -> bool:
        try:
            return bool(self.view.winfo_exists())
        except tk.TclError:
            return False

    def close(self) -> None:
        self._flush()
        self.view.destroy()
        self.controls.grid()
        self.parent.update_idletasks()
        self.parent.geometry("")
        if self.on_close:
            self.on_close()

    def _touch(self) -> None:
        if self._save_job is not None:
            try:
                self.parent.after_cancel(self._save_job)
            except tk.TclError:
                pass
        self._save_job = self.parent.after(500, self._flush)

    def _flush(self) -> None:
        if self._save_job is not None:
            try:
                self.parent.after_cancel(self._save_job)
            except tk.TclError:
                pass
            self._save_job = None
        S.save(self.path, self.state)

    # ---------- 모드 / 층 ----------
    def _page_key(self) -> str:
        m = self.state.mode_obj()
        pg = self.state.page.get(m.key)
        return pg if pg in {k for k, _l, _n in m.pages} else m.pages[0][0]

    def _on_mode(self) -> None:
        self.state.mode = self.mode_var.get()
        self._rebuild_pages()
        self._rebuild_cards()
        self._touch()
        self._fit_window()

    def _rebuild_pages(self) -> None:
        for w in self.page_holder.winfo_children():
            w.destroy()
        m = self.state.mode_obj()
        self.page_var = tk.StringVar(value=self._page_key())
        opts = [(f"{lab}", key) for key, lab, _n in m.pages]
        self.page_seg = Segmented(self.page_holder, opts, self.page_var, command=self._on_page)
        self.page_seg.grid(row=0, column=0, sticky="ew")
        self.page_seg.refresh(self.scale)
        self.mode_seg.refresh(self.scale)
        lv = self.state.lv()
        self._building = True
        for v, x in zip(self.lv_vars, lv):
            v.set(f"{x:g}")
        self._building = False

    def _on_page(self) -> None:
        self.state.page[self.state.mode] = self.page_var.get()
        self._rebuild_cards()
        self._touch()

    def _on_level(self, i: int) -> None:
        if self._building:
            return
        self.state.lv()[i] = min(max(_parse(self.lv_vars[i].get()), 0), 999)
        self._recompute()
        self._touch()

    # ---------- 카드 ----------
    def _rebuild_cards(self) -> None:
        for w in self.cards_frame.winfo_children():
            w.destroy()
        self.card_ui = []
        cards = self.state.cards(page=self._page_key())
        self._building = True
        for i, cd in enumerate(cards):
            fr = tk.Frame(self.cards_frame, bg=PANEL, highlightthickness=2, highlightbackground=EDGE, bd=0)
            fr.grid(row=i, column=0, sticky="ew", pady=(0, 8))
            fr.columnconfigure(0, weight=1)
            head = tk.Frame(fr, bg=PANEL)
            head.grid(row=0, column=0, sticky="ew", padx=8, pady=(6, 2))
            head.columnconfigure(0, weight=1)
            nv = tk.StringVar(value=cd.n)
            ne = self._entry(head, nv, 14)
            ne.configure(justify="left")
            ne.grid(row=0, column=0, sticky="ew")
            nv.trace_add("write", lambda *_a, k=i: self._on_field(k, "n"))
            badge = tk.Label(head, text="", bg=PANEL, fg=GOLD)
            badge.grid(row=0, column=1, padx=(8, 0))
            row = tk.Frame(fr, bg=PANEL)
            row.grid(row=1, column=0, sticky="ew", padx=8, pady=2)
            vars_ = {"n": nv}
            for j, (f, lab) in enumerate(self.FIELD_LABELS):
                col = tk.Frame(row, bg=PANEL)
                col.grid(row=0, column=j, padx=(0 if j == 0 else 4, 0))
                tk.Label(col, text=lab, bg=PANEL, fg=MUTED).pack()
                v = tk.StringVar(value=f"{getattr(cd, f):g}" if getattr(cd, f) else "")
                self._entry(col, v, 5).pack()
                v.trace_add("write", lambda *_a, k=i, ff=f: self._on_field(k, ff))
                vars_[f] = v
            res = tk.Frame(fr, bg=PANEL)
            res.grid(row=2, column=0, sticky="ew", padx=8, pady=(4, 6))
            deal = tk.Label(res, text="", bg=PANEL, fg=GOLD, anchor="w")
            deal.pack(side="left")
            take = tk.Label(res, text="", bg=PANEL, fg=RED, anchor="e")
            take.pack(side="right")
            self.card_ui.append({"frame": fr, "badge": badge, "deal": deal, "take": take, "vars": vars_, "widgets": [ne]})
        self._building = False
        self._apply_fonts()
        self._recompute()

    def _apply_fonts(self) -> None:
        import tkinter.font as tkfont

        base = max(8, round(10 * self.scale))
        small = tkfont.Font(family=FONT, size=max(8, round(base * 0.85)))
        norm = tkfont.Font(family=FONT, size=base)
        bold = tkfont.Font(family=FONT, size=base, weight="bold")
        self._fonts = (small, norm, bold)  # 참조 유지
        for ui in self.card_ui:
            ui["badge"].configure(font=bold)
            ui["deal"].configure(font=bold)
            ui["take"].configure(font=norm)
            for w in ui["frame"].winfo_children():
                self._font_tree(w, small, norm)

    def _font_tree(self, w, small, norm) -> None:
        for c in w.winfo_children():
            if isinstance(c, tk.Entry):
                c.configure(font=norm)
            elif isinstance(c, tk.Label) and c.cget("fg") == MUTED:
                c.configure(font=small)
            self._font_tree(c, small, norm)

    def _on_field(self, i: int, f: str) -> None:
        if self._building:
            return
        cd = self.state.cards(page=self._page_key())[i]
        v = self.card_ui[i]["vars"][f].get()
        if f == "n":
            cd.n = v[:24]
        else:
            setattr(cd, f, min(max(_parse(v), -1000.0), 1000.0))
        self._recompute()
        self._touch()

    def _recompute(self) -> None:
        a, md, eo, ed = self.state.lv()
        page = self._page_key()
        cards = self.state.cards(page=page)
        rs, b, b2 = S.rank(cards, a, ed, eo, md, S.is_hard_page(page))
        bt = S.best_take(cards, rs)
        for i, ui in enumerate(self.card_ui):
            r = rs[i]
            ui["deal"].configure(text=f"필요 피해량 증가 {_fmt(r['deal'])}")
            ui["take"].configure(text=f"받는 피해 {_fmt(r['take'])}" + ("  (최소)" if i == bt and cards[i].filled else ""))
            if i == b:
                ui["frame"].configure(highlightbackground=GOLD)
                ui["badge"].configure(text="딜 손실 최소", fg=GOLD)
            elif i == b2:
                ui["frame"].configure(highlightbackground=SECOND)
                ui["badge"].configure(text="딜 손실 2위", fg=SECOND)
            else:
                ui["frame"].configure(highlightbackground=EDGE)
                ui["badge"].configure(text="")
        self._update_summary()

    def _update_summary(self) -> None:
        m = self.state.mode_obj()
        a, md, eo, ed = self.state.lv()
        segs = S.cumulative(m, self.state.store.get(m.key, {}), a, ed, eo, md)
        if not segs:
            self.sum_var.set("" if m.key == "pre" else "값을 입력하면 층마다 고른 카드를 합친 누적 필요 피해량 증가가 여기에 나와요.")
            return
        lines = [f"{lab}  {' + '.join(n or '(이름 없음)' for n in names)}  →  누적 {_fmt(t)}" for lab, _add, t, names in segs]
        self.sum_var.set("층별 합산 (딜 손실 최소 카드를 계속 더함)\n" + "\n".join(lines))

    # ---------- 화면에서 읽기 ----------
    def _read_screen(self) -> None:
        if self.on_read is None:
            return
        self.read_msg.set("읽는 중… (카드마다 글자를 알아보느라 몇 초 걸려요)")
        from .schemadata import table_floor

        self.on_read(len(self.state.cards(page=self._page_key())), table_floor(self._page_key()))

    def apply_read(self, rows, note: str = "읽어서 채웠어요. 값이 맞는지 확인해 주세요.") -> None:
        """읽은 카드 수치를 지금 층의 카드에 채운다. 하나도 못 읽었으면 아무것도 바꾸지 않는다."""
        from .schemaocr import apply_rows

        if not [r for r in rows if r.L or r.any() or r.snapped]:
            self.read_msg.set("고난 선택 화면을 못 찾았어요. 화면을 띄운 채로 다시 눌러 주세요.")
            return
        notes = apply_rows(self.state.cards(page=self._page_key()), rows)
        self._rebuild_cards()
        self._touch()
        self.read_msg.set(note + (("\n" + "\n".join(notes)) if notes else ""))

    def auto_apply(self, mode_key: str, page_key: str, rows, note: str) -> None:
        """자동으로 읽은 값을 알맞은 모드/층에 넣고 그 화면으로 옮긴다."""
        self.state.mode = mode_key
        self.state.page[mode_key] = page_key
        self.mode_var.set(mode_key)
        self._rebuild_pages()
        self._rebuild_cards()
        self.apply_read(rows, note)
        self._fit_window()

    def say(self, text: str) -> None:
        self.read_msg.set(text)

    def current_cards(self) -> int:
        return len(self.state.cards(page=self._page_key()))

    def _refit_last(self) -> None:
        """자동으로 층이 어긋났을 때: 지금 보는 층을 고른 뒤 눌러서, 방금 읽은 값을 그 층 기준으로 다시 맞춰 넣는다."""
        from .schemadata import table_floor
        from .schemaocr import refit

        rows = self.last_rows() if self.last_rows else None
        if not rows:
            self.read_msg.set("아직 읽은 값이 없어요. 고난 화면에서 '현재 화면에서 읽기'를 먼저 눌러 주세요.")
            return
        n = len(self.state.cards(page=self._page_key()))
        if len(rows) != n:
            self.read_msg.set(f"방금 읽은 카드는 {len(rows)}장인데 이 층은 {n}장이에요. 모드(노멀/하드)를 맞춰 주세요.")
            return
        self.apply_read(refit(rows, table_floor(self._page_key())), "방금 읽은 값을 이 층에 입력했어요.")

    # ---------- 비우기 ----------
    def _clear_page(self) -> None:
        for i, cd in enumerate(self.state.cards(page=self._page_key())):
            cd.n = f"제약 {i + 1}"
            for f in S.FIELDS:
                setattr(cd, f, 0)
        self._rebuild_cards()
        self._touch()

    def _clear_mode(self) -> None:
        self.state.store.pop(self.state.mode, None)
        self._rebuild_cards()
        self._touch()
