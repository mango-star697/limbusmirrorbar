"""정가 계산기 창. 계산은 jeongga.py, 화면 읽기는 passscreen.py / inventoryscreen.py (읽기는 게임 창 캡처가 필요해서 호출한 쪽이 맡는다)."""
from __future__ import annotations

import json
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from typing import Callable, Optional

from . import jeongga as J
from . import screenfit
from .theme import BG, FONT, GOLD, MUTED, PANEL, PANEL2, TEXT, LimButton, apply_titlebar
from .widgets import Segmented

SINNERS = ("이상", "파우스트", "돈키호테", "료슈", "뫼르소", "홍루", "히스클리프", "이스마엘", "로쟈", "싱클레어", "오티스", "그레고르")
PASS_HINT = "게임에서 패스 화면을 연 뒤 눌러 주세요."
PASS_WRONG = "패스 화면을 확인해 주세요."
BOX_HINT = "게임에서 인벤토리 → 소모품을 연 뒤 눌러 주세요."
BOX_MISS = "선택 상자가 보이도록 스크롤하거나 개수를 입력해 주세요."
NEED = "확인 필요"
_DIGITS = "0123456789"


def _int(s, lo=0, hi=10 ** 7, default=0) -> int:
    try:
        return min(hi, max(lo, int(str(s).replace(",", "").strip())))
    except ValueError:
        return default


class JeonggaWindow:
    def __init__(self, parent: tk.Misc, path, scale: float = 1.0, on_read_pass: Optional[Callable[[], None]] = None,
                 on_read_boxes: Optional[Callable[[], None]] = None, on_close: Optional[Callable[[], None]] = None):
        self.path = Path(path)
        self.on_read_pass, self.on_read_boxes, self.on_close = on_read_pass, on_read_boxes, on_close
        s = max(0.8, float(scale))
        fs = max(9, round(10 * s))
        self.f = (FONT, fs)
        win = tk.Toplevel(parent)
        self.win = win
        win.title("정가 계산기")
        apply_titlebar(win)
        win.configure(bg=BG)
        w, h = screenfit.clamp_size(win, round(520 * s), round(640 * s))
        win.geometry(f"{w}x{h}")
        win.protocol("WM_DELETE_WINDOW", self.close)
        win.columnconfigure(0, weight=1)

        st = self._load()
        self.sinner = tk.StringVar(value=st.get("sinner", SINNERS[0]))
        self.target = tk.StringVar(value=st.get("target", J.TARGETS[0]))
        self.owned = tk.StringVar(value=str(st.get("owned", 0)))
        self.boxes = tk.StringVar(value=str(st.get("boxes", 0)))
        self.level = tk.StringVar(value=str(st.get("level", "")))
        self.xp = tk.StringVar(value=str(st.get("xp", "")))
        self.paid = tk.StringVar(value=st.get("paid", ""))  # "" = 아직 모름 (무료로 치지 않는다)
        self.remain = tk.StringVar(value=str(st.get("remain", 3)))
        self.mode = tk.StringVar(value=st.get("mode", J.MODES[0]))
        self.need_txt = tk.StringVar()
        self.pass_msg = tk.StringVar(value=PASS_HINT)
        self.pass_link_txt = tk.StringVar()  # "[수정]" 또는 "[다시 읽기]" (눌러서 쓰는 글자)
        self._link_mode = ""
        self.box_msg = tk.StringVar(value=BOX_HINT)
        self.head = tk.StringVar()
        self.detail = tk.StringVar()
        self._row = 0
        self.pass_fix_btn: Optional[tk.Widget] = None

        self._section("무엇을 정가할까요")
        r = self._line()
        ttk.Combobox(r, textvariable=self.sinner, values=SINNERS, state="readonly", width=10, font=self.f).pack(side="left")
        Segmented(r, [(t, t) for t in J.TARGETS], self.target, self.refresh).pack(side="left", padx=8)
        self._label_var(self.need_txt)

        self._section("가진 것")
        self._entry("자아 파편", self.owned)
        r = self._entry("보유 선택 상자", self.boxes)
        LimButton(r, "화면에서 읽기", self._read_boxes).pack(side="left", padx=8)
        self._label_var(self.box_msg, muted=True)

        self._section("패스")
        r = self._line()
        LimButton(r, "게임 화면에서 불러오기", self._read_pass, accent=True).pack(side="left")
        r = self._line()
        tk.Label(r, textvariable=self.pass_msg, bg=BG, fg=MUTED, font=self.f, anchor="w").pack(side="left")
        self.pass_link = tk.Label(r, textvariable=self.pass_link_txt, bg=BG, fg=GOLD, font=self.f, cursor="hand2")
        self.pass_link.pack(side="left", padx=(6, 0))
        self.pass_link.bind("<Button-1>", lambda _e: self._link_click())
        r = self._line()
        self._small(r, "레벨")
        self.level_entry = self._ent(r, self.level, 6)
        self._small(r, "경험치")
        self._ent(r, self.xp, 3)
        self._small(r, "/10")
        Segmented(r, [("무료", "free"), ("유료", "paid")], self.paid, self.refresh).pack(side="left", padx=8)

        self._section("이번 주 거던 보너스")
        r = self._line()
        self._small(r, "남은 횟수")
        Segmented(r, [(str(i), str(i)) for i in range(4)], self.remain, self.refresh).pack(side="left", padx=4)
        r = self._line()
        self._small(r, "수령 방식")
        Segmented(r, [(m, m) for m in J.MODES], self.mode, self.refresh).pack(side="left", padx=4)

        self._section("결과")
        tk.Label(win, textvariable=self.head, bg=BG, fg=GOLD, font=(FONT, fs + 3, "bold"), anchor="w", justify="left",
                 wraplength=round(470 * s)).grid(row=self._next(), column=0, sticky="ew", padx=16)
        tk.Label(win, textvariable=self.detail, bg=BG, fg=TEXT, font=self.f, anchor="w", justify="left",
                 wraplength=round(470 * s)).grid(row=self._next(), column=0, sticky="ew", padx=16, pady=(2, 10))
        for v in (self.owned, self.boxes, self.level, self.xp):
            v.trace_add("write", lambda *_: self.refresh())
        self.refresh()

    # ---- 만들기 도우미 ----
    def _next(self) -> int:
        self._row += 1
        return self._row

    def _section(self, text: str) -> None:
        tk.Label(self.win, text=text, bg=BG, fg=GOLD, font=(FONT, self.f[1] + 1, "bold"), anchor="w").grid(
            row=self._next(), column=0, sticky="ew", padx=16, pady=(12, 2))

    def _line(self) -> tk.Frame:
        fr = tk.Frame(self.win, bg=BG)
        fr.grid(row=self._next(), column=0, sticky="ew", padx=16, pady=2)
        return fr

    def _small(self, master, text: str) -> None:
        tk.Label(master, text=text, bg=BG, fg=MUTED, font=self.f).pack(side="left", padx=(0, 4))

    def _ent(self, master, var, width: int) -> tk.Entry:
        e = tk.Entry(master, textvariable=var, width=width, bg=PANEL2, fg=TEXT, insertbackground=GOLD, relief="flat",
                     highlightthickness=1, highlightbackground=PANEL, font=self.f, justify="right")
        e.pack(side="left", padx=(0, 8))
        return e

    def _entry(self, label: str, var) -> tk.Frame:
        r = self._line()
        self._small(r, label)
        self._ent(r, var, 8)
        return r

    def _label_var(self, var, muted: bool = False) -> None:
        tk.Label(self.win, textvariable=var, bg=BG, fg=MUTED if muted else TEXT, font=self.f, anchor="w", justify="left",
                 wraplength=480).grid(row=self._next(), column=0, sticky="ew", padx=16)

    # ---- 저장 ----
    def _load(self) -> dict:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            return raw if isinstance(raw, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self) -> None:
        data = {k: v.get() for k, v in (("sinner", self.sinner), ("target", self.target), ("owned", self.owned), ("boxes", self.boxes),
                                         ("level", self.level), ("xp", self.xp), ("paid", self.paid), ("remain", self.remain), ("mode", self.mode))}
        try:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            pass

    # ---- 계산 ----
    def refresh(self) -> None:
        tgt = self.target.get()
        self.need_txt.set(f"{self.sinner.get()} {tgt} 정가에는 자아 파편 {J.required_fragments(tgt)}개가 필요합니다.")
        self._save()
        lv, xp = self.level.get().strip(), self.xp.get().strip()
        missing = [n for n, ok in (("패스 레벨", lv.isdigit()), ("경험치", xp.isdigit()), ("유료 여부", bool(self.paid.get()))) if not ok]
        d = J.shortfall(tgt, _int(self.owned.get()))
        boxes = _int(self.boxes.get())
        if d == 0 or boxes >= d or boxes * J.BOX_AVG >= d:
            p = J.plan(tgt, _int(self.owned.get()), boxes, 0, 0, False, self.mode.get(), 0)
            self.head.set(p.headline)
            self.detail.set("\n".join(p.lines))
            return
        remain = _int(self.remain.get(), 0, 3, 3)
        if self.mode.get() == "하드 몰아서" and not J.hard_all_at_once_ok(remain):
            self.head.set("")
            self.detail.set("하드 몰아서는 남은 보너스가 3회일 때만 고를 수 있습니다.")
            return
        if missing:
            self.head.set("")
            self.detail.set(f"{', '.join(missing)}를 입력하거나 불러와 주세요.")
            return
        p = J.plan(tgt, _int(self.owned.get()), boxes, int(lv), min(9, int(xp)), self.paid.get() == "paid", self.mode.get(), remain)
        self.head.set(p.headline)
        self.detail.set("\n".join(p.lines))

    # ---- 화면 읽기 ----
    def _read_pass(self) -> None:
        if self.on_read_pass:
            self.on_read_pass()

    def _read_boxes(self) -> None:
        if self.on_read_boxes:
            self.on_read_boxes()

    def apply_pass(self, rd) -> None:
        """패스 화면 읽기 결과. 읽은 값만 채우고, 못 읽은 값은 그대로 둔 채 '확인 필요'를 띄운다."""
        if not rd.is_pass_screen:
            self.pass_msg.set(PASS_WRONG)
            self._set_link("retry")
            return
        if rd.level is not None:
            self.level.set(str(rd.level))
        if rd.xp is not None:
            self.xp.set(str(rd.xp))
        if rd.paid is not None:
            self.paid.set("paid" if rd.paid else "free")
        lv = f"Lv.{rd.level}" if rd.level is not None else f"패스 레벨 {NEED}"
        xp = f"경험치 {rd.xp}/10" if rd.xp is not None else f"경험치 {NEED}"
        pd = ("유료 패스" if rd.paid else "무료 패스") if rd.paid is not None else f"유료 패스 {NEED}"
        self.pass_msg.set(f"{lv}　{xp}　{pd}")
        self._set_link("edit")
        self.refresh()

    def apply_boxes(self, rd) -> None:
        if rd.found and rd.count is not None:
            self.boxes.set(str(rd.count))
            self.box_msg.set(f"선택 상자 {rd.count:,}개를 읽었습니다. 칸에서 바로 고칠 수 있습니다.")
            self.refresh()
        else:
            self.box_msg.set(BOX_MISS)

    def _set_link(self, mode: str) -> None:
        self._link_mode = mode
        self.pass_link_txt.set({"edit": "[수정]", "retry": "[다시 읽기]"}.get(mode, ""))

    def _link_click(self) -> None:
        if self._link_mode == "retry":
            self._read_pass()
        elif self._link_mode == "edit":
            self.level_entry.focus_set()
            self.level_entry.select_range(0, "end")

    def alive(self) -> bool:
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def close(self) -> None:
        self._save()
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        if self.on_close:
            self.on_close()
