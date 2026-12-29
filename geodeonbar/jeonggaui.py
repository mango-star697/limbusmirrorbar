"""정가 계산기 창. 계산은 jeongga.py, 화면 읽기는 passscreen.py / inventoryscreen.py (읽기는 게임 창 캡처가 필요해서 호출한 쪽이 맡는다)."""
from __future__ import annotations

import json
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from typing import Callable, Optional

from . import identityids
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
        w, h = screenfit.clamp_size(win, round(640 * s), round(860 * s))
        win.geometry(f"{w}x{h}")
        win.protocol("WM_DELETE_WINDOW", self.close)
        win.columnconfigure(0, weight=1)

        st = self._load()
        # 여러 개를 한꺼번에 정가할 수 있다: [{"sinner","kind","persona"}]
        raw = st.get("targets")
        if not isinstance(raw, list) or not raw:
            raw = [{"sinner": st.get("sinner", SINNERS[0]), "kind": st.get("target", J.TARGETS[0]), "persona": ""}]
        self.targets = [{"sinner": t.get("sinner") if t.get("sinner") in SINNERS else SINNERS[0],
                         "kind": t.get("kind") if t.get("kind") in J.TARGETS else J.TARGETS[0],
                         "persona": str(t.get("persona", ""))} for t in raw if isinstance(t, dict)][:12] or [
            {"sinner": SINNERS[0], "kind": J.TARGETS[0], "persona": ""}]
        saved = st.get("owned")
        self.owned_by = {k: str(v) for k, v in saved.items()} if isinstance(saved, dict) else {}
        self.owned_vars: dict = {}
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
        self.tbox = tk.Frame(win, bg=BG)
        self.tbox.grid(row=self._next(), column=0, sticky="ew", padx=16)
        LimButton(win, "+ 정가할 인격 더 추가", self.add_target).grid(row=self._next(), column=0, sticky="w", padx=16, pady=(4, 0))
        self._label_var(self.need_txt)

        self._section("가진 것")
        self.obox = tk.Frame(win, bg=BG)
        self.obox.grid(row=self._next(), column=0, sticky="ew", padx=16)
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
                 wraplength=round(590 * s)).grid(row=self._next(), column=0, sticky="ew", padx=16)
        tk.Label(win, textvariable=self.detail, bg=BG, fg=TEXT, font=self.f, anchor="w", justify="left",
                 wraplength=round(590 * s)).grid(row=self._next(), column=0, sticky="ew", padx=16, pady=(2, 10))
        self._build_targets()
        for v in (self.boxes, self.level, self.xp):
            v.trace_add("write", lambda *_: self.refresh())
        self.refresh()

    # ---- 정가할 대상 목록 ----
    @staticmethod
    def personas_of(sinner: str) -> list:
        """그 수감자의 인격 이름 (인격 번호표). 기본 인격(LCB 수감자)은 정가 대상이 아니라 뺀다."""
        try:
            no = SINNERS.index(sinner) + 1
        except ValueError:
            return []
        return [n for n in identityids.TABLE.get(no, {}).values() if n != "LCB 수감자"]

    def add_target(self) -> None:
        if len(self.targets) < 12:
            self.targets.append({"sinner": self.targets[-1]["sinner"], "kind": self.targets[-1]["kind"], "persona": ""})
            self._build_targets()
            self.refresh()

    def remove_target(self, i: int) -> None:
        if len(self.targets) > 1:
            del self.targets[i]
            self._build_targets()
            self.refresh()

    def _build_targets(self) -> None:
        for w in self.tbox.winfo_children():
            w.destroy()
        for i, t in enumerate(self.targets):
            fr = tk.Frame(self.tbox, bg=BG)
            fr.pack(fill="x", pady=2)
            sv, kv, pv = tk.StringVar(value=t["sinner"]), tk.StringVar(value=t["kind"]), tk.StringVar(value=t["persona"])
            cb = ttk.Combobox(fr, textvariable=sv, values=SINNERS, state="readonly", width=9, font=self.f)
            cb.pack(side="left")
            Segmented(fr, [(k, k) for k in J.TARGETS], kv, lambda i=i, kv=kv: self._set(i, "kind", kv.get())).pack(side="left", padx=6)
            if t["kind"] != "E.G.O":
                pc = ttk.Combobox(fr, textvariable=pv, values=[""] + self.personas_of(t["sinner"]), state="readonly", width=18, font=self.f)
                pc.pack(side="left", padx=(0, 6))
                pc.bind("<<ComboboxSelected>>", lambda _e, i=i, pv=pv: self._set(i, "persona", pv.get(), rebuild=False))
            cb.bind("<<ComboboxSelected>>", lambda _e, i=i, sv=sv: self._set(i, "sinner", sv.get(), persona=""))
            if len(self.targets) > 1:
                LimButton(fr, "빼기", lambda i=i: self.remove_target(i)).pack(side="left")
        self._build_owned()

    def _set(self, i: int, key: str, val: str, rebuild: bool = True, persona=None) -> None:
        self.targets[i][key] = val
        if persona is not None:
            self.targets[i]["persona"] = persona
        if key == "kind" and val == "E.G.O":
            self.targets[i]["persona"] = ""
        if rebuild:
            self._build_targets()
        self.refresh()

    def _build_owned(self) -> None:
        """대상에 나온 수감자마다 자아 파편 칸 하나 (같은 수감자는 한 칸)."""
        for w in self.obox.winfo_children():
            w.destroy()
        self.owned_vars = {}
        for sinner in dict.fromkeys(t["sinner"] for t in self.targets):
            v = tk.StringVar(value=self.owned_by.get(sinner, "0"))
            v.trace_add("write", lambda *_a, sn=sinner, v=v: (self.owned_by.__setitem__(sn, v.get()), self.refresh()))
            self.owned_vars[sinner] = v
            r = tk.Frame(self.obox, bg=BG)
            r.pack(fill="x", pady=2)
            self._small(r, f"{sinner} 자아 파편")
            self._ent(r, v, 8)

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
                 wraplength=590).grid(row=self._next(), column=0, sticky="ew", padx=16)

    # ---- 저장 ----
    def _load(self) -> dict:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            return raw if isinstance(raw, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self) -> None:
        data = {"targets": self.targets, "owned": self.owned_by}
        data.update({k: v.get() for k, v in (("boxes", self.boxes), ("level", self.level), ("xp", self.xp), ("paid", self.paid), ("remain", self.remain), ("mode", self.mode))})
        try:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            pass

    # ---- 계산 ----
    def refresh(self) -> None:
        owned = {k: _int(v) for k, v in self.owned_by.items()}
        rows = J.multi_shortfall([(t["sinner"], t["kind"]) for t in self.targets], owned)
        lines = []
        for sn, (need, have, short) in rows.items():
            names = [(t["persona"] or t["kind"]) if t["kind"] != "E.G.O" else "E.G.O" for t in self.targets if t["sinner"] == sn]
            lines.append(f"{sn} ({' / '.join(names)})  필요 {need}, 보유 {have}, 부족 {short}")
        self.need_txt.set("\n".join(lines))
        self._save()
        d = sum(short for _n, _h, short in rows.values())
        lv, xp = self.level.get().strip(), self.xp.get().strip()
        missing = [n for n, ok in (("패스 레벨", lv.isdigit()), ("경험치", xp.isdigit()), ("유료 여부", bool(self.paid.get()))) if not ok]
        boxes = _int(self.boxes.get())
        if d == 0 or boxes >= d or boxes * J.BOX_AVG >= d:
            p = J.plan_shortfall(d, boxes, 0, 0, False, self.mode.get(), 0)
        else:
            remain = _int(self.remain.get(), 0, 3, 3)
            if self.mode.get() == "하드 몰아서" and not J.hard_all_at_once_ok(remain):
                self.head.set("")
                self.detail.set("하드 몰아서는 남은 보너스가 3회일 때만 고를 수 있습니다.")
                return
            if missing:
                self.head.set("")
                self.detail.set(f"{', '.join(missing)}를 입력하거나 불러와 주세요.")
                return
            p = J.plan_shortfall(d, boxes, int(lv), min(9, int(xp)), self.paid.get() == "paid", self.mode.get(), remain)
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
