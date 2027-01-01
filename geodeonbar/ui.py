"""tkinter UI: 작은 컨트롤 창 + 게임 위에 뜨는 클릭 투과 오버레이 창."""
from __future__ import annotations

import logging
import queue
import re
import sys
from pathlib import Path
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk
from typing import Callable, Optional

from PIL import ImageTk

from . import displaytext, giftcatalog, __version__, sync, updater
from . import mascot, screenfit, winutil
from .paths import app_dir
from .decks import DeckStore
from .deckui import DeckWindow
from .overlay_render import KEY, icon_size_for_height, render_overlay, render_reco_marks, render_skill_targets
from .repository import PackRepository
from .settings import Settings
from .routes import PICK_KEY, RouteLog, START_KEY
from .routeui import RouteView
from .schemaui import SchemaView
from .stopwatch import RunLog, StopwatchPanel
from .tracker import Action
from .theme import BG, EDGE, GOLD, LINE, MUTED, PANEL, PANEL2, TAN, TEXT, Check, Header, IconTextButton, LimButton, VScroll, apply_titlebar, card, section, setup_style
from .widgets import NAME_W, OverlayMinimap, Segmented, SliderRow, TabBar, fit_wrap
from .winutil import make_click_through
from . import dialogs, diagsend, imekeep, qthub, telemetry, telemetry_ui
from .diagnose import clear_diagnostics, count_diagnostics
from .worker import Msg, Worker

log = logging.getLogger("geodeonbar")

IS_WIN = sys.platform == "win32"
KEY_HEX = "#%02x%02x%02x" % KEY


class OverlayWindow:
    def __init__(self, root: tk.Tk, alpha: float):
        self.root = root
        self.alpha = alpha
        self.win: Optional[tk.Toplevel] = None
        self.label: Optional[tk.Label] = None
        self.photo = None
        self._styled = False
        self.visible = False
        self.rect = None  # 화면에 떠 있는 영역 (x, y, w, h)

    def _create(self) -> None:
        w = tk.Toplevel(self.root)
        w.overrideredirect(True)
        w.configure(bg=KEY_HEX)
        w.attributes("-topmost", True)
        if IS_WIN:
            w.attributes("-transparentcolor", KEY_HEX)
        try:
            w.attributes("-alpha", self.alpha)
        except tk.TclError:
            pass
        lbl = tk.Label(w, bd=0, highlightthickness=0, bg=KEY_HEX)
        lbl.pack()
        self.win, self.label = w, lbl

    def set_alpha(self, alpha: float) -> None:
        self.alpha = alpha
        if self.win is not None:
            try:
                self.win.attributes("-alpha", alpha)
            except tk.TclError:
                pass

    def show(self, img, x: int, y: int) -> None:
        if self.win is None:
            self._create()
        assert self.win is not None and self.label is not None
        self.photo = ImageTk.PhotoImage(img)
        self.label.configure(image=self.photo)
        self.win.geometry(f"{img.width}x{img.height}+{x}+{y}")
        self.win.deiconify()
        self.win.attributes("-topmost", True)
        self.win.update_idletasks()
        if not self._styled:
            make_click_through(self.win)
            self._styled = True
        self.rect = (x, y, img.width, img.height)
        self.visible = True

    def hide(self) -> None:
        if self.win is not None:
            self.win.withdraw()
        self.visible = False
        self.rect = None


class App:
    DIAG_NOTE = "진단 파일에는 게임 화면 캡처가 포함됩니다."

    def __init__(
        self,
        repo: PackRepository,
        settings: Settings,
        ocr_factory: Callable[[], object],
        grabber_factory: Callable[[], object],
        diag_dir,
    ):
        self.repo = repo
        self.settings = settings
        self.out_q: "queue.Queue[Msg]" = queue.Queue()

        self.root = tk.Tk()
        self.root.title(f"거던바 PC {__version__}")
        self.root.resizable(False, True)  # 세로로는 늘이고 줄일 수 있다 (작은 화면에서는 안쪽이 스크롤된다)
        self.root.rowconfigure(0, weight=1)
        self.root.columnconfigure(0, weight=1)
        try:
            from .appicon import ICON_PNG_B64

            self._icon = tk.PhotoImage(data=ICON_PNG_B64)
            self.root.iconphoto(True, self._icon)
        except Exception:  # noqa: BLE001  아이콘 실패는 무시
            pass
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        if not getattr(settings, "ui_scale_user", False):
            settings.ui_scale = screenfit.default_scale(self.root, settings.ui_scale)  # 직접 고른 적이 없으면 화면이 작을 때 글자 배율을 낮춘다
        setup_style(self.root)
        apply_titlebar(self.root)
        dialogs.configure(self.root, lambda: float(self.settings.ui_scale) * self.pixel_factor())  # 확인·알림 창도 본창과 같은 글자 크기·배율
        self.overlay = OverlayWindow(self.root, settings.alpha)
        self.reco_marks = OverlayWindow(self.root, 1.0)  # 팩 선택 화면의 추천 카드 테두리
        self._marks_key = None
        self._marks_payload = None  # 지금 팩 선택 화면이면 마지막으로 읽은 내용
        self._marks_geo = None
        self.skill_marks = OverlayWindow(self.root, 1.0)  # 상점의 수감자별 스킬 목표 (추천 덱 기준)
        self._shop_on = False
        self._shop_geo = None
        self._shop_key = None

        self.last_action: Optional[Action] = None
        self.last_geo = None
        self._fatal_shown = False
        self._hidden_by_follow = False

        self.routes = RouteLog(Path(settings.path).parent / "routes.json")
        self.routes.owner_lookup = repo.gift_packs
        repo.user_icon_dir = Path(settings.path).parent / "gifticons"  # 화면에서 잘라 둔 일반 기프트 그림
        imekeep.install(self.root)  # 다른 창에 갔다 와도 한글 입력 상태 유지
        self.telemetry = telemetry.Telemetry(settings, app_dir() / "telemetry.json", self._telemetry_context)  # 기본 미동의: 동의 전에는 측정 스레드도 없다
        self._build_controls()  # 설정 탭이 self.telemetry 를 쓰므로 그 앞에 만든다

        self.worker = Worker(repo, ocr_factory, grabber_factory, self.out_q, settings.interval, diag_dir)
        self.worker.mask_provider = self._mask_rect
        self.worker.auto_stopwatch = self.settings.auto_stopwatch
        self.worker.auto_schema = self.settings.auto_schema
        self._last_schema = None
        self.decks = DeckStore(Path(settings.path).parent / "decks.json")
        self._deck_win: Optional[DeckWindow] = None

    # ---------- UI 구성 ----------
    def _build_controls(self) -> None:
        f = ttk.Frame(self.root, padding=(14, 8, 14, 12))
        f.grid(sticky="nsew")
        self._controls = f
        self._wrap_labels = []
        self._buttons = []
        f.columnconfigure(0, weight=1)
        self._spacer_row = 8  # 창이 넉넉할 때 남는 빈 공간이 가는 줄 (맨 아래)
        f.rowconfigure(3, weight=1)  # 창이 모자랄 때는 탭 내용 칸만 줄어서(스크롤), 아래 버튼 줄은 항상 보인다

        self._title_font = tkfont.Font(family="Malgun Gothic", weight="bold")
        self._small_font = tkfont.Font(family="Malgun Gothic")
        self._floor_font = tkfont.Font(family="Malgun Gothic", weight="bold")
        self.header = Header(f, "거던바 PC", f"v{__version__}")
        self.header.set_mascot(mascot.bust_frames(), mascot.FRAME_MS)  # 금색 // 자리: 단테 상반신 (불꽃만 계속 탄다)
        self.header.grid(row=0, column=0, sticky="ew")
        self.header.set_button(IconTextButton(self.header, "도감", self.open_synth, "book", self._small_font))  # 눈에 잘 띄게 제목 줄에 둔다

        # 상태 카드: 큰 층 글자 + 상태 + 보조 줄, 아래에 스톱워치
        st = card(f)
        st.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        top = tk.Frame(st.inner, bg=PANEL)
        top.pack(fill="x")
        self.floor_var = tk.StringVar(value="?층")
        self.floor_lbl = tk.Label(top, textvariable=self.floor_var, bg=PANEL, fg=GOLD, font=self._floor_font, width=4)
        self.floor_lbl.pack(side="left", padx=(0, 10))
        txt = tk.Frame(top, bg=PANEL)
        txt.pack(side="left", fill="x", expand=True)
        self.status_var = tk.StringVar(value="시작하는 중…")
        lb = ttk.Label(txt, textvariable=self.status_var, justify="left", style="Card.TLabel")
        lb.pack(anchor="w")
        self.sub_var = tk.StringVar(value="")  # 보조 문구: 고유 기프트 · 보유 개수
        lbs = ttk.Label(txt, textvariable=self.sub_var, justify="left", style="CardMuted.TLabel")
        lbs.pack(anchor="w", pady=(1, 0))
        self.info_var = tk.StringVar(value="")
        lb2 = ttk.Label(txt, textvariable=self.info_var, justify="left", style="CardMuted.TLabel")
        lb2.pack(anchor="w", pady=(2, 0))
        # 줄바꿈 폭은 고정값이 아니라 실제 칸 너비를 따라간다 (고정하면 오른쪽 글자가 잘린다)
        txt.bind("<Configure>", lambda e, a=lb, b=lb2, c=lbs: [x.configure(wraplength=max(120, e.width - 6)) for x in (a, b, c)])
        # 상태 글이 한 줄 <-> 두 줄로 바뀔 때마다 창이 늘었다 줄었다 하지 않도록, 글 칸 높이는 지금까지 필요했던 가장 큰 값으로 고정한다
        self._txt_box = txt
        self._txt_h = 0
        txt.pack_propagate(False)
        self.status_var.trace_add("write", lambda *_a: self.root.after_idle(self._reserve_status_height))
        self.sub_var.trace_add("write", lambda *_a: self.root.after_idle(self._reserve_status_height))
        self.info_var.trace_add("write", lambda *_a: self.root.after_idle(self._reserve_status_height))
        self._pick_host = tk.Frame(st.inner, bg=PANEL)  # 시작 선택 확인 카드 자리 (평소엔 비어 있다)
        self._pick_host.pack(fill="x")
        tk.Frame(st.inner, bg=LINE, height=1).pack(fill="x", pady=(8, 6))
        self.stopwatch = StopwatchPanel(
            st.inner, RunLog(Path(self.settings.path).parent / "stopwatch.json"),
            auto=self.settings.auto_stopwatch, on_auto_change=self._on_auto_stopwatch,
            on_stop=self._on_stopwatch_stop,
        )
        self.stopwatch.pack(fill="x")
        self._buttons.extend(self.stopwatch.buttons)
        self.root.after_idle(self._reserve_status_height)

        # 탭 줄
        self.tabs = TabBar(f, [("overlay", "오버레이"), ("deck", "덱 메모"), ("schema", "고난"), ("tools", "도구")], self._on_tab)
        self.tabs.grid(row=2, column=0, sticky="ew", pady=(12, 0))
        body = ttk.Frame(f)
        body.grid(row=3, column=0, sticky="new", pady=(10, 0))
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        self._body = body
        self._tab_frames = {}
        self._tab_scrolls = {}
        for key in ("overlay", "deck", "schema", "tools"):
            sf = VScroll(body, BG, self._max_body_height)
            fr = sf.inner
            fr.columnconfigure(0, weight=1)
            self._tab_frames[key] = fr
            self._tab_scrolls[key] = sf
        self._build_overlay_tab(self._tab_frames["overlay"])
        self._build_deck_tab(self._tab_frames["deck"])
        self._build_schema_tab(self._tab_frames["schema"])
        self._build_tools_tab(self._tab_frames["tools"])
        self._tab_scrolls["overlay"].grid(row=0, column=0, sticky="nsew")
        # 위쪽 줄(상태 글 · 스톱워치) 높이가 바뀌면 탭 내용 칸이 커질 수 있는 높이도 다시 잰다
        f.bind("<Configure>", lambda _e: self.root.after_idle(self._resync_tabs), add="+")
        f.bind("<Configure>", lambda _e: self.root.after_idle(self._relayout), add="+")

        # 아래 두 버튼
        bar = ttk.Frame(f)
        self._bottom_bar = bar  # 오버레이 탭에서만 보인다 (다른 탭에서는 자리도 접는다)
        bar.grid(row=4, column=0, sticky="ew", pady=(12, 0))
        bar.columnconfigure(0, weight=1, uniform="bb")
        bar.columnconfigure(1, weight=1, uniform="bb")
        b1 = LimButton(bar, "새 판 시작", self._new_run, accent=True, primary=True)
        b1.grid(row=0, column=0, sticky="ew", padx=(0, 5))
        b2 = LimButton(bar, "미리보기", self.preview)
        b2.grid(row=0, column=1, sticky="ew", padx=(5, 0))
        self._buttons.extend([b1, b2])

        tk.Frame(f, bg=LINE, height=1).grid(row=5, column=0, sticky="ew", pady=(12, 8))
        lb = ttk.Label(f, text="게임은 '창모드'로 실행하는 걸 권장합니다.", style="Muted.TLabel", justify="left")
        lb.grid(row=6, column=0, sticky="w")
        self._wrap_labels.append(lb)
        self.cap_var = tk.StringVar(value="")
        lb = ttk.Label(f, textvariable=self.cap_var, style="Muted.TLabel", justify="left")
        lb.grid(row=7, column=0, sticky="w", pady=(2, 0))
        self._wrap_labels.append(lb)
        self._apply_ui_scale()

    def _relayout(self) -> None:
        """창 높이가 모자라면 탭 내용 칸이 줄어들며 스크롤되고(아래 버튼은 계속 보임), 넉넉하면 내용 칸은 필요한 높이만 쓰고
        남는 공간은 맨 아래로 보낸다 (설정 아래에 큰 빈칸이 생기지 않고 버튼이 설정 바로 아래에 붙는다)."""
        try:
            f = self._controls
            roomy = f.winfo_height() >= f.winfo_reqheight()
            f.rowconfigure(3, weight=0 if roomy else 1)
            f.rowconfigure(self._spacer_row, weight=1 if roomy else 0)
        except (tk.TclError, IndexError):
            pass

    def _build_overlay_tab(self, t) -> None:
        ttk.Label(t, text="게임 화면에서 오버레이가 놓이는 자리 (끌어서 옮기기)", style="Muted.TLabel").grid(row=0, column=0, sticky="w")
        self.side_var = tk.StringVar(value=self.settings.overlay_side)
        self.ypos_var = tk.DoubleVar(value=self.settings.overlay_y)
        self.minimap = OverlayMinimap(t, self.settings.overlay_side, self.settings.overlay_y,
                                      on_move=self._on_map_move, on_drop=self._on_map_drop)
        self.minimap.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        row = ttk.Frame(t)
        row.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        row.columnconfigure(1, weight=1)
        ttk.Label(row, text="붙는 위치", width=NAME_W).grid(row=0, column=0, sticky="w", padx=(0, 12))
        self.segment = Segmented(row, [("왼쪽", "left"), ("오른쪽", "right")], self.side_var, command=self._on_pos)
        self.segment.grid(row=0, column=1, sticky="ew")
        self.alpha_var = tk.DoubleVar(value=self.settings.alpha)
        self.alpha_row = SliderRow(t, "투명도", self.alpha_var, 0.25, 0.95, lambda v: f"{round(v * 100)}%", on_change=self._on_alpha)
        self.alpha_row.grid(row=3, column=0, sticky="ew", pady=(12, 0))
        self.scale_var = tk.DoubleVar(value=self.settings.icon_scale)
        self.scale_row = SliderRow(t, "아이콘 크기", self.scale_var, 0.6, 3.0, lambda v: f"{v:.1f}x", on_release=self._on_scale)
        self.scale_row.grid(row=4, column=0, sticky="ew", pady=(10, 0))

    def _build_deck_tab(self, t) -> None:
        self.deck_count_var = tk.StringVar(value="")
        t.columnconfigure(0, weight=1)
        # 제목과 설명 줄은 없애고 기록 칸만 남긴다 (고른 팩과 먹은 기프트는 층마다 자동으로 쌓인다)
        # 덱 관리·공유는 첫 화면에서 바로 보이도록 맨 위에 둔다 (작은 화면에서 아래로 밀려 안 보이던 문제)
        dh = ttk.Frame(t)
        dh.grid(row=0, column=0, sticky="ew")
        dh.columnconfigure(0, weight=1)
        ttk.Label(dh, textvariable=self.deck_count_var).grid(row=0, column=0, sticky="w")
        b3 = LimButton(dh, "덱 관리 및 공유 코드 열기", self.open_decks, accent=True)
        b3.grid(row=0, column=1, sticky="e")
        self._buttons.append(b3)
        self.route_var = tk.StringVar()
        self.route_combo = ttk.Combobox(t, textvariable=self.route_var, state="readonly")
        self.route_combo.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        self.route_combo.grid_remove()  # 화면에서는 숨기고 항상 '이번 판'을 보여준다 (지난 판은 층별 상세 창에서 본다)
        self.route_combo.bind("<<ComboboxSelected>>", lambda _e: self._render_route())
        lf = tk.Frame(t, bg=PANEL, highlightthickness=1, highlightbackground=EDGE)
        lf.grid(row=3, column=0, sticky="ew", pady=(6, 0))
        lf.columnconfigure(0, weight=1)
        self.route_list = tk.Listbox(lf, height=6, bg=PANEL, fg=TEXT, bd=0, highlightthickness=0, activestyle="none",
                                     selectbackground=PANEL, selectforeground=TEXT, exportselection=False)
        self.route_list.grid(row=0, column=0, sticky="ew", padx=8, pady=6)
        sb = ttk.Scrollbar(lf, orient="vertical", command=self.route_list.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.route_list.configure(yscrollcommand=sb.set)
        b4 = LimButton(t, "층별 상세, 기프트, 시간 고치기", self.open_routes, accent=True)
        b4.grid(row=4, column=0, sticky="ew", pady=(8, 0))
        rb = ttk.Frame(t)
        rb.grid(row=5, column=0, sticky="ew", pady=(6, 0))
        rb.columnconfigure(0, weight=1, uniform="rb")
        rb.columnconfigure(1, weight=1, uniform="rb")
        b = LimButton(rb, "덱 메모로 저장", self._route_to_deck)
        b.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        b2 = LimButton(rb, "이번 판 기록 지우기", self._route_clear)
        b2.grid(row=0, column=1, sticky="ew", padx=(4, 0))
        self._buttons.extend([b, b2, b4])
        self.route_msg = tk.StringVar(value="")
        lb = ttk.Label(t, textvariable=self.route_msg, style="Muted.TLabel", justify="left")
        lb.grid(row=6, column=0, sticky="w", pady=(6, 0))
        self._wrap_labels.append(lb)
        self._refresh_routes()

    def _build_schema_tab(self, t) -> None:
        t.columnconfigure(0, weight=1)  # 글자는 창 너비에 맞춰 줄바꿈된다 (글자 길이에 창이 늘어나지 않게)
        fit_wrap(ttk.Label(t, text="고난(제약) 카드를 비교해서 딜 손실이 가장 적은 카드를 찾아줘요.", style="Muted.TLabel", justify="left")).grid(row=0, column=0, sticky="ew")
        fit_wrap(ttk.Label(t, text="카드의 레벨·체력·피해량 수치를 넣으면 필요 피해량 증가와 받는 피해를 계산하고, 층마다 고른 카드를 합쳐서 보여줘요.",
                           style="Muted.TLabel", justify="left")).grid(row=1, column=0, sticky="ew", pady=(6, 0))
        b = LimButton(t, "고난 카드 비교 열기", self.open_schema, accent=True)
        b.grid(row=2, column=0, sticky="ew", pady=(12, 0))
        self._buttons.append(b)
        fit_wrap(ttk.Label(t, text="계산 방식: namelessslime 님의 '거울던전 제약 비교'\n(제작자 허락을 받아 사용)", style="Muted.TLabel", justify="left")).grid(row=3, column=0, sticky="ew", pady=(10, 0))

    # ---------- 팩 기록 ----------
    def _refresh_routes(self, keep: bool = True) -> None:
        labels = self.routes.labels()
        cur = self.route_combo.current() if keep else 0
        self.route_combo.configure(values=labels)
        self.route_combo.current(min(max(cur, 0), len(labels) - 1))
        self._render_route()

    def _render_route(self) -> None:
        which = max(self.route_combo.current(), 0)
        route = self.routes.route(which)
        self.route_list.delete(0, "end")
        if not route:
            self.route_list.insert("end", "아직 기록이 없어요. 게임에서 팩을 고르면 여기에 쌓여요.")
            return
        for f in range(1, 16):
            r = route.get(f)
            self.route_list.insert("end", f"{f:>2}층   {r.name}" if r else f"{f:>2}층   -")

    def open_routes(self) -> None:
        if getattr(self, "_route_win", None) is not None and self._route_win.alive():
            return
        self._route_win = RouteView(self.root, self._controls, self.repo, self.routes, float(self.settings.ui_scale),
                                    on_close=self._routes_closed, on_save_deck=self._route_view_save,
                                    which=max(self.route_combo.current(), 0))

    def _routes_closed(self) -> None:
        self._route_win = None
        self._refresh_routes()

    def _route_view_save(self, which: int) -> None:
        self.route_combo.current(min(which, len(self.routes.labels()) - 1))
        self._route_to_deck()
        win = getattr(self, "_route_win", None)
        if win is not None and win.alive():
            win.msg.set(self.route_msg.get())

    def _route_to_deck(self) -> None:
        which = max(self.route_combo.current(), 0)
        route = self.routes.route(which)
        if not route:
            self.route_msg.set("저장할 기록이 없어요")
            return
        name = "이번 판 기록" if which == 0 else self.routes.label(which).split(" (")[0]
        pl, note = self.routes.to_deck(route, name)
        if not pl.packs:
            self.route_msg.set("1층 기록이 없어서 덱으로 만들 수 없어요\n(판 도중에 켜면 그 전 층은 기록되지 않아요)")
            return
        gd = self.routes.detail(which)["gifts"]
        pl.observed = (list(gd.get(START_KEY, [])) + [g for g in gd.get(PICK_KEY, []) if g not in gd.get(START_KEY, [])])[:6]  # 시작 선택·관측 기프트도 같이
        try:
            from . import formationcode as FC
            fm = FC.from_names(list(self.routes.detail(which).get("party_names", [])))
            if fm is not None:
                pl.formation = FC.encode(fm)  # 편성 화면에서 읽은 인격 12개 (E.G.O 는 비어 있음)
        except Exception:  # noqa: BLE001
            pass
        try:
            self.decks.add_list(pl)
        except Exception as e:  # noqa: BLE001
            self.route_msg.set(str(e))
            return
        self._refresh_deck_count()
        self.route_msg.set(f"덱 메모에 '{pl.name}' 덱으로 저장했어요 ({len(pl.packs)}개)" + (f"\n{note}" if note else ""))

    def _clear_cache(self) -> None:
        """diagnostics 폴더(진단 화면 저장·기프트 획득 인식 자료)에 쌓인 파일을 지운다. 판 기록과는 무관하다."""
        d = self.worker.diag_dir
        n = count_diagnostics(d)
        zips = diagsend.zip_files(d.parent)
        if n == 0 and not zips:
            dialogs.notice(self.root, "진단 파일 삭제", "삭제할 진단 파일이 없어요")
            return
        parts = []
        if n:
            parts.append(f"저장된 진단 화면과 기프트 획득 인식 자료 {n}개")
        if zips:
            parts.append(f"전송용 진단 ZIP {len(zips)}개")
        if not self._confirm_delete("진단 파일 삭제", "\n".join(parts) + "를 삭제할까요?" if zips else parts[0] + "를 삭제할까요?"):
            return
        try:
            done = clear_diagnostics(d) + diagsend.clear_zips(d.parent)
        except Exception as e:  # noqa: BLE001
            dialogs.notice(self.root, "진단 파일 삭제", f"지우지 못했어요: {e}")
            return
        dialogs.notice(self.root, "진단 파일 삭제", f"파일 {done}개를 지웠어요.")

    def _confirm_delete(self, title: str, text: str) -> bool:
        """[취소] [삭제] 두 버튼의 확인창. 기본 선택은 취소(Enter·Esc 모두 취소)."""
        return self._ask(title, text, "삭제", ok_accent=False, default_ok=False)

    def _ask(self, title: str, text: str, ok_text: str, ok_accent: bool, default_ok: bool) -> bool:
        """[취소] [ok_text] 두 버튼의 안내창. Esc·창 닫기는 취소, Enter 는 default_ok 에 따른다.
        기본 선택 쪽 버튼이 금색 강조(accent)다. ok_accent 가 True 면 실행 버튼을 강조한다."""
        return dialogs.ask(self.root, title, text, ok_text=ok_text, cancel_text="취소", default_ok=default_ok, ok_accent=ok_accent)

    def _diag_say(self, msg: str) -> None:
        """도구 탭 버튼 아래 안내 줄에 잠깐 알린다 (8초 뒤 원래 문구로)."""
        self.diag_note.set(msg)
        old = getattr(self, "_diag_note_job", None)
        if old:
            try:
                self.root.after_cancel(old)
            except tk.TclError:
                pass
        self._diag_note_job = self.root.after(8000, lambda: self.diag_note.set(self.DIAG_NOTE))

    def _bug_report(self) -> None:
        """기본 브라우저로 GitHub 새 이슈 작성 화면을 연다 (현재 버전·안내가 미리 채워진다. 등록은 사용자가 직접 한다)."""
        if diagsend.open_url(diagsend.issue_url(__version__)):
            self._diag_say("버그 제보 화면을 열었어요. 내용을 적고 직접 등록해 주세요.")
        else:
            self._diag_say("브라우저를 열지 못했어요. github.com/mango-star697/limbusmirrorbar/issues 에서 제보해 주세요.")

    def _send_diag(self) -> None:
        """진단 파일을 ZIP 하나로 묶고, 탐색기(ZIP 선택)와 메일 작성 창(받는 사람·제목·본문)을 연다. 첨부는 사용자가 한다."""
        d = self.worker.diag_dir
        n = count_diagnostics(d)
        if n == 0:
            self._diag_say("보낼 진단 파일이 없어요.")
            return
        if not self._ask(
            "진단 파일 보내기",
            f"저장된 진단 파일 {n}개를 ZIP 파일 하나로 묶습니다.\n"
            "메일 작성 창이 열리면 탐색기에서 선택된 ZIP 파일을 끌어다 첨부한 뒤 보내 주세요.",
            "압축하고 메일 열기", ok_accent=True, default_ok=True,
        ):
            return
        try:
            z = diagsend.make_zip(d, d.parent, __version__)
        except OSError as e:
            dialogs.notice(self.root, "진단 파일 보내기", f"ZIP 파일을 만들지 못했어요: {e}")
            return
        if z is None:
            self._diag_say("보낼 진단 파일이 없어요.")
            return
        diagsend.reveal_in_explorer(z)
        if diagsend.open_mail(diagsend.mail_url(__version__)):
            self._diag_say("ZIP 파일을 만들었어요. 메일에 첨부해 주세요.")
        else:
            self._mail_fallback(z)

    def _mail_fallback(self, zip_path) -> None:
        """기본 메일 앱을 못 열 때: ZIP 은 그대로 두고, 주소 복사 · ZIP 위치 열기를 준다 (웹메일로 보낼 수 있게)."""
        if dialogs.raise_open("mailfallback"):
            return
        win = dialogs.new_window(self.root, "진단 파일 보내기")
        dialogs.register("mailfallback", win)

        def copy() -> None:
            self.root.clipboard_clear()
            self.root.clipboard_append(diagsend.CONTACT_EMAIL)
            self._diag_say("메일 주소를 복사했어요.")

        lim = dialogs.limits(win)
        dialogs.buttons(win, [("주소 복사", copy, False), ("ZIP 위치 열기", lambda: diagsend.reveal_in_explorer(zip_path), False), ("닫기", win.destroy, True)])
        dialogs.add_body(win, [("기본 메일 앱을 열 수 없어요. ZIP 파일은 만들어 두었어요.\n"
                                "웹메일 등에서 아래 주소로 ZIP 파일을 첨부해 보내 주세요.\n\n" + diagsend.CONTACT_EMAIL, "")], lim)
        win.bind("<Escape>", lambda _e: win.destroy())
        dialogs.show(win, None)
        win.focus_force()
        self._diag_say("ZIP 파일을 만들었어요. 메일에 첨부해 주세요.")

    def _route_clear(self) -> None:
        # 저장하려다 잘못 눌러도 기록이 바로 사라지지 않게 한 번 묻는다
        if not dialogs.ask(
            self.root, "이번 판 기록 삭제",
            "이번 판 기록을 삭제할까요?\n\n기록한 테마팩, 획득 기프트, 편성 및 탐사 시간이 함께 삭제됩니다.\n(되돌릴 수 없어요)",
            ok_text="예", cancel_text="아니요", default_ok=False,
        ):
            return
        self.routes.clear_current()
        self._refresh_routes(keep=False)
        self.route_msg.set("이번 판 기록을 지웠어요")

    def _new_run(self) -> None:
        """새 판 시작: 지금까지의 기록은 지난 판으로 넘기고 인식 상태를 초기화한다."""
        self.routes.new_run()
        self._pick_ask = None
        self._pick_round = None
        self._bonus_saved, self._bonus_round = [], None
        self._hide_pick_card()  # 새 판이면 지난 판의 확인 카드는 치운다
        self._obs_last = {}  # 덱 메모에 붙일 시작 기프트 기억도 새 판부터
        self._refresh_routes(keep=False)
        self._run_difficulty = None
        self.worker.command("reset")

    def _build_tools_tab(self, t) -> None:
        t.columnconfigure(1, weight=1, uniform="tb")
        t.columnconfigure(0, weight=1, uniform="tb")
        btns = [
            (0, 0, "데이터 다시 불러오기", lambda: self.worker.command("reload"), False),
            (0, 1, "데이터 업데이트", self._sync, False),
            (2, 0, "현재 화면 진단 저장", lambda: self.worker.command("diagnose"), False),
            (2, 1, "개선된 거던바 받기", self._update_check, True),
            (3, 0, "진단 파일 보내기…", self._send_diag, False),
            (3, 1, "진단 파일 삭제…", self._clear_cache, False),
        ]
        for r, c, text, cmd, accent in btns:
            b = LimButton(t, text, cmd, accent=accent)
            b.grid(row=r, column=c, sticky="ew", padx=3, pady=3)
            self._buttons.append(b)
        # 진단 줄: 왼쪽 '진단' 제목, 오른쪽 클릭하는 '버그 제보 ↗' (GitHub 새 이슈 작성 화면)
        tk.Label(t, text="진단", bg=BG, fg=TAN, anchor="w").grid(row=1, column=0, sticky="w", padx=5, pady=(8, 0))
        self.bug_link = tk.Label(t, text="버그 제보 ↗", bg=BG, fg=GOLD, anchor="e", cursor="hand2")
        self.bug_link.grid(row=1, column=1, sticky="e", padx=5, pady=(8, 0))
        self.bug_link.bind("<Button-1>", lambda _e: self._bug_report())
        self.bug_link.bind("<Enter>", lambda _e: self.bug_link.configure(fg=TEXT))
        self.bug_link.bind("<Leave>", lambda _e: self.bug_link.configure(fg=GOLD))
        self.diag_note = tk.StringVar(value=self.DIAG_NOTE)
        note = tk.Label(t, width=1, textvariable=self.diag_note, bg=BG, fg=MUTED, anchor="w", justify="left")
        note.grid(row=4, column=0, columnspan=2, sticky="ew", padx=5, pady=(0, 2))
        # 줄바꿈 폭을 칸 너비에서 따오는 글이 스스로 칸 너비를 키우면, 창이 늘었다 줄었다 반복한다 (width=1 로 막음)
        note.bind("<Configure>", lambda e, w=note: w.configure(wraplength=max(120, e.width - 4)))  # 글자를 키워도 잘리지 않고 줄이 바뀐다
        self.auto_new_var = tk.BooleanVar(value=bool(self.settings.auto_new_run))
        chk = Check(
            t, text="스톱워치가 멈추면 새 판을 자동으로 시작", variable=self.auto_new_var, command=self._on_auto_new_run,
            bg=BG, fg=TEXT, activebackground=BG, activeforeground=GOLD, selectcolor=PANEL2,
            highlightthickness=0, bd=0, anchor="w", cursor="hand2",
        )
        chk.grid(row=5, column=0, columnspan=2, sticky="w", pady=(10, 0))
        self.auto_new_chk = chk
        self.auto_schema_var = tk.BooleanVar(value=bool(self.settings.auto_schema))
        chk2 = Check(
            t, text="고난 선택 화면이 뜨면 카드 수치를 자동으로 입력", variable=self.auto_schema_var, command=self._on_auto_schema,
            bg=BG, fg=TEXT, activebackground=BG, activeforeground=GOLD, selectcolor=PANEL2,
            highlightthickness=0, bd=0, anchor="w", cursor="hand2",
        )
        chk2.grid(row=6, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.auto_schema_chk = chk2
        self.auto_update_var = tk.BooleanVar(value=bool(self.settings.auto_update))
        chk3 = Check(
            t, text="켤 때 개선된 거던바가 있으면 자동으로 받아서 바꾸기", variable=self.auto_update_var, command=self._on_auto_update,
            bg=BG, fg=TEXT, activebackground=BG, activeforeground=GOLD, selectcolor=PANEL2,
            highlightthickness=0, bd=0, anchor="w", cursor="hand2",
        )
        chk3.grid(row=7, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.auto_update_chk = chk3
        self.pack_check_var = tk.BooleanVar(value=bool(self.settings.startup_pack_check))
        chk4 = Check(
            t, text="켤 때 새 팩 정보가 있는지 확인해서 알려 주기 (이틀에 한 번)", variable=self.pack_check_var, command=self._on_pack_check,
            bg=BG, fg=TEXT, activebackground=BG, activeforeground=GOLD, selectcolor=PANEL2,
            highlightthickness=0, bd=0, anchor="w", cursor="hand2",
        )
        chk4.grid(row=8, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.pack_check_chk = chk4
        self.ui_var = tk.DoubleVar(value=self.settings.ui_scale)
        self.ui_row = SliderRow(t, "글자 크기", self.ui_var, 0.9, 2.6, lambda v: f"{v:.1f}x", on_release=self._on_ui_scale)
        self.ui_row.grid(row=9, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        jb = LimButton(t, "정가 계산기", self.open_jeongga)
        jb.grid(row=10, column=0, columnspan=2, sticky="ew", padx=3, pady=(12, 3))
        self._buttons.append(jb)
        lb = LimButton(t, "인격 레벨링 계산기", self.open_levelup)
        lb.grid(row=11, column=0, columnspan=2, sticky="ew", padx=3, pady=3)
        self._buttons.append(lb)
        mb = LimButton(t, "미니 오버레이", self.open_mini)
        mb.grid(row=12, column=0, columnspan=2, sticky="ew", padx=3, pady=3)
        self._buttons.append(mb)
        # 성능 진단 참여(선택): 기본 해제. 켜면 동의창, 끄면 즉시 중단하고 아직 보내지 않은 데이터 삭제
        self.perf_var = tk.BooleanVar(value=self.telemetry.active())
        dchk = Check(
            t, text="성능 진단 참여 (선택)", variable=self.perf_var, command=self._on_perf_toggle,
            bg=BG, fg=TEXT, activebackground=BG, activeforeground=GOLD, selectcolor=PANEL2,
            highlightthickness=0, bd=0, anchor="w", cursor="hand2",
        )
        dchk.grid(row=13, column=0, columnspan=2, sticky="w", pady=(12, 0))
        self.perf_chk = dchk
        self.perf_note = tk.StringVar(value=self._perf_note_text())
        dn = tk.Label(t, width=1, textvariable=self.perf_note, bg=BG, fg=MUTED, anchor="w", justify="left")
        dn.grid(row=14, column=0, columnspan=2, sticky="ew", padx=5)
        dn.bind("<Configure>", lambda e, w=dn: w.configure(wraplength=max(120, e.width - 4)))
        pb = LimButton(t, "전송 예정 데이터 보기", self._perf_preview)
        pb.grid(row=15, column=0, sticky="ew", padx=3, pady=3)
        pb2 = LimButton(t, "개인정보·수집 항목 안내", self._perf_policy)
        pb2.grid(row=15, column=1, sticky="ew", padx=3, pady=3)
        self._buttons += [pb, pb2]
        # 새 화면(Qt) 사용: 정가·레벨링·도감·미니 오버레이를 새 창으로 연다. 끄면 예전 Tkinter 창
        self.qt_var = tk.BooleanVar(value=bool(self.settings.qt_tools))
        qchk = Check(
            t, text="새 화면 사용 (정가·레벨링·도감·미니 오버레이)", variable=self.qt_var, command=self._on_qt_toggle,
            bg=BG, fg=TEXT, activebackground=BG, activeforeground=GOLD, selectcolor=PANEL2,
            highlightthickness=0, bd=0, anchor="w", cursor="hand2",
        )
        qchk.grid(row=16, column=0, columnspan=2, sticky="w", pady=(12, 0))
        self.qt_chk = qchk
        self.qt_note = tk.StringVar(value=self._qt_note_text())
        qn = tk.Label(t, width=1, textvariable=self.qt_note, bg=BG, fg=MUTED, anchor="w", justify="left")
        qn.grid(row=17, column=0, columnspan=2, sticky="ew", padx=5)
        qn.bind("<Configure>", lambda e, w=qn: w.configure(wraplength=max(120, e.width - 4)))

    # ---- 성능 진단(선택 참여)
    def _telemetry_context(self) -> dict:
        try:
            import psutil
            ram = float(psutil.virtual_memory().total)
        except Exception:  # noqa: BLE001
            ram = 0.0
        try:
            pct = float(self.root.winfo_fpixels("1i")) / 96.0 * 100.0
        except tk.TclError:
            pct = 100.0
        return {"app_version": __version__, "ram_total": ram, "scale_pct": pct, "qml": bool(self.settings.qt_tools and qthub.available()), "ocr": True}

    def _perf_note_text(self) -> str:
        if self.telemetry.active():
            return "참여 중: 이 PC 안에서 통계만 집계합니다. " + ("" if telemetry.TRANSMISSION_ENABLED else "아직 시험 단계라 외부로 전송되지 않습니다. ") + "끄면 보내지 않은 데이터가 삭제됩니다."
        return "참여하지 않는 상태입니다. 측정도 전송도 하지 않으며 모든 기능은 똑같이 쓸 수 있습니다."

    def _qt_note_text(self) -> str:
        if not qthub.available():
            return "이 PC의 거던바에는 새 화면 구성 요소(PySide6)가 없어 쓸 수 없습니다. 예전 화면으로 열립니다."
        return "켜면 다음에 여는 창부터 새 화면으로 열립니다. 문제가 있으면 끄면 예전 화면으로 돌아갑니다."

    def _on_qt_toggle(self) -> None:
        if not qthub.available():
            self.qt_var.set(False)
            self.qt_note.set(self._qt_note_text())
            return
        self.settings.qt_tools = bool(self.qt_var.get())
        self.settings.save()
        self.info_var.set("새 화면을 켰습니다. 다음에 여는 창부터 적용됩니다" if self.settings.qt_tools else "예전 화면으로 돌아갑니다. 다음에 여는 창부터 적용됩니다")

    def _telemetry_startup(self) -> None:
        try:
            if self.telemetry.needs_prompt():
                telemetry_ui.ConsentDialog(self.root, self._on_consent_done)
            elif self.telemetry.active():
                self.telemetry.start()
        except Exception:  # noqa: BLE001
            pass

    def _on_consent_done(self, agreed: bool) -> None:
        self.telemetry.set_consent(agreed)
        self.perf_var.set(self.telemetry.active())
        self.perf_note.set(self._perf_note_text())

    def _on_perf_toggle(self) -> None:
        if self.perf_var.get():
            self.perf_var.set(False)  # 동의창에서 '동의하고 계속' 을 눌러야 켜진다
            telemetry_ui.ConsentDialog(self.root, self._on_consent_done)
        else:
            self.telemetry.withdraw()
            self.perf_note.set(self._perf_note_text())
            self.info_var.set("성능 진단 참여를 중단했고, 보내지 않은 진단 데이터를 삭제했습니다")

    def _perf_preview(self) -> None:
        telemetry_ui.TextDialog(self.root, "전송 예정 데이터", self.telemetry.preview_text(), width=54, height=22, key="detail")

    def _perf_policy(self) -> None:
        telemetry_ui.TextDialog(self.root, "개인정보·수집 항목 안내", telemetry.consent_text(), key="detail")

    def _resync_tabs(self) -> None:
        for sf in self._tab_scrolls.values():
            sf.sync()

    def _max_body_height(self) -> int:
        """탭 내용 칸이 커질 수 있는 가장 큰 높이: 화면 쓸 수 있는 높이에서, 칸 밖의 다른 줄(제목 · 상태 · 탭 · 아래 버튼)을 뺀 값."""
        try:
            _aw, ah = screenfit.work_area(self.root)
            others = self._controls.winfo_reqheight() - self._body.winfo_reqheight()
            return max(120, ah - screenfit.TITLE_MARGIN - others - 8)
        except tk.TclError:
            return 10 ** 6

    def _on_tab(self, key: str) -> None:
        for k, fr in self._tab_scrolls.items():
            if k == key:
                fr.grid(row=0, column=0, sticky="nsew")
            else:
                fr.grid_remove()
        if key == "deck":
            self._refresh_deck_count()
        if key == "overlay":
            self._bottom_bar.grid()
        else:
            self._bottom_bar.grid_remove()
        self.root.update_idletasks()
        self._autosize()

    def _autosize(self) -> None:
        """내용에 맞게 창 크기를 다시 잡되, 화면 작업 영역보다 커지지 않게 한다 (넘치는 만큼은 탭 내용 칸이 줄어들며 스크롤된다)."""
        self.root.geometry("")
        self.root.update_idletasks()
        limit = screenfit.work_area(self.root)[1] - screenfit.TITLE_MARGIN
        if self.root.winfo_reqheight() > limit:
            self.root.geometry(f"{self.root.winfo_reqwidth()}x{limit}")

    def _refresh_deck_count(self) -> None:
        try:
            n = len(self.decks.decks)
        except Exception:  # noqa: BLE001
            n = 0
        self.deck_count_var.set(f"저장된 덱 {n}개")

    def _on_map_move(self, side: str, y: float) -> None:
        self.side_var.set(side)
        self.ypos_var.set(y)

    def _on_map_drop(self, side: str, y: float) -> None:
        self.side_var.set(side)
        self.ypos_var.set(y)
        self._on_pos()

    # ---------- Windows 화면 배율 (앱 글자 배율과 별개) ----------
    def pixel_factor(self) -> float:
        """지금 Tk 가 쓰는 화면 배율 (96dpi=1.0). tk scaling 은 1pt 가 몇 픽셀인지라 96/72 가 100% 이다."""
        try:
            return max(0.75, float(self.root.tk.call("tk", "scaling")) * 72.0 / 96.0)
        except (tk.TclError, ValueError):
            return 1.0

    def _sync_monitor_dpi(self) -> None:
        """창이 배율이 다른 모니터로 옮겨지면 (Windows 만) Tk 글자 배율과 픽셀 크기를 새 배율에 맞춰 다시 잡는다."""
        d = winutil.window_dpi(self.root)
        if not d or abs(d - self.pixel_factor() * 96) < 1:
            self._dpi_pending = (0, 0)
            return
        # 배율이 다른 모니터 경계에서는 창이 커지면 반대 모니터 쪽으로 걸쳐 배율이 다시 바뀌어, 오른쪽이 늘었다 줄었다 반복할 수 있다.
        # 그래서 (1) 창을 끄는 중에는 건드리지 않고 (2) 같은 값이 0.6초(3번) 이어질 때만 바꾸며 (3) 한 번 바꾼 뒤 3초는 다시 바꾸지 않는다.
        if winutil.left_button_down() or time.monotonic() < getattr(self, "_dpi_cool", 0.0):
            self._dpi_pending = (0, 0)
            return
        pd, n = getattr(self, "_dpi_pending", (0, 0))
        n = n + 1 if pd == d else 1
        self._dpi_pending = (d, n)
        if n >= 3:
            self._dpi_pending = (0, 0)
            self._dpi_cool = time.monotonic() + 3.0
            self.set_monitor_dpi(d)

    def set_monitor_dpi(self, dpi: int) -> bool:
        if abs(dpi - self.pixel_factor() * 96) < 1:
            return False
        self.root.tk.call("tk", "scaling", dpi / 72.0)
        self._apply_ui_scale()
        return True

    def _apply_ui_scale(self) -> None:
        sc = float(self.settings.ui_scale)
        base = max(8, round(10 * sc))
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont", "TkCaptionFont", "TkTooltipFont"):
            try:
                fo = tkfont.nametofont(name)
                fo.configure(family="Malgun Gothic", size=base)
            except tk.TclError:
                pass
        self._title_font.configure(size=round(base * 1.6))
        self._small_font.configure(size=max(8, round(base * 0.85)))
        pf = self.pixel_factor()  # Windows 화면 배율 (100%=1.0, 125%=1.25 …). 글자는 pt 라서 저절로 곱해지고, 픽셀로 잡는 칸·그림·여백만 여기에 맞춘다
        px = sc * pf
        wrap = round(360 * px)
        for lb in self._wrap_labels:
            lb.configure(wraplength=wrap)
        for b in self._buttons:
            b.configure(pady=round(5 * px), padx=round(8 * px))
        self._floor_font.configure(size=round(base * 2.4))
        vf = tkfont.Font(family="Malgun Gothic", size=max(9, round(base * 1.1)))  # 슬라이더 값(85% · 1.0x)은 플레이 중에 읽으니 한 단계 크게
        self._value_font = vf
        for rw in (getattr(self, n, None) for n in ("alpha_row", "scale_row", "ui_row")):
            if rw is not None:
                rw.value.configure(font=vf)
        self.tabs.refresh(sc, px)
        self.segment.refresh(sc, px)
        self.minimap.size_for(round(360 * px))
        self.header.refresh(self._title_font, self._small_font, round(380 * px))
        if hasattr(self, "stopwatch"):
            self.stopwatch.refresh(sc, px)
        self.root.update_idletasks()
        if hasattr(self, "_txt_box"):
            self._txt_h = 0  # 글자 크기가 바뀌면 필요한 높이를 처음부터 다시 잰다
            self._txt_box.configure(height=1)
            self._reserve_status_height()
        self._autosize()  # 내용에 맞게 창 크기 다시 계산 (화면보다 크면 줄인다)
        dialogs.relayout_all()  # 떠 있는 글 창(자세히 보기)도 새 배율로

    def _reserve_status_height(self) -> None:
        """상태 글(위)과 안내 글(아래) 높이의 합이 지금까지 가장 컸던 값만큼 칸을 확보한다. 줄어들지는 않는다."""
        try:
            need = 0
            for lb in self._txt_box.winfo_children():
                lb.update_idletasks()
                need += lb.winfo_reqheight() + (2 if lb is not self._txt_box.winfo_children()[0] else 0)
            floor_h = self.floor_lbl.winfo_reqheight()
            need = max(need, floor_h)
            if need > self._txt_h:
                self._txt_h = need
                self._txt_box.configure(height=need)
        except tk.TclError:
            pass

    def _set_status(self, text: str) -> None:
        """'상태  |  5층 · 팩 이름 (보유 N개)' 를 층(큰 글자) / 주 상태 / 보조 문구로 나눠 보여 준다."""
        parts = displaytext.split_status(text)
        if parts.floor:
            self.floor_var.set(parts.floor)
        self.status_var.set(parts.main)
        self.sub_var.set(parts.sub)

    def _auto_new_run(self, why: str) -> None:
        """한 판이 끝났을 때 새 판 시작을 대신 눌러 준다 (팩 기록은 지난 판으로 넘어간다)."""
        if not self.settings.auto_new_run:
            self.routes.archive()  # 기록 보관은 항상 한다
            self._refresh_routes(keep=False)
            self._run_difficulty = None
            return
        self._new_run()
        self.info_var.set(f"{why} 새 판을 자동으로 시작했어요")

    def _on_stopwatch_stop(self, auto: bool) -> None:
        if not auto:  # 직접 정지 버튼을 눌렀을 때 (화면 인식 종료는 run_event 쪽에서 처리)
            self._auto_new_run("스톱워치가 멈춰서")

    def _on_auto_schema(self) -> None:
        self.settings.auto_schema = bool(self.auto_schema_var.get())
        self.worker.auto_schema = self.settings.auto_schema
        self.settings.save()

    def _on_auto_update(self) -> None:
        self.settings.auto_update = bool(self.auto_update_var.get())
        if self.settings.auto_update:
            self.settings.auto_update_tag = ""  # 새로 켜면 지금 나온 버전부터 다시 시도한다
        self.settings.save()

    def _on_pack_check(self) -> None:
        self.settings.startup_pack_check = bool(self.pack_check_var.get())
        self.settings.save()

    def _on_auto_new_run(self) -> None:
        self.settings.auto_new_run = bool(self.auto_new_var.get())
        self.settings.save()

    def _on_auto_stopwatch(self, on: bool) -> None:
        self.settings.auto_stopwatch = on
        self.worker.auto_stopwatch = on
        self.settings.save()

    def open_decks(self) -> None:
        """덱 메모 화면 (새 창이 아니라 메인 창이 덱 메모 모양으로 바뀐다)."""
        if self._deck_win is not None and self._deck_win.alive():
            return
        self._deck_win = DeckWindow(self.root, self._controls, self.repo, self.decks,
                                    float(self.settings.ui_scale), on_close=self._deck_closed)

    def _gift_name_of(self, gid: str) -> str:
        names = getattr(self, "_gift_names", None)
        if names is None:
            names = {}
            for p in self.repo.packs:
                for g in p.gifts:
                    names.setdefault(g.id, g.name)
            for g in getattr(self.repo, "general", []):
                names.setdefault(g.id, g.name)
            self._gift_names = names
        return names.get(gid, "")

    def _synth_follow(self, ids) -> None:
        """합성 기프트 창이 열려 있으면, 방금 먹은(고른) 기프트 이름으로 자동 검색한다 (인식 로직은 건드리지 않는다)."""
        win = getattr(self, "_synth_win", None)
        if win is None or not win.alive():
            return
        for gid in reversed(sorted(ids)):
            name = self._gift_name_of(gid)
            if name and win.follow(name):
                break

    def open_levelup(self) -> None:
        """인격 레벨링 경험치 · 학습 티켓 계산기 (별도 창)."""
        if self._hub_open("levelup", state=dict(self.settings.levelup)):
            return
        from .levelupui import LevelUpWindow
        win = getattr(self, "_levelup_win", None)
        if win is not None and win.alive():
            dialogs.bring_front(win.win)  # 최소화돼 있으면 복원
            return
        def _save_levelup(d: dict) -> None:
            self.settings.levelup = d
            self.settings.save()

        self._levelup_win = LevelUpWindow(self.root, float(self.settings.ui_scale), state=dict(self.settings.levelup), on_save=_save_levelup)

    def open_jeongga(self) -> None:
        """정가 계산기 (별도 창). 패스 화면 · 선택 상자 수량은 게임 화면을 한 번 캡처해서 읽는다."""
        if self._hub_open("jeongga", path=str(Path(self.settings.path).parent / "jeongga.json")):
            return
        from .jeonggaui import JeonggaWindow
        win = getattr(self, "_jeongga_win", None)
        if win is not None and win.alive():
            dialogs.bring_front(win.win)
            return
        self._jeongga_win = JeonggaWindow(
            self.root, Path(self.settings.path).parent / "jeongga.json", float(self.settings.ui_scale),
            on_read_pass=lambda: self.worker.command("pass_read"), on_read_boxes=lambda: self.worker.command("box_read"))

    # ---------- Qt 허브 (정가 · 레벨링 · 도감 · 미니를 한 프로세스에서) ----------
    def _hub(self):
        if getattr(self, "_qthub", None) is None:
            self._qthub = qthub.HubClient(self.settings.qt_render)
        return self._qthub

    def _hub_open(self, tool: str, **kw) -> bool:
        """설정에서 켜 두었고 Qt 가 있으면 허브로 연다 (이미 떠 있으면 새 창 없이 앞으로). 못 열면 False -> 기존 Tkinter 창."""
        if not self.settings.qt_tools or not qthub.available():
            return False
        if tool in getattr(self, "_hub_failed", set()):
            return False
        try:
            return self._hub().open(tool, **kw)
        except Exception:  # noqa: BLE001
            return False

    def _hub_event(self, m: dict) -> None:
        ev = m.get("evt")
        if ev == "read":
            self.worker.command("pass_read" if m.get("what") == "pass" else "box_read")
        elif ev == "levelup_save":
            self.settings.levelup = m["state"]
            self.settings.save()
        elif ev == "mini_dex":
            self.open_synth()
        elif ev == "mini_full" or (ev == "closed" and m.get("tool") == "mini"):
            self._leave_mini()
            if ev == "mini_full":
                self._hub().send({"cmd": "close", "tool": "mini"})
        elif ev == "error":
            tool = m.get("tool", "")
            self.info_var.set(f"{tool} Qt 창을 열지 못해 기존 창으로 엽니다")
            if m.get("why") != "render":
                self._hub_failed = getattr(self, "_hub_failed", set()) | {tool}
                {"jeongga": self.open_jeongga, "levelup": self.open_levelup, "dex": self.open_synth}.get(tool, lambda: None)()
            if tool == "mini":
                self._leave_mini()
        elif ev == "render_fallback":  # 그래픽 가속이 안 돼서 software 로 다시 띄웠다 -> 열려 있던 도구를 다시 연다
            for msg in m.get("reopen", []):
                self._hub().open(msg["tool"], **{k: v for k, v in msg.items() if k not in ("cmd", "tool")})
        elif ev == "hub_exit":
            self._leave_mini()  # 허브가 사라져도 메인 창은 반드시 돌려 놓는다

    def _push_mini(self) -> None:
        """미니 오버레이에 게임 상태를 보낸다 (이미 읽은 값만 - 새 OCR 은 없다). 바뀐 때만, 2초에 한 번 이하."""
        h = getattr(self, "_qthub", None)
        if h is None or not h.is_open("mini"):
            return
        try:
            d = self.routes.detail(0)
            packs = d["packs"]
            floor = max(packs) if packs else None
            ids = {g for gl in d["gifts"].values() for g in gl} | set(d["unknown"])
            from . import keywordicons
            kw: dict = {}
            for gid in ids:
                k = keywordicons.keyword_of(self._gift_name_of(gid) or "")
                if k:
                    kw[k] = kw.get(k, 0) + 1
            sw = self.stopwatch.sw
            st = {"floor": floor, "pack": packs[floor].name if floor else "", "difficulty": getattr(self, "_run_difficulty", None),
                  "elapsed": float(sw.elapsed()), "running": bool(sw.running), "total": len(ids), "kw": kw}
        except Exception:  # noqa: BLE001
            return
        if st != getattr(self, "_mini_last", None):
            self._mini_last = st
            h.send({"cmd": "mini_state", "state": st})

    def open_mini(self) -> None:
        """미니 오버레이로 전환: 메인 창은 숨기고(같은 인식 스레드·기록을 그대로 쓴다) 작은 창을 띄운다."""
        if not self._hub_open("mini", prefs=str(Path(self.settings.path).parent / "mini_qml.json")):
            self.info_var.set("미니 오버레이는 도구 탭의 '새 화면 사용'을 켜야 열립니다")
            return
        self._mini_last = None
        self.root.withdraw()
        self.root.after(300, self._push_mini)

    def _leave_mini(self) -> None:
        try:
            if str(self.root.state()) == "withdrawn":
                self.root.deiconify()
                self.root.lift()
        except tk.TclError:
            pass

    def open_synth(self) -> None:
        """합성 E.G.O 기프트 조합식 · 효과 보기 (별도 창)."""
        if self._hub_open("dex", data_dir=str(self.repo.data_dir), user_icon_dir=str(self.repo.user_icon_dir or ""), topmost=bool(self.settings.synth_topmost),
                          prefs=str(Path(self.settings.path).parent / "dex_qml.json")):
            return
        from .synthui import SynthWindow
        win = getattr(self, "_synth_win", None)
        if win is not None and win.alive():
            dialogs.bring_front(win.win)
            win.entry.focus_set()
            return
        def prefs(alpha: float, topmost: bool) -> None:
            self.settings.synth_alpha, self.settings.synth_topmost = alpha, topmost
            self.settings.save()

        def glass_prefs(on: bool, level: float) -> None:
            self.settings.synth_glass, self.settings.synth_glass_level = on, level
            self.settings.save()

        self._synth_win = SynthWindow(self.root, float(self.settings.ui_scale), alpha=self.settings.synth_alpha,
                                      topmost=self.settings.synth_topmost, on_prefs=prefs,
                                      glass=self.settings.synth_glass, glass_level=self.settings.synth_glass_level,
                                      on_glass=glass_prefs, icon_of=self._synth_icon, rows=giftcatalog.from_repo(self.repo),
                                      pack_of=self._synth_packs)

    def _synth_packs(self, name: str):
        """조합 재료 이름 -> 그 기프트가 나오는 팩들 [(팩 이름, 표지 그림)]. 일반 기프트나 합성 기프트면 빈 목록
        (특정 팩에서만 나오는 기프트만). '~ BokGak' 팩은 기본 팩과 같은 것으로 보고 하나로 묶는다."""
        from .repository import normalize
        from .synthdata import SYNTH
        key = normalize(name.rstrip("+"))
        if any(normalize(r["name"]) == key for r in SYNTH) or any(normalize(g.name.rstrip("+")) == key for g in self.repo.general):
            return []
        out, seen = [], set()
        for p in self.repo.packs:
            if any(normalize(g.name.rstrip("+")) == key for g in p.gifts):
                base = p.pack_name.replace(" BokGak", "").strip()
                if base in seen:
                    continue
                seen.add(base)
                try:
                    cover = self.repo.load_pack_cover(p)
                except Exception:  # noqa: BLE001
                    cover = None
                out.append((base, cover))
        return out

    def _synth_icon(self, name: str):
        """기프트 도감에 보일 그림: 위키 원본(assets/ego_icons) -> 없으면 팩 기프트 그림 (이름이 같은 것)."""
        from . import egoicons
        from .repository import normalize
        img = egoicons.load(name)
        if img is not None:
            return img
        key = normalize(name)
        for p in self.repo.packs:
            for g in p.gifts:
                if g.icon and normalize(g.name) == key:
                    return self.repo.load_gift_icon(g)
        return None

    def open_schema(self) -> None:
        """고난 카드 비교 화면 (덱 메모처럼 메인 창 안에서 바뀐다)."""
        if getattr(self, "_schema_win", None) is not None and self._schema_win.alive():
            return
        self._schema_win = SchemaView(self.root, self._controls, Path(self.settings.path).parent / "schema.json",
                                      float(self.settings.ui_scale), on_close=self._schema_closed, on_read=self._schema_read,
                                      last_rows=lambda: self._last_schema[0] if self._last_schema else None)

    def _schema_read(self, n: int, floor=None) -> None:
        self.worker.schema_n = n
        self.worker.schema_floor = floor
        self.worker.command("schema")

    def _on_schema_cards(self, rows, n: int, floor_hint, auto: bool) -> None:
        from . import schema as S

        self._last_schema = (rows, n)
        win = getattr(self, "_schema_win", None)
        alive = win is not None and win.alive()
        if not auto:
            if alive:
                win.apply_read(rows)
            return
        # 하드/노멀은 테마팩 선택 화면 위쪽의 HARD / NORMAL 표시로 판단한다 (아직 못 봤으면 고난 카드 수: 하드 4장, 노멀 3장)
        diff = getattr(self, "_run_difficulty", None)
        hard = (diff == "hard") if diff else n == 4
        label = ("하드" if hard else "노멀")

        def say(short: str, long: str) -> None:
            self.info_var.set(short)  # 메인 창 안내 줄은 짧게
            if alive:
                win.say(long)  # 고난 화면을 보고 있으면 메인 창의 안내 줄은 가려져 있으니 자세한 설명은 여기에

        if not rows or not any(r.L or r.any() or r.snapped for r in rows):
            say(f"{label} 화면 인식: 글자 못 읽음", f"{label} 고난 화면({n}장)은 찾았지만 글자를 읽지 못했어요. '현재 화면에서 읽기'를 눌러 보세요.")
            return
        known = bool(floor_hint) and 1 <= floor_hint <= 4
        if known:
            mode_key, page_key = ("hard", f"h{floor_hint}") if hard else ("main", f"f{floor_hint}")
            where = f"{label} {floor_hint}층"
            note = f"자동으로 읽었어요 ({where}). 층이 다르면 맞는 층을 고르고 '방금 읽은 값 입력'을 눌러 주세요."
        elif alive and win.current_cards() == n:
            # 층을 모르거나 표 밖이면, 지금 보고 있는 층에 넣는다 (카드 수가 같을 때만)
            from .schemadata import table_floor
            from .schemaocr import refit

            mode_key, page_key = win.state.mode, win._page_key()
            tf = table_floor(page_key)
            if tf is not None:
                rows = refit(rows, tf)
            where = "지금 보고 있는 층"
            note = "자동으로 읽어서 지금 보고 있는 층에 넣었어요. 층이 다르면 맞는 층을 고르고 '방금 읽은 값 입력'을 눌러 주세요."
        else:
            say(f"{label} 화면 인식: 층 확인 필요", f"{label} 고난 화면({n}장)을 읽었는데 층을 몰라서 넣지 못했어요. 고난 탭에서 층을 고르고 '방금 읽은 값 입력'을 눌러 주세요.")
            return
        if alive:
            win.auto_apply(mode_key, page_key, rows, note)
        else:
            from .schemaocr import apply_rows

            path = Path(self.settings.path).parent / "schema.json"
            st = S.load(path)
            apply_rows(st.cards(mode_key, page_key), rows)
            st.mode = mode_key
            st.page[mode_key] = page_key
            S.save(path, st)
        self.info_var.set(f"{label} 화면 인식: {n}장 입력")

    def _schema_closed(self) -> None:
        self._schema_win = None

    def _deck_closed(self) -> None:
        self._deck_win = None

    def _mask_rect(self):
        """오버레이는 녹화·스크린샷에 게임과 같이 찍힌다. 그 대신 인식할 때는 오버레이 자리를 가려서 읽는다."""
        return self.overlay.rect if self.overlay.visible else None

    # ---------- 이벤트 ----------
    def _on_alpha(self, _v=None) -> None:
        a = float(self.alpha_var.get())
        self.settings.alpha = a
        self.overlay.set_alpha(a)

    def _on_pos(self) -> None:
        self.settings.overlay_side = self.side_var.get()
        self.settings.overlay_y = float(self.ypos_var.get())
        self.settings.save()
        self.minimap.set(self.settings.overlay_side, self.settings.overlay_y)
        self._redraw()

    def _follow(self) -> None:
        """게임 창이 움직이거나 가려지면 오버레이가 같이 따라가게 한다 (0.2초마다)."""
        try:
            self._sync_monitor_dpi()
            probe = getattr(self.worker, "probe", None)
            res = probe() if probe else None
            if res is not None:
                rect, active = res
                self._follow_marks(rect, active)
                self._follow_shop(rect, active)
                showing = self.last_action is not None and self.last_action.kind == "show"
                if rect is None or (self.settings.hide_when_inactive and not active):
                    if self.overlay.visible and showing:
                        self.overlay.hide()
                        self._hidden_by_follow = True
                else:
                    changed = rect != self.last_geo
                    if changed:
                        self.last_geo = rect
                    if showing and (changed or self._hidden_by_follow):
                        self._render(self.last_action, self.last_geo)
                    self._hidden_by_follow = False
        except Exception:  # noqa: BLE001
            pass
        finally:
            self.root.after(200, self._follow)

    def _on_ui_scale(self, _e=None) -> None:
        self.settings.ui_scale = float(self.ui_var.get())
        self.settings.ui_scale_user = True
        self.settings.save()
        self._apply_ui_scale()

    def _on_scale(self, _e=None) -> None:
        self.settings.icon_scale = float(self.scale_var.get())
        self.settings.save()
        self._redraw()

    def _sync(self) -> None:
        self.info_var.set("GitHub 에서 데이터를 확인하는 중…")
        self.worker.command("sync")

    # ---------- 프로그램(exe) 업데이트 ----------
    def _post(self, kind: str, text: str = "", payload=None) -> None:
        self.out_q.put(Msg(kind, text, payload=payload))

    def _update_check(self) -> None:
        reason = updater.can_self_update()
        if reason:
            self.info_var.set(reason)
            return
        self.info_var.set("개선된 거던바가 나왔는지 보는 중…")

        def job():
            try:
                info = updater.check_latest()
            except updater.UpdateError as e:
                self._post("info", str(e))
                return
            except Exception as e:  # noqa: BLE001
                self._post("info", f"확인하지 못했어요: {e!r}")
                return
            if info is None:
                self._post("info", f"이미 가장 새로운 거던바예요 (v{__version__})")
            else:
                self._post("update_available", payload=info)

        threading.Thread(target=job, daemon=True, name="update-check").start()

    def _ask_update(self, info) -> None:
        notes = (info.notes or "").strip()
        if len(notes) > 3000:  # 길어도 본문만 스크롤되므로 넉넉히 보여 준다
            notes = notes[:3000] + "…"
        if dialogs.is_open("update"):  # 패치 내역 창은 하나만: 이미 떠 있으면 앞으로만 올린다
            dialogs.raise_open("update")
            return
        ok = dialogs.ask(
            self.root, "개선된 거던바",
            f"개선된 거던바 {info.tag} 이(가) 나왔어요! (지금 v{__version__})\n\n{notes}\n\n"
            "받아서 바꿀까요?\n"
            "(받은 파일은 SHA-256 해시를 확인하고 바꿔요. 설정·데이터는 그대로 유지돼요)",
            ok_text="예", cancel_text="아니요", default_ok=True, ok_accent=True, key="update",
        )
        if ok:
            self._update_download(info)
        else:
            self.info_var.set("괜찮아요, 다음에 받을게요.")

    def _startup_update_check(self) -> None:
        """켤 때 한 번 조용히 확인한다. 새 버전이 있을 때만 알리고, 없거나 실패하면 아무 말도 하지 않는다."""
        auto = bool(getattr(self.settings, "auto_update", False))
        if not (auto or getattr(self.settings, "startup_update_check", True)) or updater.can_self_update():
            return

        def job():
            try:
                info = updater.check_latest()
            except Exception:  # noqa: BLE001  (인터넷 없음 등은 조용히 넘어간다)
                return
            if info is None:
                return
            # 자동 받기: 같은 버전은 한 번만 시도한다 (바꾸기가 실패해도 켤 때마다 재시작을 반복하지 않도록)
            if auto and info.tag != getattr(self.settings, "auto_update_tag", ""):
                self._post("update_auto", payload=info)
            else:
                self._post("update_notice", payload=info)

        threading.Thread(target=job, daemon=True, name="startup-update-check").start()

    def _startup_pack_check(self) -> None:
        """켤 때 이틀에 한 번, 새 팩 정보가 올라왔는지 조용히 본다. 있을 때만 묻고, 없거나 연결이 안 되면 아무 말도 하지 않는다."""
        import datetime

        if not getattr(self.settings, "startup_pack_check", True):
            return
        today = datetime.date.today().isoformat()
        try:  # 이틀에 한 번: 마지막 확인 뒤 2일이 지나야 다시 본다
            last = datetime.date.fromisoformat(getattr(self.settings, "pack_check_day", ""))
            if (datetime.date.today() - last).days < 2:
                return
        except ValueError:
            pass

        def job():
            try:
                upd = sync.check_pack_update(self.repo)
            except Exception:  # noqa: BLE001
                return  # 인터넷이 안 되면 오늘은 다시 본다 (날짜를 적지 않는다)
            self._post("pack_check_done", today)
            if upd is not None:
                self._post("pack_update", payload=upd)

        threading.Thread(target=job, daemon=True, name="pack-check").start()

    def _ask_pack_update(self, upd) -> None:
        extra = ""
        if upd.new_packs:
            names = ", ".join(upd.names) + (" 등" if upd.new_packs > len(upd.names) else "")
            extra = f"새 팩 {upd.new_packs}개: {names}\n"
        if dialogs.is_open("packupdate"):
            dialogs.raise_open("packupdate")
            return
        ok = dialogs.ask(
            self.root, "새 팩 정보",
            f"새 팩 정보가 올라왔어요.\n{extra}\n지금 팩 데이터를 업데이트할까요?\n"
            "(팩·기프트 이름, 그림, 층 정보를 받아요. 내 덱 메모와 설정은 그대로 유지돼요)",
            ok_text="예", cancel_text="아니요", default_ok=True, ok_accent=True, key="packupdate",
        )
        if ok:
            self._sync()
        else:
            self.info_var.set("괜찮아요, 도구 탭의 '데이터 업데이트'로 나중에 받을 수 있어요.")

    def _show_update_toast(self, info) -> None:
        """창 아래쪽에 3초 동안 뜨는 알림. 누르면 업데이트 안내 창이 열린다."""
        self.info_var.set(f"개선된 거던바 {info.tag} 이(가) 나왔어요 (도구 탭에서 받을 수 있어요)")
        self._hide_toast()
        t = tk.Label(
            self.root, text=f"개선된 거던바 {info.tag} 정보를 관측했습니다.\n(누르면 받기 안내가 열려요)",
            bg=PANEL, fg=GOLD, justify="center", cursor="hand2", padx=16, pady=10,
            highlightthickness=1, highlightbackground=GOLD, font=self._small_font,
        )
        t.place(relx=0.5, rely=0.97, anchor="s")
        t.lift()
        t.bind("<Button-1>", lambda _e: (self._hide_toast(), self._ask_update(info)))
        self._toast = t
        self._toast_after = self.root.after(3000, self._hide_toast)

    def _hide_toast(self) -> None:
        after = getattr(self, "_toast_after", None)
        if after is not None:
            try:
                self.root.after_cancel(after)
            except Exception:  # noqa: BLE001
                pass
            self._toast_after = None
        t = getattr(self, "_toast", None)
        if t is not None:
            try:
                t.destroy()
            except tk.TclError:
                pass
            self._toast = None

    def _update_download(self, info) -> None:
        self.info_var.set(f"개선된 거던바 {info.tag} 받는 중")

        def progress(done: int, total: int) -> None:
            if total:
                self._post("info", f"개선된 거던바 {info.tag} " + displaytext.progress("받는 중", done, total))

        def job():
            try:
                staged = updater.download_and_stage(info, progress)
            except updater.UpdateError as e:
                self._post("update_failed", str(e))
                return
            except Exception as e:  # noqa: BLE001
                self._post("update_failed", f"받지 못했어요: {e!r}")
                return
            self._post("update_ready", payload=(info, staged))

        threading.Thread(target=job, daemon=True, name="update-download").start()

    def preview(self) -> None:
        pack = next((p for p in self.repo.packs if p.gifts), None)
        acquired = frozenset([pack.gifts[0].id]) if pack else frozenset()
        act = Action("show", pack, acquired, empty_message=pack is None)
        geo = self.last_geo or (0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight())
        self._render(act, geo)
        self.root.after(4000, lambda: self._redraw())

    # ---------- 렌더링 ----------
    def _render(self, action: Action, geo) -> None:
        left, top, w, h = geo
        icon_px = icon_size_for_height(h, self.settings.icon_scale)
        rec = bool(action.pack) and self.decks.recommends(action.floor, action.pack.pack_id)
        if not (action.pack and action.pack.gifts) and not rec:  # 고유 기프트가 없는 팩이면 '고유에깊 없음' 창도 띄우지 않는다
            self.overlay.hide()
            return
        img = render_overlay(self.repo, action.pack, action.acquired, icon_px, action.empty_message, rec)
        # 기본: 게임 영역 좌측 벽, 높이의 25% 지점 (원본과 동일). 좌/우, 세로 위치는 설정에서 변경
        x = left if self.settings.overlay_side != "right" else left + w - img.width
        self.overlay.show(img, x, top + round(h * float(self.settings.overlay_y)))

    def _follow_marks(self, rect, active) -> None:
        """추천 카드 테두리: 게임 창이 내려가거나 가려지면 바로 숨기고, 창이 움직이면 같이 옮긴다."""
        if self._marks_payload is None:
            return
        gone = rect is None or (self.settings.hide_when_inactive and not active)
        if gone:
            if self.reco_marks.visible:
                self.reco_marks.hide()
                self._marks_key = None
            return
        if rect != self._marks_geo or not self.reco_marks.visible:
            self._on_pack_select(self._marks_payload, rect)

    def _on_shop(self, on: bool, geo) -> None:
        """상점 화면에 들어오거나 나갔다 (워커가 알려 준다)."""
        self._shop_on = bool(on and geo)
        self._shop_geo = tuple(geo) if (on and geo) else None
        self._render_shop()

    def _follow_shop(self, rect, active) -> None:
        """상점 스킬 목표: 게임 창이 내려가거나 가려지면 숨기고, 창이 움직이거나 덱의 목표가 바뀌면 다시 그린다."""
        if not self._shop_on:
            return
        if rect is None or (self.settings.hide_when_inactive and not active):
            if self.skill_marks.visible:
                self.skill_marks.hide()
                self._shop_key = None
            return
        if tuple(rect) != self._shop_geo:
            self._shop_geo = tuple(rect)
        self._render_shop()

    def _render_shop(self) -> None:
        skills = self.decks.reco_skills() if self._shop_on and self._shop_geo else []
        if not skills or not any(c is not None for c in skills):
            if self.skill_marks.visible or self._shop_key is not None:
                self.skill_marks.hide()
                self._shop_key = None
            return
        key = (self._shop_geo, tuple(skills))
        if key == self._shop_key and self.skill_marks.visible:
            return
        self._shop_key = key
        left, top, w, h = self._shop_geo
        self.skill_marks.show(render_skill_targets((w, h), skills), left, top)

    def _on_pack_select(self, payload, geo) -> None:
        """팩 선택 화면: 추천 덱에 든 팩의 카드에 금색 테두리를 씌운다."""
        self._marks_payload = payload if geo else None
        self._marks_geo = tuple(geo) if geo else None
        rects = []
        if payload is not None and geo:
            floor, entries = payload
            rects = [tuple(card) for card, pid in entries if pid and self.decks.recommends(floor, pid)]
        if not rects:
            if self._marks_key is not None:
                self.reco_marks.hide()
                self._marks_key = None
            return
        key = (tuple(geo), tuple(rects))
        if key == self._marks_key:
            return
        self._marks_key = key
        left, top, w, h = geo
        self.reco_marks.show(render_reco_marks((w, h), rects), left, top)

    def _redraw(self) -> None:
        """현재 상태 기준으로 오버레이를 다시 그림 (크기 변경/미리보기 종료 후)."""
        if self.last_action is not None and self.last_action.kind == "show" and self.last_geo:
            self._render(self.last_action, self.last_geo)
        else:
            self.overlay.hide()

    def _handle(self, msg: Msg) -> None:
        if msg.kind.startswith("startpick_"):  # 녹화 영상과 대조할 수 있게 캡처·판정 시각(msg.text)과 함께 남긴다
            log.info("시작선택 처리 %s %s | %s", msg.kind, msg.payload, msg.text)
        if msg.kind == "overlay":
            act = msg.action
            if msg.geometry:
                self.last_geo = msg.geometry
            if act is None:
                return
            self.last_action = act
            if act.kind == "show" and self.last_geo:
                self._render(act, self.last_geo)
            else:
                self.overlay.hide()
        elif msg.kind == "status":
            self._set_status(msg.text)
            if msg.payload:
                fl, pid = msg.payload
                pack = self.repo.get_pack_by_id(pid) if pid else None
                if pack is not None and self.routes.observe(fl, pid, pack.pack_name):
                    self._refresh_routes()
        elif msg.kind == "observed":
            self._on_observed(msg.payload)
        elif msg.kind == "startpick_confirm":
            ids, missed = msg.payload[0], msg.payload[1]
            self._apply_start_pick(ids, missed)
        elif msg.kind == "startpick_gift":
            self._on_start_choice_gift(msg.payload)
        elif msg.kind == "startpick_reset":
            self._reset_start_pick_round(msg.payload)
        elif msg.kind == "bonus_gift":
            self._on_bonus_gift(msg.payload)
        elif msg.kind == "bonus_reset":
            self._reset_bonus_round(msg.payload)
        elif msg.kind == "startpick_hold":
            self._hold_late_gifts(msg.payload)
        elif msg.kind == "startpick_ask":
            self._ask_start_pick(*msg.payload)
        elif msg.kind == "shop":
            self._on_shop(msg.payload, msg.geometry)
        elif msg.kind == "party":
            if self.routes.save_party(msg.payload):
                self.info_var.set("편성 화면에서 인격 그림 12장을 저장했어요")
                self._refresh_routes()
                win = getattr(self, "_route_win", None)
                if win is not None and win.alive():
                    win.refresh()
        elif msg.kind == "blessings":
            if msg.text == "update":  # 같은 가호 화면에서 값이 바뀌었다 (판은 그대로): 현재 판의 가호만 고친다
                self.routes.set_run_blessings(msg.payload, new_run=False)
            else:
                self._pick_ask = None
                self._hide_pick_card()
                self._obs_last = {}  # 새 판: 지난 판에서 읽은 시작 기프트는 덱 메모에서 다시 붙이지 않는다
                self._bonus_saved, self._bonus_round = [], None
                self.routes.set_run_blessings(msg.payload, new_run=(msg.text != "late"))
            win = getattr(self, "_route_win", None)
            if win is not None and win.alive():
                win.refresh()
        elif msg.kind == "party_names":
            if self.routes.party:
                self.routes.set_party_names(msg.payload)
                win = getattr(self, "_route_win", None)
                if win is not None and win.alive():
                    win.refresh()
        elif msg.kind == "gifts":
            ids, fl = msg.payload
            if msg.text == "acquire":
                ok = self.routes.add_before_first_floor(ids)
                ok = ok or self.routes.add_gifts(fl, ids)
            elif msg.text == "observe":
                ok = self.routes.see_start_gifts(START_KEY, ids)
            elif msg.text == "startpick":
                ok = False  # 시작 선택 기프트는 시작 관측까지만 기록한다 (선택 화면에서 읽은 것은 따로 적지 않는다)
            else:
                ok = self.routes.note_owned(ids)
            if ok:
                self._refresh_routes()
                win = getattr(self, "_route_win", None)
                if win is not None and win.alive():
                    win.refresh()
                if msg.text in ("acquire", "startpick"):
                    self._synth_follow(ids)
        elif msg.kind == "difficulty":
            self._run_difficulty = msg.payload if msg.payload in ("hard", "normal") else None
        elif msg.kind == "pack_select":
            self._on_pack_select(msg.payload, msg.geometry)
        elif msg.kind == "run_event":
            if msg.text == "start":
                if self.stopwatch.auto_start(float(msg.payload or 0)):
                    self.info_var.set("편성 확인 화면이 닫혀서 스톱워치를 자동으로 시작했어요")
            elif msg.text == "end":
                self.routes.mark_end(time.time() - float(msg.payload or 0))
                stopped = self.stopwatch.auto_stop(float(msg.payload or 0))
                if stopped:
                    self.info_var.set("탐사 완료 화면이 나와서 스톱워치를 자동으로 멈췄어요")
                self._auto_new_run("탐사 완료 화면이 나와서 스톱워치를 자동으로 멈추고" if stopped else "탐사 완료 화면이 나와서")
            elif msg.text == "cancel":
                if self.stopwatch.auto_cancel():
                    self.info_var.set("편성 화면으로 돌아와서 자동 시작을 취소했어요")
        elif msg.kind == "capture":
            self.cap_var.set(msg.text)
        elif msg.kind in ("info", "ocr"):
            self.info_var.set(msg.text)
        elif msg.kind == "update_available":
            self._ask_update(msg.payload)
        elif msg.kind == "pack_check_done":
            self.settings.pack_check_day = msg.text
            self.settings.save()
        elif msg.kind == "pack_update":
            self._ask_pack_update(msg.payload)
        elif msg.kind in ("jeongga_pass", "jeongga_boxes"):
            win = getattr(self, "_jeongga_win", None)
            if win is not None and win.alive():
                (win.apply_pass if msg.kind == "jeongga_pass" else win.apply_boxes)(msg.payload)
            elif getattr(self, "_qthub", None) is not None and self._qthub.is_open("jeongga"):
                rd = msg.payload
                if msg.kind == "jeongga_pass":
                    self._qthub.send({"cmd": "read_result", "what": "pass", "rd": {"is_pass_screen": bool(rd.is_pass_screen), "level": rd.level, "xp": rd.xp, "paid": rd.paid}})
                else:
                    self._qthub.send({"cmd": "read_result", "what": "box", "rd": {"found": bool(rd.found), "count": rd.count}})
        elif msg.kind == "schema_cards":
            self._on_schema_cards(*msg.payload)
        elif msg.kind == "update_notice":
            self._show_update_toast(msg.payload)
        elif msg.kind == "update_auto":
            self.settings.auto_update_tag = msg.payload.tag
            self.settings.save()
            self._auto_applying = True
            self._update_download(msg.payload)
        elif msg.kind == "update_failed":
            self.info_var.set("받지 못했어요")
            if getattr(self, "_auto_applying", False):
                self._auto_applying = False  # 자동 받기는 조용히 실패하고, 도구 탭에서 직접 받을 수 있다
                self.info_var.set(f"자동으로 받지 못했어요 ({msg.text.splitlines()[0]}). 도구 탭에서 직접 받아 보세요")
            else:
                dialogs.notice(self.root, "개선된 거던바", msg.text)
        elif msg.kind == "update_ready":
            info, (src, work) = msg.payload
            if not getattr(self, "_auto_applying", False):
                dialogs.notice(
                    self.root, "개선된 거던바",
                    f"개선된 거던바 {info.tag} 받기와 해시 확인을 마쳤어요.\n확인을 누르면 잠깐 꺼졌다가 새 거던바로 바뀌어 다시 켜져요.",
                )
            self._auto_applying = False
            try:
                updater.apply_and_restart(src, work)
            except Exception as e:  # noqa: BLE001
                updater.discard(work)  # 받아 둔 zip/압축 해제본 정리
                dialogs.notice(self.root, "개선된 거던바", str(e) if isinstance(e, updater.UpdateError) else f"바꾸기를 시작하지 못했어요: {e!r}")
                return
            self.close()
        elif msg.kind == "fatal":
            self.status_var.set("OCR 를 사용할 수 없습니다")
            self.sub_var.set("")
            self.info_var.set(msg.text)
            if not self._fatal_shown:
                self._fatal_shown = True
                dialogs.notice(self.root, "거던바 PC", msg.text)

    def _apply_start_pick(self, ids, missed: int, prefix: str = "") -> None:
        """확정(자동 또는 사용자가 확인한) 시작 선택 기프트를 기록·덱 메모에 적고 안내한다 (두 안내가 다 보이게 합친다)."""
        added = self.routes.confirm_start_pick(ids)
        note = prefix + self._start_pick_note(len(ids), added, missed, getattr(self.routes, "last_moved", 0))
        deck_note = self._on_observed(("startpick", list(ids)), announce=False) if ids else None  # 덱 메모에도 같은 규칙
        self._ack_pending = True  # 저장을 마쳤다: 큐를 다 비운 뒤 워커에 알려 임시 파일을 지우게 한다
        self.info_var.set(note + (f" · {deck_note}" if deck_note else ""))
        if added:
            self._refresh_routes()
            win = getattr(self, "_route_win", None)
            if win is not None and win.alive():
                win.refresh()

    def _on_start_choice_gift(self, payload) -> None:
        """'선택 N/3' 카드 화면 뒤에 뜬 획득 팝업의 기프트 = 시작 선택. 하나씩 기록하고 덱 메모에도 붙인다.
        고르기가 0/3 에서 다시 시작됐으면(round 가 바뀜) 앞 줄에서 적은 시작 선택은 비우고 새로 적는다."""
        gid, rnd = payload if isinstance(payload, tuple) else (payload, 0)
        if getattr(self, "_pick_round", None) not in (None, rnd):
            self.routes.reset_start_pick()
        self._pick_round = rnd
        was_there = gid in self.routes.gifts.get(PICK_KEY, [])  # 확정 때 이미 적었다면 안내를 덮어쓰지 않는다
        added = self.routes.confirm_start_pick([gid])
        self._ack_pending = True
        picks = list(self.routes.gifts.get(PICK_KEY, []))
        deck_note = self._on_observed(("startpick", picks), announce=False) if picks else None
        gift = self.repo.get_gift(gid)
        name = getattr(gift, "name", "") or gid
        n = len(picks)
        if was_there and not added:
            return
        text = (f"시작 선택 {n}/3 기록: {name}" if added else f"시작 선택 기프트 '{name}'은 3개를 넘거나 직접 고친 목록이라 새로 기록하지 않았어요")
        if added and getattr(self.routes, "last_moved", 0):
            text += " (1층에 먼저 적혀 있어서 시작 선택으로 옮겼어요)"
        self.info_var.set(text + (f" · {deck_note}" if deck_note else ""))
        if added:
            self._refresh_routes()
            win = getattr(self, "_route_win", None)
            if win is not None and win.alive():
                win.refresh()

    def _reset_start_pick_round(self, rnd) -> None:
        """고르기가 0/3 에서 새로 시작됐다: 앞 라운드에서 적은 시작 선택·덱 메모를 바로 버린다 (직접 고친 목록은 건드리지 않는다)."""
        self._pick_round = rnd
        self._pick_ask = None
        self._hide_pick_card()
        if self.routes.reset_start_pick():
            self._refresh_routes()
        last = getattr(self, "_obs_last", None) or {}
        if self.decks.decks and any(k[1] == "startpick" for k in last):
            self._on_observed(("startpick", []), announce=False)  # 덱 메모에서도 앞 라운드 항목을 뺀다

    def _on_bonus_gift(self, payload) -> None:
        """가호 보너스 보상 선택(큰 카드 3장) 뒤 팝업의 기프트: 시작 선택이 아니라 1층 앞 획득으로 적는다. 앞 라운드를 되돌릴 수 있게 적은 id 를 기억한다."""
        gid, rnd = payload if isinstance(payload, tuple) else (payload, 0)
        saved = getattr(self, "_bonus_saved", None)
        if saved is None:
            saved = self._bonus_saved = []
        if getattr(self, "_bonus_round", None) not in (None, rnd) and saved:
            self.routes.remove_gifts(saved)
            saved.clear()
        self._bonus_round = rnd
        known = gid in {g for gl in self.routes.gifts.values() for g in gl}
        if not known and self._release_held([gid]):
            saved.append(gid)

    def _reset_bonus_round(self, rnd) -> None:
        """보너스 선택이 0/3 에서 새로 시작됐다: 앞 라운드에서 적은 기프트를 되돌린다 (받지 않은 것이다)."""
        saved = getattr(self, "_bonus_saved", None) or []
        if saved and self.routes.remove_gifts(saved):
            self._refresh_routes()
        if saved:
            saved.clear()
        self._bonus_round = rnd

    def _hold_late_gifts(self, ids) -> None:
        """기준 30초를 넘겨 받은 기프트: 확인 카드가 있으면 거기에 모으고(일반 저장은 보류), 카드가 이미 끝났으면 일반 경로로 적는다."""
        ask = getattr(self, "_pick_ask", None)
        if ask is not None:
            ask["held"] = list(dict.fromkeys(list(ask.get("held", [])) + list(ids)))
        else:
            self._release_held(ids)

    def _release_held(self, ids) -> bool:
        """보류해 둔 기프트를 일반 경로로 적는다: 1층 앞 기록이 안 되면(카드가 열린 사이 1층 팩 기록이 생겼다 등) 일반 층 기록으로 넘긴다."""
        ids = set(ids)
        ok = self.routes.add_before_first_floor(ids)
        if not ok:
            cur = self.routes.current
            ok = self.routes.add_gifts(max(cur) if cur else None, ids)
        if ok:
            self._refresh_routes()
        return ok

    def _ask_start_pick(self, ids, missed: int, why: str) -> None:
        """자동으로 저장하지 않은 시작 선택 기프트: 조용히 버리지 않고 거던바 안 확인 카드로 맡긴다 (별도 창·포커스 이동 없음)."""
        if ids and set(ids) <= set(self.routes.gifts.get(PICK_KEY, [])):
            self._ack_pending = True  # 이미 시작 선택에 적힌 목록이다: 같은 목록으로 다시 묻지 않는다 (선택 화면을 다시 거쳐 가는 경우)
            return
        self._pick_ask = {"ids": list(ids), "missed": int(missed), "why": why, "held": []}
        if not ids:
            self._hide_pick_card()
            self.info_var.set(f"시작 선택 기프트를 읽지 못해서 저장하지 않았어요 ({why})")
            return
        self.info_var.set(f"시작 선택 기프트 {len(ids)}개를 읽었지만 저장 전에 확인이 필요해요 ({why})")
        self._show_pick_card()

    def _pick_ask_confirm(self, selected) -> None:
        ask = getattr(self, "_pick_ask", None)
        if not ask:
            return
        self._ack_pending = True  # 사용자가 확인했다 (저장 또는 모두 뺌): 임시 파일을 지워도 된다
        keep = [g for g in ask["ids"] if g in set(selected)]  # 체크를 푼 기프트는 뺀다
        keep += [g for g in ask.get("held", []) if g not in keep and g not in ask["ids"]]  # 늦게 받아 보류해 둔 기프트는 목록에 없어도 함께
        self._pick_ask = None
        self._hide_pick_card()
        if not keep:
            self.info_var.set("시작 선택 기프트를 모두 빼서 기록하지 않았어요")
            return
        dropped = len(ask["ids"]) - len(keep)
        self._apply_start_pick(keep, ask["missed"], prefix=(f"(빼 둔 {dropped}개 제외) " if dropped else ""))

    def _pick_ask_dismiss(self) -> None:
        ask = getattr(self, "_pick_ask", None)
        self._ack_pending = True  # 무시도 확인이다
        if ask:
            if ask.get("held"):
                self._release_held(ask["held"])  # 무시해도 실제로 받은 기프트는 일반 경로(1층)로 적는다
            self._pick_ask = None
            self.info_var.set("시작 선택 기프트 기록을 건너뛰었어요 (무시)")
        self._hide_pick_card()

    def _show_pick_card(self) -> None:
        from .pickcard import PickCard
        self._hide_pick_card()
        ask = self._pick_ask
        items = []
        for g in ask["ids"]:
            gift = self.repo.get_gift(g)
            items.append((g, getattr(gift, "name", "") or g))
        note = f"{ask['why']}. 빼려면 체크를 풀고 '기록'을 누르세요."
        self._pick_card = PickCard(self._pick_host, items, note, self._pick_ask_confirm, self._pick_ask_dismiss)
        self._pick_card.pack(fill="x", pady=(6, 0))
        self.root.after_idle(self._reserve_status_height)

    def _hide_pick_card(self) -> None:
        card = getattr(self, "_pick_card", None)
        if card is not None:
            try:
                card.destroy()
            except tk.TclError:
                pass
            self._pick_card = None

    @staticmethod
    def _start_pick_note(read: int, added: int, missed: int, moved: int = 0) -> str:
        """시작 선택 확정 안내: 읽은 수와 새로 기록한 수를 따로 말한다 (0개도 알린다)."""
        if read == 0:
            return "시작 선택 기프트를 읽지 못했어요 (3칸 모두 못 읽음)"
        s = f"시작 선택 기프트 {read}개를 읽었고 새로 기록한 건 {added}개예요"
        if moved:
            s += f" · 1층에 먼저 적혀 있던 {moved}개는 시작 선택으로 옮겼어요"
        if added == 0:
            s += " (이미 시작 선택에 적혀 있거나 다른 층에 적혀 있거나 직접 고친 목록이에요)"
        if missed:
            s += f" · 못 읽은 칸 {missed}개"
        return s

    def _on_observed(self, payload, announce: bool = True) -> Optional[str]:
        """시작 선택 화면 / 별빛 기프트 관측 화면에서 읽은 기프트를 지금 고른 덱에 붙인다.
        두 화면이 서로 덮어쓰지 않도록, 같은 화면에서 전에 읽은 것만 바꿔 넣는다."""
        source, gift_ids = payload if isinstance(payload, tuple) else ("observe", payload)
        if not self.decks.decks:
            return None
        idx = self.decks.selected
        last = getattr(self, "_obs_last", None)
        if last is None:
            last = self._obs_last = {}
        # 출처별로 읽은 순서를 따로 기억해, 덱에는 관측 → 시작 선택 순서로 붙인다.
        olds = set(last.get((idx, "observe"), [])) | set(last.get((idx, "startpick"), []))
        last[(idx, source)] = list(dict.fromkeys(gift_ids)) if isinstance(gift_ids, (list, tuple)) else sorted(gift_ids)
        new = []
        for src in ("observe", "startpick"):  # 관측 -> 시작 선택
            new += [g for g in last.get((idx, src), []) if g not in new]
        keep = [g for g in self.decks.decks[idx].observed if g not in olds and g not in new]
        merged = keep[: max(0, 6 - len(new))] + new
        if self.decks.set_observed(idx, merged):
            n = len(self.decks.decks[idx].observed)
            note = f"시작 기프트 {n}개를 '{self.decks.decks[idx].name}' 덱에 저장했어요"
            if announce:
                self.info_var.set(note)
            if self._deck_win is not None and self._deck_win.alive():
                self._deck_win.refresh()
            return note
        return None

    def _flush_pending_ack(self) -> None:
        if getattr(self, "_ack_pending", False):
            self._ack_pending = False
            w = getattr(self, "worker", None)
            if w is not None:
                w.command("startpick_ack")

    def _poll(self) -> None:
        try:
            while True:
                self._handle(self.out_q.get_nowait())
        except queue.Empty:
            pass
        self._flush_pending_ack()
        h = getattr(self, "_qthub", None)
        if h is not None:
            h.drain(self._hub_event)
            self._mini_tick = getattr(self, "_mini_tick", 0) + 1
            if self._mini_tick % 20 == 0:
                self._push_mini()
        self.root.after(100, self._poll)

    def run(self) -> None:
        try:
            updater.cleanup_stale()  # 예전 업데이트 찌꺼기 정리
        except Exception:  # noqa: BLE001
            pass
        try:  # 지난 번 바꾸기가 실패했다면 이유를 알려 준다
            ef = app_dir() / "update_error.txt"
            if ef.is_file():
                self.info_var.set(ef.read_text(encoding="utf-8-sig", errors="replace").strip()[:300])
        except Exception:  # noqa: BLE001
            pass
        self.worker.start()
        self.root.after(100, self._poll)
        self.root.after(200, self._follow)
        self.root.after(1500, self._startup_update_check)
        self.root.after(5000, self._startup_pack_check)
        self.root.after(2500, self._telemetry_startup)
        self.root.mainloop()

    def close(self) -> None:
        self.settings.alpha = float(self.alpha_var.get())
        self.settings.icon_scale = float(self.scale_var.get())
        self.settings.save()
        try:
            self.telemetry.on_close()  # 동의한 경우에만 집계를 저장 (승인 전에는 전송 없음)
        except Exception:  # noqa: BLE001
            pass
        self.worker.stop()
        h = getattr(self, "_qthub", None)
        if h is not None:
            h.stop()  # 남는 Qt 프로세스가 없게
        self.overlay.hide()
        updater.cleanup_active()  # 받다 만 zip/임시 파일 정리 (교체 중인 것은 제외)
        self.root.destroy()
