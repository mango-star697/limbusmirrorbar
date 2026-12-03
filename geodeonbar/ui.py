"""tkinter UI: 작은 컨트롤 창 + 게임 위에 뜨는 클릭 투과 오버레이 창."""
from __future__ import annotations

import queue
import sys
from pathlib import Path
import threading
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox, ttk
from typing import Callable, Optional

from PIL import ImageTk

from . import __version__, updater
from .paths import app_dir
from .decks import DeckStore
from .deckui import DeckWindow
from .overlay_render import KEY, icon_size_for_height, render_overlay
from .repository import PackRepository
from .settings import Settings
from .stopwatch import RunLog, StopwatchPanel
from .tracker import Action
from .theme import BG, GOLD, MUTED, LimButton, Header, card, section, setup_style
from .winutil import make_click_through
from .worker import Msg, Worker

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
        self.root.resizable(False, False)
        try:
            from .appicon import ICON_PNG_B64

            self._icon = tk.PhotoImage(data=ICON_PNG_B64)
            self.root.iconphoto(True, self._icon)
        except Exception:  # noqa: BLE001  아이콘 실패는 무시
            pass
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        setup_style(self.root)
        self.overlay = OverlayWindow(self.root, settings.alpha)

        self.last_action: Optional[Action] = None
        self.last_geo = None
        self._fatal_shown = False
        self._hidden_by_follow = False

        self._build_controls()

        self.worker = Worker(repo, ocr_factory, grabber_factory, self.out_q, settings.interval, diag_dir)
        self.worker.mask_provider = self._mask_rect
        self.worker.auto_stopwatch = self.settings.auto_stopwatch
        self.decks = DeckStore(Path(settings.path).parent / "decks.json")
        self._deck_win: Optional[DeckWindow] = None

    # ---------- UI 구성 ----------
    def _build_controls(self) -> None:
        f = ttk.Frame(self.root, padding=(12, 8, 12, 12))
        f.grid(sticky="nsew")
        self._controls = f
        self._wrap_labels = []
        self._buttons = []

        self._title_font = tkfont.Font(family="Malgun Gothic", weight="bold")
        self._small_font = tkfont.Font(family="Malgun Gothic")
        self.header = Header(f, "거던바 PC", f"v{__version__}")
        self.header.grid(row=0, column=0, columnspan=2, sticky="ew")

        # 상태 카드
        st = card(f)
        st.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        self.status_var = tk.StringVar(value="시작하는 중…")
        lb = ttk.Label(st.inner, textvariable=self.status_var, justify="left", style="Card.TLabel")
        lb.pack(anchor="w")
        self._wrap_labels.append(lb)
        self.info_var = tk.StringVar(value="")
        lb = ttk.Label(st.inner, textvariable=self.info_var, justify="left", style="CardMuted.TLabel")
        lb.pack(anchor="w", pady=(2, 0))
        self._wrap_labels.append(lb)
        tk.Frame(st.inner, bg="#3b3428", height=1).pack(fill="x", pady=(8, 6))
        self.stopwatch = StopwatchPanel(
            st.inner, RunLog(Path(self.settings.path).parent / "stopwatch.json"),
            auto=self.settings.auto_stopwatch, on_auto_change=self._on_auto_stopwatch,
        )
        self.stopwatch.pack(fill="x")
        self._buttons.extend(self.stopwatch.buttons)

        section(f, "기능", row=2)
        bf = ttk.Frame(f)
        bf.grid(row=3, column=0, columnspan=2, sticky="ew")
        bf.columnconfigure(0, weight=1, uniform="b")
        bf.columnconfigure(1, weight=1, uniform="b")
        btns = [
            ("새 판 초기화", lambda: self.worker.command("reset"), False),
            ("미리보기", self.preview, False),
            ("JSON 다시 로드", lambda: self.worker.command("reload"), False),
            ("데이터 업데이트", self._sync, False),
            ("현재 화면 진단 저장", lambda: self.worker.command("diagnose"), False),
            ("개선된 거던바 받기", self._update_check, True),
        ]
        for i, (text, cmd, accent) in enumerate(btns):
            b = LimButton(bf, text, cmd, accent=accent)
            b.grid(row=i // 2, column=i % 2, sticky="ew", padx=3, pady=3)
            self._buttons.append(b)

        deck_btn = LimButton(bf, "덱 메모 · 공유 코드", self.open_decks, accent=True)
        deck_btn.grid(row=3, column=0, columnspan=2, sticky="ew", padx=3, pady=3)
        self._buttons.append(deck_btn)

        self._settings_open = False
        self.toggle_btn = LimButton(f, "표시 설정 ▾", self._toggle_settings)
        self.toggle_btn.grid(row=4, column=0, columnspan=2, sticky="ew", padx=3, pady=(12, 4))
        self._buttons.append(self.toggle_btn)
        sf = ttk.Frame(f)
        self.settings_panel = sf  # 평소에는 접어 둔다 (버튼을 눌렀을 때만 펼침)
        sf.columnconfigure(1, weight=1)

        def row_label(r, text):
            ttk.Label(sf, text=text).grid(row=r, column=0, sticky="w", pady=3, padx=(0, 12))

        row_label(0, "투명도")
        self.alpha_var = tk.DoubleVar(value=self.settings.alpha)
        ttk.Scale(sf, from_=0.25, to=0.95, variable=self.alpha_var, command=self._on_alpha).grid(row=0, column=1, sticky="ew")

        row_label(1, "아이콘 크기")
        self.scale_var = tk.DoubleVar(value=self.settings.icon_scale)
        sc = ttk.Scale(sf, from_=0.6, to=3.0, variable=self.scale_var, command=lambda _v: None)
        sc.grid(row=1, column=1, sticky="ew")
        sc.bind("<ButtonRelease-1>", self._on_scale)

        row_label(2, "글자 크기")
        self.ui_var = tk.DoubleVar(value=self.settings.ui_scale)
        us = ttk.Scale(sf, from_=0.9, to=2.6, variable=self.ui_var, command=lambda _v: None)
        us.grid(row=2, column=1, sticky="ew")
        us.bind("<ButtonRelease-1>", self._on_ui_scale)

        row_label(3, "붙는 위치")
        side = ttk.Frame(sf)
        side.grid(row=3, column=1, sticky="w")
        self.side_var = tk.StringVar(value=self.settings.overlay_side)
        for txt, val in (("왼쪽", "left"), ("오른쪽", "right")):
            ttk.Radiobutton(side, text=txt, value=val, variable=self.side_var, command=self._on_pos).pack(side="left", padx=(0, 10))

        row_label(4, "세로 위치")
        self.ypos_var = tk.DoubleVar(value=self.settings.overlay_y)
        ys = ttk.Scale(sf, from_=0.0, to=0.85, variable=self.ypos_var, command=lambda _v: None)
        ys.grid(row=4, column=1, sticky="ew")
        ys.bind("<ButtonRelease-1>", lambda _e: self._on_pos())

        tk.Frame(f, bg="#3b3428", height=1).grid(row=6, column=0, columnspan=2, sticky="ew", pady=(12, 8))
        lb = ttk.Label(
            f,
            text="※ 게임은 '창모드'로 실행하는 걸 권장합니다.\n(전체 화면에서는 오버레이가 보이지 않을 수 있습니다.)",
            style="Muted.TLabel",
            justify="left",
        )
        lb.grid(row=7, column=0, columnspan=2, sticky="w")
        self._wrap_labels.append(lb)
        self.cap_var = tk.StringVar(value="")
        lb = ttk.Label(f, textvariable=self.cap_var, style="Muted.TLabel", justify="left")
        lb.grid(row=8, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self._wrap_labels.append(lb)
        f.columnconfigure(0, weight=1)
        f.columnconfigure(1, weight=1)
        self._apply_ui_scale()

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
        wrap = round(360 * sc)
        for lb in self._wrap_labels:
            lb.configure(wraplength=wrap)
        for b in self._buttons:
            b.configure(pady=round(5 * sc), padx=round(8 * sc))
        self.header.refresh(self._title_font, self._small_font, round(380 * sc))
        if hasattr(self, "stopwatch"):
            self.stopwatch.refresh(sc)
        self.root.update_idletasks()
        self.root.geometry("")  # 내용에 맞게 창 크기 다시 계산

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

    def _deck_closed(self) -> None:
        self._deck_win = None

    def _mask_rect(self):
        """오버레이는 녹화·스크린샷에 게임과 같이 찍힌다. 그 대신 인식할 때는 오버레이 자리를 가려서 읽는다."""
        return self.overlay.rect if self.overlay.visible else None

    def _toggle_settings(self) -> None:
        self._settings_open = not self._settings_open
        if self._settings_open:
            self.settings_panel.grid(row=5, column=0, columnspan=2, sticky="ew")
            self.toggle_btn.configure(text="표시 설정 ▴")
        else:
            self.settings_panel.grid_remove()
            self.toggle_btn.configure(text="표시 설정 ▾")
        self.root.update_idletasks()
        self.root.geometry("")  # 내용에 맞게 창 크기 다시 계산

    # ---------- 이벤트 ----------
    def _on_alpha(self, _v=None) -> None:
        a = float(self.alpha_var.get())
        self.settings.alpha = a
        self.overlay.set_alpha(a)

    def _on_pos(self) -> None:
        self.settings.overlay_side = self.side_var.get()
        self.settings.overlay_y = float(self.ypos_var.get())
        self.settings.save()
        self._redraw()

    def _follow(self) -> None:
        """게임 창이 움직이거나 가려지면 오버레이가 같이 따라가게 한다 (0.2초마다)."""
        try:
            probe = getattr(self.worker, "probe", None)
            res = probe() if probe else None
            if res is not None:
                rect, active = res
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

    def _update_download(self, info) -> None:
        self.info_var.set(f"개선된 거던바 {info.tag} 받는 중…")

        def progress(done: int, total: int) -> None:
            if total:
                self._post("info", f"개선된 거던바 {info.tag} 받는 중… {done * 100 // total}%")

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
        img = render_overlay(self.repo, action.pack, action.acquired, icon_px, action.empty_message)
        # 기본: 게임 영역 좌측 벽, 높이의 25% 지점 (원본과 동일). 좌/우, 세로 위치는 설정에서 변경
        x = left if self.settings.overlay_side != "right" else left + w - img.width
        self.overlay.show(img, x, top + round(h * float(self.settings.overlay_y)))

    def _redraw(self) -> None:
        """현재 상태 기준으로 오버레이를 다시 그림 (크기 변경/미리보기 종료 후)."""
        if self.last_action is not None and self.last_action.kind == "show" and self.last_geo:
            self._render(self.last_action, self.last_geo)
        else:
            self.overlay.hide()

    def _handle(self, msg: Msg) -> None:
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
            self.status_var.set(msg.text)
        elif msg.kind == "run_event":
            if msg.text == "start":
                if self.stopwatch.auto_start(float(msg.payload or 0)):
                    self.info_var.set("편성 확인 화면이 닫혀서 스톱워치를 자동으로 시작했어요")
            elif msg.text == "end":
                if self.stopwatch.auto_stop(float(msg.payload or 0)):
                    self.info_var.set("탐사 완료 화면이 나와서 스톱워치를 자동으로 멈췄어요")
            elif msg.text == "cancel":
                if self.stopwatch.auto_cancel():
                    self.info_var.set("편성 화면으로 돌아와서 자동 시작을 취소했어요")
        elif msg.kind == "capture":
            self.cap_var.set(msg.text)
        elif msg.kind in ("info", "ocr"):
            self.info_var.set(msg.text)
        elif msg.kind == "update_available":
            info = msg.payload
            notes = (info.notes or "").strip()
            if len(notes) > 600:
                notes = notes[:600] + "…"
            ok = messagebox.askyesno(
                "개선된 거던바",
                f"개선된 거던바 {info.tag} 이(가) 나왔어요! (지금 v{__version__})\n\n{notes}\n\n"
                "받아서 바꿀까요?\n"
                "(받은 파일은 SHA-256 해시를 확인하고 바꿔요. 설정·데이터는 그대로 유지돼요)",
            )
            if ok:
                self._update_download(info)
            else:
                self.info_var.set("괜찮아요, 다음에 받을게요.")
        elif msg.kind == "update_failed":
            self.info_var.set("받지 못했어요")
            messagebox.showerror("개선된 거던바", msg.text)
        elif msg.kind == "update_ready":
            info, (src, work) = msg.payload
            messagebox.showinfo(
                "개선된 거던바",
                f"개선된 거던바 {info.tag} 받기와 해시 확인을 마쳤어요.\n확인을 누르면 잠깐 꺼졌다가 새 거던바로 바뀌어 다시 켜져요.",
            )
            try:
                updater.apply_and_restart(src, work)
            except Exception as e:  # noqa: BLE001
                updater.discard(work)  # 받아 둔 zip/압축 해제본 정리
                messagebox.showerror("개선된 거던바", str(e) if isinstance(e, updater.UpdateError) else f"바꾸기를 시작하지 못했어요: {e!r}")
                return
            self.close()
        elif msg.kind == "fatal":
            self.status_var.set("OCR 를 사용할 수 없습니다")
            self.info_var.set(msg.text)
            if not self._fatal_shown:
                self._fatal_shown = True
                messagebox.showerror("거던바 PC", msg.text)

    def _poll(self) -> None:
        try:
            while True:
                self._handle(self.out_q.get_nowait())
        except queue.Empty:
            pass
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
        self.root.mainloop()

    def close(self) -> None:
        self.settings.alpha = float(self.alpha_var.get())
        self.settings.icon_scale = float(self.scale_var.get())
        self.settings.save()
        self.worker.stop()
        self.overlay.hide()
        updater.cleanup_active()  # 받다 만 zip/임시 파일 정리 (교체 중인 것은 제외)
        self.root.destroy()
