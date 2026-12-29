"""QML 도구 반복 열기/닫기·조작 스트레스 + 자원 측정 (Linux 오프스크린, software 렌더). 결과는 JSON 으로 저장한다.
    QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software python tools/stress_qt.py out.json [--scale 1.0]
측정: RSS, USS(가능하면), 스레드 수, 파일 핸들 수, tracemalloc(파이썬 객체), Qt 객체 수. 안정 구간(초반 워밍업 이후)의 기울기로 누수를 판단한다."""
from __future__ import annotations

import gc
import json
import os
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

ROOT = Path(os.environ.get("STRESS_ROOT", Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

import psutil  # noqa: E402
from PySide6.QtCore import QCoreApplication, QEvent, QObject, QUrl  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication  # noqa: E402
from PySide6.QtQuick import QQuickView  # noqa: E402

QML = ROOT / "geodeonbar" / "qml"
app = QGuiApplication(sys.argv[:1])
proc = psutil.Process()
tracemalloc.start()


def pump(ms=30):
    end = time.time() + ms / 1000
    while time.time() < end:
        QCoreApplication.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)  # app.exec() 밖이라 deleteLater(카드·창 정리)를 직접 처리해 준다


def sample():
    mi = proc.memory_full_info() if hasattr(proc, "memory_full_info") else proc.memory_info()
    cur, _ = tracemalloc.get_traced_memory()
    return {"rss": mi.rss / 1e6, "uss": getattr(mi, "uss", mi.rss) / 1e6, "threads": proc.num_threads(), "fds": proc.num_fds() if hasattr(proc, "num_fds") else 0,
            "py_mb": cur / 1e6, "qobj": len(app.findChildren(QObject)), "t": time.time()}


def make_view(qml, bridge, providers=()):
    v = QQuickView()
    v.engine().addImportPath(str(ROOT / "geodeonbar"))
    for name, prov in providers:
        v.engine().addImageProvider(name, prov)
    v.setColor(QColor(0, 0, 0, 0))
    v.rootContext().setContextProperty("bridge", bridge)
    v.setResizeMode(QQuickView.SizeRootObjectToView)
    v.setSource(QUrl.fromLocalFile(str(QML / qml)))
    assert v.status() == QQuickView.Ready, v.errors()
    v.resize(1120, 700)
    v.show()
    return v


def close_view(v, bridge=None):
    v.setSource(QUrl())
    v.destroy()
    v.deleteLater()
    if bridge is not None:
        bridge.deleteLater()
    pump(5)
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)  # 이벤트 루프 밖이라 deleteLater 를 직접 처리해 준다 (허브는 app.exec() 안이라 자동)


def run(name, n, step, every, series):
    s = []
    for i in range(n + 1):
        if i:
            step(i)
        if i % every == 0:
            s.append(dict(sample(), i=i))
    series[name] = s
    print(f"{name}: rss {s[0]['rss']:.0f}->{s[-1]['rss']:.0f}MB py {s[0]['py_mb']:.1f}->{s[-1]['py_mb']:.1f}MB threads {s[0]['threads']}->{s[-1]['threads']} fds {s[0]['fds']}->{s[-1]['fds']}", flush=True)


def main():
    out = Path(sys.argv[1])
    k = float(sys.argv[sys.argv.index("--scale") + 1]) if "--scale" in sys.argv else 1.0
    N = lambda x: max(2, int(x * k))  # noqa: E731
    series: dict = {}
    from geodeonbar.paths import data_dir
    from geodeonbar.repository import PackRepository
    from geodeonbar.qt import giftdex_qml as D
    from geodeonbar.qt import jeongga_qml as J
    from geodeonbar.qt import levelup_qml as LV
    repo = PackRepository(data_dir())
    tmp = Path(tempfile.mkdtemp())
    series["baseline"] = [dict(sample(), i=0)]

    # 1) 도감 열기/닫기
    def dex_cycle(i):
        b = D.make_bridge_from_repo(repo)
        v = make_view("GiftDexMain.qml", b, [("gift", D.GiftImages(D.icon_loader(repo)))])
        pump(60)
        close_view(v, b)
    run("dex_open_close", N(100), dex_cycle, 10, series)

    # 2) 정가 계산기 열기/닫기
    def jg_cycle(i):
        b = J.Bridge(tmp / "j.json")
        v = make_view("JeonggaMain.qml", b, [("portrait", J.Portraits())])
        pump(40)
        close_view(v, b)
    run("jeongga_open_close", N(100), jg_cycle, 10, series)

    # 3) 레벨링 열기/닫기
    def lv_cycle(i):
        b = LV.LevelBridge(None)
        v = make_view("LevelupMain.qml", b)
        pump(30)
        close_view(v, b)
    run("levelup_open_close", N(100), lv_cycle, 10, series)

    # 4) 도감 창 하나를 열어 둔 채 조작
    b = D.make_bridge_from_repo(repo)
    v = make_view("GiftDexMain.qml", b, [("gift", D.GiftImages(D.icon_loader(repo)))])
    pump(100)
    n_items = b.model.rowCount()
    run("dex_detail_switch", N(1000), lambda i: (b.select(i % n_items), pump(2)), 100, series)
    kws = ["화상", "출혈", "진동", "IV", "합성", "일반", "EX", "불꽃", "ㅎㅅ", ""]
    run("dex_search_filter", N(500), lambda i: (b.setQuery(kws[i % len(kws)]), b.setKeyword(b.d["kws"][i % len(b.d["kws"])]), pump(3)), 50, series)
    b.setQuery(""), b.setKeyword("전체")
    run("dex_alpha", N(200), lambda i: (b.setAlpha(0.25 + (i % 76) / 100), pump(2)), 20, series)
    close_view(v, b)

    # 5) 정가 계산기 인격 선택 변경
    jb = J.Bridge(tmp / "j2.json")
    jv = make_view("JeonggaMain.qml", jb, [("portrait", J.Portraits())])
    pump(60)

    def pick(i):
        t = jb.d["targets"][0]
        names = [x for x in t["personas"][1:]]
        if names:
            jb.setTarget(0, "persona", names[i % len(names)])
        if i % 7 == 0:
            jb.setTarget(0, "sinner", jb.d["sinners"][(i // 7) % len(jb.d["sinners"])])
        if i % 11 == 0:
            jb.setTarget(0, "kind", jb.d["kinds"][(i // 11) % len(jb.d["kinds"])]["value"])
        pump(3)
    run("persona_select", N(500), pick, 50, series)
    close_view(jv, jb)

    # 6) 이미지 캐시(egoicons/identity) 전체 훑기
    from geodeonbar import egoicons
    egoicons._load_index()
    names = list(egoicons._index.keys())
    run("ego_cache_sweep", len(names) * 2, lambda i: egoicons.load(names[i % len(names)]), 100, series)
    series["ego_cache_entries"] = len(egoicons._cache)

    gc.collect()
    series["final"] = [dict(sample(), i=0)]
    out.write_text(json.dumps(series, ensure_ascii=False), encoding="utf-8")
    print("saved", out)
    os._exit(0)


main()
