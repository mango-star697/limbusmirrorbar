"""팩 기록 상세 화면: 층마다 고른 팩 · 걸린 시간 · 고른 가호 · 먹은 E.G.O 기프트(아이콘)를 보고, 이번 판 기록은 직접 고친다.

덱 메모처럼 메인 창 안에서 모양이 바뀐다 ('← 돌아가기'로 되돌아감).
"""
from __future__ import annotations

import time
import tkinter as tk
from PIL import Image, ImageTk
from tkinter import ttk
from typing import Callable, Dict, List, Optional

from . import imecomp
from .deckui import IconCache
from .routes import MAX_BLESSING, MAX_FLOOR, PICK_KEY, PackRef, RouteLog, START_KEY
from .theme import BG, EDGE, GOLD, MUTED, PANEL, PANEL2, TAN, TEXT, LimButton, pointer_widget, section, unbind_all_one
from .widgets import fit_wrap


def fmt_seconds(sec: Optional[float]) -> str:
    if sec is None:
        return "-"
    s = int(round(sec))
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def parse_seconds(text: str) -> Optional[float]:
    """'1:23' / '83' / '0:01:23' → 초. 비우면 None, 못 읽으면 ValueError."""
    t = (text or "").strip()
    if not t:
        return None
    parts = t.split(":")
    if len(parts) > 3 or not all(p.strip().isdigit() for p in parts):
        raise ValueError(t)
    sec = 0
    for p in parts:
        sec = sec * 60 + int(p)
    return float(sec)


def _norm_q(s) -> str:
    return "".join(str(s).split()).lower()


def resolve_choice(text: str, values) -> Optional[str]:
    """친 글자를 목록의 값으로 맞춘다: 똑같으면 그것, 아니면 글자를 포함하는 값이 딱 하나일 때 그것 (앞부분이 같은 게 하나뿐이어도 된다)."""
    q = _norm_q(text)
    if not q:
        return None
    vals = list(values)
    for v in vals:
        if _norm_q(v) == q:
            return v
    starts = [v for v in vals if _norm_q(v).startswith(q)]
    if len(starts) == 1:
        return starts[0]
    cont = [v for v in vals if q in _norm_q(v)]
    return cont[0] if len(cont) == 1 else None


def make_searchable(cb, var, values, on_change=None) -> None:
    """콤보박스에 글자를 쳐서 찾을 수 있게 한다 (고르기도 그대로). 칠 때마다 목록이 걸러지고, 엔터·다른 곳 누름·고르면 목록의 값으로 맞춘다."""
    vals = list(values)
    cb.configure(state="normal")

    def refilter(e=None) -> None:
        if e is not None and e.keysym in ("Up", "Down", "Left", "Right", "Return", "Tab", "Escape", "Shift_L", "Shift_R"):
            return
        q = _norm_q(imecomp.merge(var.get(), len(var.get()), imecomp.composing()))  # 아직 조합 중인 마지막 글자도 포함
        shown = [v for v in vals if q in _norm_q(v)] if q else vals
        cb.configure(values=shown or vals)
        if on_change is not None:
            on_change()

    def commit(_e=None) -> None:
        m = resolve_choice(var.get(), vals)
        if m is not None and m != var.get():
            var.set(m)
        cb.configure(values=vals)
        if on_change is not None:
            on_change()

    cb.bind("<KeyRelease>", refilter, add="+")
    cb.bind("<<SearchRefilter>>", lambda _e: refilter(), add="+")  # 시험용·수동 호출
    cb.bind("<Return>", commit, add="+")
    cb.bind("<<SearchCommit>>", commit, add="+")
    cb.bind("<FocusOut>", commit, add="+")
    cb.bind("<<ComboboxSelected>>", lambda _e: cb.configure(values=vals), add="+")


class RouteView:
    def __init__(self, parent: tk.Tk, controls: tk.Misc, repo, routes: RouteLog, scale: float,
                 on_close: Optional[Callable[[], None]] = None,
                 on_save_deck: Optional[Callable[[int], None]] = None, which: int = 0):
        self.parent, self.controls, self.repo, self.routes, self.scale = parent, controls, repo, routes, scale
        self.on_close, self.on_save_deck = on_close, on_save_deck
        self.which = which
        self.icons = IconCache(repo, max(20, round(26 * scale)))
        self.big_icons = IconCache(repo, max(34, round(40 * scale)))  # 기프트 고르는 칸은 그림을 크게
        self.gifts: Dict[str, object] = {}
        for p in repo.packs:
            for g in p.gifts:
                self.gifts.setdefault(g.id, g)
        for g in getattr(repo, "general", []):  # 일반 기프트도 이름·그림을 찾을 수 있게
            self.gifts.setdefault(g.id, g)
        self.editing: Optional[int] = None
        self._bless_edit = False

        parent.update_idletasks()
        w0, h0 = parent.winfo_width(), parent.winfo_height()  # 메인 창 크기를 그대로 쓴다 (화면이 쪼그라들지 않게)
        controls.grid_remove()
        view = tk.Frame(parent, bg=BG)
        self.view = view
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)
        view.grid(row=0, column=0, sticky="nsew")
        view.columnconfigure(0, weight=1)
        view.rowconfigure(2, weight=1)

        top = ttk.Frame(view, padding=(12, 10, 12, 0))
        top.grid(row=0, column=0, sticky="ew")
        LimButton(top, "← 돌아가기", self.close).pack(side="left")
        ttk.Label(top, text="팩 기록 및 층별 상세", style="Section.TLabel").pack(side="left", padx=14)

        bar = ttk.Frame(view, padding=(12, 8, 12, 0))
        bar.grid(row=1, column=0, sticky="ew")
        bar.columnconfigure(0, weight=1)
        self.combo = ttk.Combobox(bar, state="readonly")
        self.combo.grid(row=0, column=0, sticky="ew")
        self.combo.bind("<<ComboboxSelected>>", lambda _e: self._on_combo())

        body = ttk.Frame(view, padding=(12, 8, 12, 0))
        body.grid(row=2, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(body, bg=BG, highlightthickness=0, width=200, height=200)  # 실제 크기는 창 크기에 맞춰 늘어난다
        sb = ttk.Scrollbar(body, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        self.inner = tk.Frame(self.canvas, bg=BG)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", self._sync_scroll)
        self.canvas.bind("<Configure>", lambda e: (self.canvas.itemconfigure(self._win, width=e.width), self._sync_scroll()))
        self._wheel_id = parent.bind_all("<MouseWheel>", self._wheel, add="+")

        foot = ttk.Frame(view, padding=(12, 8, 12, 12))
        foot.grid(row=3, column=0, sticky="ew")
        foot.columnconfigure(0, weight=1)
        self.msg = tk.StringVar(value="")
        fit_wrap(ttk.Label(foot, textvariable=self.msg, style="Muted.TLabel", justify="left")).grid(row=0, column=0, sticky="ew")
        LimButton(foot, "덱 메모로 저장", self._save_deck, accent=True).grid(row=1, column=0, sticky="ew", pady=(6, 0))

        self._refresh_combo()
        self.render()
        parent.geometry(f"{w0}x{h0}")  # 메인 화면과 같은 크기로 고정 (보는 동안 창이 쪼그라들거나 커지지 않게)

    # ---------- 공통 ----------
    def alive(self) -> bool:
        try:
            return bool(self.view.winfo_exists())
        except tk.TclError:
            return False

    def _sync_scroll(self, _e=None) -> None:
        """내용이 창보다 짧으면 맨 위에 붙여 두고 스크롤하지 못하게 한다 (빈 칸이 위에 생기지 않게)."""
        try:
            bb = self.canvas.bbox("all")
            if not bb:
                return
            ch = max(self.canvas.winfo_height(), 1)
            self.canvas.configure(scrollregion=(0, 0, bb[2], max(bb[3], ch)))
            if bb[3] <= ch:
                self.canvas.yview_moveto(0)
        except tk.TclError:
            pass

    def _wheel(self, e) -> None:
        if not self.alive():
            return
        wd = pointer_widget(e)  # 휠은 초점 위젯으로 오므로 포인터 아래 위젯으로 판단한다
        try:
            wc = wd.winfo_class() if hasattr(wd, "winfo_class") else ""
            if wc in ("Listbox", "TCombobox", "ComboboxPopdown") or "popdown" in str(wd):
                return  # 콤보박스 목록을 굴릴 때 뒤 화면까지 같이 내려가지 않게
        except tk.TclError:
            pass
        try:
            bb = self.canvas.bbox("all")
            if bb and bb[3] > self.canvas.winfo_height():
                self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")
        except tk.TclError:
            pass

    def close(self) -> None:
        try:
            unbind_all_one(self.parent, "<MouseWheel>", self._wheel_id)  # 내 핸들러만 (전부 지우면 다른 탭의 휠이 죽는다)
        except tk.TclError:
            pass
        self.view.destroy()
        self.controls.grid()
        try:
            self.parent.geometry("")  # 메인 화면은 다시 내용에 맞춰 자동 크기로
        except tk.TclError:
            pass
        if self.on_close:
            self.on_close()

    def _refresh_combo(self) -> None:
        labels = self.routes.labels()
        self.combo.configure(values=labels)
        self.combo.current(min(self.which, len(labels) - 1))

    def _on_combo(self) -> None:
        self.which = max(self.combo.current(), 0)
        self.editing = None
        self.render()

    def refresh(self) -> None:
        """기록이 바뀌었을 때 바깥에서 부른다 (편집 중이면 편집 칸은 그대로 둔다)."""
        if self.alive() and self.editing is None:
            self._refresh_combo()
            self.render()

    def _save_deck(self) -> None:
        if self.on_save_deck:
            self.on_save_deck(self.which)

    def _gift(self, gid: str):
        return self.gifts.get(gid)

    def _gift_name(self, gid: str) -> str:
        g = self._gift(gid)
        return g.name if g is not None else gid

    def _strip(self, parent, ids: List[str], bg: str, on_click: Optional[Callable[[str], None]] = None) -> None:
        for gid in ids:
            g = self._gift(gid)
            ph = self.icons.get(g) if g is not None else None
            if ph is not None:
                lb = tk.Label(parent, image=ph, bg=bg, bd=0, cursor="hand2" if on_click else "")
                lb.image = ph  # type: ignore[attr-defined]
            else:
                lb = tk.Label(parent, text=self._gift_name(gid)[:6], bg=bg, fg=TEXT, cursor="hand2" if on_click else "")
            lb.pack(side="left", padx=(0, 3), pady=1)
            if on_click:
                lb.bind("<Button-1>", lambda _e, gid=gid: on_click(gid))

    # ---------- 목록 ----------
    def render(self) -> None:
        for w in self.inner.winfo_children():
            w.destroy()
        d = self.routes.detail(self.which)
        secs = self.routes.floor_seconds(self.which)
        editable = self.which == 0
        packs, gifts = d["packs"], d["gifts"]
        last = max([*packs.keys(), *(f for f in gifts if f > 0), 10])
        last = min(last, MAX_FLOOR)
        if not packs and not gifts:
            self.msg.set("아직 기록이 없어요. 게임을 켜 두면 층마다 쌓여요." if editable else "비어 있는 기록이에요")
        else:
            self.msg.set("층 줄을 눌러서 고칠 수 있어요" if editable else "지난 판 기록은 보기만 할 수 있어요")
        self._bless_row(d.get("bl") or [])
        self._party_row(d.get("party") or [], d.get("pnames") or [], d.get("pm") or [])
        # 시작 선택 / 기프트 관측 (층이 아니라 시작 전에 고르는 기프트)
        start_gifts = list(gifts.get(START_KEY, [])) + [g for g in gifts.get(PICK_KEY, []) if g not in gifts.get(START_KEY, [])]  # 관측 -> 시작 선택 순서
        if start_gifts or (editable and self.editing == PICK_KEY):  # 시작 선택 화면 + 별빛 기프트 관측 화면에서 고른 것을 한 줄로
            self._row(PICK_KEY, "시작", None, None, None, start_gifts, False, editable)
        for f in range(1, last + 1):
            self._row(f, f"{f}층", packs.get(f), secs.get(f), d["blessings"].get(f), gifts.get(f, []), f in packs, editable)
        if d["end"] and (self.which == 0 or d["end"]):
            starts = [t for t in d["times"].values() if t]
            total = f"   총 소요 시간 {fmt_seconds(d['end'] - min(starts))}" if starts and d["end"] > min(starts) else "   총 소요 시간 미측정"
            tk.Label(self.inner, text="탐사 완료 " + time.strftime("%m/%d %H:%M", time.localtime(d["end"])) + total, bg=BG, fg=MUTED,
                     anchor="w").pack(fill="x", pady=(8, 0))

    def _bless_row(self, levels: List[int]) -> None:
        """시작 가호 (판 시작 전 '시지프 별의 가호' 화면에서 읽은 것). 이번 판은 눌러서 고칠 수 있다."""
        from . import blessings as BL

        if not levels and self.which != 0:
            return
        editable = self.which == 0
        box = tk.Frame(self.inner, bg=PANEL, highlightthickness=1, highlightbackground=GOLD if self._bless_edit else EDGE,
                       cursor="hand2" if editable else "")
        box.pack(fill="x", pady=(0, 6))
        box.columnconfigure(0, weight=1)
        h = tk.Label(box, text="시작 가호", bg=PANEL, fg=GOLD, anchor="w")
        h.grid(row=0, column=0, sticky="w", padx=8, pady=(8, 0))
        widgets = [box, h]
        if editable:
            eb = LimButton(box, "수정", self._toggle_bless)
            eb.configure(padx=10, pady=3)
            eb.grid(row=0, column=1, sticky="ne", padx=(4, 8), pady=(8, 0))
            self._bless_btn = eb
        summ = BL.summary(levels) if levels else ""
        if summ:  # 모두 같은 단계: 한 줄 요약 (크게)
            body = tk.Label(box, text=summ, bg=PANEL, fg=TEXT, anchor="w", justify="left",
                            font=(self._font_name(), self._font_size() + 3, "bold"))
        else:
            body = tk.Label(box, text=BL.display(levels) if levels else "아직 읽은 가호가 없어요", bg=PANEL,
                            fg=TEXT if levels else MUTED, anchor="w", justify="left", width=1)
            body.bind("<Configure>", lambda e, b=body: b.configure(wraplength=max(60, e.width - 4)))  # 글자를 키우면 이름이 줄바꿈된다
        bonus = BL.entry_bonus_text(levels) if levels else ""
        body.grid(row=1, column=0, columnspan=2, sticky="ew", padx=8, pady=(6, 8 if not bonus else 2))
        widgets.append(body)
        if bonus:  # 위성계 상점·완전한 가능성 단계로 알 수 있는 입장 보너스 기프트 수
            bl = tk.Label(box, text=bonus, bg=PANEL, fg=MUTED, anchor="w", justify="left")
            bl.grid(row=2, column=0, columnspan=2, sticky="ew", padx=8, pady=(0, 8))
            widgets.append(bl)
        if editable:
            for w in widgets:
                w.bind("<Button-1>", lambda _e: self._toggle_bless())
            box.configure(cursor="hand2")
        if editable and self._bless_edit:
            ed = tk.Frame(box, bg=PANEL)
            ed.grid(row=2, column=0, columnspan=2, sticky="ew", padx=8, pady=(0, 8))
            lv = (list(levels) + [0] * 10)[:10]
            lv = [min(max(int(x), 0), 2) for x in lv]
            words = ["노강", "1강", "2강"]
            colors = [MUTED, TEXT, GOLD]
            btns: List[LimButton] = []

            def paint(i: int) -> None:
                btns[i].configure(text=f"{BL.NAMES[i]}   {words[lv[i]]}", fg=colors[lv[i]])

            def cycle(i: int) -> None:
                lv[i] = (lv[i] + 1) % 3  # 노강 -> 1강 -> 2강 -> 노강
                paint(i)

            def setall(n: int) -> None:
                for i in range(10):
                    lv[i] = n
                    paint(i)

            top = tk.Frame(ed, bg=PANEL)
            top.pack(fill="x", pady=(0, 6))
            for c in range(3):
                top.columnconfigure(c, weight=1, uniform="a")
            LimButton(top, "전체 노강", lambda: setall(0)).grid(row=0, column=0, sticky="ew", padx=(0, 3))
            LimButton(top, "전체 +", lambda: setall(1)).grid(row=0, column=1, sticky="ew", padx=3)
            LimButton(top, "전체 ++", lambda: setall(2)).grid(row=0, column=2, sticky="ew", padx=(3, 0))
            grid = tk.Frame(ed, bg=PANEL)
            grid.pack(fill="x")
            grid.columnconfigure(0, weight=1, uniform="g")
            grid.columnconfigure(1, weight=1, uniform="g")
            for i in range(10):
                b = LimButton(grid, "", lambda i=i: cycle(i))
                b.grid(row=i // 2, column=i % 2, sticky="ew", padx=2, pady=2)
                btns.append(b)
                paint(i)
            tk.Label(ed, text="가호를 누를 때마다 노강 → 1강 → 2강 순서로 바뀌어요", bg=PANEL, fg=MUTED, anchor="w").pack(fill="x", pady=(4, 0))

            def save() -> None:
                self.routes.set_run_blessings(list(lv))
                self._bless_edit = False
                self.render()

            LimButton(ed, "저장", save, accent=True).pack(fill="x", pady=(8, 0))

    @staticmethod
    def _font_name() -> str:
        import tkinter.font as tkfont

        return tkfont.nametofont("TkDefaultFont").actual("family")

    @staticmethod
    def _font_size() -> int:
        import tkinter.font as tkfont

        return abs(int(tkfont.nametofont("TkDefaultFont").actual("size"))) or 10

    def _toggle_bless(self) -> None:
        self._bless_edit = not self._bless_edit
        self.render()

    def _party_row(self, names: List[str], pnames: Optional[List[str]] = None, manual: Optional[List[int]] = None) -> None:
        """편성 화면에서 잘라 둔 인격 그림과 이름 (두 줄, 6칸씩). 이번 판은 그림을 눌러서 이름을 직접 고를 수 있다."""
        if not names:
            return
        box = tk.Frame(self.inner, bg=PANEL, highlightthickness=1, highlightbackground=EDGE)
        box.pack(fill="x", pady=(0, 6))
        head = "편성 인격" + (" (그림을 누르면 이름을 고쳐요)" if self.which == 0 else "")
        tk.Label(box, text=head, bg=PANEL, fg=GOLD, anchor="w").pack(fill="x", padx=8, pady=(6, 2))
        self._party_imgs = []
        pnames = (pnames or []) + [""] * 12
        size = max(34, round(46 * self.scale))
        grid = tk.Frame(box, bg=PANEL)
        grid.pack(fill="x", padx=6, pady=(0, 6))
        for c in range(6):  # 6칸이 창 너비를 똑같이 나눠 쓰니, 이름이 길어도 옆 칸이 밀려나지 않는다
            grid.columnconfigure(c, weight=1, uniform="party")
        from . import identityimgs as II
        from .identitynames import BASE

        manual = manual or []
        bound = (size + 20, size + 4)
        for i, n in enumerate(names[:12]):
            im = None
            if i in manual and pnames[i]:  # 직접 이름을 고른 칸은 보유 인격 목록의 그림으로
                im = II.load(i, pnames[i])
            if im is None:  # 기본은 편성 화면에서 잘라 둔 그림
                try:
                    im = Image.open(self.routes.party_dir / n).convert("RGB")
                except Exception:  # noqa: BLE001
                    im = II.load(i, BASE)  # 잘라 둔 그림이 없으면 LCB 수감자
            if im is None:
                continue
            im = im.copy()
            im.thumbnail(bound)
            ph = ImageTk.PhotoImage(im)
            self._party_imgs.append(ph)
            cell = tk.Frame(grid, bg=PANEL)
            cell.grid(row=i // 6, column=i % 6, padx=1, pady=2, sticky="nsew")
            holder = tk.Frame(cell, bg=PANEL, height=size + 4)  # 그림 높이가 달라도 이름 줄이 가지런하게
            holder.pack(fill="x")
            holder.pack_propagate(False)
            lb = tk.Label(holder, image=ph, bg=PANEL, bd=0, cursor="hand2" if self.which == 0 else "")
            lb.pack(anchor="s", expand=True)
            nm = tk.Label(cell, text=pnames[i] or "", bg=PANEL, fg=TEXT if pnames[i] else MUTED, wraplength=size + 6,
                          justify="center", anchor="n", font=("Malgun Gothic", 7))
            nm.pack(fill="x")
            if self.which == 0:
                lb.bind("<Button-1>", lambda e, i=i: self._pick_identity(i, e))

    def _pick_identity(self, slot: int, event) -> None:
        from . import identitynames as IN

        m = tk.Menu(self.view, tearoff=0, bg=PANEL, fg=TEXT, activebackground=GOLD, activeforeground="#101010")
        for o in IN.sorted_options(slot):  # 가나다순
            m.add_command(label=o, command=lambda o=o: self._set_identity(slot, o))
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()

    def _set_identity(self, slot: int, name: str) -> None:
        cur = list(self.routes.party_names) + [""] * 12
        cur[slot] = name
        self.routes.set_party_names(cur[:12], manual=slot)
        self.render()

    def _row(self, floor: int, label: str, ref: Optional[PackRef], seconds: Optional[float], blessing: Optional[str],
             ids: List[str], has_pack: bool, editable: bool) -> None:
        sel = editable and self.editing == floor
        self._sel_widget = None
        f = tk.Frame(self.inner, bg=PANEL2 if has_pack or ids else PANEL, highlightthickness=1,
                     highlightbackground=GOLD if sel else EDGE, cursor="hand2" if editable else "")
        f.pack(fill="x", pady=(0, 4))
        f.columnconfigure(1, weight=1)
        bg = f.cget("bg")
        tk.Label(f, text=label, bg=bg, fg=GOLD if has_pack or ids else MUTED, width=4, anchor="w").grid(
            row=0, column=0, padx=(8, 4), pady=(5, 0), sticky="w")
        name = ref.name if ref else ("-" if floor > 0 else ("시작 선택 기프트" if floor < 0 else "기프트 관측"))
        tk.Label(f, text=name, bg=bg, fg=TEXT if ref or floor <= 0 else MUTED, anchor="w").grid(row=0, column=1, sticky="ew", pady=(5, 0))
        extra = []
        if floor > 0:
            extra.append(fmt_seconds(seconds))
        tk.Label(f, text="  ".join(extra), bg=bg, fg=MUTED).grid(row=0, column=2, padx=8, pady=(5, 0), sticky="e")
        strip = tk.Frame(f, bg=bg)
        strip.grid(row=2, column=0, columnspan=3, sticky="w", padx=8, pady=(2, 5))
        if ids:
            self._strip(strip, ids, bg)
        if editable:
            for w in (f, *f.winfo_children()):
                w.bind("<Button-1>", lambda _e, fl=floor: self._edit(fl), add="+")
        if sel:
            self._editor(floor)
            self.canvas.after(30, self._reveal)

    def _reveal(self) -> None:
        """편집 칸이 보이도록 스크롤한다."""
        try:
            self.inner.update_idletasks()
            box = getattr(self, "_box", None)
            total = max(self.inner.winfo_height(), 1)
            if box is not None and box.winfo_exists():
                top = max(box.winfo_y() - 60, 0)
                self.canvas.yview_moveto(min(top / total, 1.0))
        except tk.TclError:
            pass

    # ---------- 편집 ----------
    def _packs_for(self, floor: int) -> list:
        """그 층에 나오는 팩만 (1~4층은 그 층, 5~10층은 5~10층, 11층 이후는 11층 이후). 데이터에 층 정보가 없으면 전부."""
        if floor <= 4:
            ok = lambda f: f == floor  # noqa: E731
        elif floor <= 10:
            ok = lambda f: 4 < f <= 10  # noqa: E731
        else:
            ok = lambda f: f > 10  # noqa: E731
        found = [p for p in self.repo.packs if any(ok(f) for f in p.floors)]
        return found or list(self.repo.packs)

    def _edit(self, floor: int) -> None:
        self.editing = None if self.editing == floor else floor
        self.render()

    def _editor(self, floor: int) -> None:
        r = self.routes
        box = tk.Frame(self.inner, bg=BG, highlightthickness=1, highlightbackground=GOLD)
        box.pack(fill="x", pady=(0, 6))
        self._box = box
        box.columnconfigure(1, weight=1)
        row = 0
        pack_var = tk.StringVar()
        names = sorted({p.pack_name for p in self._packs_for(floor)}) if floor > 0 else []
        if floor > 0:
            tk.Label(box, text="팩", bg=BG, fg=MUTED).grid(row=row, column=0, sticky="w", padx=8, pady=(8, 0))
            cur = r.current.get(floor)
            if cur and cur.name and cur.name not in names:
                names = sorted([*names, cur.name])  # 이미 기록된 팩은 목록에 남겨 둔다
            pack_var.set(cur.name if cur else "")
            cb = ttk.Combobox(box, textvariable=pack_var, values=["(없음)", *names])
            make_searchable(cb, pack_var, ["(없음)", *names])  # 글자를 쳐서도 찾을 수 있다
            cb.grid(row=row, column=1, sticky="ew", padx=8, pady=(8, 0))
            row += 1
            # 시간은 스톱워치·층 이동 기록에서 읽은 값을 보여 주기만 한다 (저장해도 기존 시간값은 그대로)
            tk.Label(box, text="이 층 소요 시간", bg=BG, fg=MUTED).grid(row=row, column=0, sticky="w", padx=8, pady=(6, 0))
            cur_s = r.floor_seconds(0).get(floor)
            tk.Label(box, text=fmt_seconds(cur_s) if cur_s is not None else "미측정", bg=BG, fg=TEXT if cur_s is not None else MUTED,
                     anchor="w").grid(row=row, column=1, sticky="ew", padx=8, pady=(6, 0))
            row += 1
        # 먹은 기프트
        draft: List[str] = r.start_group() if floor == PICK_KEY else list(r.gifts.get(floor, []))
        tk.Label(box, text="먹은 기프트 (눌러서 빼기)", bg=BG, fg=MUTED).grid(row=row, column=0, columnspan=2, sticky="w", padx=8, pady=(8, 0))
        row += 1
        strip = tk.Frame(box, bg=BG)
        strip.grid(row=row, column=0, columnspan=2, sticky="w", padx=8)
        row += 1
        search_var = tk.StringVar()
        GEN = "일반 기프트"
        src_names = sorted({p.pack_name for p in self.repo.packs})
        src_var = tk.StringVar(value="이 층의 팩" if floor > 0 else GEN)
        pick_grid = tk.Frame(box, bg=BG)

        def redraw_strip() -> None:
            for w in strip.winfo_children():
                w.destroy()
            self._strip(strip, draft, BG, on_click=remove)
            show()

        def remove(gid: str) -> None:
            if gid in draft:
                draft.remove(gid)
            redraw_strip()

        def add(gid: str) -> None:
            if gid not in draft and len(draft) < 40:
                draft.append(gid)
                if floor > 0 and not pack_var.get().strip():  # 팩 고유 기프트면 그 팩을 이 층의 팩으로 같이 채운다
                    mine = [n for n in names if n in self.repo.gift_packs(gid)]
                    if len(mine) == 1:
                        pack_var.set(mine[0])
            redraw_strip()

        def gifts_of(pack_name: str) -> list:
            out, seen = [], set()
            for pk in self.repo.packs:
                if pk.pack_name == pack_name:
                    for g in pk.gifts:
                        if g.id not in seen:
                            seen.add(g.id)
                            out.append(g)
            return out

        PAGE = 20
        page = {"n": 0}

        def show(*_a) -> None:
            """그림으로 고르는 칸. 이 층의 팩 기프트 / 일반 기프트 / 팩 고르기, 이름을 치면 이름으로 찾는다."""
            for w in pick_grid.winfo_children():
                w.destroy()
            q = "".join(search_var.get().split()).lower()
            mode = resolve_choice(src_var.get(), src_values) or src_var.get()  # 친 글자도 목록의 값으로 맞춘다
            if mode == GEN:
                pool = [g for g in self.repo.general if not g.name.endswith("+")]  # 강화(+, ++) 판은 이름으로 찾을 때만
            elif floor > 0 and mode == "이 층의 팩":  # 이 층에 고른 팩의 고유 기프트 + 그 팩에서 나오는 일반 기프트
                pn = pack_var.get().strip()
                pool = gifts_of(pn) if pn else []
                if pn:
                    have = {g.id for g in pool}
                    pool = [*pool, *[g for g in self.repo.group_gifts(pn) if g.id not in have]]
            else:
                pool = gifts_of(mode)
            if q:  # 이름으로 찾기는 지금 보는 목록 + 일반 기프트에서
                extra = [g for g in self.repo.general if g not in pool] if mode != GEN else []
                pool = [*pool, *extra]
            items = [g for g in pool if not q or q in "".join(g.name.split()).lower()]
            items = [g for g in items if g.id not in draft]
            total = len(items)
            pages = max((total + PAGE - 1) // PAGE, 1)
            page["n"] = min(page["n"], pages - 1)
            items = items[page["n"] * PAGE:(page["n"] + 1) * PAGE]
            if not items:
                if floor > 0 and mode == "이 층의 팩" and not q and not pool:
                    msg = "위에서 이 층의 팩을 먼저 고르면 그 팩의 기프트가 나와요"
                else:
                    msg = "찾은 기프트가 없어요" if q else "고를 수 있는 기프트가 없어요"
                tk.Label(pick_grid, text=msg, bg=BG, fg=MUTED).grid(row=0, column=0, sticky="w")
                return
            cols = 5
            if pages > 1:
                nav = tk.Frame(pick_grid, bg=BG)
                nav.grid(row=99, column=0, columnspan=cols, sticky="w", pady=(4, 0))
                LimButton(nav, "◀", lambda: (page.__setitem__("n", (page["n"] - 1) % pages), show())).pack(side="left")
                tk.Label(nav, text=f"{page['n'] + 1} / {pages}  (이름으로 찾으면 더 빨라요)", bg=BG, fg=MUTED).pack(side="left", padx=8)
                LimButton(nav, "▶", lambda: (page.__setitem__("n", (page["n"] + 1) % pages), show())).pack(side="left")
            for k, g in enumerate(items):
                cell = tk.Frame(pick_grid, bg=BG, cursor="hand2")
                cell.grid(row=k // cols, column=k % cols, padx=2, pady=3, sticky="n")
                ph = self.big_icons.get(g)
                if ph is not None:
                    im = tk.Label(cell, image=ph, bg=BG, bd=0)
                    im.image = ph  # type: ignore[attr-defined]
                    im.pack()
                nm = tk.Label(cell, text=g.name, bg=BG, fg=TEXT, wraplength=max(64, self.big_icons.size + 28), justify="center",
                              font=("Malgun Gothic", 8))
                nm.pack()
                for w in (cell, nm, *( [im] if ph is not None else [] )):
                    w.bind("<Button-1>", lambda _e, gid=g.id: add(gid))

        tk.Label(box, text="기프트 고르기 (그림을 누르면 넣어요)", bg=BG, fg=MUTED).grid(row=row, column=0, columnspan=2, sticky="w", padx=8, pady=(6, 0))
        row += 1
        tk.Label(box, text="보기", bg=BG, fg=MUTED).grid(row=row, column=0, sticky="w", padx=8, pady=(4, 0))
        src_values = (["이 층의 팩", GEN] if floor > 0 else [GEN, *src_names])
        src_cb = ttk.Combobox(box, textvariable=src_var, values=src_values)
        src_cb.grid(row=row, column=1, sticky="ew", padx=8, pady=(4, 0))
        src_cb.bind("<<ComboboxSelected>>", lambda _e: (search_var.set(""), page.__setitem__("n", 0), show()))
        make_searchable(src_cb, src_var, src_values, on_change=lambda: (page.__setitem__("n", 0), show()))  # 팩 이름을 쳐서도 고른다
        row += 1
        tk.Label(box, text="이름으로 찾기", bg=BG, fg=MUTED).grid(row=row, column=0, sticky="w", padx=8, pady=(4, 0))
        ent = tk.Entry(box, textvariable=search_var, bg=PANEL2, fg=TEXT, insertbackground=GOLD, relief="flat", highlightthickness=1,
                       highlightbackground=TAN, highlightcolor=GOLD)
        ent.grid(row=row, column=1, sticky="ew", padx=8, ipady=3, pady=(4, 0))
        search_var.trace_add("write", lambda *_a: (page.__setitem__("n", 0), show()))
        row += 1
        pick_grid.grid(row=row, column=0, columnspan=2, sticky="w", padx=8, pady=(6, 4))
        row += 1
        if floor > 0:
            pack_var.trace_add("write", show)  # 위에서 팩을 바꾸면 그 팩의 기프트가 바로 보인다
        redraw_strip()

        note = tk.StringVar()

        def commit() -> None:
            if floor > 0:
                name = pack_var.get().strip()
                name = resolve_choice(name, ["(없음)", *names]) or name  # 글자만 치고 저장해도 목록의 팩으로 맞춘다
                cur = r.current.get(floor)
                if not name or name == "(없음)":
                    if cur is not None:
                        r.set_floor_pack(floor, None)
                else:
                    pk = next((p for p in self.repo.packs if p.pack_name == name), None)
                    if pk is None:
                        note.set("목록에 없는 팩이에요. 목록에서 골라 주세요")
                        return
                    if cur is None or cur.id != pk.pack_id:
                        r.set_floor_pack(floor, PackRef(pk.pack_id, pk.pack_name))
            if floor == PICK_KEY:
                r.set_start_group(draft)
            else:
                r.set_floor_gifts(floor, draft)
            self.editing = None
            self.render()

        def cancel() -> None:
            self.editing = None
            self.render()

        fit_wrap(tk.Label(box, textvariable=note, bg=BG, fg=GOLD, justify="left")).grid(row=row, column=0, columnspan=2, sticky="ew", padx=8)
        row += 1
        bf = tk.Frame(box, bg=BG)
        bf.grid(row=row, column=0, columnspan=2, sticky="ew", padx=8, pady=8)
        bf.columnconfigure(0, weight=1, uniform="eb")
        bf.columnconfigure(1, weight=1, uniform="eb")
        LimButton(bf, "저장", commit, accent=True).grid(row=0, column=0, sticky="ew", padx=(0, 4))
        LimButton(bf, "취소", cancel).grid(row=0, column=1, sticky="ew", padx=(4, 0))
