"""정가 계산기 (PySide6 시험판). Tkinter 창과 별도 프로세스로 돈다:  python -m geodeonbar.qt.jeongga_qt <jeongga.json> [배율]
계산·데이터·저장 파일은 기존 것을 그대로 쓰고 (jeongga.py / jeonggamodel.py / jeongga.json), 이 파일은 화면만 만든다.
화면 읽기(패스·선택 상자)는 게임 창 캡처가 필요해 아직 이 창에 연결하지 않았다 (직접 입력)."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTimer
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QProgressBar,
                               QPushButton, QScrollArea, QVBoxLayout, QWidget)

from .. import jeongga as J
from ..jeonggamodel import SINNERS, compute_view, load_state, personas_of, save_state
from .theme_qt import QSS

WIDE = 900


class SmoothScroll(QScrollArea):
    """마우스 휠을 한 번에 점프하지 않고 부드럽게 굴리는 스크롤 영역."""

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._anim = QPropertyAnimation(self.verticalScrollBar(), b"value", self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

    def wheelEvent(self, e) -> None:
        bar = self.verticalScrollBar()
        if bar.maximum() <= 0:
            e.ignore()
            return
        base = self._anim.endValue() if self._anim.state() == QPropertyAnimation.Running else bar.value()
        self._anim.stop()
        self._anim.setStartValue(bar.value())
        self._anim.setEndValue(max(0, min(bar.maximum(), int(base) - e.angleDelta().y() // 2)))
        self._anim.start()
        e.accept()


def card(parent=None) -> tuple:
    f = QFrame(parent)
    f.setObjectName("card")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(12, 10, 12, 10)
    lay.setSpacing(6)
    return f, lay


def label(text="", name="", bold=False, size_add=0) -> QLabel:
    lb = QLabel(text)
    if name:
        lb.setObjectName(name)
    if bold or size_add:
        f = lb.font()
        f.setBold(bold)
        f.setPointSizeF(f.pointSizeF() + size_add)
        lb.setFont(f)
    return lb


def choice_row(options, current, on_change) -> tuple:
    """모양이 같은 단추 줄 (고른 것이 금색으로 켜진다)."""
    box = QWidget()
    lay = QHBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(4)
    grp = QButtonGroup(box)
    grp.setExclusive(True)
    btns = {}
    for text, val in options:
        b = QPushButton(text)
        b.setCheckable(True)
        b.setProperty("choice", True)
        b.setCursor(Qt.PointingHandCursor)
        b.setChecked(val == current)
        b.clicked.connect(lambda _c=False, v=val: on_change(v))
        grp.addButton(b)
        lay.addWidget(b, 1)
        btns[val] = b
    box._btns = btns  # type: ignore[attr-defined]
    return box, btns


def title_row(text: str, right: Optional[QWidget] = None) -> QWidget:
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 8, 0, 2)
    lay.addWidget(label(text, "title", size_add=1))
    lay.addStretch(1)
    if right is not None:
        lay.addWidget(right)
    return w


class JeonggaQt(QWidget):
    def __init__(self, path: Path):
        super().__init__()
        self.setObjectName("win")
        self.setWindowTitle("정가 계산기 (PySide6 시험판)")
        self.path = Path(path)
        self.st = load_state(self.path)
        self._wide: Optional[bool] = None
        self._saver = QTimer(self)
        self._saver.setSingleShot(True)
        self._saver.setInterval(250)
        self._saver.timeout.connect(lambda: save_state(self.path, self.st))

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 10, 20, 10)
        hd = QHBoxLayout()
        hd.addWidget(label("정가 계산기", bold=True, size_add=8))
        hd.addWidget(label("E.G.O SHARD EXCHANGE PLANNER", "sub"), 0, Qt.AlignBottom)
        hd.addStretch(1)
        rs = QPushButton("초기화")
        rs.setCursor(Qt.PointingHandCursor)
        rs.clicked.connect(self.reset)
        hd.addWidget(rs)
        root.addLayout(hd)

        self.body = QGridLayout()
        self.body.setHorizontalSpacing(18)
        root.addLayout(self.body, 1)
        self.left_scroll, self.left = SmoothScroll(), QWidget()
        self.left_scroll.setWidget(self.left)
        self.left_lay = QVBoxLayout(self.left)
        self.left_lay.setContentsMargins(0, 0, 6, 0)
        self.right = QWidget()
        self.right_lay = QVBoxLayout(self.right)
        self.right_lay.setContentsMargins(0, 0, 0, 0)
        self.rscroll_host, self.rscroll = QWidget(), QWidget()
        self._build_right()
        self._build_left()
        self.refresh()

    # ---- 상태 ----
    def _touch(self) -> None:
        self._saver.start()

    def reset(self) -> None:
        from ..jeonggamodel import default_state
        self.st = default_state()
        self._rebuild_left()
        self._sync_inputs()
        self.refresh()
        self._touch()

    def closeEvent(self, e) -> None:
        save_state(self.path, self.st)
        super().closeEvent(e)

    # ---- 왼쪽 ----
    def _build_left(self) -> None:
        L = self.left_lay
        add = QPushButton("+  정가 대상 추가")
        add.setCursor(Qt.PointingHandCursor)
        add.clicked.connect(self.add_target)
        L.addWidget(title_row("01  정가 대상", add))
        self.targets_box = QVBoxLayout()
        self.targets_box.setSpacing(8)
        L.addLayout(self.targets_box)
        L.addWidget(title_row("02  보유 자원"))
        f, self.owned_lay = card()
        L.addWidget(f)
        self.owned_widgets: Dict[str, tuple] = {}
        r = QHBoxLayout()
        r.addWidget(label("자아 파편 선택 상자"))
        r.addStretch(1)
        self.e_boxes = self._num_edit("boxes", 90)
        r.addWidget(self.e_boxes)
        self.owned_extra = r
        L.addWidget(self._sep_card_row(r))
        L.addWidget(title_row("03  림버스 패스"))
        f, lay = card()
        row = QHBoxLayout()
        row.addWidget(label("Lv."))
        self.e_level = self._num_edit("level", 64)
        row.addWidget(self.e_level)
        row.addWidget(label("EXP"))
        self.e_xp = self._num_edit("xp", 44)
        row.addWidget(self.e_xp)
        row.addWidget(label("/ 10", "sub"))
        w, self.paid_btns = choice_row([("무료", "free"), ("유료", "paid")], self.st.get("paid", ""), lambda v: self._set("paid", v))
        row.addWidget(w, 1)
        lay.addLayout(row)
        lay.addWidget(label("패스·상자 화면 읽기는 시험판에서는 아직 연결하지 않았습니다. 직접 입력해 주세요.", "sub"))
        L.addWidget(f)
        L.addStretch(1)
        self._rebuild_left()

    def _sep_card_row(self, row_layout) -> QWidget:
        # 보유 자원 카드 안에 선택 상자 줄을 붙인다
        self.owned_lay.addLayout(row_layout)
        w = QWidget()
        w.setFixedHeight(0)
        return w

    def _num_edit(self, key: str, width: int) -> QLineEdit:
        e = QLineEdit(str(self.st.get(key, "")))
        e.setAlignment(Qt.AlignRight)
        e.setFixedWidth(width)
        e.textChanged.connect(lambda t, k=key: self._set(k, t))
        return e

    def _set(self, key: str, val) -> None:
        self.st[key] = val
        self.refresh()
        self._touch()

    def _sync_inputs(self) -> None:
        for e, k in ((self.e_boxes, "boxes"), (self.e_level, "level"), (self.e_xp, "xp")):
            e.blockSignals(True)
            e.setText(str(self.st.get(k, "")))
            e.blockSignals(False)
        for v, b in self.paid_btns.items():
            b.setChecked(v == self.st.get("paid", ""))
        for v, b in self.remain_btns.items():
            b.setChecked(v == str(self.st.get("remain", 3)))
        for v, b in self.mode_btns.items():
            b.setChecked(v == self.st.get("mode"))

    def add_target(self) -> None:
        if len(self.st["targets"]) < 12:
            last = self.st["targets"][-1]
            self.st["targets"].append({"sinner": last["sinner"], "kind": last["kind"], "persona": "", "grade": ""})
            self._rebuild_left()
            self.refresh()
            self._touch()

    def remove_target(self, i: int) -> None:
        if len(self.st["targets"]) > 1:
            del self.st["targets"][i]
            self._rebuild_left()
            self.refresh()
            self._touch()

    def _clear(self, lay) -> None:
        while lay.count():
            it = lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
            elif it.layout():
                self._clear(it.layout())

    def _portrait(self, t: dict) -> QPixmap:
        from .. import egoimgs, identityimgs
        img = None
        if t["persona"]:
            try:
                img = (egoimgs.load(t["sinner"], t["persona"]) if t["kind"] == "E.G.O" else identityimgs.load(SINNERS.index(t["sinner"]), t["persona"]))
            except Exception:  # noqa: BLE001
                img = None
        if img is None:
            return QPixmap()
        im = img.convert("RGBA")
        im.thumbnail((77, 96))
        return QPixmap.fromImage(QImage(im.tobytes(), im.width, im.height, QImage.Format_RGBA8888).copy())

    def _rebuild_left(self) -> None:
        self._clear(self.targets_box)
        ts = self.st["targets"]
        for i, t in enumerate(ts):
            f, lay = card()
            row = QHBoxLayout()
            row.setSpacing(12)
            pv = QLabel()
            pv.setObjectName("portrait")
            pv.setFixedSize(77, 96)
            pv.setAlignment(Qt.AlignCenter)
            pm = self._portrait(t)
            if not pm.isNull():
                pv.setPixmap(pm)
            row.addWidget(pv, 0, Qt.AlignTop)
            info = QVBoxLayout()
            top = QHBoxLayout()
            cb = QComboBox()
            cb.addItems(SINNERS)
            cb.setCurrentText(t["sinner"])
            cb.setCursor(Qt.PointingHandCursor)
            cb.currentTextChanged.connect(lambda v, i=i: self._set_target(i, "sinner", v))
            top.addWidget(cb)
            top.addStretch(1)
            top.addWidget(label(f"필요 파편  {J.required_fragments(t['kind'])}", "gold"))
            if len(ts) > 1:
                x = QPushButton("×")
                x.setFixedWidth(34)
                x.setCursor(Qt.PointingHandCursor)
                x.clicked.connect(lambda _c=False, i=i: self.remove_target(i))
                top.addWidget(x)
            info.addLayout(top)
            w, _b = choice_row([("E.G.O" if k == "E.G.O" else k.replace(" 인격", ""), k) for k in J.TARGETS], t["kind"],
                               lambda v, i=i: self._set_target(i, "kind", v))
            info.addWidget(w)
            pc = QComboBox()
            pc.setCursor(Qt.PointingHandCursor)
            taken = {o["persona"] for j, o in enumerate(ts) if j != i and o["sinner"] == t["sinner"] and (o["kind"] == "E.G.O") == (t["kind"] == "E.G.O") and o["persona"]}
            names = [n for n in personas_of(t["sinner"], t["kind"], t.get("grade", "")) if n == t["persona"] or n not in taken]
            pc.addItem("E.G.O 선택" if t["kind"] == "E.G.O" else "인격 선택", "")
            for n in names:
                pc.addItem(n, n)
            pc.setCurrentIndex(max(0, pc.findData(t["persona"])))
            pc.currentIndexChanged.connect(lambda _ix, i=i, pc=pc: self._set_target(i, "persona", pc.currentData() or ""))
            info.addWidget(pc)
            row.addLayout(info, 1)
            lay.addLayout(row)
            self.targets_box.addWidget(f)
        self._rebuild_owned()

    def _set_target(self, i: int, key: str, val: str) -> None:
        t = self.st["targets"][i]
        t[key] = val
        if key in ("sinner", "kind", "grade"):
            t["persona"] = ""
        if key in ("sinner", "kind"):
            t["grade"] = ""
        self._rebuild_left()
        self.refresh()
        self._touch()

    def _rebuild_owned(self) -> None:
        # 선택 상자 줄(맨 아래)은 남기고 수감자별 줄만 다시 만든다
        keep = self.owned_lay.takeAt(self.owned_lay.count() - 1) if self.owned_lay.count() else None
        self._clear(self.owned_lay)
        self.owned_widgets = {}
        for sn in dict.fromkeys(t["sinner"] for t in self.st["targets"]):
            box = QVBoxLayout()
            top = QHBoxLayout()
            top.addWidget(label(f"{sn} 자아 파편", bold=True))
            top.addStretch(1)
            need = label("", "sub")
            top.addWidget(need)
            e = QLineEdit(self.st["owned"].get(sn, "0"))
            e.setAlignment(Qt.AlignRight)
            e.setFixedWidth(90)
            e.textChanged.connect(lambda t, sn=sn: (self.st["owned"].__setitem__(sn, t), self.refresh(), self._touch()))
            top.addWidget(e)
            box.addLayout(top)
            bar = QProgressBar()
            bar.setRange(0, 1000)
            bar.setTextVisible(False)
            box.addWidget(bar)
            lack = label("", "bad")
            lack.setAlignment(Qt.AlignRight)
            box.addWidget(lack)
            self.owned_lay.addLayout(box)
            self.owned_widgets[sn] = (need, bar, lack)
        if keep is not None:
            self.owned_lay.addLayout(keep.layout()) if keep.layout() else None

    # ---- 오른쪽 ----
    def _build_right(self) -> None:
        R = self.right_lay
        R.addWidget(title_row("정가 계산 결과"))
        f, lay = card()
        lay.addWidget(label("추가 거울 던전 예상 횟수", "sub"))
        row = QHBoxLayout()
        self.big = label("", "gold", size_add=10)
        row.addWidget(self.big)
        row.addStretch(1)
        self.note = label("", "bad")
        self.note.setWordWrap(True)
        self.note.setMaximumWidth(220)
        row.addWidget(self.note)
        lay.addLayout(row)
        self.sub = label("", "sub")
        lay.addWidget(self.sub)
        R.addWidget(f)
        f, lay = card()
        row = QHBoxLayout()
        a, b = QVBoxLayout(), QVBoxLayout()
        a.addWidget(label("부족한 파편", "sub"))
        self.h_short = label("", size_add=4, bold=True)
        a.addWidget(self.h_short)
        b.addWidget(label("추가 필요 상자 (평균)", "sub"))
        self.h_extra = label("", "gold", size_add=4)
        b.addWidget(self.h_extra)
        row.addLayout(a, 1)
        row.addLayout(b, 1)
        lay.addLayout(row)
        R.addSpacing(6)
        R.addWidget(f)
        self.box_note = label("", "sub")
        R.addWidget(title_row("상자 개봉 결과별 추가 필요량", self.box_note))
        f, lay = card()
        self.box_vals: List[QLabel] = []
        for name, per in (("최소", J.BOX_MAX), ("평균", J.BOX_AVG), ("확정", J.BOX_MIN)):
            row = QHBoxLayout()
            row.addWidget(label(name, bold=True))
            row.addWidget(label(f"{per}개 / 상자", "sub"))
            row.addStretch(1)
            v = label("", "gold", size_add=3)
            row.addWidget(v)
            self.box_vals.append(v)
            lay.addLayout(row)
        R.addWidget(f)
        R.addWidget(title_row("04  주간 보너스"))
        f, lay = card()
        row = QHBoxLayout()
        row.addWidget(label("남은 횟수"))
        w, self.remain_btns = choice_row([(str(i), str(i)) for i in range(4)], str(self.st.get("remain", 3)), lambda v: self._set("remain", int(v)))
        row.addWidget(w, 1)
        lay.addLayout(row)
        w, self.mode_btns = choice_row([(m, m) for m in J.MODES], self.st.get("mode"), lambda v: self._set("mode", v))
        lay.addWidget(w)
        R.addWidget(f)
        R.addStretch(1)

    def refresh(self) -> None:
        v = compute_view(self.st)
        for r in v.rows:
            w = self.owned_widgets.get(r.sinner)
            if w:
                need, bar, lack = w
                need.setText(f"/ {r.need:,}")
                bar.setValue(int(1000 * (r.have / r.need if r.need else 1.0)))
                lack.setText(f"{r.short:,}개 부족" if r.short else "충분합니다")
                lack.setObjectName("bad" if r.short else "ok")
                lack.style().unpolish(lack)
                lack.style().polish(lack)
        self.h_short.setText(v.h_short)
        self.h_extra.setText(v.h_extra)
        self.big.setText(v.big)
        self.note.setText(v.note)
        self.sub.setText(v.sub)
        self.box_note.setText(v.box_note)
        for lb, t in zip(self.box_vals, v.box_vars):
            lb.setText(t)

    # ---- 반응형 ----
    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        wide = self.width() >= WIDE
        if wide == self._wide:
            return
        self._wide = wide
        for w in (self.left_scroll, self.right):
            self.body.removeWidget(w)
        if wide:
            self.body.addWidget(self.left_scroll, 0, 0)
            self.body.addWidget(self.right, 0, 1)
            self.body.setColumnStretch(0, 6)
            self.body.setColumnStretch(1, 5)
        else:  # 좁으면 한 줄: 결과를 위에, 입력을 아래에
            self.body.addWidget(self.right, 0, 0)
            self.body.addWidget(self.left_scroll, 1, 0)
            self.body.setColumnStretch(0, 1)
            self.body.setColumnStretch(1, 0)


def main(argv: Optional[list] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    path = Path(argv[0]) if argv else Path("jeongga.json")
    app = QApplication(sys.argv[:1])
    app.setStyleSheet(QSS)
    w = JeonggaQt(path)
    geo = app.primaryScreen().availableGeometry()  # 실제 쓸 수 있는 화면 안에 맞춘다 (DPI 배율은 Qt 가 처리)
    size = (min(1120, geo.width() - 40), min(700, geo.height() - 80))
    if "--size" in argv:  # 시험용: 창 크기를 직접 정한다 (예: --size 1120x608)
        size = tuple(int(x) for x in argv[argv.index("--size") + 1].split("x"))
    w.resize(*size)
    w.show()
    if "--shot" in argv:
        out = argv[argv.index("--shot") + 1]
        QTimer.singleShot(400, lambda: (w.grab().save(out), app.quit()))
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
