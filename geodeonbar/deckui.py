"""덱 메모 화면: 덱 목록(최대 15개) + 1~4층 칸 + 5~10층 / 11층 이후 묶음 + 공유 코드 복사/붙여넣기."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Dict, List, Optional

from PIL import Image, ImageTk

from . import decks as D, imecomp, keywordicons, packsearch
from .decks import DeckError, DeckStore
from .sharecode import PackList, PackRef, ShareCodeError
from .skillui import SkillTargetDialog
from .skilltargets import COUNT as SKILL_SINNERS
from .widgets import fit_wrap
from . import screenfit
from .theme import VScroll, SlotButton, BG, EDGE, GOLD, HOVER, MUTED, PANEL, PANEL2, RED, TAN, TEXT, LimButton, section, LINE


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
                im = keywordicons.with_badge(im, gift.id, gift.name)  # 키워드 기프트면 우측 하단(게임과 같은 자리)에 키워드 표시
                photo = ImageTk.PhotoImage(im)
        except Exception:  # noqa: BLE001
            photo = None
        if photo is not None or gift.icon:  # 그림 없는 일반 기프트는 기억하지 않는다 (나중에 저장되면 바로 보이게)
            self._c[gift.id] = photo
        return photo


class CoverCache:
    """팩 표지(세로로 긴 카드 그림)를 일정한 높이로 줄여서 들고 있는다."""

    def __init__(self, repo, height: int):
        self.repo, self.height = repo, height
        self._c: Dict[str, Optional[ImageTk.PhotoImage]] = {}

    def get(self, pack) -> Optional[ImageTk.PhotoImage]:
        if pack.pack_id in self._c:
            return self._c[pack.pack_id]
        photo = None
        try:
            img = self.repo.load_pack_cover(pack)
            if img is not None:
                w = max(1, round(img.width * self.height / img.height))
                photo = ImageTk.PhotoImage(img.resize((w, self.height), Image.LANCZOS))
        except Exception:  # noqa: BLE001
            photo = None
        self._c[pack.pack_id] = photo
        return photo


def _paint(widget, bg: str) -> None:
    try:
        widget.configure(bg=bg)
    except tk.TclError:
        pass
    for c in widget.winfo_children():
        _paint(c, bg)


def _bind_all(widget, seq: str, fn) -> None:
    widget.bind(seq, fn)
    for c in widget.winfo_children():
        _bind_all(c, seq, fn)


class PackPicker:
    """팩 고르는 서랍. 카드(팩 이름 + 대표 에깊 아이콘)를 눌러 고른다. 덱 메모 창 옆으로 열린다.

    multi=False: 누르면 바로 선택하고 닫힘 (1~4층 칸).  multi=True: 여러 개 체크 후 '선택 완료' (5층 이후).
    limit: 한 번에 고를 수 있는 최대 개수 (multi 일 때). 꽉 차면 나머지 카드는 잠기고 limit_text 를 알려준다.
    """

    def __init__(self, parent: tk.Misc, title: str, packs: list, selected_ids: set, multi: bool,
                 icons: IconCache, covers: CoverCache, scale: float, on_done: Callable[[list], None], hint: str = "",
                 limit: Optional[int] = None, limit_text: str = "", on_close: Optional[Callable[[], None]] = None):
        self.packs, self.multi, self.icons, self.covers, self.on_done = packs, multi, icons, covers, on_done
        self.on_close = on_close or (lambda: None)
        self.limit, self.limit_text = limit, limit_text
        self.selected: List[str] = [p.pack_id for p in packs if p.pack_id in selected_ids]
        self.cards: Dict[str, tk.Frame] = {}
        self.frame = f = tk.Frame(parent, bg=BG, highlightthickness=1, highlightbackground=TAN)

        head = ttk.Frame(f, padding=(12, 10, 12, 4))
        head.pack(fill="x")
        ttk.Label(head, text=title, style="Section.TLabel").pack(anchor="w")
        if hint:
            ttk.Label(head, text=hint, style="Muted.TLabel", wraplength=round(400 * scale), justify="left").pack(anchor="w")
        self.count_var = tk.StringVar()
        if multi:
            ttk.Label(head, textvariable=self.count_var, style="Muted.TLabel").pack(anchor="w", pady=(2, 0))
        self.notice_var = tk.StringVar()
        ttk.Label(head, textvariable=self.notice_var, foreground=RED, wraplength=round(400 * scale), justify="left").pack(anchor="w")

        sf = ttk.Frame(f, padding=(12, 0, 12, 6))
        sf.pack(fill="x")
        self.q = tk.StringVar()
        self.entry = tk.Entry(sf, textvariable=self.q, bg=PANEL2, fg=TEXT, insertbackground=GOLD, relief="flat",
                              highlightthickness=1, highlightbackground=TAN, highlightcolor=GOLD)
        self.entry.pack(fill="x", ipady=4)
        self.find_var = tk.StringVar(value="팩 이름 검색 (예: 정기, 워살, ㅅㅅㅅ, 5)")
        ttk.Label(sf, textvariable=self.find_var, style="Muted.TLabel", wraplength=round(400 * scale), justify="left").pack(anchor="w", pady=(3, 0))
        self._comp = ""
        self._ime_job = None
        self.q.trace_add("write", lambda *_a: self._filter())

        foot = ttk.Frame(f, padding=(12, 6, 12, 10))
        foot.pack(side="bottom", fill="x")
        if multi:
            LimButton(foot, "선택 완료", self._finish, accent=True).pack(side="right", padx=(6, 0))
        LimButton(foot, "닫기", self.on_close).pack(side="right")

        body = ttk.Frame(f)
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

        self.cols = 2
        for c in range(self.cols):
            self.inner.columnconfigure(c, weight=1, uniform="card")
        if not packs:
            tk.Label(self.inner, text="고를 수 있는 팩이 없어요", bg=BG, fg=MUTED).grid(row=0, column=0, pady=20)
        for k, p in enumerate(packs):
            card = self._make_card(p, scale)
            card.grid(row=k // self.cols, column=k % self.cols, sticky="nsew", padx=(0, 8), pady=(0, 8))
            self.cards[p.pack_id] = card
        _bind_all(f, "<MouseWheel>", lambda e: self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        self._refresh_cards()
        if imecomp.AVAILABLE:
            self._ime_poll()

    def destroy(self) -> None:
        if self._ime_job is not None:
            try:
                self.frame.after_cancel(self._ime_job)
            except tk.TclError:
                pass
            self._ime_job = None
        try:
            self.frame.destroy()
        except tk.TclError:
            pass

    def _query(self) -> str:
        """검색어: 칸의 글자 + 조합 중인 한글 한 글자 (확정 전에도 바로 걸러지게)."""
        return imecomp.merge(self.q.get(), self.entry.index("insert"), self._comp)

    def _ime_poll(self) -> None:
        """한글 조합 중인 글자를 40ms 마다 읽어 검색에 반영한다 (Windows 에서만)."""
        self._ime_job = None
        try:
            if not self.frame.winfo_exists():
                return
            comp = imecomp.composing() if self.frame.focus_get() is self.entry else ""
            if comp != self._comp:
                self._comp = comp
                self._filter()
            self._ime_job = self.frame.after(40, self._ime_poll)
        except tk.TclError:
            self._ime_job = None

    def _filter(self) -> None:
        """검색어에 맞는 카드만 맞는 순서대로 보여 준다. 고른 팩은 검색어와 상관없이 그대로 유지된다."""
        query = self._query()
        shown = packsearch.search(self.packs, query)
        for card in self.cards.values():
            card.grid_forget()
        for k, p in enumerate(shown):
            self.cards[p.pack_id].grid(row=k // self.cols, column=k % self.cols, sticky="nsew", padx=(0, 8), pady=(0, 8))
        if packsearch.norm(query):
            self.find_var.set(f"검색 결과 {len(shown)}개" if shown else "맞는 팩이 없어요")
        else:
            self.find_var.set("팩 이름 검색 (예: 정기, 워살, ㅅㅅㅅ, 5)")
        self.canvas.yview_moveto(0)

    def _make_card(self, pack, scale: float) -> tk.Frame:
        f = tk.Frame(self.inner, bg=PANEL2, highlightthickness=1, highlightbackground=TAN, cursor="hand2")
        cover = self.covers.get(pack)
        if cover is not None:
            lb = tk.Label(f, image=cover, bg=PANEL2, bd=0)
            lb.image = cover  # type: ignore[attr-defined]
            lb.pack(side="left", padx=(6, 0), pady=6)
        info = tk.Frame(f, bg=PANEL2)
        info.pack(side="left", fill="both", expand=True)
        f.name_lb = tk.Label(info, text=pack.pack_name, bg=PANEL2, fg=TEXT, anchor="w", justify="left",
                             wraplength=round(150 * scale))
        f.name_lb.pack(fill="x", padx=8, pady=(6, 2))
        row = tk.Frame(info, bg=PANEL2)
        row.pack(fill="x", padx=8)
        for g in pack.gifts[:3]:
            ph = self.icons.get(g)
            if ph is not None:
                lb = tk.Label(row, image=ph, bg=PANEL2)
                lb.image = ph  # type: ignore[attr-defined]
                lb.pack(side="left", padx=(0, 4))
        f.base_text = floors_text(pack.floors)
        f.floor_lb = tk.Label(info, text=f.base_text, bg=PANEL2, fg=MUTED, anchor="w", justify="left",
                              wraplength=round(150 * scale))
        f.floor_lb.pack(fill="x", padx=8, pady=(2, 6))
        _bind_all(f, "<Button-1>", lambda _e, p=pack: self._click(p))
        return f

    def _reason(self, pid: str) -> Optional[str]:
        """이 팩을 지금 더 고를 수 없는 이유 (고를 수 있으면 None)."""
        if self.multi and self.limit is not None and pid not in self.selected and len(self.selected) >= self.limit:
            return self.limit_text or "더 고를 수 없어요"
        return None

    def _click(self, pack) -> None:
        pid = pack.pack_id
        if not self.multi:
            self.on_close()
            self.on_done([pack])
            return
        self.notice_var.set("")
        if pid in self.selected:
            self.selected.remove(pid)
        else:
            why = self._reason(pid)
            if why:
                self.notice_var.set(why)
                return
            self.selected.append(pid)
        self._refresh_cards()

    def _refresh_cards(self) -> None:
        for pid, card in self.cards.items():
            on = pid in self.selected
            why = self._reason(pid)
            card.configure(highlightbackground=GOLD if on else TAN, highlightthickness=2 if on else 1,
                           cursor="arrow" if why else "hand2")
            _paint(card, HOVER if on else PANEL2)
            card.name_lb.configure(fg=MUTED if why else TEXT)
            base = card.base_text
            card.floor_lb.configure(text=f"{base}  (가득)" if why else base,
                                    fg=RED if why else MUTED)
        self.count_var.set(f"{len(self.selected)}/{self.limit}개 선택됨" if self.limit is not None else f"{len(self.selected)}개 선택됨")

    def _finish(self) -> None:
        chosen = [p for p in self.packs if p.pack_id in self.selected]  # packs.json 순서 (순서 무관 묶음이라 상관없음)
        self.on_close()
        self.on_done(chosen)


class DeckWindow:
    """덱 메모 화면. 새 창이 아니라 메인 창 안에서 모양이 바뀌며 나타난다 ('← 돌아가기'로 되돌아감)."""

    def __init__(self, parent: tk.Tk, controls: tk.Misc, repo, store: DeckStore, scale: float,
                 on_close: Optional[Callable[[], None]] = None):
        self.parent, self.controls, self.repo, self.store, self.scale = parent, controls, repo, store, scale
        self.on_close = on_close
        self.icons = IconCache(repo, max(20, round(28 * scale)))
        self.covers = CoverCache(repo, round(54 * scale))
        self._slot_icons: List[ImageTk.PhotoImage] = []

        w = parent
        self.win = w  # 창 크기·위치는 메인 창을 그대로 쓴다
        controls.grid_remove()
        view = tk.Frame(w, bg=BG)
        self.view = view
        w.columnconfigure(0, weight=1)
        w.rowconfigure(0, weight=1)
        view.grid(row=0, column=0, sticky="nsew")
        view.columnconfigure(1, weight=1)  # 팩 고르는 서랍(왼쪽 칸 0): 평소엔 숨겨 두었다가, 열면 창이 왼쪽으로 늘어나며 보인다
        view.rowconfigure(1, weight=1)

        top = ttk.Frame(view, padding=(12, 10, 12, 0))
        top.grid(row=0, column=0, columnspan=2, sticky="ew")
        LimButton(top, "← 돌아가기", self.close).pack(side="left")
        ttk.Label(top, text="덱 메모 및 공유 코드", style="Section.TLabel").pack(side="left", padx=14)

        root = ttk.Frame(view, padding=12)
        root.grid(row=1, column=1, sticky="nsew")
        self.drawer = tk.Frame(view, bg=BG)
        self._picker: Optional[PackPicker] = None
        self._leaving: Optional[PackPicker] = None  # 닫히는 중인 서랍
        self._shown = False  # 서랍이 (열리는 중이거나) 열려 있음
        self._anim = None
        self._w0 = self._h0 = self._dw = 0
        self._right = self._gy = 0  # 서랍이 열려 있는 동안 창의 오른쪽 끝(고정)과 위쪽 위치
        self._esc = w.bind("<Escape>", lambda _e: self._close_picker(), add="+")

        root.columnconfigure(1, weight=1)  # 글자는 창 너비에 맞춰 줄바꿈된다 (글자 길이에 창이 맞춰지지 않게)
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
        # 편집 칸이 화면보다 길면(1366x768 등) 이 칸만 세로로 스크롤된다. 위 제목줄·아래 안내줄은 그대로 보인다
        self._rscroll = VScroll(root, BG, self._right_max_height)
        self._rscroll.grid(row=0, column=1, sticky="nsew")
        right = self._rscroll.inner
        right.columnconfigure(0, weight=1)
        section(right, "덱 이름", row=0, columnspan=1, pady=(0, 4))
        self.name_var = tk.StringVar()
        self.name_entry = tk.Entry(
            right, textvariable=self.name_var, bg=PANEL2, fg=TEXT, insertbackground=GOLD, relief="flat",
            highlightthickness=1, highlightbackground=TAN, highlightcolor=GOLD,
        )
        self.name_entry.grid(row=1, column=0, sticky="ew", ipady=4)
        self.reco_btn = LimButton(right, "", self._toggle_reco)  # 덱 이름 바로 아래: 코드 작업이 한곳에 모인다
        self.reco_btn.grid(row=2, column=0, sticky="ew", pady=(6, 0))
        self.name_entry.bind("<Return>", lambda _e: self._commit_name())
        self.name_entry.bind("<FocusOut>", lambda _e: self._commit_name())

        section(right, "1~4층 (순서가 중요해요)", row=3, columnspan=1)
        self.slot_btns: List[SlotButton] = []
        self.clear_btns: List[LimButton] = []
        sf = ttk.Frame(right)
        sf.grid(row=4, column=0, sticky="ew")
        sf.columnconfigure(0, weight=1)
        for i in range(D.ORDERED):
            b = SlotButton(sf, lambda i=i: self._pick_slot(i), icon_w=self.icons.size)  # 층 번호 · 팩 이름 · ▾ 가 한 버튼 안에 (어디를 눌러도 팩 고르기)
            b.grid(row=i, column=0, sticky="ew", pady=2)
            c = LimButton(sf, "비우기", lambda i=i: self._clear_slot(i))
            c.grid(row=i, column=1, sticky="ns", padx=(6, 0), pady=2)
            self.slot_btns.append(b)
            self.clear_btns.append(c)

        section(right, "5~10층 (순서 없음)", row=5, columnspan=1)
        self.mid_var = tk.StringVar()
        fit_wrap(ttk.Label(right, textvariable=self.mid_var, justify="left")).grid(row=6, column=0, sticky="ew")
        self.mid_btn = LimButton(right, "5~10층 팩 고르기", self._pick_mid)
        self.mid_btn.grid(row=7, column=0, sticky="ew", pady=(6, 0))

        section(right, "11층 이후 (순서 없음)", row=8, columnspan=1)
        self.late_var = tk.StringVar()
        fit_wrap(ttk.Label(right, textvariable=self.late_var, justify="left")).grid(row=9, column=0, sticky="ew")
        self.late_btn = LimButton(right, "11층 이후 팩 고르기", self._pick_late)
        self.late_btn.grid(row=10, column=0, sticky="ew", pady=(6, 0))

        section(right, "시작 선택 E.G.O 기프트", row=11, columnspan=1)
        self.obs_var = tk.StringVar()
        fit_wrap(ttk.Label(right, textvariable=self.obs_var, justify="left")).grid(row=12, column=0, sticky="ew")
        self.obs_btn = LimButton(right, "시작 기프트 비우기", self._clear_observed)
        self.obs_btn.grid(row=13, column=0, sticky="ew", pady=(6, 0))

        section(right, "거던바 덱 공유 코드", row=14, columnspan=1)
        cf = ttk.Frame(right)
        cf.grid(row=15, column=0, sticky="ew")
        cf.columnconfigure(0, weight=1, uniform="c")
        cf.columnconfigure(1, weight=1, uniform="c")
        LimButton(cf, "덱 공유 코드 복사", self._copy).grid(row=0, column=0, sticky="ew", padx=(0, 3))
        LimButton(cf, "덱 공유 코드 붙여넣기", self._paste).grid(row=0, column=1, sticky="ew", padx=(3, 0))

        # ---- 게임 인격 편성 코드: 비어 있으면 붙여넣기가 주 버튼, 저장되면 복사가 주 버튼 ----
        hf = ttk.Frame(right)
        hf.grid(row=16, column=0, sticky="ew", pady=(14, 4))
        ttk.Label(hf, text="게임 인격 편성 코드", style="Section.TLabel").pack(side="left")
        self.form_clear = LimButton(hf, "비우기", self._form_clear)  # 오른쪽 위에 작게
        self.form_clear.configure(padx=7, pady=1)
        self.form_clear.pack(side="right")
        tk.Frame(hf, bg=LINE, height=1).pack(side="left", fill="x", expand=True, padx=8, pady=(2, 0))
        self.form_var = tk.StringVar()
        self.form_note = fit_wrap(ttk.Label(right, textvariable=self.form_var, justify="left"))
        self.form_note.grid(row=17, column=0, sticky="ew")
        tf = ttk.Frame(right)  # 한 줄: 왼쪽 '인격 N개 구성 보기', 오른쪽 '스킬 목표 설정'
        tf.grid(row=18, column=0, sticky="ew")
        self.form_toggle = ttk.Label(tf, text="", style="Section.TLabel", cursor="hand2")  # 인격 N개 · 구성 보기 ▾
        self.form_toggle.bind("<Button-1>", lambda _e: self._form_toggle())
        self.form_toggle.pack(side="left")
        self.skill_btn = LimButton(tf, "스킬 목표 설정", self._skill_open)
        self.skill_btn.configure(padx=7, pady=1)
        self.skill_btn.pack(side="right")
        self.form_list_var = tk.StringVar()
        self.form_list = fit_wrap(ttk.Label(right, textvariable=self.form_list_var, justify="left", style="Muted.TLabel"))
        self.form_list.grid(row=19, column=0, sticky="ew", pady=(2, 0))
        self._form_open = False
        self._form_idx: Optional[int] = None
        ff = ttk.Frame(right)
        ff.grid(row=20, column=0, sticky="ew", pady=(6, 0))
        ff.columnconfigure(0, weight=1, uniform="f")
        ff.columnconfigure(1, weight=1, uniform="f")
        self.form_copy = LimButton(ff, "편성 코드 복사", self._form_copy, accent=True)
        self.form_paste = LimButton(ff, "편성 코드 붙여넣기", self._form_paste, accent=True)
        self._form_btns = ff

        self.msg_var = tk.StringVar()
        self.msg_label = fit_wrap(ttk.Label(root, textvariable=self.msg_var, style="Muted.TLabel", justify="left"))
        self.msg_label.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 0))

        self.refresh()
        self._top, self._root_pad = top, 24
        self._rscroll.sync()
        self._fit_window()

    def _right_max_height(self) -> int:
        """편집 칸이 쓸 수 있는 최대 높이: 화면 작업 영역 - 제목 막대 - 위 제목줄 - 아래 안내줄 - 여백."""
        try:
            chrome = self._top.winfo_reqheight() + self.msg_label.winfo_reqheight() + 10 + self._root_pad + 12
            return max(160, screenfit.work_area(self.win)[1] - screenfit.TITLE_MARGIN - chrome)
        except (tk.TclError, AttributeError):
            return 400

    def _fit_window(self) -> None:
        """내용에 맞게 창 크기를 다시 잡고, 화면 아래로 삐져나가면 위로 올린다."""
        import re

        w = self.win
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
    def alive(self) -> bool:
        try:
            return bool(self.view.winfo_exists())
        except tk.TclError:
            return False

    def focus(self) -> None:
        pass

    def close(self) -> None:
        """메인 화면으로 돌아간다."""
        self._commit_name()
        # 서랍이 열려(또는 닫히는 중)이면, 돌아간 뒤에도 창이 서랍 때문에 밀린 왼쪽이 아니라 원래 자리(서랍 없을 때의 왼쪽 끝)에 오게 한다
        right = gy = None
        if self._shown:
            try:
                if self._anim is not None:
                    right, gy = self._right, self._gy  # 서랍이 움직이는 중이면 붙잡아 둔 오른쪽 끝이 곧 원래 자리
                else:
                    right, gy = self.win.winfo_x() + self.win.winfo_width(), self.win.winfo_y()  # 열려 있는 동안 창을 옮겼으면 지금 위치 기준
            except tk.TclError:
                right = gy = None
        self._cancel_anim()
        try:
            self.parent.unbind("<Escape>", self._esc)
        except tk.TclError:
            pass
        for pk in (self._picker, self._leaving):
            if pk is not None:
                pk.destroy()
        self._picker = self._leaving = None
        self.view.destroy()
        self.controls.grid()
        self.parent.update_idletasks()
        self.parent.geometry("")
        if right is not None:
            try:
                self.parent.update_idletasks()
                x = max(0, right - self._w0)  # 서랍 없이 덱 메모만 떠 있던 창의 왼쪽 끝 = 원래 거던바 창 자리
                self.parent.geometry(f"+{x}+{gy}")
            except tk.TclError:
                pass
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
            self.listbox.insert("end", f"{'★ ' if s.reco == k else ''}{k + 1}. {d.name}  ({len(d.packs)})")
        if s.decks:
            self.listbox.selection_set(s.selected)
            self.listbox.see(s.selected)
        self.count_var.set(f"{len(s.decks)} / {D.MAX_DECKS}")

        d = self.deck
        editing = d is not None
        if editing and s.reco == s.selected:
            self.reco_btn.configure(text="★ 오버레이 추천 덱 (누르면 해제)", state="normal")
        else:
            self.reco_btn.configure(text="이 덱을 오버레이 추천에 쓰기", state="normal" if editing else "disabled")
        self.name_entry.configure(state="normal" if editing else "disabled")
        self.name_var.set(d.name if d else "")
        self._slot_icons = []
        n = D.filled_slots(d) if d else 0
        for i in range(D.ORDERED):
            b, c = self.slot_btns[i], self.clear_btns[i]
            ref = d.packs[i] if d and i < len(d.packs) else None
            if ref is not None:
                p = self._pack(ref)
                img = self.icons.get(p.gifts[0]) if p and p.gifts else None
                if img is not None:
                    self._slot_icons.append(img)
                b.set(f"{i + 1}층", self._label(ref), img, TEXT, "normal")
            elif editing and i == n:
                b.set(f"{i + 1}층", "+ 팩 고르기", None, GOLD, "normal")
            else:
                b.set(f"{i + 1}층", "(앞 층을 먼저 고르세요)" if editing else "", None, MUTED, "disabled", arrow=False)
            can_clear = bool(d) and ref is not None and i == n - 1 and len(d.packs) <= D.ORDERED
            c.configure(state="normal" if can_clear else "disabled", fg=TEXT if can_clear else MUTED)
        mid = D.mid(d) if d else []
        late = D.late(d) if d else []
        none = "아직 고른 팩이 없어요" if editing else ""
        self.mid_var.set(", ".join(self._label(r) for r in mid) if mid else none)
        self.late_var.set(", ".join(self._label(r) for r in late) if late else none)
        ok = editing and n >= D.ORDERED
        self.mid_btn.configure(
            state="normal" if ok else "disabled", fg=TEXT if ok else MUTED,
            text=f"5~10층 팩 고르기 ({len(mid)}/{D.MID_SLOTS})" if ok else "5~10층 팩 고르기 (1~4층을 먼저 채우세요)",
        )
        ok2 = editing and len(d.packs) >= D.MID_END
        self.late_btn.configure(
            state="normal" if ok2 else "disabled", fg=TEXT if ok2 else MUTED,
            text=f"11층 이후 팩 고르기 ({len(late)}/{D.LATE_SLOTS})" if ok2 else "11층 이후 팩 고르기 (5~10층을 먼저 채우세요)",
        )
        obs = [self._gift_name(g) for g in (d.observed if d else [])]
        self.obs_var.set(", ".join(obs) if obs else ("시작 선택이나 기프트 관측 화면에서 고르면 자동으로 여기에 붙어요" if editing else ""))
        self.obs_btn.configure(state="normal" if obs else "disabled", fg=TEXT if obs else MUTED)
        self._refresh_formation(editing)
        self.win.update_idletasks()

    def _refresh_formation(self, editing: bool) -> None:
        d = self.deck
        saved = bool(editing and d and d.formation)
        names = [n for n in (self.store.formation_names(self.store.selected) if saved else []) if n]
        if self._form_idx != self.store.selected:
            self._form_idx, self._form_open = self.store.selected, False
        for wdg in (self.form_copy, self.form_paste):
            wdg.grid_forget()
        if not editing:
            self.form_var.set("")
        elif not saved:
            self.form_var.set("아직 저장된 편성 코드가 없어요.\n게임에서 복사한 코드를 이 덱에 보관할 수 있어요.")
        else:
            self.form_var.set("" if names else "편성 코드 저장됨")
        if self.form_var.get():
            self.form_note.grid()
        else:
            self.form_note.grid_remove()
        if names:
            self.form_toggle.configure(text=f"인격 {len(names)}개 " + ("접기 ▴" if self._form_open else "구성 보기 ▾"))
            self.form_toggle.pack(side="left")
        else:
            self.form_toggle.pack_forget()
        n_sk = sum(1 for c in (d.skills if (editing and d) else []) if c is not None)
        self.skill_btn.configure(text="스킬 목표 설정" + (f" ({n_sk}명)" if n_sk else ""), state="normal" if editing else "disabled")
        if names and self._form_open:
            self.form_list_var.set("\n".join(", ".join(names[k:k + 6]) for k in range(0, len(names), 6)))
            self.form_list.grid()
        else:
            self.form_list_var.set("")
            self.form_list.grid_remove()
        if saved:
            self.form_copy.grid(row=0, column=0, sticky="ew", padx=(0, 3))
            self.form_paste.grid(row=0, column=1, sticky="ew", padx=(3, 0))
        else:
            self.form_paste.grid(row=0, column=0, columnspan=2, sticky="ew")
        self._style_form_paste(saved)
        self.form_clear.configure(state="normal" if saved else "disabled", fg=TEXT if saved else MUTED)
        self.form_copy.configure(state="normal" if saved else "disabled")
        self.form_paste.configure(state="normal" if editing else "disabled")
        if not editing:
            self._form_btns.grid_remove()
        else:
            self._form_btns.grid()

    def _style_form_paste(self, saved: bool) -> None:
        """저장 전에는 붙여넣기가 주 버튼(accent), 저장 후에는 복사가 주 버튼이고 붙여넣기는 '새 코드 붙여넣기' 보조 버튼."""
        self.form_paste.configure(text="새 코드 붙여넣기" if saved else "편성 코드 붙여넣기")
        self.form_paste.set_accent(not saved)
        self.form_copy.set_accent(saved)

    def _form_toggle(self) -> None:
        self._form_open = not self._form_open
        self.refresh()
        self._rscroll.sync()
        self._fit_window()

    def _gift_name(self, gift_id: str) -> str:
        g = self.repo.get_gift(gift_id)
        return g.name if g is not None else "알 수 없는 기프트"

    def _clear_observed(self) -> None:
        if self.idx is not None:
            self.store.set_observed(self.idx, [])
            self.refresh()
            self.say("시작 기프트를 비웠어요")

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
            self._close_picker()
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
        self._close_picker()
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
        self._close_picker()
        self._commit_name()

        def go():
            self.store.duplicate(self.idx)
            self.refresh()
            self.say("덱을 복제했어요.")

        self._guard(go)

    def _delete(self) -> None:
        if self.idx is None:
            return
        from . import dialogs

        name = self.deck.name
        self._close_picker()
        if dialogs.ask(self.win, "덱 삭제", f"'{name}' 덱을 지울까요?\n(되돌릴 수 없어요)", ok_text="예", cancel_text="아니요", default_ok=False):
            self.store.delete(self.idx)
            self.refresh()
            self.say(f"'{name}' 덱을 지웠어요.")

    # ---------- 팩 고르는 서랍 ----------
    def _cancel_anim(self) -> None:
        if self._anim is not None:
            try:
                self.win.after_cancel(self._anim)
            except tk.TclError:
                pass
            self._anim = None

    def _slide(self, start: int, end: int, finish=None) -> None:
        """창 너비를 start -> end 로 부드럽게 바꾼다 (서랍이 스르륵 열리고 닫히는 느낌)."""
        self._cancel_anim()
        steps = 4
        state = {"t": 0}

        def tick():
            if not self.alive():
                return
            state["t"] += 1
            k = 1 - (1 - state["t"] / steps) ** 3  # ease-out
            nw = round(start + (end - start) * k)
            self.win.geometry(f"{nw}x{self._h0}+{self._right - nw}+{self._gy}")  # 오른쪽 끝을 붙잡고 왼쪽으로 늘어난다
            if state["t"] < steps:
                self._anim = self.win.after(1, tick)
            else:
                self._anim = None
                if finish:
                    finish()

        tick()

    def _open_picker(self, title: str, packs: list, cur: set, multi: bool, on_done, hint: str = "",
                     limit: Optional[int] = None, limit_text: str = "") -> None:
        import re

        w = self.win
        self._cancel_anim()
        replacing = self._shown
        for old in (self._picker, self._leaving):
            if old is not None:
                old.destroy()
        self._picker = self._leaving = None
        if not replacing:
            w.update_idletasks()
            m = re.match(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", w.geometry())
            gw, gh, gx, gy = (int(v) for v in m.groups()) if m else (w.winfo_width(), w.winfo_height(), w.winfo_x(), w.winfo_y())
            self._w0, self._h0 = gw, max(gh, round(430 * self.scale))
            sw = w.winfo_screenwidth()
            self._dw = max(360, min(round(450 * self.scale), sw - self._w0 - 20))
            gx = min(gx, max(0, sw - self._w0 - 10))
            self._right, self._gy = gx + self._w0, gy
            if self._right - self._w0 - self._dw < 0:  # 왼쪽에 자리가 모자라면 창을 오른쪽으로 옮겨 서랍 자리를 낸다
                self._right = self._w0 + self._dw
            w.geometry(f"{self._w0}x{self._h0}+{gx}+{gy}")
            self.drawer.configure(width=self._dw, height=self._h0)
            self.drawer.grid(row=1, column=0, sticky="nsew")
            self._shown = True
        pk = PackPicker(self.drawer, title, packs, cur, multi, self.icons, self.covers, self.scale, on_done, hint,
                        limit=limit, limit_text=limit_text, on_close=self._close_picker)
        pk.frame.place(x=0, y=0, width=self._dw, relheight=1)
        self._picker = pk
        if replacing:
            w.geometry(f"{self._w0 + self._dw}x{self._h0}+{self._right - self._w0 - self._dw}+{self._gy}")
        else:
            self._slide(self._w0, self._w0 + self._dw)

    def _close_picker(self, animate: bool = True) -> None:
        pk = self._picker
        if pk is None:
            return
        self._cancel_anim()
        self._picker = None
        self._leaving = pk

        def fin():
            pk.destroy()
            self._leaving = None
            self._shown = False
            if self.alive():
                self.drawer.grid_remove()
                self.win.geometry("")  # 내용에 맞게 다시 줄인다

        if animate and self.alive():
            try:  # 서랍이 열려 있는 동안 창을 옮겼으면 지금 위치의 오른쪽 끝을 기준으로 닫는다
                self._right, self._gy = self.win.winfo_x() + self.win.winfo_width(), self.win.winfo_y()
            except tk.TclError:
                pass
            self._slide(self.win.winfo_width(), self._w0, fin)
        else:
            fin()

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
        self._open_picker(f"{floor}층 팩 고르기", cands, cur, False, done, hint)

    def _clear_slot(self, i: int) -> None:
        d = self.deck
        if d is None:
            return
        self._guard(lambda: (D.clear_slot(d, i), self.store.save(), self.refresh(), self.say(f"{i + 1}층을 비웠어요.")))

    def _pick_mid(self) -> None:
        d = self.deck
        if d is None:
            return
        taken = {r.id for r in d.packs[: D.ORDERED]} | {r.id for r in D.late(d)}
        cands = [p for p in self.repo.packs if any(D.ORDERED < f <= D.MID_END for f in p.floors) and p.pack_id not in taken]
        cur = {r.id for r in D.mid(d)}
        # 내 데이터에 없는 팩(가져온 것)은 그대로 유지한다
        unknown = [r for r in D.mid(d) if self._pack(r) is None]

        def done(chosen):
            refs = [D.ref_of(p) for p in chosen] + unknown

            def go():
                dropped = D.set_mid(d, refs)
                self.store.save()
                self.refresh()
                extra = f" 6개가 안 차서 11층 이후 팩 {dropped}개는 비웠어요." if dropped else ""
                self.say(f"5~10층 팩 {len(D.mid(d))}개를 골랐어요.{extra}")

            self._guard(go)

        self._open_picker("5~10층 팩 고르기", cands, cur, True, done,
                          "순서는 상관없어요. 6개까지 고를 수 있고, 6개를 채워야 11층 이후 팩을 고를 수 있어요.",
                          D.MID_SLOTS - len(unknown), "5~10층은 6개까지만 담을 수 있어요")

    def _pick_late(self) -> None:
        d = self.deck
        if d is None:
            return
        taken = {r.id for r in d.packs[: D.MID_END]}
        cands = [p for p in self.repo.packs if any(f > D.MID_END for f in p.floors) and p.pack_id not in taken]
        cur = {r.id for r in D.late(d)}
        unknown = [r for r in D.late(d) if self._pack(r) is None]

        def done(chosen):
            refs = [D.ref_of(p) for p in chosen] + unknown
            self._guard(lambda: (D.set_late(d, refs), self.store.save(), self.refresh(),
                                 self.say(f"11층 이후 팩 {len(D.late(d))}개를 골랐어요.")))

        self._open_picker("11층 이후 팩 고르기", cands, cur, True, done,
                          "순서는 상관없어요. 5개까지 고를 수 있어요.",
                          D.LATE_SLOTS - len(unknown), "11층 이후는 5개까지만 담을 수 있어요")

    def _toggle_reco(self) -> None:
        s = self.store
        if not self.deck:
            return
        if s.reco == s.selected:
            s.set_reco(None)
            self.say("추천을 껐어요.")
        else:
            s.set_reco(s.selected)
            self.say("이 덱을 추천 기준으로 사용합니다.\n게임에서 이 덱에 담긴 팩이 뜨면 추천으로 테두리가 나옵니다.")
        self.refresh()

    # ---------- 편성 코드 ----------
    def _form_copy(self) -> None:
        if self.idx is None or not self.deck or not self.deck.formation:
            self.say("이 덱에 보관한 편성 코드가 없어요.", error=True)
            return
        self.win.clipboard_clear()
        self.win.clipboard_append(self.deck.formation)
        self.win.update()
        self.say("편성 코드를 복사했어요. 게임 편성 화면에서 붙여넣으면 됩니다.")

    def _form_paste(self) -> None:
        if self.idx is None:
            self.say("덱을 먼저 만들어 주세요.", error=True)
            return
        try:
            raw = self.win.clipboard_get()
        except tk.TclError:
            self.say("클립보드가 비어 있어요. 게임에서 편성 코드를 복사한 뒤 눌러 주세요.", error=True)
            return
        self._close_picker()

        def go():
            self.store.set_formation(self.idx, raw)
            self.refresh()
            names = self.store.formation_names(self.idx)
            unk = sum(1 for n in names if n.startswith("인격 #"))
            extra = f"\n(이름을 모르는 인격 {unk}개는 번호로 보여요. 코드는 그대로 보관됩니다)" if unk else ""
            self.say("편성 코드를 이 덱에 보관했어요." + extra)

        self._guard(go)

    def _skill_open(self) -> None:
        """수감자별 1·2·3스킬 목표 개수 창. 목표는 수감자 번호에 붙어서, 편성 코드를 새로 붙여도 다른 수감자로 옮겨 가지 않는다."""
        if self.idx is None or not self.deck:
            self.say("덱을 먼저 만들어 주세요.", error=True)
            return
        old = getattr(self, "_skill_win", None)
        if old is not None and old.win.winfo_exists():
            from . import dialogs

            dialogs.bring_front(old.win)
            return
        idx = self.idx
        persona = (self.store.formation_names(idx) + [""] * SKILL_SINNERS)[:SKILL_SINNERS]
        cur = self.store.skills(idx)
        rows = [i for i in range(SKILL_SINNERS) if persona[i] or (i < len(cur) and cur[i] is not None)] if any(persona) else list(range(SKILL_SINNERS))

        def save(skills) -> None:
            self.store.set_skills(idx, skills)
            self.refresh()
            n = sum(1 for c in self.store.skills(idx) if c is not None)
            self.say(f"스킬 목표를 저장했어요 ({n}명)." + (" 이 덱이 추천 기준이면 상점에서 보여요." if self.store.reco == idx else ""))

        self._skill_win = SkillTargetDialog(self.win, self.deck.name, rows, persona, cur, save)

    def _form_clear(self) -> None:
        if self.idx is not None:
            self.store.clear_formation(self.idx)
            self.refresh()
            self.say("보관한 편성 코드를 비웠어요.")

    # ---------- 공유 코드 ----------
    def _copy(self) -> None:
        if self.idx is None:
            self.say("덱을 먼저 만들어 주세요.", error=True)
            return
        self._commit_name()

        def go():
            code = self.store.export_code(self.idx, self.repo)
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
        self._close_picker()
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
        self.say(f"'{self.store.decks[idx].name}' 덱을 가져왔어요. 이 덱을 추천 기준으로 사용합니다.\n게임에서 이 덱에 담긴 팩이 뜨면 추천으로 테두리가 나옵니다.{extra}")
