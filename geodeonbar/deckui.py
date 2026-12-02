"""덱 메모 화면: 덱 목록(최대 15개) + 1~4층 칸 + 5층 이후 묶음 + 공유 코드 복사/붙여넣기."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Dict, List, Optional

from PIL import Image, ImageTk

from . import decks as D
from .decks import DeckError, DeckStore
from .sharecode import PackList, PackRef, ShareCodeError
from .theme import BG, EDGE, GOLD, HOVER, MUTED, PANEL, PANEL2, RED, TAN, TEXT, LimButton, section


def floors_text(floors: List[int]) -> str:
    """[4,5,6,7] -> '4~7층', [1,3] -> '1·3층'"""
    fs = sorted(set(floors))
    if not fs:
        return ""
    runs, start, prev = [], fs[0], fs[0]
    for f in fs[1:]:
        if f == prev + 1:
            prev = f
            continue
        runs.append((start, prev))
        start = prev = f
    runs.append((start, prev))
    return "·".join(str(a) if a == b else f"{a}~{b}" for a, b in runs) + "층"


class IconCache:
    def __init__(self, repo, size: int):
        self.repo, self.size = repo, size
        self._c: Dict[str, Optional[ImageTk.PhotoImage]] = {}

    def get(self, gift) -> Optional[ImageTk.PhotoImage]:
        if gift.id in self._c:
            return self._c[gift.id]
        photo = None
        try:
            img = self.repo.load_gift_icon(gift)
            if img is not None:
                im = img.convert("RGBA")
                im.thumbnail((self.size, self.size))
                photo = ImageTk.PhotoImage(im)
        except Exception:  # noqa: BLE001
            photo = None
        self._c[gift.id] = photo
        return photo


def _bind_all(widget, seq: str, fn) -> None:
    widget.bind(seq, fn)
    for c in widget.winfo_children():
        _bind_all(c, seq, fn)


class PackPicker:
    """팩 고르는 창. 카드(팩 이름 + 대표 에깊 아이콘)를 눌러 고른다.

    multi=False: 누르면 바로 선택하고 닫힘 (1~4층 칸).  multi=True: 여러 개 체크 후 '선택 완료' (5층 이후).
    """

    def __init__(self, owner: tk.Misc, title: str, packs: list, selected_ids: set, multi: bool,
                 icons: IconCache, scale: float, on_done: Callable[[list], None], hint: str = ""):
        self.packs, self.multi, self.icons, self.on_done = packs, multi, icons, on_done
        self.selected: List[str] = [p.pack_id for p in packs if p.pack_id in selected_ids]
        self.cards: Dict[str, tk.Frame] = {}
        w = tk.Toplevel(owner)
        self.win = w
        w.title(title)
        w.configure(bg=BG)
        w.transient(owner)
        sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
        w.geometry(f"{min(round(620 * scale), sw - 80)}x{min(round(620 * scale), sh - 120)}")
        w.minsize(round(380 * scale), round(300 * scale))

        head = ttk.Frame(w, padding=(12, 10, 12, 4))
        head.pack(fill="x")
        ttk.Label(head, text=title, style="Section.TLabel").pack(anchor="w")
        if hint:
            ttk.Label(head, text=hint, style="Muted.TLabel", wraplength=round(560 * scale), justify="left").pack(anchor="w")
        self.count_var = tk.StringVar()
        if multi:
            ttk.Label(head, textvariable=self.count_var, style="Muted.TLabel").pack(anchor="w", pady=(2, 0))

        body = ttk.Frame(w)
        body.pack(fill="both", expand=True, padx=(12, 0))
        self.canvas = tk.Canvas(body, bg=BG, highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(body, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=BG)
        self._win_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win_id, width=e.width))
        w.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))

        self.cols = 2
        for c in range(self.cols):
            self.inner.columnconfigure(c, weight=1, uniform="card")
        if not packs:
            tk.Label(self.inner, text="고를 수 있는 팩이 없어요", bg=BG, fg=MUTED).grid(row=0, column=0, pady=20)
        for k, p in enumerate(packs):
            card = self._make_card(p, scale)
            card.grid(row=k // self.cols, column=k % self.cols, sticky="nsew", padx=(0, 8), pady=(0, 8))
            self.cards[p.pack_id] = card
        self._refresh_cards()

        foot = ttk.Frame(w, padding=(12, 6, 12, 10))
        foot.pack(fill="x")
        if multi:
            LimButton(foot, "선택 완료", self._finish, accent=True).pack(side="right", padx=(6, 0))
        LimButton(foot, "닫기", w.destroy).pack(side="right")

    def _make_card(self, pack, scale: float) -> tk.Frame:
        f = tk.Frame(self.inner, bg=PANEL2, highlightthickness=1, highlightbackground=TAN, cursor="hand2")
        tk.Label(f, text=pack.pack_name, bg=PANEL2, fg=TEXT, anchor="w", justify="left",
                 wraplength=round(230 * scale)).pack(fill="x", padx=8, pady=(6, 2))
        row = tk.Frame(f, bg=PANEL2)
        row.pack(fill="x", padx=8)
        for g in pack.gifts[:3]:
            ph = self.icons.get(g)
            if ph is not None:
                lb = tk.Label(row, image=ph, bg=PANEL2)
                lb.image = ph  # type: ignore[attr-defined]
                lb.pack(side="left", padx=(0, 4))
        tk.Label(f, text=floors_text(pack.floors), bg=PANEL2, fg=MUTED, anchor="w").pack(fill="x", padx=8, pady=(2, 6))
        _bind_all(f, "<Button-1>", lambda _e, p=pack: self._click(p))
        return f

    def _click(self, pack) -> None:
        if not self.multi:
            self.win.destroy()
            self.on_done([pack])
            return
        if pack.pack_id in self.selected:
            self.selected.remove(pack.pack_id)
        else:
            self.selected.append(pack.pack_id)
        self._refresh_cards()

    def _refresh_cards(self) -> None:
        for pid, card in self.cards.items():
            on = pid in self.selected
            card.configure(highlightbackground=GOLD if on else TAN, highlightthickness=2 if on else 1)
            bg = HOVER if on else PANEL2
            card.configure(bg=bg)
            for c in card.winfo_children():
                c.configure(bg=bg)
                for cc in c.winfo_children():
                    cc.configure(bg=bg)
        self.count_var.set(f"{len(self.selected)}개 선택됨")

    def _finish(self) -> None:
        chosen = [p for p in self.packs if p.pack_id in self.selected]  # packs.json 순서 (순서 무관 묶음이라 상관없음)
        self.win.destroy()
        self.on_done(chosen)


class DeckWindow:
    def __init__(self, parent: tk.Tk, repo, store: DeckStore, scale: float,
                 on_close: Optional[Callable[[], None]] = None):
        self.parent, self.repo, self.store, self.scale = parent, repo, store, scale
        self.on_close = on_close
        self.icons = IconCache(repo, max(20, round(28 * scale)))
        self._slot_icons: List[ImageTk.PhotoImage] = []

        w = tk.Toplevel(parent)
        self.win = w
        w.title("덱 메모")
        w.configure(bg=BG)
        w.protocol("WM_DELETE_WINDOW", self.close)
        w.resizable(False, False)

        root = ttk.Frame(w, padding=12)
        root.grid(sticky="nsew")

        # ---- 왼쪽: 덱 목록 ----
        left = ttk.Frame(root)
        left.grid(row=0, column=0, sticky="ns", padx=(0, 14))
        section(left, "내 덱", row=0, columnspan=1, pady=(0, 4))
        self.listbox = tk.Listbox(
            left, height=10, width=max(16, round(16 * scale * 0.8)), bg=PANEL, fg=TEXT, selectbackground=GOLD,
            selectforeground="#101010", activestyle="none", relief="flat", highlightthickness=1,
            highlightbackground=EDGE, highlightcolor=GOLD, exportselection=False, bd=0,
        )
        self.listbox.grid(row=1, column=0, sticky="ns")
        self.listbox.bind("<<ListboxSelect>>", self._on_select)
        self.count_var = tk.StringVar()
        ttk.Label(left, textvariable=self.count_var, style="Muted.TLabel").grid(row=2, column=0, sticky="w", pady=(4, 6))
        bf = ttk.Frame(left)
        bf.grid(row=3, column=0, sticky="ew")
        bf.columnconfigure(0, weight=1)
        LimButton(bf, "새 덱", self._new).grid(row=0, column=0, sticky="ew", pady=2)
        LimButton(bf, "복제", self._dup).grid(row=1, column=0, sticky="ew", pady=2)
        LimButton(bf, "삭제", self._delete).grid(row=2, column=0, sticky="ew", pady=2)

        # ---- 오른쪽: 편집 ----
        right = ttk.Frame(root)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        section(right, "덱 이름", row=0, columnspan=1, pady=(0, 4))
        self.name_var = tk.StringVar()
        self.name_entry = tk.Entry(
            right, textvariable=self.name_var, bg=PANEL2, fg=TEXT, insertbackground=GOLD, relief="flat",
            highlightthickness=1, highlightbackground=TAN, highlightcolor=GOLD,
        )
        self.name_entry.grid(row=1, column=0, sticky="ew", ipady=4)
        self.name_entry.bind("<Return>", lambda _e: self._commit_name())
        self.name_entry.bind("<FocusOut>", lambda _e: self._commit_name())

        section(right, "1~4층 (순서가 중요해요)", row=2, columnspan=1)
        self.slot_btns: List[LimButton] = []
        self.clear_btns: List[LimButton] = []
        sf = ttk.Frame(right)
        sf.grid(row=3, column=0, sticky="ew")
        sf.columnconfigure(0, weight=1)
        for i in range(D.ORDERED):
            b = LimButton(sf, "", lambda i=i: self._pick_slot(i))
            b.configure(anchor="w", compound="left")
            b.grid(row=i, column=0, sticky="ew", pady=2)
            c = LimButton(sf, "비우기", lambda i=i: self._clear_slot(i))
            c.grid(row=i, column=1, sticky="ns", padx=(6, 0), pady=2)
            self.slot_btns.append(b)
            self.clear_btns.append(c)

        section(right, "5층 이후 (순서 없음)", row=4, columnspan=1)
        self.pool_var = tk.StringVar()
        self.pool_label = ttk.Label(right, textvariable=self.pool_var, justify="left", wraplength=round(360 * scale))
        self.pool_label.grid(row=5, column=0, sticky="w")
        self.pool_btn = LimButton(right, "5층 이후 팩 고르기", self._pick_pool)
        self.pool_btn.grid(row=6, column=0, sticky="ew", pady=(6, 0))

        section(right, "공유 코드", row=7, columnspan=1)
        cf = ttk.Frame(right)
        cf.grid(row=8, column=0, sticky="ew")
        cf.columnconfigure(0, weight=1, uniform="c")
        cf.columnconfigure(1, weight=1, uniform="c")
        LimButton(cf, "코드 복사", self._copy, accent=True).grid(row=0, column=0, sticky="ew", padx=(0, 3))
        LimButton(cf, "코드 붙여넣기", self._paste, accent=True).grid(row=0, column=1, sticky="ew", padx=(3, 0))

        self.msg_var = tk.StringVar()
        self.msg_label = ttk.Label(root, textvariable=self.msg_var, style="Muted.TLabel", wraplength=round(560 * scale), justify="left")
        self.msg_label.grid(row=1, column=0, columnspan=2, sticky="w", pady=(10, 0))

        self.refresh()
        w.update_idletasks()
        # 메인 창 옆에 띄운다
        try:
            w.geometry(f"+{parent.winfo_rootx() + 40}+{parent.winfo_rooty() + 40}")
        except tk.TclError:
            pass

    # ---------- 공통 ----------
    def alive(self) -> bool:
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def focus(self) -> None:
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()

    def close(self) -> None:
        self._commit_name()
        self.win.destroy()
        if self.on_close:
            self.on_close()

    def say(self, text: str, error: bool = False) -> None:
        self.msg_var.set(text)
        self.msg_label.configure(foreground=RED if error else MUTED)

    @property
    def idx(self) -> Optional[int]:
        return self.store.selected if self.store.decks else None

    @property
    def deck(self) -> Optional[PackList]:
        return self.store.decks[self.store.selected] if self.store.decks else None

    def _pack(self, ref: PackRef):
        return self.repo.get_pack_by_id(ref.id)

    def _label(self, ref: PackRef) -> str:
        p = self._pack(ref)
        return p.pack_name if p else f"{ref.name or ref.id} (내 데이터에 없음)"

    # ---------- 화면 갱신 ----------
    def refresh(self) -> None:
        s = self.store
        self.listbox.delete(0, "end")
        for k, d in enumerate(s.decks):
            self.listbox.insert("end", f"{k + 1}. {d.name}  ({len(d.packs)})")
        if s.decks:
            self.listbox.selection_set(s.selected)
            self.listbox.see(s.selected)
        self.count_var.set(f"{len(s.decks)} / {D.MAX_DECKS}")

        d = self.deck
        editing = d is not None
        self.name_entry.configure(state="normal" if editing else "disabled")
        self.name_var.set(d.name if d else "")
        self._slot_icons = []
        n = D.filled_slots(d) if d else 0
        for i in range(D.ORDERED):
            b, c = self.slot_btns[i], self.clear_btns[i]
            ref = d.packs[i] if d and i < len(d.packs) else None
            if ref is not None:
                p = self._pack(ref)
                b.configure(text=f" {i + 1}층   {self._label(ref)}", state="normal", fg=TEXT)
                img = self.icons.get(p.gifts[0]) if p and p.gifts else None
                if img is not None:
                    self._slot_icons.append(img)
                b.configure(image=img or "")
            elif editing and i == n:
                b.configure(text=f" {i + 1}층   + 팩 고르기", state="normal", fg=GOLD, image="")
            else:
                b.configure(text=f" {i + 1}층   (앞 층을 먼저 고르세요)" if editing else f" {i + 1}층", state="disabled", fg=MUTED, image="")
            can_clear = bool(d) and ref is not None and i == n - 1 and len(d.packs) <= D.ORDERED
            c.configure(state="normal" if can_clear else "disabled", fg=TEXT if can_clear else MUTED)
        pl = D.pool(d) if d else []
        self.pool_var.set(", ".join(self._label(r) for r in pl) if pl else ("아직 고른 팩이 없어요" if editing else ""))
        ok = editing and n >= D.ORDERED
        self.pool_btn.configure(
            state="normal" if ok else "disabled", fg=TEXT if ok else MUTED,
            text=f"5층 이후 팩 고르기 ({len(pl)}개)" if ok else "5층 이후 팩 고르기 (1~4층을 먼저 채우세요)",
        )
        self.win.update_idletasks()

    # ---------- 덱 목록 동작 ----------
    def _commit_name(self) -> None:
        if self.idx is not None and self.name_entry.winfo_exists() and self.name_entry.cget("state") == "normal":
            new = self.name_var.get().strip()
            if new and new != self.deck.name:
                self.store.rename(self.idx, new)
                self.refresh()

    def _on_select(self, _e=None) -> None:
        sel = self.listbox.curselection()
        if sel and sel[0] != self.store.selected:
            self._commit_name()
            self.store.selected = sel[0]
            self.store.save()
            self.refresh()
            self.say("")

    def _guard(self, fn) -> None:
        try:
            fn()
        except DeckError as e:
            self.say(str(e), error=True)

    def _new(self) -> None:
        self._commit_name()

        def go():
            self.store.add()
            self.refresh()
            self.say("새 덱을 만들었어요. 1층부터 팩을 골라 주세요.")
            self.name_entry.focus_set()
            self.name_entry.selection_range(0, "end")

        self._guard(go)

    def _dup(self) -> None:
        if self.idx is None:
            return
        self._commit_name()

        def go():
            self.store.duplicate(self.idx)
            self.refresh()
            self.say("덱을 복제했어요.")

        self._guard(go)

    def _delete(self) -> None:
        if self.idx is None:
            return
        from tkinter import messagebox

        name = self.deck.name
        if messagebox.askyesno("덱 삭제", f"'{name}' 덱을 지울까요?\n(되돌릴 수 없어요)", parent=self.win):
            self.store.delete(self.idx)
            self.refresh()
            self.say(f"'{name}' 덱을 지웠어요.")

    # ---------- 팩 고르기 ----------
    def _pick_slot(self, i: int) -> None:
        d = self.deck
        if d is None:
            return
        floor = i + 1
        used = {r.id for k, r in enumerate(d.packs) if k != i}
        cands = [p for p in self.repo.packs if floor in p.floors and p.pack_id not in used]
        cur = {d.packs[i].id} if i < len(d.packs) else set()

        def done(chosen):
            if chosen:
                self._guard(lambda: (D.set_slot(d, i, D.ref_of(chosen[0])), self.store.save(), self.refresh(), self.say(f"{floor}층: {chosen[0].pack_name}")))

        hint = "이 층에 나올 수 있는 팩만 보여요." if cands else "이 층에 나올 수 있는 팩이 데이터에 없어요."
        PackPicker(self.win, f"{floor}층 팩 고르기", cands, cur, False, self.icons, self.scale, done, hint)

    def _clear_slot(self, i: int) -> None:
        d = self.deck
        if d is None:
            return
        self._guard(lambda: (D.clear_slot(d, i), self.store.save(), self.refresh(), self.say(f"{i + 1}층을 비웠어요.")))

    def _pick_pool(self) -> None:
        d = self.deck
        if d is None:
            return
        head = {r.id for r in d.packs[: D.ORDERED]}
        cands = [p for p in self.repo.packs if any(f >= D.ORDERED + 1 for f in p.floors) and p.pack_id not in head]
        cur = {r.id for r in D.pool(d)}
        # 내 데이터에 없는 팩(가져온 것)은 그대로 유지한다
        unknown = [r for r in D.pool(d) if self._pack(r) is None]

        def done(chosen):
            refs = [D.ref_of(p) for p in chosen] + unknown
            self._guard(lambda: (D.set_pool(d, refs), self.store.save(), self.refresh(), self.say(f"5층 이후 팩 {len(refs)}개를 골랐어요.")))

        PackPicker(self.win, "5층 이후 팩 고르기", cands, cur, True, self.icons, self.scale, done,
                   "5층부터는 순서가 상관없어요. 먹을 팩을 모두 체크하세요.")

    # ---------- 공유 코드 ----------
    def _copy(self) -> None:
        if self.idx is None:
            self.say("덱을 먼저 만들어 주세요.", error=True)
            return
        self._commit_name()

        def go():
            code = self.store.export_code(self.idx)
            self.win.clipboard_clear()
            self.win.clipboard_append(code)
            self.win.update()
            self.say(f"코드를 복사했어요 ({len(code)}자). 채팅창에 붙여넣어 공유하세요.")

        self._guard(go)

    def _paste(self) -> None:
        try:
            raw = self.win.clipboard_get()
        except tk.TclError:
            self.say("클립보드가 비어 있어요. 코드를 복사한 뒤 눌러 주세요.", error=True)
            return
        self._commit_name()
        try:
            idx = self.store.import_code(raw, self.repo)
        except ShareCodeError as e:
            self.say(D.describe_share_error(e), error=True)
            return
        except DeckError as e:
            self.say(str(e), error=True)
            return
        self.refresh()
        missing = [r for r in self.store.decks[idx].packs if self.repo.get_pack_by_id(r.id) is None]
        extra = f" (내 데이터에 없는 팩 {len(missing)}개는 '데이터 업데이트' 후 연결될 수 있어요)" if missing else ""
        self.say(f"'{self.store.decks[idx].name}' 덱을 가져왔어요.{extra}")
