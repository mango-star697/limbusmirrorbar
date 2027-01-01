# -*- coding: utf-8 -*-
"""편성 감시 진단 로그: 필요한 항목이 한 줄에 다 나오고, 이유가 상태별로 나온다. 동작(감지 결과)은 그대로다."""
import logging
import pathlib
import unittest
from types import SimpleNamespace

from PIL import Image

from geodeonbar.startscreen import StartScreenDetector, StartWatcher
from geodeonbar.worker import Worker

ROOT = pathlib.Path(__file__).resolve().parent.parent


class Grab:
    monitor = 2


def _worker(auto=True):
    w = SimpleNamespace(auto_stopwatch=auto, PARTY_LOG_GAP=Worker.PARTY_LOG_GAP, _cur_grabber=Grab())
    w._cur_frame = SimpleNamespace(source="LimbusCompany.exe", left=100, top=50, width=1712, height=1320, from_window=True)
    w._log_party_watch = Worker._log_party_watch.__get__(w)
    return w


class PartyWatchLogTests(unittest.TestCase):
    def _lines(self, fn):
        with self.assertLogs("geodeonbar", level="INFO") as cm:
            fn()
        return [r.getMessage() for r in cm.records]

    def test_line_has_every_field_and_reason(self):
        w = _worker()
        det, sw = StartScreenDetector(), StartWatcher(lambda: 0.0)
        img = Image.new("RGB", (1712, 1320), (60, 50, 40))
        img.paste((0, 0, 0), (0, 1276, 1712, 1320))   # 한쪽에만 있는 어두운 띠 = 여백 아님
        det.detect(img)
        (line,) = self._lines(lambda: w._log_party_watch(img, det, sw, False, "시작 감지 안 됨: 편성 확인 화면이 아니에요 (점수 0.50 < 기준 0.93)"))
        for part in ("편성감시 t=", "출처=LimbusCompany.exe", "모니터=2", "창=(100,50,1712x1320)", "분석그림=1712x1320", "여백제거=아니오",
                     "자동스톱워치=켜짐", "점수=", "기준=0.93", "팝업큐건너뜀=아니오", "시작 감지 안 됨"):
            self.assertIn(part, line)

    def test_symmetric_bars_reported_and_skip_and_off_states(self):
        w = _worker(auto=False)
        det, sw = StartScreenDetector(), StartWatcher(lambda: 0.0)
        img = Image.new("RGB", (1920, 1200), (60, 50, 40))
        img.paste((0, 0, 0), (0, 0, 1920, 60)); img.paste((0, 0, 0), (0, 1140, 1920, 1200))
        (a,) = self._lines(lambda: w._log_party_watch(img, det, sw, None, "자동 스톱워치가 꺼져 있어 편성 감시를 하지 않아요"))
        self.assertIn("여백제거=예", a); self.assertIn("자동스톱워치=꺼짐", a)
        (b,) = self._lines(lambda: w._log_party_watch(img, det, sw, None, "팝업 큐에서 꺼낸 지난 프레임이라 편성 감시를 건너뜀", sniffed=True))
        self.assertIn("팝업큐건너뜀=예", b)

    def test_same_state_is_throttled_but_change_is_logged(self):
        w = _worker()
        det, sw = StartScreenDetector(), StartWatcher(lambda: 0.0)
        img = Image.new("RGB", (640, 480), (60, 50, 40))
        n = []

        def go():
            for _ in range(5):
                w._log_party_watch(img, det, sw, False, "시작 감지 안 됨: 편성 확인 화면이 아니에요 (점수 0.50 < 기준 0.93)")
            w._log_party_watch(img, det, sw, True, "편성 확인 화면이 보여요")
        self.assertEqual(len(self._lines(go)), 2)

    def test_no_frame_line(self):
        w = _worker(); w._cur_frame = None
        det, sw = StartScreenDetector(), StartWatcher(lambda: 0.0)
        (line,) = self._lines(lambda: w._log_party_watch(None, det, sw, None, "시작 감지 안 됨: 게임 창 화면을 못 잡았어요 (창을 못 찾음/최소화)"))
        self.assertIn("프레임 없음", line)


if __name__ == "__main__":
    unittest.main()
