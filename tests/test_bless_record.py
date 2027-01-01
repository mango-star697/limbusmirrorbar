# -*- coding: utf-8 -*-
"""가호 기록: 편성 확인(시작 이벤트) 감지와 관계없이 가호 화면에서 읽은 값이 기록으로 저장된다."""
import pathlib
import queue
import tempfile
import time
import unittest
from types import SimpleNamespace

from geodeonbar.worker import Msg, Worker

ROOT = pathlib.Path(__file__).resolve().parent.parent
DIAG = ROOT / "diagnostics" / "diag_20261231_132353_frame.png"
ALL2 = [2] * 10
NONE0 = [0] * 10
GARBAGE = [0, 0, 0, 2, 0, 0, 0, 0, 2, 0]  # 확인 팝업이 카드를 가린 프레임에서 읽힌 값 (영상 13.8초)


def _worker():
    w = SimpleNamespace(_bless=None, _bless_prev=None, _bless_sent=None, _bless_visit_t=0.0, out_q=queue.Queue(),
                        BLESS_VISIT_GAP=Worker.BLESS_VISIT_GAP)
    w._note_blessings = Worker._note_blessings.__get__(w)
    return w


def _drain(w):
    out = []
    while not w.out_q.empty():
        out.append(w.out_q.get())
    return out


def _ui(tmp):
    from geodeonbar.routes import RouteLog
    from geodeonbar.ui import App
    fake = SimpleNamespace(routes=RouteLog(pathlib.Path(tmp) / "routes.json", confirm=1), _pick_ask=None, _obs_last={},
                           _hide_pick_card=lambda: None, _route_win=None)
    fake._handle = App._handle.__get__(fake)
    return fake


def res(lv):
    return SimpleNamespace(blessings=list(lv))


class BlessingRecordTests(unittest.TestCase):
    def test_recorded_without_start_event(self):
        w = _worker()
        w._note_blessings(res(NONE0))
        self.assertEqual(_drain(w), [])                       # 한 프레임만으로는 아직
        w._note_blessings(res(NONE0))
        m = _drain(w)
        self.assertEqual([(x.kind, x.text, x.payload) for x in m], [("blessings", "new", NONE0)])
        self.assertIsNone(w._bless)                            # 시작 이벤트가 늦게 와도 다시 넘기지 않는다

    def test_changed_value_is_an_update_and_garbage_frame_is_skipped(self):
        w = _worker()
        for lv in (NONE0, NONE0, ALL2, ALL2, GARBAGE, ALL2, ALL2):   # 마지막: 팝업이 가린 한 프레임
            w._note_blessings(res(lv))
        got = [(x.text, x.payload) for x in _drain(w)]
        self.assertEqual(got, [("new", NONE0), ("update", ALL2)])

    def test_new_visit_after_gap_is_a_new_run(self):
        w = _worker()
        for _ in range(2):
            w._note_blessings(res(ALL2))
        _drain(w)
        w._bless_visit_t -= Worker.BLESS_VISIT_GAP + 1
        for _ in range(2):
            w._note_blessings(res(ALL2))
        self.assertEqual([x.text for x in _drain(w)], ["new"])

    def test_ui_saves_and_update_keeps_the_run(self):
        with tempfile.TemporaryDirectory() as d:
            app = _ui(d)
            app.routes.add_gifts(1, ["gift_00000001"])
            app._handle(Msg("blessings", "new", payload=NONE0))
            self.assertEqual(app.routes.run_blessings, NONE0)
            app._handle(Msg("blessings", "update", payload=ALL2))
            self.assertEqual(app.routes.run_blessings, ALL2)

    @unittest.skipUnless(DIAG.exists(), "13:23 진단 프레임이 없다")
    def test_real_diag_frame_132353_is_saved(self):
        from PIL import Image
        from geodeonbar.analyzer import ScreenAnalyzer
        from geodeonbar.ocr import OcrUnavailable, create_ocr
        from geodeonbar.repository import PackRepository
        try:
            ocr = create_ocr()
        except OcrUnavailable as e:
            self.skipTest(str(e))
        r = ScreenAnalyzer(PackRepository(ROOT / "LimbusOverlay"), ocr).analyze_frame(Image.open(DIAG).convert("RGB"))
        self.assertEqual(r.blessings, ALL2)
        w = _worker()
        w._note_blessings(r)
        w._note_blessings(r)
        with tempfile.TemporaryDirectory() as d:
            app = _ui(d)
            for m in _drain(w):
                app._handle(m)
            self.assertEqual(app.routes.run_blessings, ALL2)
            again = type(app.routes)(pathlib.Path(d) / "routes.json", confirm=1)   # 다시 열어도 남아 있다
            self.assertEqual(again.run_blessings, ALL2)


if __name__ == "__main__":
    unittest.main()
