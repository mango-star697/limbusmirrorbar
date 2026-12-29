import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
pytest.importorskip("psutil")
import longrun_monitor as L  # noqa: E402


def row(t, mem=300.0, gdi=100, running=1.0, procs=2):
    r = dict.fromkeys(L.FIELDS, 0.0)
    r.update(time="x", elapsed_s=float(t), target_running=running, procs=float(procs), total_private_mb=mem, main_private_mb=mem, threads=20.0, handles=200.0, gdi=float(gdi), user=10.0)
    return r


def test_slope_linear():
    sl, r2 = L.slope_per_hour([0, 1800, 3600], [100, 110, 120])
    assert abs(sl - 20) < 1e-6 and r2 > 0.99


def test_flat_series_has_no_anomaly():
    rows, st, an = [], {}, []
    for i in range(0, 4 * 3600, 30):
        rows.append(row(i, 300 + (i % 60) * 0.01))
        an += L.detect(rows, st)
    assert an == []


def test_leak_after_warmup_detected_and_cooled_down():
    rows, st, an = [], {}, []
    for i in range(0, 3 * 3600, 30):
        rows.append(row(i, 300 + i / 3600 * 60))  # 시간당 60MB
        an += L.detect(rows, st)
    kinds = [a["kind"] for a in an]
    assert any("메모리" in k and "지속" in k for k in kinds)
    assert len([k for k in kinds if "지속 증가: 메모리" in k]) <= 3 * 6  # 10분 쿨다운


def test_warmup_growth_is_ignored():
    rows, st, an = [], {}, []
    for i in range(0, 14 * 60, 30):
        rows.append(row(i, 100 + i * 0.2))
        an += L.detect(rows, st)
    assert not [a for a in an if a["kind"].startswith("지속")]


def test_jump_and_exit_detected():
    rows, st = [row(0), row(30, 500)], {}
    assert L.detect(rows, st)[0]["kind"] == "메모리 급증"
    rows.append(row(60, 500, running=0.0))
    assert any(a["kind"] == "거던바 종료" for a in L.detect(rows, st))


def test_report_written(tmp_path):
    rows = [row(i * 30, 300 + i * 0.1) for i in range(200)]
    L.write_reports(tmp_path, rows, [{"time": "x", "elapsed_min": 10.0, "kind": "메모리 급증", "detail": "d"}], {"start": "s", "interval": 30, "env": "t"})
    assert "<svg" in (tmp_path / "report.html").read_text(encoding="utf-8")
    assert "판정" in (tmp_path / "report.txt").read_text(encoding="utf-8")


def test_csv_roundtrip_report_only(tmp_path):
    import csv
    with open(tmp_path / "samples.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, L.FIELDS)
        w.writeheader()
        for i in range(10):
            w.writerow(row(i * 30, 300))
    assert L.main(["--report-only", str(tmp_path)]) == 0
    assert (tmp_path / "report.html").exists()
