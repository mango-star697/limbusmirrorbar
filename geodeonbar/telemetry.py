"""성능 진단(선택 참여): 동의 관리 · 가벼운 자원 측정 · PC 안 통계 집계 · 전송 대기 데이터.

원칙
- 기본은 미동의. 미동의(또는 정책 버전이 올라가 다시 동의하지 않은) 상태에서는 측정도 전송도 하지 않는다 (측정 스레드조차 만들지 않는다).
- 원본 측정 기록은 저장도 전송도 하지 않는다. 측정값은 평균·최대·기울기 같은 합계로만 메모리에 쌓는다.
- 보내는 것은 PAYLOAD_FIELDS 에 적힌 항목뿐이다. 사용자 안내문(ITEMS)과 같은 목록에서 만들고, 시험이 일치를 확인한다.
- TRANSMISSION_ENABLED 가 False 인 동안(최종 승인 전)은 어떤 상황에서도 네트워크 연결을 만들지 않는다.
"""
from __future__ import annotations

import json
import math
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Optional

try:
    import psutil
except ImportError:  # 없으면 진단 기능만 조용히 꺼진다 (프로그램 기능에는 영향 없음)
    psutil = None

POLICY_VERSION = 1  # 수집 항목·목적이 바뀌면 올린다 -> 모두에게 다시 동의를 묻는다
TRANSMISSION_ENABLED = False  # 최종 승인 전까지 False. 켜기 전에는 외부 전송 코드가 실행되지 않는다
ENDPOINT = ""  # 승인 후 https:// 주소를 넣는다 (http 는 거부)
SAMPLE_INTERVAL_S = 60.0  # 30~60초
WARMUP_S = 15 * 60  # 캐시가 채워지는 처음 15분은 증가량 계산에서 뺀다
MIN_REPORT_S = 10 * 60  # 이보다 짧게 켠 기록은 보고서를 만들지 않는다
MAX_SENDS_PER_DAY = 2
MAX_FAILS_PER_DAY = 3  # 실패해도 무한 재시도하지 않는다

# 서버(limbusmirrorbar_telemetry)가 받는 항목과 똑같다 (docs/report-contract.json 으로 양쪽을 같이 시험한다)
PAYLOAD_FIELDS = (
    "policy_version", "app_version", "windows", "ram_bucket", "scale_pct", "runtime_bucket", "ui_framework", "ocr_enabled",
    "mem_avg_mb", "mem_max_mb", "growth_mb_h", "cpu_avg_pct", "cpu_max_pct", "threads_max", "handles_max",
)

# 사용자 안내문에 그대로 나오는 수집 항목 (이름, 설명, 이 항목이 만드는 전송 필드)
ITEMS = (
    ("거던바 버전", "어느 버전에서 성능이 좋아졌는지 비교하기 위해", ("app_version", "policy_version")),
    ("Windows 버전", "Windows 10 / 11 / 그 밖 중 하나로만", ("windows",)),
    ("RAM 용량 구간", "8GB 미만, 8~15GB, 16~31GB, 32GB 이상 중 하나로만", ("ram_bucket",)),
    ("화면 배율", "100, 125, 150, 175, 200% 중 하나 (그 밖은 '기타')", ("scale_pct",)),
    ("프로그램을 켠 시간 구간", "1시간 미만 ~ 12시간 이상 중 하나로만 (정확한 시각은 보내지 않음)", ("runtime_bucket",)),
    ("메모리 사용량", "평균과 최대, 시간당 증가량", ("mem_avg_mb", "mem_max_mb", "growth_mb_h")),
    ("CPU 사용률", "평균과 최대", ("cpu_avg_pct", "cpu_max_pct")),
    ("스레드·핸들 수", "최대값", ("threads_max", "handles_max")),
    ("화면 글자 인식(OCR) 사용 여부", "켜짐 / 꺼짐", ("ocr_enabled",)),
    ("화면 방식", "Tkinter 또는 QML", ("ui_framework",)),
)
NOT_COLLECTED = (
    "게임 화면·스크린샷", "OCR 로 읽은 글자 원문", "게임 계정·UID", "보유 인격·기프트 정보", "덱 코드·개인 메모",
    "IP 주소(진단 데이터베이스에는 저장하지 않음)", "MAC 주소·기기 고유 번호", "Windows 사용자 이름·PC 이름", "파일 경로·원본 로그", "사용자를 이어서 따라가는 고유 번호",
)
PURPOSE = "메모리 누수 방지, CPU 사용량 개선 및 장시간 실행 안정성 향상"
RETENTION = "개별 진단 보고서는 30일간 보관한 뒤 통계 데이터로 집계하고 삭제합니다 (집계 통계에서는 개별 보고서를 복원할 수 없습니다)."
LOCATION = "데이터베이스는 미국(워싱턴 D.C.) 리전에 있습니다."
SEND_RULE = "전송은 하루 최대 2회, 프로그램 종료 시 또는 일정 시간마다 보내며 실패해도 계속 다시 시도하지 않습니다. 원본 측정 기록은 보내지 않고 이 PC 안에서 집계한 통계만 보냅니다."
ANON_NOTE = "서버에는 위 항목만 저장하도록 설계했지만, 호스팅 업체의 접속 기록에 IP 가 일시적으로 남는지는 확인 중이라 '완전한 익명'이라고 단정하지 않습니다."
TEST_NOTE = "현재는 시험 단계라 동의하셔도 아직 외부로 전송되지 않고, 이 PC 안에서 집계만 합니다."

SCALES = (100, 125, 150, 175, 200)
RUNTIME_BUCKETS = ((3600, "lt1h"), (3 * 3600, "1to3h"), (6 * 3600, "3to6h"), (12 * 3600, "6to12h"))


def consent_text() -> str:
    """동의창의 '수집 항목 자세히 보기' 에 그대로 나오는 글. 실제 전송 항목(ITEMS)에서 만든다."""
    lines = ["[수집하는 항목]"] + [f"- {n}: {d}" for n, d, _f in ITEMS]
    lines += ["", "[수집하지 않는 것]"] + [f"- {x}" for x in NOT_COLLECTED]
    lines += ["", "[목적]", PURPOSE, "", "[보관 기간]", RETENTION, "", "[서버 위치]", LOCATION, "", "[전송 방식]", SEND_RULE, "", "[참고]", ANON_NOTE]
    if not TRANSMISSION_ENABLED:
        lines += ["", TEST_NOTE]
    lines += ["", "참여는 선택이며 동의하지 않아도 모든 기능을 똑같이 쓸 수 있습니다. 설정에서 언제든 참여를 중단할 수 있고, 중단하면 아직 보내지 않은 진단 데이터는 삭제됩니다."]
    return "\n".join(lines)


def item_fields() -> set:
    return {f for _n, _d, fs in ITEMS for f in fs}


# ---------------------------------------------------------------- 측정 환경 값 (구간으로만)
def windows_bucket() -> str:
    try:
        b = sys.getwindowsversion().build  # type: ignore[attr-defined]
    except AttributeError:
        return "other"
    return "win11" if b >= 22000 else ("win10" if b >= 10240 else "other")


def ram_bucket(total_bytes: float) -> str:
    gb = total_bytes / (1024 ** 3)
    return "lt8" if gb < 7.5 else ("8to15" if gb < 15.5 else ("16to31" if gb < 31.5 else "32plus"))


def scale_bucket(pct: float) -> int:
    best = min(SCALES, key=lambda s: abs(s - pct))
    return best if abs(best - pct) <= 7 else 0


def runtime_bucket(seconds: float) -> str:
    for lim, name in RUNTIME_BUCKETS:
        if seconds < lim:
            return name
    return "gt12h"


# ---------------------------------------------------------------- 자원 측정 (psutil)
def process_sample() -> Optional[dict]:
    """이 프로그램과 자식 프로세스(Qt 허브 등)의 합계. 개인 정보는 읽지 않는다 (이름·경로·명령줄 없음)."""
    if psutil is None:
        return None
    me = psutil.Process()
    procs = [me]
    try:
        procs += me.children(recursive=True)
    except psutil.Error:
        pass
    mem = cpu = 0.0
    th = hd = 0
    for p in procs:
        try:
            mi = p.memory_info()
            mem += getattr(mi, "private", mi.rss) / 1e6
            cpu += p.cpu_percent(None)
            th += p.num_threads()
            hd += p.num_handles() if hasattr(p, "num_handles") else p.num_fds()
        except psutil.Error:
            continue
    return {"mem": mem, "cpu": cpu / (psutil.cpu_count() or 1), "threads": th, "handles": hd}


class Stats:
    """원본 기록을 남기지 않는 누적 통계 (합계만)."""

    def __init__(self):
        self.n = 0
        self.mem_sum = self.mem_max = 0.0
        self.cpu_sum = self.cpu_max = 0.0
        self.threads_max = self.handles_max = 0
        self.gn = 0  # 증가량 계산용 (워밍업 이후)
        self.sx = self.sy = self.sxx = self.sxy = 0.0

    def add(self, t_s: float, s: dict) -> None:
        self.n += 1
        self.mem_sum += s["mem"]; self.mem_max = max(self.mem_max, s["mem"])
        self.cpu_sum += s["cpu"]; self.cpu_max = max(self.cpu_max, s["cpu"])
        self.threads_max = max(self.threads_max, int(s["threads"])); self.handles_max = max(self.handles_max, int(s["handles"]))
        if t_s >= WARMUP_S:
            self.gn += 1; self.sx += t_s; self.sy += s["mem"]; self.sxx += t_s * t_s; self.sxy += t_s * s["mem"]

    def growth_per_hour(self) -> float:
        d = self.gn * self.sxx - self.sx * self.sx
        if self.gn < 5 or d <= 0:
            return 0.0
        return (self.gn * self.sxy - self.sx * self.sy) / d * 3600.0


def _clamp(v: float, lo: float, hi: float) -> float:
    return min(max(v, lo), hi)


class Telemetry:
    """동의 상태(settings) + 집계기 + 전송 대기 파일. settings 는 diag_* 필드와 save() 가 있는 객체."""

    def __init__(self, settings, pending_path: Path, context: Callable[[], dict], source: Callable[[], Optional[dict]] = process_sample,
                 clock: Callable[[], float] = time.monotonic, interval: float = SAMPLE_INTERVAL_S):
        self.settings, self.pending_path, self.context, self.source, self.clock, self.interval = settings, Path(pending_path), context, source, clock, interval
        self.stats = Stats()
        self._t0 = 0.0
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    # ---- 동의
    def needs_prompt(self) -> bool:
        s = self.settings
        return (not s.diag_decided) or int(s.diag_policy_version) < POLICY_VERSION

    def active(self) -> bool:
        s = self.settings
        return bool(s.diag_agreed) and bool(s.diag_decided) and int(s.diag_policy_version) == POLICY_VERSION and psutil is not None

    def set_consent(self, agreed: bool) -> None:
        s = self.settings
        s.diag_agreed, s.diag_decided, s.diag_policy_version = bool(agreed), True, POLICY_VERSION
        s.save()
        if agreed:
            self.start()
        else:
            self.withdraw_data()

    def withdraw(self) -> None:
        """설정에서 참여 중단: 측정을 멈추고 아직 보내지 않은 데이터를 지운다."""
        self.set_consent(False)

    def withdraw_data(self) -> None:
        self.stop()
        with self._lock:
            self.stats = Stats()
        try:
            self.pending_path.unlink(missing_ok=True)
        except OSError:
            pass

    # ---- 측정
    def start(self) -> bool:
        if not self.active() or self._thread is not None:
            return False
        self._t0 = self.clock()
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="diag-sampler", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()
        t, self._thread = self._thread, None
        if t is not None and t is not threading.current_thread():
            t.join(timeout=2.0)

    def _loop(self) -> None:
        while not self._stop.wait(self.interval):
            self.sample_once()

    def sample_once(self) -> None:
        if not self.active():  # 도중에 동의가 철회되면 즉시 멈춘다
            return
        s = self.source()
        if s is None:
            return
        with self._lock:
            self.stats.add(self.clock() - self._t0, s)

    # ---- 전송될 내용 (미리보기와 실제 전송이 같은 함수)
    def build_payload(self) -> Optional[dict]:
        with self._lock:
            st, elapsed = self.stats, self.clock() - self._t0
        if not self.active() or st.n == 0 or elapsed < MIN_REPORT_S:
            return None
        c = self.context()
        mem_avg = st.mem_sum / st.n
        cpu_avg = st.cpu_sum / st.n
        p = {
            "policy_version": POLICY_VERSION,
            "app_version": str(c["app_version"]),
            "windows": windows_bucket(),
            "ram_bucket": ram_bucket(c["ram_total"]),
            "scale_pct": scale_bucket(c["scale_pct"]),
            "runtime_bucket": runtime_bucket(elapsed),
            "ui_framework": "qml" if c.get("qml") else "tkinter",
            "ocr_enabled": bool(c.get("ocr", True)),
            "mem_avg_mb": round(_clamp(mem_avg, 0, 16384), 1),
            "mem_max_mb": round(_clamp(max(st.mem_max, mem_avg), 0, 16384), 1),
            "growth_mb_h": round(_clamp(st.growth_per_hour(), -4096, 4096), 2),
            "cpu_avg_pct": round(_clamp(cpu_avg, 0, 100), 1),
            "cpu_max_pct": round(_clamp(max(st.cpu_max, cpu_avg), 0, 100), 1),
            "threads_max": int(_clamp(st.threads_max, 0, 5000)),
            "handles_max": int(_clamp(st.handles_max, 0, 100000)),
        }
        assert tuple(p) == PAYLOAD_FIELDS
        return p

    def preview_text(self) -> str:
        """사용자가 '전송 예정 데이터 보기'에서 보는 JSON. 지금 보내게 될 내용과 같다."""
        if not self.active():
            return "참여하지 않는 상태입니다. 아무것도 측정하거나 보내지 않습니다."
        p = self.build_payload()
        head = "" if TRANSMISSION_ENABLED else "(시험 단계: 아래 내용은 외부로 전송되지 않습니다)\n\n"
        if p is None:
            return head + "아직 보낼 내용이 없습니다. 프로그램을 10분 이상 켜 두면 통계가 만들어집니다."
        return head + json.dumps(p, ensure_ascii=False, indent=2)

    # ---- 종료할 때: 대기 파일 저장 → 전송 시도(승인 전에는 아무 일도 안 함)
    def on_close(self) -> str:
        p = self.build_payload() if self.active() else None
        self.stop()
        if p is None:
            return "nothing"
        try:
            self.pending_path.write_text(json.dumps({"pending": p, "day": time.strftime("%Y-%m-%d")}, ensure_ascii=False), encoding="utf-8")
        except OSError:
            return "nosave"
        return self.send_pending()

    def send_pending(self, urlopen: Optional[Callable] = None) -> str:
        """대기 데이터를 보낸다. 승인 전(TRANSMISSION_ENABLED=False)·미동의·http 주소·하루 한도면 네트워크를 열지 않고 돌아간다."""
        if not TRANSMISSION_ENABLED:
            return "disabled"
        if not self.active():
            return "no_consent"
        if not ENDPOINT.startswith("https://"):
            return "bad_endpoint"
        try:
            doc = json.loads(self.pending_path.read_text(encoding="utf-8"))
            payload = doc["pending"]
        except (OSError, ValueError, KeyError):
            return "nothing"
        today = time.strftime("%Y-%m-%d")
        log = self._load_log(today)
        if log["sent"] >= MAX_SENDS_PER_DAY:
            return "daily_limit"
        if log["fails"] >= MAX_FAILS_PER_DAY:
            return "gave_up"
        import urllib.request
        req = urllib.request.Request(ENDPOINT, data=json.dumps(payload).encode("utf-8"), method="POST",
                                     headers={"content-type": "application/json", "user-agent": "geodeonbar-diag"})
        try:
            with (urlopen or urllib.request.urlopen)(req, timeout=10) as r:  # 재시도 루프 없음: 한 번만
                ok = 200 <= getattr(r, "status", 200) < 300
        except Exception:  # noqa: BLE001
            ok = False
        log["sent" if ok else "fails"] += 1
        self._save_log(today, log)
        if ok:
            try:
                self.pending_path.unlink(missing_ok=True)
            except OSError:
                pass
        return "sent" if ok else "failed"

    def _log_path(self) -> Path:
        return self.pending_path.with_name(self.pending_path.stem + "_log.json")

    def _load_log(self, today: str) -> dict:
        try:
            d = json.loads(self._log_path().read_text(encoding="utf-8"))
            if d.get("day") == today:
                return {"sent": int(d.get("sent", 0)), "fails": int(d.get("fails", 0))}
        except (OSError, ValueError):
            pass
        return {"sent": 0, "fails": 0}

    def _save_log(self, today: str, log: dict) -> None:
        try:
            self._log_path().write_text(json.dumps({"day": today, **log}), encoding="utf-8")
        except OSError:
            pass
