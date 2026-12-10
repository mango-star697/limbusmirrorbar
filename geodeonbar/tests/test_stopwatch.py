import tempfile
import unittest
from pathlib import Path

from geodeonbar.stopwatch import RunLog, Stopwatch, fmt


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class StopwatchTest(unittest.TestCase):
    def test_fmt(self):
        self.assertEqual(fmt(0), "0:00:00.000")
        self.assertEqual(fmt(73.456), "0:01:13.456")
        self.assertEqual(fmt(3700), "1:01:40.000")
        self.assertEqual(fmt(3600 * 2 + 5.007), "2:00:05.007")
        self.assertEqual(fmt(-5), "0:00:00.000")

    def test_flow(self):
        c = Clock()
        sw = Stopwatch(c)
        self.assertEqual(sw.elapsed(), 0)
        sw.start()
        c.t += 12.5
        self.assertAlmostEqual(sw.elapsed(), 12.5)
        c.t += 7.5
        self.assertAlmostEqual(sw.stop(), 20.0)
        c.t += 99  # 정지 뒤에는 시간이 흐르지 않는다
        self.assertAlmostEqual(sw.elapsed(), 20.0)
        sw.start()  # 정지 뒤 다시 시작하면 새로 잰다
        c.t += 3
        self.assertAlmostEqual(sw.elapsed(), 3.0)
        sw.reset()
        self.assertEqual(sw.elapsed(), 0)
        self.assertFalse(sw.running)

    def test_pause_resume(self):
        c = Clock()
        sw = Stopwatch(c)
        sw.start()
        c.t += 10
        sw.pause()
        self.assertTrue(sw.paused and sw.active and not sw.running)
        c.t += 500  # 일시정지 중에는 시간이 흐르지 않는다
        self.assertAlmostEqual(sw.elapsed(), 10.0)
        sw.start()  # 일시정지 뒤 시작 = 이어서 재기 (새로 재지 않는다)
        c.t += 5
        self.assertAlmostEqual(sw.elapsed(), 15.0)
        sw.pause()
        c.t += 99
        self.assertAlmostEqual(sw.stop(), 15.0)  # 일시정지 중에 끝내면 멈춘 순간까지
        self.assertEqual(sw.state, "stopped")
        sw.pause()  # 멈춘 뒤의 일시정지는 아무 일도 없다
        self.assertEqual(sw.state, "stopped")

    def test_stop_backdate(self):
        c = Clock()
        sw = Stopwatch(c)
        sw.start()
        c.t += 100
        self.assertAlmostEqual(sw.stop(backdate=0.6), 99.4)
        sw.start(backdate=2.0)  # 시작도 소급해서 잰다
        c.t += 10
        self.assertAlmostEqual(sw.stop(), 12.0)

    def test_double_start_keeps_time(self):
        c = Clock()
        sw = Stopwatch(c)
        sw.start()
        c.t += 5
        sw.start()
        c.t += 5
        self.assertAlmostEqual(sw.elapsed(), 10.0)


class RunLogTest(unittest.TestCase):
    def test_persist_best_last(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "stopwatch.json"
            log = RunLog(p)
            self.assertIsNone(log.last)
            log.add(0.4)  # 너무 짧은 건 무시
            log.add(600.0)
            log.add(540.5)
            log.add(700.0)
            again = RunLog(p)
            self.assertEqual(again.last, 700.0)
            self.assertEqual(again.best, 540.5)
            self.assertEqual(len(again.records), 3)

    def test_source_tag(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "stopwatch.json"
            log = RunLog(p)
            log.add(600.0, "auto")
            log.add(500.0)  # 기본은 수동
            log.add(550.0, "엉뚱한값")  # 이상한 값은 수동으로 취급
            again = RunLog(p)
            self.assertEqual([r["src"] for r in again.records], ["auto", "manual", "manual"])
            self.assertEqual(again.best_rec["sec"], 500.0)
            self.assertEqual(again.last_rec["src"], "manual")
            # 예전 형식(src 없음) 기록도 읽힌다
            p.write_text('{"records": [{"at": 1, "sec": 77.5}]}', encoding="utf-8")
            self.assertEqual(RunLog(p).records[0]["src"], "manual")

    def test_limit_and_broken_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "stopwatch.json"
            log = RunLog(p)
            for i in range(40):
                log.add(10 + i)
            self.assertEqual(len(log.records), 30)
            p.write_text("{깨진 파일", encoding="utf-8")
            self.assertEqual(RunLog(p).records, [])
            p.write_text('{"records": [{"sec": "x"}, {"sec": 5}]}', encoding="utf-8")
            self.assertEqual(RunLog(p).last, None)


if __name__ == "__main__":
    unittest.main()
