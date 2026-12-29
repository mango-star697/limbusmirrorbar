"""정가 계산기 (PySide6 + Qt Quick/QML 시험판). Widgets 판(jeongga_qt)과 같은 계산·저장 파일을 쓰고, 화면만 QML 로 그린다.
    python -m geodeonbar.qt.jeongga_qml <jeongga.json> [--size 1120x608] [--shot out.png]
셰이더가 필요한 효과(MultiEffect)는 쓰지 않고, 겹친 반투명 면·Canvas 로 그림자/게이지/발광을 만들었다 (소프트웨어 렌더에서도 같고 가볍다)."""
from __future__ import annotations

import os
import sys
from collections import OrderedDict
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtQuick import QQuickImageProvider, QQuickView

from .. import jeongga as J
from ..jeonggamodel import SINNERS, compute_view, default_state, load_state, personas_of, save_state

QML_DIR = Path(__file__).resolve().parent.parent / "qml"


class Portraits(QQuickImageProvider):
    """인격/E.G.O 그림 제공. 화면에는 77x96(2배 154x192)만 쓰므로 원본(450x562 등)은 캐시하지 않고,
    줄인 그림만 상한이 있는 LRU 로 둔다 (원본을 256장 캐시하면 수백 MB 가 상주했다)."""
    CACHE_MAX = 192

    def __init__(self):
        super().__init__(QQuickImageProvider.Image)
        self._cache: "OrderedDict[str, QImage]" = OrderedDict()

    def requestImage(self, id, size, requestedSize):  # noqa: A002
        hit = self._cache.get(id)
        if hit is not None:
            self._cache.move_to_end(id)
            return hit
        from urllib.parse import unquote
        from .. import egoimgs, identityimgs
        try:
            sinner, kind, persona = unquote(id).split("|", 2)
            # __wrapped__: 원본 크기 그림을 lru_cache 에 남기지 않고 한 번 읽어 줄인다
            if kind == "E.G.O":
                img = egoimgs.load.__wrapped__(sinner, persona)
            else:
                img = identityimgs.load.__wrapped__(SINNERS.index(sinner), persona)
        except Exception:  # noqa: BLE001
            img = None
        if img is None:
            return QImage()
        im = img.convert("RGBA")
        im.thumbnail((154, 192))  # 화면 2배 크기까지만 (비율 유지)
        out = QImage(im.tobytes(), im.width, im.height, QImage.Format_RGBA8888).copy()
        self._cache[id] = out
        while len(self._cache) > self.CACHE_MAX:
            self._cache.popitem(last=False)
        return out


class Bridge(QObject):
    changed = Signal()
    readRequested = Signal(str)   # 'pass' / 'box' - 읽기는 메인 앱(OCR 스레드)이 한다. 여기서는 요청만 보내고 결과를 기다린다

    def __init__(self, path: Path):
        super().__init__()
        self.path = Path(path)
        self.st = load_state(self.path)
        self._d: dict = {}
        self.msgs = {"pass": "", "box": ""}
        self.reading = {"pass": False, "box": False}
        self._saver = QTimer(self)
        self._saver.setSingleShot(True)
        self._saver.setInterval(250)
        self._saver.timeout.connect(self.flush)
        self._build()

    def flush(self) -> None:
        save_state(self.path, self.st)

    def _touch(self) -> None:
        self._build()
        self.changed.emit()
        self._saver.start()

    def _build(self) -> None:
        st = self.st
        v = compute_view(st)
        owned = {r.sinner: st["owned"].get(r.sinner, "0") for r in v.rows}
        have_sum = sum(min(r.have, r.need) for r in v.rows)
        need_sum = sum(r.need for r in v.rows)
        ts = []
        for i, t in enumerate(st["targets"]):
            taken = {o["persona"] for j, o in enumerate(st["targets"]) if j != i and o["sinner"] == t["sinner"] and (o["kind"] == "E.G.O") == (t["kind"] == "E.G.O") and o["persona"]}
            names = [n for n in personas_of(t["sinner"], t["kind"], t.get("grade", "")) if n == t["persona"] or n not in taken]
            ts.append({**t, "need": J.required_fragments(t["kind"]), "personas": ["E.G.O 선택" if t["kind"] == "E.G.O" else "인격 선택"] + names})
        runs_txt = f"{v.runs:,}회" if v.runs is not None else "-"
        self._d = {
            "targets": ts, "sinners": list(SINNERS), "kinds": [{"label": "E.G.O" if k == "E.G.O" else k.replace(" 인격", ""), "value": k} for k in J.TARGETS],
            "modes": [{"label": m, "value": m} for m in J.MODES],
            "rows": [{"sinner": r.sinner, "need": r.need, "have": min(r.have, r.need), "short": r.short, "owned": owned[r.sinner]} for r in v.rows],
            "boxes": str(st.get("boxes", "")), "level": str(st.get("level", "")), "xp": str(st.get("xp", "")), "paid": st.get("paid", ""),
            "remain": int(st.get("remain", 3)) if str(st.get("remain", 3)).isdigit() else 3, "mode": st.get("mode", J.MODES[0]),
            "haveSum": have_sum, "needSum": need_sum, "pct": (have_sum / need_sum) if need_sum else 1.0,
            "pctText": f"{(have_sum * 100 / need_sum) if need_sum else 100:.1f}%",
            "passMsg": self.msgs["pass"], "boxMsg": self.msgs["box"], "readingPass": self.reading["pass"], "readingBox": self.reading["box"],
            "extra": list(v.extra_boxes), "boxNote": v.box_note, "runs": runs_txt,
            "runsNote": v.note or ("예상 결과" if v.runs is not None else ""), "isNote": bool(v.note),
        }

    @Property("QVariantMap", notify=changed)
    def d(self):  # noqa: D401
        return self._d

    @Slot(str, "QVariant")
    def setField(self, key, val):
        self.st[key] = val
        self._touch()

    @Slot(str, str)
    def setOwned(self, sinner, text):
        self.st["owned"][sinner] = text
        self._touch()

    @Slot()
    def addTarget(self):
        if len(self.st["targets"]) < 12:
            last = self.st["targets"][-1]
            self.st["targets"].append({"sinner": last["sinner"], "kind": last["kind"], "persona": "", "grade": ""})
            self._touch()

    @Slot(int)
    def removeTarget(self, i):
        if len(self.st["targets"]) > 1:
            del self.st["targets"][i]
            self._touch()

    @Slot(int, str, str)
    def setTarget(self, i, key, val):
        t = self.st["targets"][i]
        t[key] = val
        if key in ("sinner", "kind", "grade"):
            t["persona"] = ""
        if key in ("sinner", "kind"):
            t["grade"] = ""
        self._touch()

    @Slot(str)
    def requestRead(self, what):
        if what not in self.reading or self.reading[what]:
            return  # 읽는 중이면 또 요청하지 않는다
        self.reading[what] = True
        self.msgs[what] = "화면을 읽는 중입니다..."
        self._touch()
        self.readRequested.emit(what)
        QTimer.singleShot(20000, lambda w=what: self._timeout(w))  # 답이 없으면 풀어 준다 (입력은 그대로)

    def _timeout(self, what):
        if self.reading[what]:
            self.reading[what] = False
            self.msgs[what] = "읽지 못했습니다. 직접 입력해 주세요."
            self._touch()

    def apply_read(self, what: str, rd: dict) -> None:
        """메인 앱이 보낸 읽기 결과. 못 읽은 값은 기존 입력을 덮어쓰지 않는다."""
        from ..jeonggamodel import apply_boxes, apply_pass
        self.reading[what] = False
        self.msgs[what] = apply_pass(self.st, rd) if what == "pass" else apply_boxes(self.st, rd)
        self._touch()

    @Slot()
    def reset(self):
        self.st = default_state()
        self._touch()


def main(argv: Optional[list] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    path = Path(argv[0]) if argv and not argv[0].startswith("--") else Path("jeongga.json")
    app = QGuiApplication(sys.argv[:1])
    view = QQuickView()
    view.engine().addImageProvider("portrait", Portraits())
    view.engine().addImportPath(str(QML_DIR.parent))
    bridge = Bridge(path)
    view.rootContext().setContextProperty("bridge", bridge)
    view.setResizeMode(QQuickView.SizeRootObjectToView)
    view.setSource(QUrl.fromLocalFile(str(QML_DIR / "JeonggaMain.qml")))
    if view.status() == QQuickView.Error:
        for e in view.errors():
            print(e.toString(), file=sys.stderr)
        return 2
    view.setTitle("정가 계산기 (QML 시험판)")
    geo = app.primaryScreen().availableGeometry()
    w, h = min(1120, geo.width() - 40), min(700, geo.height() - 80)
    if "--size" in argv:
        w, h = (int(x) for x in argv[argv.index("--size") + 1].split("x"))
    view.resize(w, h)
    view.show()
    app.aboutToQuit.connect(bridge.flush)
    if "--shot" in argv:
        out = argv[argv.index("--shot") + 1]
        QTimer.singleShot(900, lambda: (view.grabWindow().save(out), app.quit()))
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
