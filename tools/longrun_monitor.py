"""거던바 장시간 자원 진단 도구 (Windows 용, 파이썬 없이 exe 로도 실행).

거던바(메인 프로그램)와 그 자식 프로세스(Qt 허브 등)의 메모리·CPU·GPU·스레드·핸들·GDI/USER 객체를
일정 간격으로 CSV 에 기록하고, 끝나면 그래프가 들어간 보고서(report.html)와 요약(report.txt)을 만든다.
게임을 하는 동안 백그라운드로 돌려도 되게 가볍게 만들었다 (낮은 우선순위, 30초마다 한 번 깨어남, 외부 패키지는 psutil 만).

사용:
  GeodeonbarDiag.exe                      -> 실행 시간을 물어본다 (1/3/6/12시간)
  GeodeonbarDiag.exe --hours 6            -> 6시간 측정
  GeodeonbarDiag.exe --hours 3 --game LimbusCompany.exe   -> 게임 프로세스도 같이 기록
  GeodeonbarDiag.exe --report-only 폴더   -> 이미 기록된 CSV 로 보고서만 다시 만든다
Ctrl+C 로 중간에 끝내도 그때까지의 보고서가 만들어진다. 거던바를 나중에 켜도 되고, 껐다 켜도 이어서 기록한다.
"""
from __future__ import annotations

import argparse
import csv
import math
import os
import subprocess
import sys
import time
from pathlib import Path

try:
    import psutil
except ImportError:  # pragma: no cover
    psutil = None

IS_WIN = sys.platform == "win32"
FIELDS = ["time", "elapsed_s", "target_running", "procs", "main_private_mb", "children_private_mb", "total_private_mb", "total_ws_mb",
          "cpu_pct", "threads", "handles", "gdi", "user", "gpu_mem_mb", "gpu_util_pct", "game_ws_mb", "game_cpu_pct",
          "sys_avail_mb", "tool_ws_mb", "tool_cpu_pct"]

# 이상 판정 기준 (보고서에 그대로 적는다)
WARMUP_MIN = 15.0          # 캐시가 채워지는 처음 구간은 증가 판정에서 뺀다
WINDOW_MIN = 30.0          # 기울기를 보는 최근 구간
JUMP_MB = 100.0            # 한 번에 이만큼 이상 늘면 '급증'
SLOPE_LIMITS = {"total_private_mb": 20.0, "gdi": 50.0, "user": 50.0, "handles": 300.0, "threads": 10.0}  # 시간당 증가 허용치
SLOPE_NAMES = {"total_private_mb": "메모리(MB/시간)", "gdi": "GDI 개체(개/시간)", "user": "USER 개체(개/시간)", "handles": "핸들(개/시간)", "threads": "스레드(개/시간)"}


# ---------------------------------------------------------------- 분석(순수 함수)
def slope_per_hour(ts: list[float], vs: list[float]) -> tuple[float, float]:
    """(시간당 기울기, 결정계수 r2). ts 는 초."""
    n = len(ts)
    if n < 3:
        return 0.0, 0.0
    mt, mv = sum(ts) / n, sum(vs) / n
    sxx = sum((t - mt) ** 2 for t in ts)
    sxy = sum((t - mt) * (v - mv) for t, v in zip(ts, vs))
    syy = sum((v - mv) ** 2 for v in vs)
    if sxx == 0:
        return 0.0, 0.0
    b = sxy / sxx
    r2 = (sxy * sxy) / (sxx * syy) if syy > 0 else 0.0
    return b * 3600.0, r2


def detect(rows: list[dict], state: dict) -> list[dict]:
    """새로 쌓인 마지막 행 기준으로 이상을 찾는다. state 는 같은 측정 안에서 계속 넘긴다(쿨다운·이전값)."""
    out: list[dict] = []
    if not rows:
        return out
    r = rows[-1]
    t = r["elapsed_s"]

    def add(kind: str, detail: str) -> None:
        last = state.setdefault("last", {}).get(kind, -1e9)
        if t - last < 600:  # 같은 종류는 10분에 한 번만
            return
        state["last"][kind] = t
        out.append({"time": r["time"], "elapsed_min": round(t / 60, 1), "kind": kind, "detail": detail})

    if len(rows) >= 2:
        p = rows[-2]
        if r["target_running"] and p["target_running"]:
            d = r["total_private_mb"] - p["total_private_mb"]
            if d >= JUMP_MB:
                add("메모리 급증", f"30초 사이 {d:+.0f} MB ({p['total_private_mb']:.0f}→{r['total_private_mb']:.0f})")
            if r["procs"] > p["procs"] + 3:
                add("프로세스 증가", f"{p['procs']}→{r['procs']}개")
        if p["target_running"] and not r["target_running"]:
            add("거던바 종료", "측정 대상 프로세스가 사라졌습니다 (정상 종료이거나 비정상 종료)")
    live = [x for x in rows if x["target_running"] and x["elapsed_s"] >= WARMUP_MIN * 60]
    win = [x for x in live if x["elapsed_s"] >= t - WINDOW_MIN * 60]
    if len(win) >= 20 and (win[-1]["elapsed_s"] - win[0]["elapsed_s"]) >= WINDOW_MIN * 60 * 0.9:
        for key, lim in SLOPE_LIMITS.items():
            sl, r2 = slope_per_hour([x["elapsed_s"] for x in win], [float(x[key]) for x in win])
            if sl > lim and r2 > 0.6:
                add("지속 증가: " + SLOPE_NAMES[key], f"최근 {WINDOW_MIN:.0f}분 기울기 {sl:+.1f}/시간 (r2 {r2:.2f})")
    return out


def summarize(rows: list[dict]) -> dict:
    live = [r for r in rows if r["target_running"]]
    s: dict = {"samples": len(rows), "running_samples": len(live)}
    if not live:
        return s
    warm = [r for r in live if r["elapsed_s"] >= WARMUP_MIN * 60] or live
    for key in ("total_private_mb", "main_private_mb", "children_private_mb", "cpu_pct", "threads", "handles", "gdi", "user"):
        vs = [float(r[key]) for r in warm]
        sl, r2 = slope_per_hour([r["elapsed_s"] for r in warm], vs)
        s[key] = {"first": float(live[0][key]), "warm_min": min(vs), "warm_max": max(vs), "last": float(live[-1][key]), "slope_h": sl, "r2": r2}
    return s


# ---------------------------------------------------------------- 보고서
def _svg_chart(rows, series, title, unit, anomalies, w=860, h=230) -> str:
    pts = [r for r in rows if r["target_running"]] or rows
    if len(pts) < 2:
        return f"<h3>{title}</h3><p>기록이 부족합니다.</p>"
    t0, t1 = pts[0]["elapsed_s"], pts[-1]["elapsed_s"] or 1
    vals = [float(r[k]) for r in pts for k, _, _ in series]
    lo, hi = 0.0, max(vals) * 1.1 or 1.0
    L, R, T, B = 52, 12, 24, 28
    X = lambda t: L + (t - t0) / max(t1 - t0, 1) * (w - L - R)  # noqa: E731
    Y = lambda v: T + (1 - (v - lo) / (hi - lo)) * (h - T - B)  # noqa: E731
    g = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}" style="background:#1a1713;border-radius:6px">',
         f'<text x="{L}" y="15" fill="#d8c9a3" font-size="13">{title} ({unit})</text>']
    for i in range(5):
        v = lo + (hi - lo) * i / 4
        g.append(f'<line x1="{L}" x2="{w - R}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="#3a342b"/><text x="{L - 6}" y="{Y(v) + 4:.1f}" fill="#9a8f78" font-size="10" text-anchor="end">{v:.0f}</text>')
    for i in range(7):
        t = t0 + (t1 - t0) * i / 6
        g.append(f'<text x="{X(t):.1f}" y="{h - 8}" fill="#9a8f78" font-size="10" text-anchor="middle">{t / 3600:.1f}h</text>')
    for a in anomalies:
        x = X(a["elapsed_min"] * 60)
        if L <= x <= w - R:
            g.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{T}" y2="{h - B}" stroke="#d35a4a" stroke-dasharray="3 3"/>')
    for k, name, col in series:
        d = " ".join(f"{X(r['elapsed_s']):.1f},{Y(float(r[k])):.1f}" for r in pts)
        g.append(f'<polyline fill="none" stroke="{col}" stroke-width="1.6" points="{d}"/>')
    for n, (k, name, col) in enumerate(series):
        g.append(f'<text x="{w - R - 4 - 100 * (len(series) - 1 - n)}" y="15" fill="{col}" font-size="11" text-anchor="end">{name}</text>')
    g.append("</svg>")
    return "".join(g)


def write_reports(out: Path, rows: list[dict], anomalies: list[dict], meta: dict) -> None:
    s = summarize(rows)
    lines = [f"거던바 장시간 자원 진단 보고서", f"기록 시작 {meta.get('start','')}  /  측정 {len(rows)}회  /  간격 {meta.get('interval','')}초  /  환경 {meta.get('env','')}", ""]
    if "total_private_mb" in s:
        lines.append(f"(처음 {WARMUP_MIN:.0f}분은 캐시가 채워지는 구간이라 증가 판정에서 제외)")
        for key, label in (("total_private_mb", "전체 메모리(MB, 전용 바이트)"), ("main_private_mb", "메인 프로그램(MB)"), ("children_private_mb", "자식 프로세스(MB)"),
                           ("cpu_pct", "CPU(%)"), ("threads", "스레드"), ("handles", "핸들"), ("gdi", "GDI 개체"), ("user", "USER 개체")):
            v = s[key]
            lines.append(f"{label}: 처음 {v['first']:.0f} / 안정 구간 {v['warm_min']:.0f}~{v['warm_max']:.0f} / 마지막 {v['last']:.0f} / 기울기 {v['slope_h']:+.1f}/시간 (r2 {v['r2']:.2f})")
        mem = s["total_private_mb"]
        verdict = "지속 증가가 관찰되지 않았습니다." if not any(a["kind"].startswith("지속 증가") for a in anomalies) else "지속 증가가 관찰되었습니다. 아래 이상 기록을 확인해 주세요."
        lines += ["", "판정: " + verdict]
    else:
        lines.append("거던바 프로세스가 기록되지 않았습니다 (실행 중이 아니었거나 이름이 다릅니다. --target 으로 지정).")
    lines += ["", f"이상 기록 {len(anomalies)}건"] + [f"  [{a['elapsed_min']}분] {a['kind']}: {a['detail']}" for a in anomalies]
    (out / "report.txt").write_text("\n".join(lines), encoding="utf-8")
    ch = [_svg_chart(rows, [("total_private_mb", "전체", "#e8c27a"), ("main_private_mb", "메인", "#6fa3d8"), ("children_private_mb", "자식", "#8fc98f")], "메모리", "MB", anomalies),
          _svg_chart(rows, [("cpu_pct", "CPU", "#e8c27a")], "CPU", "%", anomalies),
          _svg_chart(rows, [("threads", "스레드", "#6fa3d8"), ("handles", "핸들", "#e8c27a")], "스레드·핸들", "개", anomalies),
          _svg_chart(rows, [("gdi", "GDI", "#e8c27a"), ("user", "USER", "#6fa3d8")], "GDI·USER 개체", "개", anomalies),
          _svg_chart(rows, [("gpu_mem_mb", "GPU 메모리", "#e8c27a"), ("gpu_util_pct", "GPU 사용률", "#6fa3d8")], "GPU", "MB / %", anomalies)]
    if any(float(r["game_ws_mb"]) > 0 for r in rows):
        ch.append(_svg_chart(rows, [("game_ws_mb", "게임 메모리", "#e8c27a"), ("game_cpu_pct", "게임 CPU", "#6fa3d8")], "게임 프로세스", "MB / %", anomalies))
    html = ["<meta charset='utf-8'><body style='background:#12100d;color:#d8c9a3;font-family:Malgun Gothic,sans-serif;max-width:900px;margin:20px auto'>",
            "<h2>거던바 장시간 자원 진단 보고서</h2><pre style='white-space:pre-wrap'>" + "\n".join(lines).replace("<", "&lt;") + "</pre>", "<p style='color:#9a8f78'>빨간 점선 = 이상 기록 시점</p>"] + ch
    (out / "report.html").write_text("".join(html), encoding="utf-8")


def read_csv(path: Path) -> list[dict]:
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for d in csv.DictReader(f):
            r = {k: (float(v) if k not in ("time",) else v) for k, v in d.items()}
            rows.append(r)
    return rows


# ---------------------------------------------------------------- 측정
class Sampler:
    def __init__(self, target: str, pid: int | None, game: str, gpu: bool):
        self.target, self.pid, self.game, self.gpu = target.lower(), pid, game.lower(), gpu
        self.procs: dict[int, "psutil.Process"] = {}
        self.me = psutil.Process()
        self.game_proc: "psutil.Process | None" = None
        self.cores = psutil.cpu_count() or 1
        self._gpu_ok = gpu and IS_WIN
        self.me.cpu_percent(None)

    def _find_main(self):
        if self.pid:
            try:
                p = psutil.Process(self.pid)
                return p if p.is_running() else None
            except psutil.Error:
                return None
        best = None
        for p in psutil.process_iter(["name", "cmdline"]):
            try:
                nm = (p.info["name"] or "").lower()
                cl = " ".join(p.info.get("cmdline") or []).lower()
                if nm.startswith(self.target) or ("geodeonbar" in cl and "--qt-hub" not in cl and "diag" not in nm and "longrun" not in cl and nm.startswith("python")):
                    par = p.parent()
                    if par is not None and (par.name() or "").lower() == nm:  # PyInstaller onefile 는 부모·자식이 같은 이름: 가장 안쪽을 본다
                        best = best or p
                        continue
                    return p
            except psutil.Error:
                continue
        return best

    @staticmethod
    def _gui(pid: int) -> tuple[int, int]:
        if not IS_WIN:
            return 0, 0
        import ctypes
        k, u = ctypes.windll.kernel32, ctypes.windll.user32
        h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return 0, 0
        try:
            return int(u.GetGuiResources(h, 0)), int(u.GetGuiResources(h, 1))
        finally:
            k.CloseHandle(h)

    @staticmethod
    def _priv(p) -> float:
        mi = p.memory_info()
        return getattr(mi, "private", mi.rss) / 1e6 if IS_WIN else (getattr(p.memory_full_info(), "uss", mi.rss) / 1e6)

    def _gpu(self, pids: set[int]) -> tuple[float, float]:
        if not self._gpu_ok or not pids:
            return 0.0, 0.0
        try:
            cp = subprocess.run(["typeperf", r"\GPU Process Memory(*)\Dedicated Usage", r"\GPU Engine(*)\Utilization Percentage", "-sc", "1"],
                                capture_output=True, text=True, timeout=20, creationflags=0x08000000)
            lines = [x for x in cp.stdout.splitlines() if x.startswith('"')]
            if len(lines) < 2:
                return 0.0, 0.0
            head = next(csv.reader([lines[0]]))
            vals = next(csv.reader([lines[1]]))
            mem = util = 0.0
            for h, v in zip(head[1:], vals[1:]):
                try:
                    pid = int(h.split("pid_")[1].split("_")[0])
                    if pid in pids:
                        x = float(v)
                        if "Dedicated Usage" in h:
                            mem += x / 1e6
                        elif "Utilization" in h:
                            util += x
                except (IndexError, ValueError):
                    continue
            return mem, min(util, 100.0 * 8)
        except (OSError, subprocess.SubprocessError):
            self._gpu_ok = False  # typeperf 가 없거나 막히면 이후엔 건너뛴다
            return 0.0, 0.0

    def sample(self, t0: float) -> dict:
        now = time.time()
        r = dict.fromkeys(FIELDS, 0.0)
        r.update(time=time.strftime("%Y-%m-%d %H:%M:%S"), elapsed_s=round(now - t0, 1), target_running=0.0)
        main = self._find_main()
        if main is not None:
            try:
                tree = [main] + main.children(recursive=True)
            except psutil.Error:
                tree = [main]
            live = []
            for p in tree:
                try:
                    if p.pid not in self.procs:
                        self.procs[p.pid] = p
                        p.cpu_percent(None)
                    live.append(self.procs[p.pid])
                except psutil.Error:
                    continue
            self.procs = {p.pid: p for p in live}
            mp = ch = ws = cpu = 0.0
            th = hd = gdi = usr = 0
            for p in live:
                try:
                    pv = self._priv(p)
                    if p.pid == main.pid:
                        mp += pv
                    else:
                        ch += pv
                    ws += p.memory_info().rss / 1e6
                    cpu += p.cpu_percent(None)
                    th += p.num_threads()
                    hd += p.num_handles() if IS_WIN else p.num_fds()
                    g, u = self._gui(p.pid)
                    gdi += g
                    usr += u
                except psutil.Error:
                    continue
            gm, gu = self._gpu({p.pid for p in live})
            r.update(target_running=1.0, procs=float(len(live)), main_private_mb=round(mp, 1), children_private_mb=round(ch, 1), total_private_mb=round(mp + ch, 1),
                     total_ws_mb=round(ws, 1), cpu_pct=round(cpu / self.cores, 1), threads=float(th), handles=float(hd), gdi=float(gdi), user=float(usr),
                     gpu_mem_mb=round(gm, 1), gpu_util_pct=round(gu, 1))
        if self.game:
            try:
                if self.game_proc is None or not self.game_proc.is_running():
                    self.game_proc = next((p for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == self.game), None)
                    if self.game_proc:
                        self.game_proc.cpu_percent(None)
                if self.game_proc:
                    r["game_ws_mb"] = round(self.game_proc.memory_info().rss / 1e6, 1)
                    r["game_cpu_pct"] = round(self.game_proc.cpu_percent(None) / self.cores, 1)
            except psutil.Error:
                self.game_proc = None
        r["sys_avail_mb"] = round(psutil.virtual_memory().available / 1e6, 0)
        r["tool_ws_mb"] = round(self.me.memory_info().rss / 1e6, 1)
        r["tool_cpu_pct"] = round(self.me.cpu_percent(None) / self.cores, 2)
        return r


def run(a) -> int:
    out = Path(a.out or time.strftime("GeodeonbarDiag_%Y%m%d_%H%M%S"))
    out.mkdir(parents=True, exist_ok=True)
    try:  # 게임에 영향이 없게 낮은 우선순위로
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if IS_WIN else 10)
    except (psutil.Error, OSError):
        pass
    total = a.minutes * 60 if a.minutes else a.hours * 3600
    s = Sampler(a.target, a.pid, a.game or "", not a.no_gpu)
    rows: list[dict] = []
    anomalies: list[dict] = []
    state: dict = {}
    meta = {"start": time.strftime("%Y-%m-%d %H:%M:%S"), "interval": a.interval, "env": f"{sys.platform} cores={s.cores} 대상={a.target if not a.pid else a.pid}"}
    t0 = time.time()
    print(f"측정 시작: {total / 3600:.2f}시간, {a.interval:g}초 간격, 폴더 {out.resolve()}\nCtrl+C 로 중간에 끝낼 수 있습니다 (그때까지의 보고서가 만들어집니다).", flush=True)
    last_report = t0
    try:
        with open(out / "samples.csv", "w", newline="", encoding="utf-8-sig") as f, open(out / "anomalies.csv", "w", newline="", encoding="utf-8-sig") as fa:
            w = csv.DictWriter(f, FIELDS)
            w.writeheader()
            wa = csv.DictWriter(fa, ["time", "elapsed_min", "kind", "detail"])
            wa.writeheader()
            while True:
                r = s.sample(t0)
                rows.append(r)
                w.writerow(r)
                f.flush()
                for an in detect(rows, state):
                    anomalies.append(an)
                    wa.writerow(an)
                    fa.flush()
                    print("!! 이상:", an, flush=True)
                if len(rows) % 10 == 1:
                    print(f"[{r['elapsed_s'] / 60:6.1f}분] {'실행 중' if r['target_running'] else '대상 없음'} 메모리 {r['total_private_mb']:.0f}MB (자식 {r['children_private_mb']:.0f}) CPU {r['cpu_pct']}% "
                          f"스레드 {r['threads']:.0f} 핸들 {r['handles']:.0f} GDI {r['gdi']:.0f} USER {r['user']:.0f} | 진단도구 {r['tool_ws_mb']}MB", flush=True)
                if time.time() - last_report > 1800:  # 도중에 PC 가 꺼져도 남도록 30분마다 보고서를 갱신
                    write_reports(out, rows, anomalies, meta)
                    last_report = time.time()
                if time.time() - t0 >= total:
                    break
                time.sleep(max(0.0, a.interval - ((time.time() - t0) % a.interval)))
    except KeyboardInterrupt:
        print("중단됨 - 지금까지의 보고서를 만듭니다.", flush=True)
    write_reports(out, rows, anomalies, meta)
    print(f"끝. 결과: {out.resolve()}\\samples.csv, anomalies.csv, report.html, report.txt", flush=True)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="거던바 장시간 자원 진단")
    ap.add_argument("--hours", type=float, choices=[1, 3, 6, 12], help="측정 시간(1, 3, 6, 12)")
    ap.add_argument("--minutes", type=float, help=argparse.SUPPRESS)  # 시험용
    ap.add_argument("--interval", type=float, default=30.0, help="기록 간격(초), 기본 30")
    ap.add_argument("--target", default="Geodeonbar", help="측정할 프로세스 이름(앞부분), 기본 Geodeonbar")
    ap.add_argument("--pid", type=int, help="프로세스 번호를 직접 지정")
    ap.add_argument("--game", default="", help="같이 기록할 게임 프로세스 이름 (예: LimbusCompany.exe)")
    ap.add_argument("--no-gpu", action="store_true", help="GPU 기록 끄기")
    ap.add_argument("--out", help="결과 폴더")
    ap.add_argument("--report-only", metavar="폴더", help="기록된 samples.csv 로 보고서만 다시 만들기")
    a = ap.parse_args(argv)
    if psutil is None:
        print("psutil 이 필요합니다 (exe 로 받으면 들어 있습니다).")
        return 2
    if a.report_only:
        d = Path(a.report_only)
        rows = read_csv(d / "samples.csv")
        an = []
        st: dict = {}
        for i in range(1, len(rows) + 1):
            an += detect(rows[:i], st)
        write_reports(d, rows, an, {"start": rows[0]["time"] if rows else "", "interval": "?", "env": "report-only"})
        print("보고서를 다시 만들었습니다:", d / "report.html")
        return 0
    if not a.hours and not a.minutes:
        print("실행 시간을 고르세요:  1) 1시간  2) 3시간  3) 6시간  4) 12시간")
        pick = input("번호 (기본 1): ").strip() or "1"
        a.hours = {"1": 1, "2": 3, "3": 6, "4": 12}.get(pick, 1)
    return run(a)


if __name__ == "__main__":
    sys.exit(main())
