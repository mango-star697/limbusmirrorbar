"""스톱워치: 한 판이 걸린 시간을 재고 기록한다. (수동 시작/정지, 나중에 화면 인식으로 자동화 가능)"""
from __future__ import annotations

import json
import time
import tkinter as tk
from pathlib import Path
from typing import Callable, List, Optional

from PIL import Image, ImageTk

from .glasstime import GlassTime
from .stopwatch_assets import asset_path
from .theme import GOLD_HI, MUTED, PANEL, PANEL2, READ, TEXT, Check, IconButton, LimButton

MAX_RECORDS = 30
SRC_LABEL = {"auto": "자동", "manual": "수동"}  # 기록이 화면 인식으로 쟀는지, 손으로 쟀는지
RUN_FRAMES = 8
IDLE_FRAMES = 4


def fmt(sec: float) -> str:
    """시:분:초.밀리초 (15층 런은 1시간을 넘길 수 있어 시간은 항상 표시).
    73.456 -> '0:01:13.456', 3700 -> '1:01:40.000'"""
    ms = int(max(0.0, float(sec)) * 1000)
    s, ms = divmod(ms, 1000)
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}.{ms:03d}"


class Stopwatch:
    """idle -> running -> stopped. clock 은 테스트에서 바꿔 끼울 수 있다."""

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self.clock = clock
        self.state = "idle"
        self._t0 = 0.0
        self._acc = 0.0

    @property
    def running(self) -> bool:
        return self.state == "running"

    @property
    def paused(self) -> bool:
        return self.state == "paused"

    @property
    def active(self) -> bool:
        """한 판을 재는 중 (일시정지 포함)."""
        return self.state in ("running", "paused")

    def elapsed(self) -> float:
        if self.state == "running":
            return self._acc + (self.clock() - self._t0)
        return self._acc

    def pause(self) -> None:
        if self.state == "running":
            self._acc += max(0.0, self.clock() - self._t0)
            self.state = "paused"

    def resume(self) -> None:
        if self.state == "paused":
            self._t0 = self.clock()
            self.state = "running"

    def start(self, backdate: float = 0.0) -> None:
        """backdate: 실제 시작이 몇 초 전이었는지 (화면 인식은 조금 늦게 알아채므로 그만큼 당겨 잰다)."""
        if self.state == "running":
            return
        if self.state == "paused":  # 일시정지 뒤에 시작하면 이어서 잰다
            self.resume()
            return
        if self.state == "stopped":  # 정지 뒤에 다시 시작하면 새로 잰다
            self._acc = 0.0
        self._t0 = self.clock() - max(0.0, float(backdate))
        self.state = "running"

    def stop(self, backdate: float = 0.0) -> float:
        """backdate: 실제로 끝난 게 몇 초 전이었는지 (화면 인식이 늦게 알아챈 만큼 당겨서 잰다)."""
        if self.state == "running":
            self._acc += max(0.0, self.clock() - self._t0 - max(0.0, float(backdate)))
            self.state = "stopped"
        elif self.state == "paused":  # 일시정지 중에 끝내면 멈춘 순간까지의 시간이 기록된다
            self.state = "stopped"
        return self._acc

    def reset(self) -> None:
        self.state = "idle"
        self._acc = 0.0


class RunLog:
    """최근 기록을 stopwatch.json 에 저장 (최대 30개)."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.records: List[dict] = []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            for r in raw.get("records", []):
                sec = float(r["sec"])
                if sec > 0:
                    src = r.get("src") if r.get("src") in SRC_LABEL else "manual"
                    self.records.append({"at": float(r.get("at", 0)), "sec": sec, "src": src})
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self.records = []
        self.records = self.records[-MAX_RECORDS:]

    def add(self, sec: float, src: str = "manual", at: Optional[float] = None) -> None:
        """src: 'auto' = 시작·종료를 모두 화면 인식으로 쟀음, 'manual' = 한 번이라도 손으로 눌렀음."""
        if sec < 1:  # 1초도 안 되는 건 실수로 보고 기록하지 않는다
            return
        src = src if src in SRC_LABEL else "manual"
        self.records.append({"at": time.time() if at is None else at, "sec": round(sec, 3), "src": src})
        self.records = self.records[-MAX_RECORDS:]
        self.save()

    def clear(self) -> None:
        self.records = []
        self.save()

    @property
    def last(self) -> Optional[float]:
        return self.records[-1]["sec"] if self.records else None

    @property
    def best(self) -> Optional[float]:
        return min((r["sec"] for r in self.records), default=None)

    @property
    def last_rec(self) -> Optional[dict]:
        return self.records[-1] if self.records else None

    @property
    def best_rec(self) -> Optional[dict]:
        return min(self.records, key=lambda r: r["sec"], default=None)

    def save(self) -> None:
        try:
            self.path.write_text(json.dumps({"records": self.records}, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass


class StopwatchPanel(tk.Frame):
    """상태 카드 안에 들어가는 스톱워치. 달리는 단테가 시간이 흐르는 동안 뛴다."""

    RUN_MS = 85  # 달릴 때 프레임 간격
    IDLE_MS = 260  # 쉬고 있을 때(집계 안 할 때) 프레임 간격

    def __init__(self, master, log: RunLog, bg: str = PANEL, clock: Callable[[], float] = time.monotonic,
                 auto: bool = True, on_auto_change: Optional[Callable[[bool], None]] = None,
                 on_stop: Optional[Callable[[bool], None]] = None):
        super().__init__(master, bg=bg)
        self.log, self.bg = log, bg
        self._start_src = "manual"
        self.sw = Stopwatch(clock)
        self._sheets = {}  # 모션 이름 -> (시트 그림, 프레임 수)
        self._photos = {"run": [], "idle": []}
        self._fi = 0
        self._height = 0
        for key, name, n in (("run", "dante_run.png", RUN_FRAMES), ("idle", "dante_idle.png", IDLE_FRAMES)):
            try:
                self._sheets[key] = (Image.open(asset_path(name)).convert("RGBA"), n)
            except (OSError, ValueError):
                pass

        # 모션마다 그림 너비가 달라도 글자가 흔들리지 않게 고정 크기 칸 안에 넣는다
        self.box = tk.Frame(self, bg=bg)
        self.box.pack(side="left", padx=(0, 10))
        self.box.pack_propagate(False)
        self.sprite = tk.Label(self.box, bg=bg, bd=0)
        self.sprite.place(relx=0.5, rely=1.0, anchor="s")
        mid = tk.Frame(self, bg=bg)
        mid.pack(side="left", fill="both", expand=True)
        self.time_var = tk.StringVar(value=fmt(0))
        self.time_view = GlassTime(mid)
        self.time_view.pack(anchor="w")
        self.rec_var = tk.StringVar(value="")
        self.rec_lb = tk.Label(mid, textvariable=self.rec_var, bg=bg, fg=READ, anchor="w", justify="left")
        self.rec_lb.pack(fill="x")
        row = tk.Frame(mid, bg=bg)
        row.pack(fill="x", pady=(4, 0))
        self._paused_once = False  # 이번 판에 일시정지를 썼으면 시간이 실제 시계와 달라서 '수동' 기록으로 남긴다
        self.toggle_btn = IconButton(row, "play", self.toggle, "시작", accent=True)
        self.toggle_btn.pack(side="left", padx=(0, 4))
        self.stop_btn = IconButton(row, "stop", self.stop, "정지 (기록 저장)")
        self.stop_btn.pack(side="left", padx=(0, 4))
        self.reset_btn = IconButton(row, "reset", self.reset, "초기화")
        self.reset_btn.pack(side="left")
        self.buttons = [self.toggle_btn, self.stop_btn, self.reset_btn]
        self.auto_var = tk.BooleanVar(value=bool(auto))
        self._on_auto = on_auto_change
        self._on_stop = on_stop
        self.auto_chk = Check(
            mid, text="화면 인식으로 자동 시작 · 종료", variable=self.auto_var, command=self._auto_changed,
            bg=bg, fg=READ, activebackground=bg, activeforeground=GOLD_HI, selectcolor=PANEL2,
            highlightthickness=0, bd=0, anchor="w", cursor="hand2",
        )
        self.auto_chk.pack(fill="x", pady=(4, 0))
        self.refresh(1.0)
        self._tick_text()
        self._tick_anim()

    # ---------- 크기 ----------
    def refresh(self, scale: float, px: float = None) -> None:
        """글자 배율이 바뀌면 단테 그림과 글자 크기를 다시 맞춘다. 글자는 pt 라서 Windows 화면 배율이 자동으로 곱해지고, 그림·여백(픽셀)은 px 배율로 맞춘다."""
        p = px or scale
        import tkinter.font as tkfont

        base = max(8, round(10 * scale))
        self.time_view.refresh(scale, p)
        self.rec_lb.configure(font=tkfont.Font(family="Malgun Gothic", size=max(9, round(base * 1.0))))
        self.auto_chk.configure(font=tkfont.Font(family="Malgun Gothic", size=max(9, round(base * 0.95))))
        self._height = max(40, round(60 * p))
        self._photos = {"run": [], "idle": []}
        for key, (sheet, n) in self._sheets.items():
            fw = sheet.width // n
            w = max(1, round(fw * self._height / sheet.height))
            for i in range(n):
                fr = sheet.crop((i * fw, 0, (i + 1) * fw, sheet.height))
                self._photos[key].append(ImageTk.PhotoImage(fr.resize((w, self._height), Image.LANCZOS)))
        allp = [ph for v in self._photos.values() for ph in v]
        self.box.configure(width=max((ph.width() for ph in allp), default=1), height=self._height)
        self._show_frame()
        for b in self.buttons:
            b.set_size(round(14 * p))
            b.configure(pady=round(4 * p), padx=round(9 * p))
        self._update_records()

    def _motion(self) -> str:
        """달리는 중이면 'run', 아니면(대기·정지) 'idle'."""
        return "run" if self.sw.running else "idle"

    def _show_frame(self) -> None:
        photos = self._photos.get(self._motion()) or self._photos.get("idle") or []
        if photos:
            ph = photos[self._fi % len(photos)]
            self.sprite.configure(image=ph)
            self.sprite.image = ph  # type: ignore[attr-defined]

    def _auto_changed(self) -> None:
        if self._on_auto:
            self._on_auto(bool(self.auto_var.get()))

    # ---------- 동작 ----------
    def toggle(self) -> None:
        """시작 → 일시정지 → 계속 (정지는 따로 있는 정지 버튼)."""
        if self.sw.running:
            self.pause()
        else:
            self.start()

    def _sync_button(self) -> None:
        if self.sw.running:
            self.toggle_btn.set_icon("pause", "일시정지")
        else:
            self.toggle_btn.set_icon("play", "계속" if self.sw.paused else "시작")

    def pause(self) -> None:
        if not self.sw.running:
            return
        self.sw.pause()
        self._paused_once = True
        self._sync_button()
        self._fi = 0
        self._show_frame()
        self._tick_text(once=True)

    def start(self, auto: bool = False, backdate: float = 0.0) -> None:
        """auto=True 는 화면 인식이 시작시킨 경우 (직접 누르면 수동). 일시정지 중이면 이어서 잰다."""
        if self.sw.running:
            return
        if not self.sw.paused:
            self._start_src = "auto" if auto else "manual"
            self._paused_once = False
        self.sw.start(backdate)
        self._fi = 0
        self._sync_button()
        self._show_frame()

    def stop(self, auto: bool = False, backdate: float = 0.0) -> None:
        if not self.sw.active:
            return
        sec = self.sw.stop(backdate)
        # 시작과 종료가 둘 다 자동일 때만 '자동' 기록, 하나라도 손으로 했거나 일시정지를 썼으면 '수동'
        self.log.add(sec, "auto" if (auto and self._start_src == "auto" and not self._paused_once) else "manual")
        self._sync_button()
        self._fi = 0  # 멈추면 가만히 서서 쉬는 모션으로 바뀐다
        self._show_frame()
        self._update_records()
        self._tick_text(once=True)
        if self._on_stop:
            self._on_stop(auto)  # auto=True 면 화면 인식이 멈춘 것

    def auto_start(self, backdate: float = 0.0) -> bool:
        """화면 인식이 보낸 시작 신호. 이미 재고 있으면(직접 시작했거나 이미 시작됨) 무시한다.
        일시정지로 남아 있던 건 지난 판의 것이라 새로 시작한다."""
        if self.sw.running:
            return False
        if self.sw.paused:
            self.reset()
        self.start(auto=True, backdate=backdate)
        return True

    def auto_stop(self, backdate: float = 0.0) -> bool:
        """화면 인식이 보낸 끝 신호('탐사 완료' 화면). 재고 있을 때만 멈춘다.
        시작도 자동이었으면 '자동', 직접 시작했으면 '수동' 기록이 된다."""
        if not self.sw.active:
            return False
        self.stop(auto=True, backdate=backdate)
        return True

    def auto_cancel(self) -> bool:
        """시작 직후 편성 화면으로 되돌아온 경우: 자동으로 시작된 스톱워치만 취소한다."""
        if self.sw.running and self._start_src == "auto" and self.sw.elapsed() < 60:
            self.reset()
            return True
        return False

    def reset(self) -> None:
        self.sw.reset()
        self._paused_once = False
        self._sync_button()
        self._fi = 0
        self._show_frame()
        self._tick_text(once=True)

    def _update_records(self) -> None:
        last, best = self.log.last_rec, self.log.best_rec
        if last is None:
            self.rec_var.set("기록 없음")
            return

        def line(name: str, r: dict) -> str:
            return f"{name} {fmt(r['sec'])} ({SRC_LABEL.get(r.get('src'), '수동')})"

        self.rec_var.set(line("최근", last) + "\n" + line("최고", best))

    def _tick_text(self, once: bool = False) -> None:
        text = fmt(self.sw.elapsed())
        self.time_var.set(text)
        self.time_view.set_text(text)
        if not once:
            self.after(40, self._tick_text)

    def _tick_anim(self) -> None:
        n = len(self._photos.get(self._motion()) or [1])
        self._fi = (self._fi + 1) % n
        self._show_frame()
        self.after(self.RUN_MS if self.sw.running else self.IDLE_MS, self._tick_anim)
