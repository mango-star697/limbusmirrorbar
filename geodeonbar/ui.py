"""tkinter UI: 작은 컨트롤 창 + 게임 위에 뜨는 클릭 투과 오버레이 창."""
from __future__ import annotations

import queue
import sys
import threading
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox, ttk
from typing import Callable, Optional

from PIL import ImageTk

from . import __version__, updater
from .paths import app_dir
from .overlay_render import KEY, icon_size_for_height, render_overlay
from .repository import PackRepository
from .settings import Settings
from .tracker import Action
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
        self.visible = True

    def hide(self) -> None:
        if self.win is not None:
            self.win.withdraw()
        self.visible = False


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
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.overlay = OverlayWindow(self.root, settings.alpha)

        self.last_action: Optional[Action] = None
        self.last_geo = None
        self._fatal_shown = False
        self._hidden_by_follow = False

        self._build_controls()

        self.worker = Worker(repo, ocr_factory, grabber_factory, self.out_q, settings.interval, diag_dir)

    # ---------- UI 구성 ----------
    def _build_controls(self) -> None:
        f = ttk.Frame(self.root, padding=10)
        f.grid(sticky="nsew")
        self._wrap_labels = []

        self._title_font = tkfont.Font(family="Malgun Gothic", weight="bold")
        ttk.Label(f, text="거던바 PC", font=self._title_font).grid(row=0, column=0, columnspan=2, sticky="w")
        self.status_var = tk.StringVar(value="시작하는 중…")
        lb = ttk.Label(f, textvariable=self.status_var, justify="left")
        lb.grid(row=1, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self._wrap_labels.append(lb)
        self.info_var = tk.StringVar(value="")
        lb = ttk.Label(f, textvariable=self.info_var, justify="left", foreground="#555")
        lb.grid(row=2, column=0, columnspan=2, sticky="w", pady=(2, 8))
        self._wrap_labels.append(lb)

        btns = [
            ("새 판 초기화", lambda: self.worker.command("reset")),
            ("미리보기", self.preview),
            ("JSON 다시 로드", lambda: self.worker.command("reload")),
            ("데이터 업데이트", self._sync),
            ("현재 화면 진단 저장", lambda: self.worker.command("diagnose")),
            ("개선된 거던바 받기", self._update_check),
        ]
        for i, (text, cmd) in enumerate(btns):
            ttk.Button(f, text=text, command=cmd).grid(row=3 + i // 2, column=i % 2, sticky="ew", padx=2, pady=2)

        ttk.Label(f, text="투명도").grid(row=6, column=0, sticky="w", pady=(8, 0))
        self.alpha_var = tk.DoubleVar(value=self.settings.alpha)
        ttk.Scale(f, from_=0.25, to=0.95, variable=self.alpha_var, command=self._on_alpha).grid(
            row=6, column=1, sticky="ew", pady=(8, 0)
        )
        ttk.Label(f, text="아이콘 크기").grid(row=7, column=0, sticky="w")
        self.scale_var = tk.DoubleVar(value=self.settings.icon_scale)
        sc = ttk.Scale(f, from_=0.6, to=3.0, variable=self.scale_var, command=lambda _v: None)
        sc.grid(row=7, column=1, sticky="ew")
        sc.bind("<ButtonRelease-1>", self._on_scale)

        ttk.Label(f, text="글자 크기").grid(row=8, column=0, sticky="w")
        self.ui_var = tk.DoubleVar(value=self.settings.ui_scale)
        us = ttk.Scale(f, from_=0.9, to=2.6, variable=self.ui_var, command=lambda _v: None)
        us.grid(row=8, column=1, sticky="ew")
        us.bind("<ButtonRelease-1>", self._on_ui_scale)

        ttk.Label(f, text="붙는 위치").grid(row=9, column=0, sticky="w")
        side = ttk.Frame(f)
        side.grid(row=9, column=1, sticky="w")
        self.side_var = tk.StringVar(value=self.settings.overlay_side)
        for txt, val in (("왼쪽", "left"), ("오른쪽", "right")):
            ttk.Radiobutton(side, text=txt, value=val, variable=self.side_var, command=self._on_pos).pack(side="left", padx=(0, 8))
        ttk.Label(f, text="세로 위치").grid(row=10, column=0, sticky="w")
        self.ypos_var = tk.DoubleVar(value=self.settings.overlay_y)
        ys = ttk.Scale(f, from_=0.0, to=0.85, variable=self.ypos_var, command=lambda _v: None)
        ys.grid(row=10, column=1, sticky="ew")
        ys.bind("<ButtonRelease-1>", lambda _e: self._on_pos())

        lb = ttk.Label(
            f,
            text="※ 게임은 '창모드' 또는 '테두리 없는 창모드'로 실행하세요. (독점 전체화면에서는 오버레이가 보이지 않을 수 있어요)",
            foreground="#555",
            justify="left",
        )
        lb.grid(row=11, column=0, columnspan=2, sticky="w", pady=(10, 0))
        self._wrap_labels.append(lb)
        self.cap_var = tk.StringVar(value="")
        lb = ttk.Label(f, textvariable=self.cap_var, foreground="#888", justify="left")
        lb.grid(row=12, column=0, columnspan=2, sticky="w", pady=(6, 0))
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
        self._title_font.configure(size=round(base * 1.35))
        wrap = round(340 * sc)
        for lb in self._wrap_labels:
            lb.configure(wraplength=wrap)
        style = ttk.Style(self.root)
        style.configure("TButton", padding=(6, round(3 * sc)))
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
                messagebox.showerror("개선된 거던바", f"바꾸기를 시작하지 못했어요: {e!r}")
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
