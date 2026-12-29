import unittest
from pathlib import Path

from PIL import Image

from geodeonbar.startscreen import (
    EndScreenDetector, EndWatcher, StartScreenDetector, StartWatcher, VictoryMemory, VictoryScreenDetector, end_roi,
    start_roi,
)

FIX = Path(__file__).parent / "fixtures"
# 원본 캡처(1707x1026, 제목 표시줄 31px)에서 조각이 놓였던 위치 -> 게임 영역 1707x995 좌표
ROI_POS = (1380, 700 - 31)
CARDS_POS = (300, 230 - 31)


def make_busy_frame(size):
    """영역 안이 별 배지 달린 캐릭터 카드로 가득 찬 화면 (오탐 확인용)."""
    base = Image.new("RGB", (1707, 995), (14, 12, 10))
    card = Image.open(FIX / "cards_negative.webp").convert("RGB")
    for dx in (0, 230, 460):
        for dy in (0, 130):
            base.paste(card, (1250 + dx - 300, 600 + dy - 100))
    return base.resize(size, Image.LANCZOS)


def make_busy_left_frame(size):
    """'탐사 완료' 제목 영역이 캐릭터 카드·글씨로 가득 찬 다른 화면 (오탐 확인용)."""
    base = Image.new("RGB", (1707, 995), (14, 12, 10))
    card = Image.open(FIX / "cards_negative.webp").convert("RGB")
    for dx in (0, 230, 460):
        for dy in (0, 130):
            base.paste(card, (300 + dx - 300, 40 + dy))
    return base.resize(size, Image.LANCZOS)


def end_frames():
    """(1280x667 그대로, 양옆 여백을 잘라 16:9 로 맞춘 것) — '탐사 완료' 결과 화면"""
    end = Image.open(FIX / "end_screen.webp").convert("RGB")
    ref = 667 * 16 / 9
    l = int(640 - ref / 2)
    return end, end.crop((l, 0, l + int(ref), 667))


def make_frame(piece: str, pos, size):
    base = Image.new("RGB", (1707, 995), (14, 12, 10))
    base.paste(Image.open(FIX / piece).convert("RGB"), pos)
    return base.resize(size, Image.LANCZOS)


class EndDetectorTest(unittest.TestCase):
    def test_found_at_many_sizes_and_aspects(self):
        d = EndScreenDetector()
        self.assertTrue(d.available)
        wide, w169 = end_frames()
        for size in [(1280, 667), (1920, 1000), (960, 500), (2560, 1334)]:
            with self.subTest(wide=size):
                self.assertTrue(d.detect(wide.resize(size, Image.LANCZOS)), f"{size} 점수 {d.last_score:.2f}")
        for size in [(1920, 1080), (1280, 720), (1600, 900), (1366, 768), (2560, 1440)]:
            with self.subTest(w169=size):
                self.assertTrue(d.detect(w169.resize(size, Image.LANCZOS)), f"{size} 점수 {d.last_score:.2f}")

    def test_not_found_on_other_screens(self):
        d = EndScreenDetector()
        for size in [(1920, 1080), (1280, 720)]:
            for name, f in [
                ("빈 화면", Image.new("RGB", size, (14, 12, 10))),
                ("편성 확인 화면", make_frame("start_roi.webp", ROI_POS, size)),
                ("카드로 가득한 화면", make_busy_left_frame(size)),
            ]:
                with self.subTest(size=size, screen=name):
                    self.assertFalse(d.detect(f), f"{name} 점수 {d.last_score:.2f}")

    def test_screens_do_not_confuse_each_other(self):
        start, end = StartScreenDetector(), EndScreenDetector()
        wide, w169 = end_frames()
        for size in [(1920, 1080), (1280, 720)]:
            self.assertFalse(start.detect(w169.resize(size, Image.LANCZOS)), f"결과 화면을 시작으로 오인 {start.last_score:.2f}")
            self.assertFalse(end.detect(make_frame("start_roi.webp", ROI_POS, size)))

    def test_roi_inside_frame(self):
        r = end_roi(1920, 1080)
        self.assertTrue(0 <= r.left < r.right <= 1920 and 0 <= r.top < r.bottom <= 1080)


class EndWatcherTest(unittest.TestCase):
    def test_end_when_screen_appears(self):
        c = Clock()
        w = EndWatcher(c)
        ev = []
        for present in [False, False, True]:
            ev += w.feed(present); c.t += 1.2
        self.assertEqual(ev, [])  # 한 번 보인 것만으로는 끝내지 않는다
        out = w.feed(True)
        self.assertEqual(out[0][0], "end")
        self.assertTrue(0 < out[0][1] < 2.5)

    def test_fires_once_until_screen_leaves(self):
        c = Clock()
        w = EndWatcher(c)
        got = []
        for present in [False, True, True, True, True, True]:
            got += w.feed(present); c.t += 1.2
        self.assertEqual(len(got), 1)
        for present in [False, True, True]:
            got += w.feed(present); c.t += 1.2
        self.assertEqual(len(got), 2)  # 다음 판의 결과 화면에서는 다시 낸다

    def test_single_flicker_ignored(self):
        c = Clock()
        w = EndWatcher(c)
        for present in [False, True, False, True, False]:
            self.assertEqual(w.feed(present), []); c.t += 1.2


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class DetectorTest(unittest.TestCase):
    def test_found_at_many_resolutions(self):
        d = StartScreenDetector()
        self.assertTrue(d.available)
        for size in [(1707, 995), (1920, 1080), (1280, 720), (2560, 1440), (1600, 900), (1366, 768)]:
            f = make_frame("start_roi.webp", ROI_POS, size)
            with self.subTest(size=size):
                self.assertTrue(d.detect(f), f"{size} 점수 {d.last_score:.2f}")

    def test_not_found_elsewhere(self):
        d = StartScreenDetector()
        for size in [(1707, 995), (1920, 1080), (1280, 720)]:
            blank = Image.new("RGB", size, (14, 12, 10))
            busy = make_busy_frame(size)  # 별 배지가 많은 캐릭터 카드들이 영역을 채운 화면
            with self.subTest(size=size):
                self.assertFalse(d.detect(blank), f"빈 화면 {d.last_score:.2f}")
                self.assertFalse(d.detect(busy), f"카드 화면 {d.last_score:.2f}")

    def test_roi_inside_frame(self):
        r = start_roi(1920, 1080)
        self.assertTrue(0 <= r.left < r.right <= 1920 and 0 <= r.top < r.bottom <= 1080)


class WatcherTest(unittest.TestCase):
    def test_start_when_screen_disappears(self):
        c = Clock()
        w = StartWatcher(c)
        ev = []
        for present in [False, True, True, True]:
            ev += w.feed(present); c.t += 1.2
        self.assertEqual(ev, [])  # 화면을 보고만 있으면 시작하지 않는다
        self.assertEqual(w.feed(False), []); c.t += 1.2  # 한 번 안 보인 건 놓친 것일 수 있음
        out = w.feed(False)
        self.assertEqual(out[0][0], "start")
        self.assertTrue(0 < out[0][1] < 2.5)

    def test_single_miss_is_ignored(self):
        c = Clock()
        w = StartWatcher(c)
        for present in [True, True, False, True, True]:
            self.assertEqual(w.feed(present), []); c.t += 1.2

    def test_cancel_when_screen_returns(self):
        c = Clock()
        w = StartWatcher(c)
        for present in [True, False, False]:
            w.feed(present); c.t += 1.2
        c.t += 5
        self.assertEqual(w.feed(True), [("cancel", 0.0)])

    def test_no_cancel_after_window(self):
        c = Clock()
        w = StartWatcher(c)
        for present in [True, False, False]:
            w.feed(present); c.t += 1.2
        c.t += 600  # 한 판이 한창 진행된 뒤
        self.assertEqual(w.feed(True), [])

    def test_never_seen_never_starts(self):
        c = Clock()
        w = StartWatcher(c)
        for _ in range(10):
            self.assertEqual(w.feed(False), []); c.t += 1.2


class WorkerHookTest(unittest.TestCase):
    """워커가 시작/끝 화면의 변화를 UI 메시지로 바꿔 보내는지 (가짜 감지기)."""

    class Det:
        available = True

        def __init__(self, seq):
            self.seq = list(seq)

        def detect(self, img):
            return self.seq.pop(0)

    def _worker(self):
        import queue

        from geodeonbar.worker import Worker

        q = queue.Queue()
        return Worker(None, lambda: None, lambda: None, q), q

    def test_start_and_cancel(self):
        w, q = self._worker()
        c = Clock()
        sw, ew = StartWatcher(c), EndWatcher(c)
        sd, ed = self.Det([True, True, False, False, True]), self.Det([False] * 5)
        for _ in range(4):
            w._watch_screens(sd, sw, ed, ew, None)
            c.t += 1.2
        msg = q.get_nowait()
        self.assertEqual((msg.kind, msg.text), ("run_event", "start"))
        self.assertTrue(q.empty())
        w._watch_screens(sd, sw, ed, ew, None)  # 다시 보임 -> 취소
        self.assertEqual(q.get_nowait().text, "cancel")

    def test_end(self):
        w, q = self._worker()
        c = Clock()
        sw, ew = StartWatcher(c), EndWatcher(c)
        sd, ed = self.Det([False] * 4), self.Det([False, True, True, True])
        for _ in range(4):
            w._watch_screens(sd, sw, ed, ew, None)
            c.t += 1.2
        msgs = [q.get_nowait() for _ in range(q.qsize())]
        self.assertEqual([m.text for m in msgs], ["end"])
        self.assertTrue(0 < msgs[0].payload < 2.5)

    def test_disabled_sends_nothing(self):
        w, q = self._worker()
        w.auto_stopwatch = False
        c = Clock()
        sw, ew = StartWatcher(c), EndWatcher(c)
        sd, ed = self.Det([True, False, False, False]), self.Det([True] * 4)
        for _ in range(4):
            w._watch_screens(sd, sw, ed, ew, None)
        self.assertTrue(q.empty())

    def test_end_uses_earlier_victory_time(self):
        """'전투 승리' 화면이 먼저 있었으면, 탐사 완료 화면이 늦게 나와도 끝 시각은 승리 화면 때로 잡는다."""
        w, q = self._worker()
        c = Clock()
        sw, ew, vm = StartWatcher(c), EndWatcher(c), VictoryMemory(c)
        sd = self.Det([False] * 12)
        vd = self.Det([False, True, True, True, True, False, False, False, False, False, False, False])
        ed = self.Det([False] * 8 + [True, True, True, True])
        for _ in range(12):
            w._watch_screens(sd, sw, ed, ew, None, vd, vm)
            c.t += 1.2
        msgs = [q.get_nowait() for _ in range(q.qsize())]
        self.assertEqual([m.text for m in msgs], ["end"])
        # 탐사 완료는 약 9.6~10.8초, 승리 화면은 약 1.8초에 나타남 -> 그때로부터 8초 넘게 지났다
        self.assertGreater(msgs[0].payload, 8.0)

    def test_end_without_victory_is_unchanged(self):
        w, q = self._worker()
        c = Clock()
        sw, ew, vm = StartWatcher(c), EndWatcher(c), VictoryMemory(c)
        sd, ed, vd = self.Det([False] * 4), self.Det([False, True, True, True]), self.Det([False] * 4)
        for _ in range(4):
            w._watch_screens(sd, sw, ed, ew, None, vd, vm)
            c.t += 1.2
        msgs = [q.get_nowait() for _ in range(q.qsize())]
        self.assertTrue(0 < msgs[0].payload < 2.5)

    def test_victory_screen_ends_run_immediately(self):
        """승리 보상 화면이 나오면 탐사 완료 화면을 기다리지 않고 끝 이벤트를 낸다 (탐사 완료가 뒤따라도 한 번만)."""
        w, q = self._worker()
        c = Clock()
        sw, ew, vm, ve = StartWatcher(c), EndWatcher(c), VictoryMemory(c), EndWatcher(c)
        sd = self.Det([False] * 10)
        vd = self.Det([False, True, True, True, True, False, False, False, False, False])
        ed = self.Det([False] * 7 + [True, True, True])
        for _ in range(10):
            w._watch_screens(sd, sw, ed, ew, None, vd, vm, ve, lambda: 5)
            c.t += 1.2
        msgs = [q.get_nowait() for _ in range(q.qsize())]
        self.assertEqual([m.text for m in msgs], ["end"])
        self.assertLess(msgs[0].payload, 4.0)  # 승리 화면이 나온 직후 (탐사 완료 때가 아님)

    def test_victory_on_early_floor_is_ignored(self):
        w, q = self._worker()
        c = Clock()
        sw, ew, vm, ve = StartWatcher(c), EndWatcher(c), VictoryMemory(c), EndWatcher(c)
        sd, ed = self.Det([False] * 5), self.Det([False] * 5)
        vd = self.Det([False, True, True, True, True])
        for _ in range(5):
            w._watch_screens(sd, sw, ed, ew, None, vd, vm, ve, lambda: 3)
            c.t += 1.2
        self.assertEqual(q.qsize(), 0)

    def test_start_rearms_end(self):
        w, q = self._worker()
        c = Clock()
        sw, ew, vm, ve = StartWatcher(c), EndWatcher(c), VictoryMemory(c), EndWatcher(c)
        sd = self.Det([True, True, False, False, False, False])
        vd = self.Det([True, True, True, False, False, False])
        ed = self.Det([False] * 6)
        for _ in range(6):
            w._watch_screens(sd, sw, ed, ew, None, vd, vm, ve, None)
            c.t += 1.2
        kinds = [q.get_nowait().text for _ in range(q.qsize())]
        self.assertIn("end", kinds)
        self.assertIn("start", kinds)
        self.assertEqual(w._end_done_until, 0.0)


class VictoryDetectorTest(unittest.TestCase):
    def test_finds_icon_at_several_sizes(self):
        d = VictoryScreenDetector()
        im = Image.open(FIX / "victory_screen.jpg").convert("RGB")
        for w in (1920, 1440, 1280):
            h = round(w * im.height / im.width)
            self.assertTrue(d.detect(im.resize((w, h), Image.LANCZOS)), (w, d.last_score))

    def test_other_screens_are_not_victory(self):
        d = VictoryScreenDetector()
        for name in ("end_screen.webp", "cards_negative.webp"):
            self.assertFalse(d.detect(Image.open(FIX / name).convert("RGB")), (name, d.last_score))
        self.assertFalse(d.detect(Image.new("RGB", (1920, 1080), (14, 12, 10))))
        self.assertFalse(d.detect(make_busy_left_frame((1920, 1080))), d.last_score)


class VictoryMemoryTest(unittest.TestCase):
    def test_remembers_recent_victory_only(self):
        c = Clock()
        m = VictoryMemory(c)
        self.assertIsNone(m.ago())
        for p in (False, True, True, True):
            m.feed(p); c.t += 1.0
        self.assertGreater(m.ago(), 2.0)
        m.feed(False)
        c.t += VictoryMemory.WINDOW + 5  # 한참 지난 일반 전투 승리 화면은 버린다
        self.assertIsNone(m.ago())

    def test_single_blip_is_ignored(self):
        c = Clock()
        m = VictoryMemory(c)
        for p in (False, True, False, False):
            m.feed(p); c.t += 1.0
        self.assertIsNone(m.ago())


if __name__ == "__main__":
    unittest.main()
