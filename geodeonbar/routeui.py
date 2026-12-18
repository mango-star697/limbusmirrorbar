"""팩 기록 상세 화면: 층마다 고른 팩 · 걸린 시간 · 고른 가호 · 먹은 E.G.O 기프트(아이콘)를 보고, 이번 판 기록은 직접 고친다.

덱 메모처럼 메인 창 안에서 모양이 바뀐다 ('← 돌아가기'로 되돌아감).
"""
from __future__ import annotations

import time
import tkinter as tk
from PIL import Image, ImageTk
from tkinter import ttk
from typing import Callable, Dict, List, Optional

from .deckui import IconCache
from .routes import MAX_BLESSING, MAX_FLOOR, PackRef, RouteLog, START_KEY
from .theme import BG, EDGE, GOLD, MUTED, PANEL, PANEL2, TAN, TEXT, LimButton, section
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


class RouteView:
    def __init__(self, parent: tk.Tk, controls: tk.Misc, repo, routes: RouteLog, scale: float,
                 on_close: Optional[Callable[[], None]] = None,
                 on_save_deck: Optional[Callable[[int], None]] = None, which: int = 0):
        self.parent, self.controls, self.repo, self.routes, self.scale = parent, controls, repo, routes, scale
        self.on_close, self.on_save_deck = on_close, on_save_deck
        self.which = which
        self.icons = IconCache(repo, max(20, round(26 * scale)))
        self.gifts: Dict[str, object] = {}
        for p in repo.packs:
            for g in p.gifts:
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
        ttk.Label(top, text="팩 기록 · 층별 상세", style="Section.TLabel").pack(side="left", padx=14)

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
        self.canvas = tk.Canvas(body, bg=BG, highlightthickness=0, width=max(300, w0 - 60), height=max(300, h0 - 240))
        sb = ttk.Scrollbar(body, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        self.inner = tk.Frame(self.canvas, bg=BG)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        parent.bind_all("<MouseWheel>", self._wheel, add="+")

        foot = ttk.Frame(view, padding=(12, 8, 12, 12))
        foot.grid(row=3, column=0, sticky="ew")
        foot.columnconfigure(0, weight=1)
        self.msg = tk.StringVar(value="")
        fit_wrap(ttk.Label(foot, textvariable=self.msg, style="Muted.TLabel", justify="left")).grid(row=0, column=0, sticky="ew")
        LimButton(foot, "덱 메모로 저장", self._save_deck, accent=True).grid(row=1, column=0, sticky="ew", pady=(6, 0))

        self._refresh_combo()
        self.render()

    # ---------- 공통 ----------
    def alive(self) -> bool:
        try:
            return bool(self.view.winfo_exists())
        except tk.TclError:
            return False

    def _wheel(self, e) -> None:
        if self.alive():
            self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")

    def close(self) -> None:
        try:
            self.parent.unbind_all("<MouseWheel>")
        except tk.TclError:
            pass
        self.view.destroy()
        self.controls.grid()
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
        last = max([*packs.keys(), *(f for f in gifts if f), 10])
        last = min(last, MAX_FLOOR)
        if not packs and not gifts and not d["unknown"]:
            self.msg.set("아직 기록이 없어요. 게임을 켜 두면 층마다 쌓여요." if editable else "비어 있는 기록이에요")
        else:
            self.msg.set("층 줄을 눌러서 고칠 수 있어요" if editable else "지난 판 기록은 보기만 할 수 있어요")
        self._bless_row(d.get("bl") or [])
        self._party_row(d.get("party") or [], d.get("pnames") or [])
        # 시작 관측
        if gifts.get(START_KEY):
            self._row(0, "시작", None, None, None, gifts[START_KEY], False, editable)
        for f in range(1, last + 1):
            self._row(f, f"{f}층", packs.get(f), secs.get(f), d["blessings"].get(f), gifts.get(f, []), f in packs, editable)
        if d["unknown"]:
            box = tk.Frame(self.inner, bg=PANEL, highlightthickness=1, highlightbackground=EDGE)
            box.pack(fill="x", pady=(8, 0))
            tk.Label(box, text="어느 층에서 먹었는지 모르는 기프트", bg=PANEL, fg=MUTED, anchor="w").pack(fill="x", padx=8, pady=(6, 2))
            strip = tk.Frame(box, bg=PANEL)
            strip.pack(fill="x", padx=8, pady=(0, 6))
            self._strip(strip, d["unknown"], PANEL)
        if d["end"] and (self.which == 0 or d["end"]):
            tk.Label(self.inner, text="탐사 완료 " + time.strftime("%m/%d %H:%M", time.localtime(d["end"])), bg=BG, fg=MUTED,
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
        head = "시작 가호" + (" (눌러서 고치기)" if editable else "")
        h = tk.Label(box, text=head, bg=PANEL, fg=GOLD, anchor="w")
        h.pack(fill="x", padx=8, pady=(6, 0))
        body = tk.Label(box, text=BL.label(levels) if levels else "아직 읽은 가호가 없어요", bg=PANEL,
                        fg=TEXT if levels else MUTED, anchor="w", justify="left", wraplength=420)
        body.pack(fill="x", padx=8, pady=(0, 6))
        if editable:
            for w in (box, h, body):
                w.bind("<Button-1>", lambda _e: self._toggle_bless())
        if editable and self._bless_edit:
            ed = tk.Frame(box, bg=PANEL)
            ed.pack(fill="x", padx=8, pady=(0, 8))
            vars_ = []
            cur = list(levels) + [0] * 10
            for i, nm in enumerate(BL.NAMES):
                v = tk.StringVar(value=["-", "+", "++"][min(max(int(cur[i]), 0), 2)])
                vars_.append(v)
                tk.Label(ed, text=nm, bg=PANEL, fg=TEXT, anchor="w").grid(row=i // 2, column=(i % 2) * 2, sticky="w", padx=(0, 6), pady=1)
                ttk.Combobox(ed, textvariable=v, values=["-", "+", "++"], width=3, state="readonly").grid(
                    row=i // 2, column=(i % 2) * 2 + 1, padx=(0, 14), pady=1)

            def save() -> None:
                self.routes.set_run_blessings([["-", "+", "++"].index(v.get()) for v in vars_])
                self._bless_edit = False
                self.render()

            LimButton(ed, "저장", save, accent=True).grid(row=6, column=0, columnspan=4, sticky="ew", pady=(8, 0))

    def _toggle_bless(self) -> None:
        self._bless_edit = not self._bless_edit
        self.render()

    def _party_row(self, names: List[str], pnames: Optional[List[str]] = None) -> None:
        """편성 화면에서 잘라 둔 인격 그림과 이름 (두 줄, 6칸씩). 이번 판은 그림을 눌러서 이름을 직접 고를 수 있다."""
        if not names:
            return
        box = tk.Frame(self.inner, bg=PANEL, highlightthickness=1, highlightbackground=EDGE)
        box.pack(fill="x", pady=(0, 6))
        head = "편성 인격" + (" (그림을 누르면 이름을 고쳐요)" if self.which == 0 else "")
        tk.Label(box, text=head, bg=PANEL, fg=GOLD, anchor="w").pack(fill="x", padx=8, pady=(6, 2))
        self._party_imgs = []
        pnames = (pnames or []) + [""] * 12
        size = max(40, round(54 * self.scale))
        grid = tk.Frame(box, bg=PANEL)
        grid.pack(anchor="w", padx=8, pady=(0, 6))
        for i, n in enumerate(names[:12]):
            try:
                im = Image.open(self.routes.party_dir / n).convert("RGB")
                im.thumbnail((size, size))
                ph = ImageTk.PhotoImage(im)
            except Exception:  # noqa: BLE001
                continue
            self._party_imgs.append(ph)
            cell = tk.Frame(grid, bg=PANEL)
            cell.grid(row=i // 6, column=i % 6, padx=2, pady=2, sticky="n")
            lb = tk.Label(cell, image=ph, bg=PANEL, bd=0, cursor="hand2" if self.which == 0 else "")
            lb.pack()
            nm = tk.Label(cell, text=pnames[i] or "", bg=PANEL, fg=TEXT if pnames[i] else MUTED, wraplength=size + 14,
                          justify="center", font=("Malgun Gothic", 7))
            nm.pack()
            if self.which == 0:
                lb.bind("<Button-1>", lambda e, i=i: self._pick_identity(i, e))

    def _pick_identity(self, slot: int, event) -> None:
        from . import identitynames as IN

        m = tk.Menu(self.view, tearoff=0, bg=PANEL, fg=TEXT, activebackground=GOLD, activeforeground="#101010")
        m.add_command(label="(모름)", command=lambda: self._set_identity(slot, ""))
        for o in IN.options(slot):
            m.add_command(label=o, command=lambda o=o: self._set_identity(slot, o))
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()

    def _set_identity(self, slot: int, name: str) -> None:
        cur = list(self.routes.party_names) + [""] * 12
        cur[slot] = name
        self.routes.set_party_names(cur[:12])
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
        name = ref.name if ref else ("-" if floor else "시작 기프트 관측")
        tk.Label(f, text=name, bg=bg, fg=TEXT if ref or not floor else MUTED, anchor="w").grid(row=0, column=1, sticky="ew", pady=(5, 0))
        extra = []
        if floor:
            extra.append(fmt_seconds(seconds))
        tk.Label(f, text="  ".join(extra), bg=bg, fg=MUTED).grid(row=0, column=2, padx=8, pady=(5, 0), sticky="e")
        if blessing:
            tk.Label(f, text=f"가호 · {blessing}", bg=bg, fg=GOLD, anchor="w").grid(row=1, column=0, columnspan=3, sticky="w", padx=8)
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
        time_var = tk.StringVar()
        bless_var = tk.StringVar()
        names = sorted({p.pack_name for p in self.repo.packs})
        if floor:
            tk.Label(box, text="팩", bg=BG, fg=MUTED).grid(row=row, column=0, sticky="w", padx=8, pady=(8, 0))
            cur = r.current.get(floor)
            pack_var.set(cur.name if cur else "")
            cb = ttk.Combobox(box, textvariable=pack_var, values=["(없음)", *names])
            cb.grid(row=row, column=1, sticky="ew", padx=8, pady=(8, 0))
            row += 1
            tk.Label(box, text="걸린 시간", bg=BG, fg=MUTED).grid(row=row, column=0, sticky="w", padx=8, pady=(6, 0))
            cur_s = r.floor_seconds(0).get(floor)
            time_var.set(fmt_seconds(cur_s) if cur_s is not None else "")
            orig_time = time_var.get()
            tk.Entry(box, textvariable=time_var, bg=PANEL2, fg=TEXT, insertbackground=GOLD, relief="flat", highlightthickness=1,
                     highlightbackground=TAN, highlightcolor=GOLD).grid(row=row, column=1, sticky="ew", padx=8, pady=(6, 0), ipady=3)
            row += 1
            tk.Label(box, text="가호", bg=BG, fg=MUTED).grid(row=row, column=0, sticky="w", padx=8, pady=(6, 0))
            bless_var.set(r.blessings.get(floor, ""))
            tk.Entry(box, textvariable=bless_var, bg=PANEL2, fg=TEXT, insertbackground=GOLD, relief="flat", highlightthickness=1,
                     highlightbackground=TAN, highlightcolor=GOLD).grid(row=row, column=1, sticky="ew", padx=8, pady=(6, 0), ipady=3)
            row += 1
        # 먹은 기프트
        draft: List[str] = list(r.gifts.get(floor, []))
        tk.Label(box, text="먹은 기프트 (눌러서 빼기)", bg=BG, fg=MUTED).grid(row=row, column=0, columnspan=2, sticky="w", padx=8, pady=(8, 0))
        row += 1
        strip = tk.Frame(box, bg=BG)
        strip.grid(row=row, column=0, columnspan=2, sticky="w", padx=8)
        row += 1
        unk_frame = tk.Frame(box, bg=BG)
        search_var = tk.StringVar()
        results = tk.Listbox(box, height=5, bg=PANEL, fg=TEXT, selectbackground=GOLD, selectforeground="#101010",
                             activestyle="none", relief="flat", highlightthickness=1, highlightbackground=EDGE, exportselection=False)
        match_ids: List[str] = []

        def redraw_strip() -> None:
            for w in strip.winfo_children():
                w.destroy()
            self._strip(strip, draft, BG, on_click=remove)
            for w in unk_frame.winfo_children():
                w.destroy()
            unk = [g for g in r.unknown if g not in draft]
            if unk:
                tk.Label(unk_frame, text="층 미상 기프트 (눌러서 이 층에 넣기)", bg=BG, fg=MUTED).pack(anchor="w")
                u = tk.Frame(unk_frame, bg=BG)
                u.pack(anchor="w")
                self._strip(u, unk, BG, on_click=add)

        def remove(gid: str) -> None:
            if gid in draft:
                draft.remove(gid)
            redraw_strip()

        def add(gid: str) -> None:
            if gid not in draft and len(draft) < 40:
                draft.append(gid)
            redraw_strip()

        def search(*_a) -> None:
            q = "".join(search_var.get().split()).lower()
            results.delete(0, "end")
            match_ids.clear()
            if not q:
                return
            for gid, g in self.gifts.items():
                nm = "".join(g.name.split()).lower()
                if q in nm and gid not in draft:
                    match_ids.append(gid)
                    results.insert("end", g.name)
                    if len(match_ids) >= 30:
                        break

        def pick(_e=None) -> None:
            sel = results.curselection()
            if sel:
                add(match_ids[sel[0]])
                search()

        unk_frame.grid(row=row, column=0, columnspan=2, sticky="w", padx=8, pady=(4, 0))
        row += 1
        tk.Label(box, text="기프트 이름으로 찾아서 넣기", bg=BG, fg=MUTED).grid(row=row, column=0, columnspan=2, sticky="w", padx=8, pady=(6, 0))
        row += 1
        ent = tk.Entry(box, textvariable=search_var, bg=PANEL2, fg=TEXT, insertbackground=GOLD, relief="flat", highlightthickness=1,
                       highlightbackground=TAN, highlightcolor=GOLD)
        ent.grid(row=row, column=0, columnspan=2, sticky="ew", padx=8, ipady=3)
        search_var.trace_add("write", search)
        row += 1
        results.grid(row=row, column=0, columnspan=2, sticky="ew", padx=8, pady=(4, 0))
        results.bind("<Double-Button-1>", pick)
        results.bind("<Return>", pick)
        row += 1
        redraw_strip()

        note = tk.StringVar()

        def commit() -> None:
            if floor:
                try:
                    secs = parse_seconds(time_var.get())
                except ValueError:
                    note.set("시간은 1:23 처럼 분:초로 적어 주세요")
                    return
                name = pack_var.get().strip()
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
                r.set_blessing(floor, bless_var.get()[:MAX_BLESSING])
                if time_var.get().strip() != orig_time:  # 시간 칸을 건드렸을 때만 반영
                    r.set_floor_seconds(floor, secs)
                    if secs is not None and r.floor_seconds(0).get(floor) is None:
                        self.msg.set("지금 진행 중인 층의 시간은 아직 고칠 수 없어요 (다음 층이 시작되면 가능해요)")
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
