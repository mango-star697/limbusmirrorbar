"""캡처 → 인식 → 상태 갱신 루프 (백그라운드 스레드). UI 와는 큐로만 통신한다."""
from __future__ import annotations

import collections
import io
import logging
import queue
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, Tuple

import numpy as np

from .analyzer import ScreenAnalyzer
from .capture import mask_overlay
from .diagnose import save_acquire_evidence, save_diagnostics
from .ocr import OcrUnavailable
from .repository import PackRepository
from .schemadata import POOL
from .schemaocr import detect_card_count, read_cards
from .identities import brightness, crop_party
from .startscreen import (
    EndScreenDetector, EndWatcher, StartScreenDetector, StartWatcher, VictoryMemory, VictoryScreenDetector,
)
from .sync import sync_from_github
from .tracker import Action, RunTracker

log = logging.getLogger("geodeonbar")

Geometry = Tuple[int, int, int, int]  # left, top, width, height (화면 좌표)

# 빨리 닫히는 창(획득 팝업 등)을 놓치지 않게, 쉬는 동안에도 화면을 짧게 훑어서 크게 바뀌면 바로 인식한다.
FAST_STEP = 0.15  # 훑는 간격 (초)
HOT_STEP = 0.12  # 금방 바뀌는 화면(관측·획득 팝업) 뒤에는 더 촘촘히 훑는다
HOT_INTERVAL = 0.25  # 그때의 인식 간격
SNIFF_SLEEP = 0.03  # 팝업 머리판만 보는 빠른 캡처 스레드의 쉬는 시간 (초)
SNIFF_MAX_QUEUE = 8  # 아직 읽지 못한 팝업 프레임을 최대 이만큼 들고 있는다
RECENT_MAX = 24  # 진단용으로 잠시 들고 있는 최근 검사 프레임 수
RECENT_SECONDS = 8.0  # 그리고 이 초 안의 것만
EARLY_END_IGNORE = 150.0  # 판을 시작한 뒤 이 초 안에 나온 '탐사 완료' 신호는 무시한다
HOT_SECONDS = 10.0  # 마지막으로 그런 화면을 본 뒤 이만큼은 촘촘하게 본다
HOT_LEVEL = 4.0
EAGER_INTERVAL = 0.5  # 판 시작 전(시작 가호·관측·시작 선택 화면)과 상점·쉼터에서의 인식 간격 (빨리 닫는 유저가 많다)
EAGER_LEVEL = 3.0  # 그때는 화면이 조금만 바뀌어도(어두운 화면에서 어두운 화면으로 넘어가도) 바로 인식한다
CHANGE_LEVEL = 8.0  # 작은 그림(48x27, 0~255) 의 평균 밝기 차이가 이 이상이면 '화면이 바뀌었다'


def frame_signature(img) -> np.ndarray:
    """화면이 바뀌었는지 가볍게 비교하려는 작은 흑백 그림."""
    return np.asarray(img.convert("L").resize((48, 27)), dtype=np.int16)


def signature_distance(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.abs(a - b).mean())


@dataclass
class Msg:
    kind: str  # "overlay" | "status" | "ocr" | "info" | "fatal"
    text: str = ""
    action: Optional[Action] = None
    geometry: Optional[Geometry] = None
    payload: object = None


class Worker(threading.Thread):
    def __init__(
        self,
        repo: PackRepository,
        ocr_factory: Callable[[], object],
        grabber_factory: Callable[[], object],
        out_q: "queue.Queue[Msg]",
        interval: float = 1.2,
        diag_dir: Optional[Path] = None,
    ):
        super().__init__(daemon=True, name="geodeonbar-worker")
        self.repo = repo
        self.ocr_factory = ocr_factory
        self.grabber_factory = grabber_factory
        self.out_q = out_q
        self.interval = interval
        self._hot_until = 0.0
        self._eager = True  # 판 시작 전이거나 상점·쉼터에 있으면 True (더 자주 본다)
        self._party = None  # 편성 화면이 떠 있는 동안 가장 밝게 잘린 인격 그림 12장
        self._party_score = 0.0
        self._party_frame = None  # 위 그림을 잘라 낸 편성 화면 (시작할 때 이름을 읽는 데 쓴다)
        self._names_for = None
        self._popup_q = collections.deque(maxlen=SNIFF_MAX_QUEUE)  # 빠른 캡처 스레드가 잡은 팝업 프레임 (본 루프가 하나씩 읽는다)
        self.sniff_enabled = True
        self._recent = collections.deque(maxlen=RECENT_MAX)  # 최근에 실제로 검사한 프레임(진단용): 시각·그림(JPEG)·읽은 글자
        self._bless = None  # (단계 10개, 본 시각): 시작할 때 이번 판 시작 가호로 넘긴다
        self.diag_dir = Path(diag_dir) if diag_dir else Path("diagnostics")
        self.cmd_q: "queue.Queue[str]" = queue.Queue()
        self._halt = threading.Event()
        self.probe = None  # 게임 창 위치 확인 함수 (UI 가 주기적으로 호출)
        self.mask_provider = None  # 캡처에 같이 찍힌 오버레이 영역(x,y,w,h) 또는 None 을 돌려주는 함수
        self.auto_schema = True  # 고난 선택 화면이 뜨면 자동으로 읽을지 (UI 가 바꿈)
        self._schema_hits = 0
        self._schema_absent = 0
        self._schema_done = False
        self.schema_floor = None  # 고난 카드 읽기: 표의 층 (모르면 None)
        self.schema_n = 3  # 고난 카드 읽기: 지금 층의 카드 수 (UI 가 정함)
        self.auto_stopwatch = True  # 편성 확인 화면이 사라질 때 스톱워치를 자동으로 시작할지 (UI 가 바꿈)

    def _mask(self, frame) -> None:
        """캡처에 같이 찍힌 오버레이를 가린다 (오버레이 때문에 화면이 바뀐 걸로 보지 않게)."""
        if frame is not None and self.mask_provider is not None:
            try:
                mr = self.mask_provider()
                if mr:
                    mask_overlay(frame, mr)
            except Exception:  # noqa: BLE001
                log.exception("오버레이 가리기 실패")

    def _rest(self, grabber, last_sig, t0: float):
        """다음 인식 때까지 쉰다. 쉬는 동안 FAST_STEP 마다 화면을 훑어서 크게 바뀌면 그 프레임을 돌려주고 바로 인식하게 한다."""
        hot = time.time() < self._hot_until
        eager = self._eager and not hot
        step, level = (HOT_STEP, HOT_LEVEL) if hot else ((HOT_STEP, EAGER_LEVEL) if eager else (FAST_STEP, CHANGE_LEVEL))
        base = min(self.interval, HOT_INTERVAL) if hot else (min(self.interval, EAGER_INTERVAL) if eager else self.interval)
        deadline = max(t0 + base, time.time() + (0.1 if hot or eager else 0.2))
        while True:
            left = deadline - time.time()
            if left <= 0:
                return None
            if self._halt.wait(min(step, left)):
                return None
            if last_sig is None:
                continue
            try:
                nf = grabber.grab()
                if nf is None:
                    return None  # 게임 창이 사라졌다 → 바로 본 루프에서 처리
                self._mask(nf)
                if signature_distance(last_sig, frame_signature(nf.image)) >= level:
                    return nf
            except Exception:  # noqa: BLE001
                log.exception("화면 훑기 실패")
                return None

    def _sniff_loop(self, has_ocr) -> None:
        """OCR 이 돌아가는 동안에도 화면을 계속 찍어서 획득 팝업 머리판이 보이는 순간의 프레임을 따로 챙겨 둔다.
        (팝업이 0.1~0.2초만 보였다 사라져도, 프레임을 들고 있다가 본 루프가 천천히 읽는다.)
        한 팝업에서는 처음 보인 프레임 하나만 넣고, 머리판이 사라졌다가 다시 보이면 새 팝업으로 본다."""
        from .popupplaque import PLAQUE_THRESHOLD, plaque_score

        grabber = None
        try:
            grabber = self.grabber_factory()
            inside, away, taken, first_at = False, 0, 0, 0.0
            while not self._halt.is_set():
                if not self.sniff_enabled or not has_ocr():
                    self._halt.wait(0.5)
                    continue
                try:
                    fr = grabber.grab()
                    if fr is None:
                        inside, away = False, 0
                        self._halt.wait(0.4)
                        continue
                    self._mask(fr)
                    sc = plaque_score(fr.image)
                except Exception:  # noqa: BLE001
                    log.exception("빠른 캡처 실패")
                    self._halt.wait(0.5)
                    continue
                now = time.monotonic()
                if sc >= PLAQUE_THRESHOLD:
                    away = 0
                    if not inside:
                        inside, taken, first_at = True, 1, now
                        self._popup_q.append(fr)
                    elif taken < 2 and now - first_at >= 0.10:  # 처음 프레임은 글자가 덜 나타났을 수 있어 조금 뒤 프레임도 하나 더
                        taken += 1
                        self._popup_q.append(fr)
                else:
                    away += 1
                    if away >= 2:
                        inside = False
                self._halt.wait(SNIFF_SLEEP)
        except Exception:  # noqa: BLE001
            log.exception("빠른 캡처 스레드 오류")
        finally:
            if grabber is not None:
                try:
                    grabber.close()
                except Exception:  # noqa: BLE001
                    pass

    def _remember_checked(self, image, result, analyzer) -> None:
        """방금 검사한 프레임을 진단용으로 잠깐 들고 있는다 (팝업을 못 잡았을 때 '현재 화면 진단 저장'과 같이 저장한다)."""
        try:
            now = time.time()
            buf = io.BytesIO()
            image.convert("RGB").save(buf, "JPEG", quality=85)
            tr = analyzer.trace
            prev = self._recent[-1]["t"] if self._recent else None
            self._recent.append({
                "t": now,
                "gap": None if prev is None else now - prev,
                "size": image.size,
                "jpeg": buf.getvalue(),
                "summary": getattr(result, "summary", "") or "",
                "popup_seen": bool(getattr(analyzer, "popup_seen", False)),
                "header": (tr.get("acquire_header") or "").strip(),
                "name": (tr.get("acquire_name") or "").strip(),
                "hold": tr.get("acquire_hold", ""),
                "choice_tags": (tr.get("choice_tags") or "").strip(),
                "acquired": sorted(getattr(result, "newly_acquired", ()) or ()) + sorted(getattr(result, "route_gifts", ()) or ()),
            })
            while self._recent and now - self._recent[0]["t"] > RECENT_SECONDS:
                self._recent.popleft()
        except Exception:  # noqa: BLE001
            log.exception("최근 프레임 보관 실패")

    def _save_recent(self, stamp: str) -> Optional[Path]:
        """보관 중인 최근 검사 프레임과 검사 기록(시각·간격·팝업 머리글 읽은 글자·탈락 이유)을 저장한다."""
        if not self._recent:
            return None
        d = self.diag_dir / f"{stamp}_recent"
        d.mkdir(parents=True, exist_ok=True)
        now = time.time()
        lines = [
            f"저장 시각 {time.strftime('%H:%M:%S', time.localtime(now))}  /  최근 {RECENT_SECONDS:.0f}초 안에 실제로 검사한 프레임 {len(self._recent)}장",
            f"검사 간격 설정 {self.interval}s, 훑는 간격 {FAST_STEP}s(촘촘히 {HOT_STEP}s), 화면 변화 기준 {CHANGE_LEVEL}(촘촘히 {HOT_LEVEL}, 서두름 {EAGER_LEVEL})",
            "각 줄: 파일 | 저장 몇 초 전 | 앞 검사와의 간격 | 팝업 머리글을 봤나 | 판정 | 머리글 OCR | 이름 OCR | 보류 이유 | 획득",
            "",
        ]
        for i, fr in enumerate(list(self._recent)):
            name = f"{i:02d}_{time.strftime('%H%M%S', time.localtime(fr['t']))}_{int((fr['t'] % 1) * 1000):03d}.jpg"
            (d / name).write_bytes(fr["jpeg"])
            gap = "-" if fr["gap"] is None else f"{fr['gap']:.2f}s"
            lines.append(
                f"{name} | -{now - fr['t']:.1f}s | {gap} | {'예' if fr['popup_seen'] else '아니오'} | {fr['summary'] or '(인식된 화면 없음)'}"
                f" | 머리글={fr['header']!r} | 이름={fr['name']!r} | 보류={fr['hold'] or '-'} | 획득={fr['acquired'] or '-'}"
            )
        (d / "recent.txt").write_text("\n".join(lines), encoding="utf-8")
        return d

    def _log_digit_read(self, what: str, detail: str) -> None:
        """정가 계산기 숫자 읽기: OCR 원문 · 글자 모양 결과 · 판정 근거를 진단 폴더의 jeongga_read.txt 에 덧붙인다."""
        log.info("정가 계산기 읽기 %s: %s", what, detail)
        try:
            self.diag_dir.mkdir(parents=True, exist_ok=True)
            path = self.diag_dir / "jeongga_read.txt"
            try:
                if path.stat().st_size > 256_000:  # 끝없이 커지지 않게 한 번 넘기면 지난 것을 .old 로 밀고 새로 쓴다
                    path.replace(path.with_suffix(".old.txt"))
            except OSError:
                pass
            with open(path, "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {what}: {detail}\n")
        except OSError:
            pass

    def _save_unconfirmed_popup(self, image, analyzer, tracker) -> None:
        """획득 팝업은 떴는데 기프트를 정하지 못한 프레임도 근거로 남긴다 (놓친 기프트를 나중에 확인할 수 있게). 6초에 한 번만."""
        ev = getattr(analyzer, "unconfirmed", None)
        if not ev:
            return
        try:
            now = time.time()
            if now - getattr(self, "_unconf_saved", 0.0) < 6.0:
                return
            self._unconf_saved = now
            st = tracker.state
            pk = self.repo.get_pack_by_id(st.pack_id)
            ev = dict(ev, floor=st.floor, pack=pk.pack_name if pk is not None else "(모름)")
            seen = [self.repo.get_pack_by_id(i) for i in sorted(analyzer.hint_pack_ids)]
            ev["packs_seen"] = ", ".join(p.pack_name for p in seen if p is not None) or "(없음)"
            ev["belongs"] = "(정하지 못해 모름)"
            save_acquire_evidence(image, ev, self.diag_dir)
        except Exception:  # noqa: BLE001
            log.exception("보류 팝업 진단 저장 실패")

    def _save_acquire_evidence(self, image, result, tracker, analyzer) -> None:
        """획득을 확정한 프레임을 근거(읽은 영역 사각형 + 화면·원문·방법·층·팩)와 함께 diag/acquire 에 남긴다.
        같은 팝업이 계속 떠 있는 동안 같은 기프트는 8초에 한 번만 남긴다."""
        ev = getattr(result, "acquire_evidence", None)
        if not ev:
            return
        try:
            gid = ev.get("gift_id")
            now = time.time()
            last = getattr(self, "_acq_saved", None)
            if last and last[0] == gid and now - last[1] < 8.0:
                return
            self._acq_saved = (gid, now)
            st = tracker.state
            pk = self.repo.get_pack_by_id(st.pack_id)
            ev = dict(ev)
            ev["floor"] = st.floor
            ev["pack"] = pk.pack_name if pk is not None else "(모름)"
            seen = [self.repo.get_pack_by_id(i) for i in sorted(analyzer.hint_pack_ids)]
            ev["packs_seen"] = ", ".join(p.pack_name for p in seen if p is not None) or "(없음)"
            belongs = sorted(i for i in self.repo.gift_packs(gid) if self.repo.get_pack_by_id(i) is None)  # 이름들만
            ev["belongs"] = ", ".join(belongs) if belongs else ("일반 기프트" if self.repo.is_general(gid) else "(모름)")
            save_acquire_evidence(image, ev, self.diag_dir)
        except Exception:  # noqa: BLE001
            log.exception("획득 근거 저장 실패")

    # UI 에서 호출
    def command(self, name: str) -> None:
        self.cmd_q.put(name)

    def stop(self) -> None:
        self._halt.set()

    def _post(self, kind: str, text: str = "", action: Optional[Action] = None, geometry: Optional[Geometry] = None):
        self.out_q.put(Msg(kind, text, action, geometry))

    def _watch_schema(self, img, floor_hint, analyzer) -> None:
        """고난 선택 화면이 두 번 연속 보이면 카드를 한 번 읽는다. 화면이 사라지면 다음 화면을 위해 다시 준비한다."""
        n = detect_card_count(img)
        if not n:
            self._schema_absent += 1
            if self._schema_absent >= 2:
                self._schema_hits, self._schema_done = 0, False
            return
        self._schema_absent = 0
        self._schema_hits += 1
        if self._schema_hits < 2 or self._schema_done:
            return
        self._schema_done = True
        table = floor_hint + 1 if floor_hint and (floor_hint + 1) in POOL else None
        try:
            rows = read_cards(img, n, analyzer.ocr.recognize, table)
            self.out_q.put(Msg("schema_cards", payload=(rows, n, floor_hint, True)))
        except Exception as e:  # noqa: BLE001
            log.exception("고난 카드 자동 읽기 실패")
            self._post("info", f"고난 카드를 읽지 못했어요: {e!r}")

    _end_done_until = 0.0
    _sel_shown = False
    _sel_absent = 0
    SEL_ABSENT_NEEDED = 1  # 선택 화면이 안 보이면 바로 지운다 (다음 화면으로 넘어간 뒤 오래 남아 있지 않게)

    def _post_pack_select(self, result, tracker, geometry) -> None:
        """테마팩 선택 화면이면 카드 자리와 읽은 팩을 UI 로 보낸다 (추천 테두리용). 화면이 끝나면 지우라고 알린다."""
        if result.pack_select is not None:
            floor, entries = result.pack_select
            if floor is None and tracker.state.floor is not None:
                floor = min(tracker.state.floor + 1, 15)  # 방금 맵의 다음 층을 고르는 중
            self._sel_shown, self._sel_absent = True, 0
            if result.difficulty:  # 화면 위쪽 HARD / NORMAL 표시 (고난 하드·노멀 판단에 쓴다)
                self.out_q.put(Msg("difficulty", payload=result.difficulty))
            self.out_q.put(Msg("pack_select", payload=(floor, entries), geometry=geometry))
        elif self._sel_shown:
            self._sel_absent += 1
            if self._sel_absent >= self.SEL_ABSENT_NEEDED:
                self._sel_shown = False
                self.out_q.put(Msg("pack_select", payload=None))

    _shop_shown = False
    _shop_absent = 0
    _shop_geo = None
    SHOP_ABSENT_NEEDED = 2  # 상점이 아닌 화면이 두 번 이어질 때 거둔다 (한 번 못 읽은 것으로 깜빡이지 않게)

    def _post_shop(self, on: bool, geometry) -> None:
        """상점 화면에 있는 동안 UI 에 알린다 (수감자별 스킬 목표 오버레이용). 벗어나면 거두라고 알린다."""
        if on:
            self._shop_absent = 0
            if not self._shop_shown or geometry != self._shop_geo:
                self._shop_shown, self._shop_geo = True, geometry
                self.out_q.put(Msg("shop", payload=True, geometry=geometry))
        elif self._shop_shown:
            self._shop_absent += 1
            if self._shop_absent >= self.SHOP_ABSENT_NEEDED:
                self._clear_shop()

    def _clear_shop(self) -> None:
        if self._shop_shown:
            self._shop_shown, self._shop_geo, self._shop_absent = False, None, 0
            self.out_q.put(Msg("shop", payload=False))

    def _clear_pack_select(self) -> None:
        """게임 창이 사라졌을 때처럼 즉시 지워야 할 때."""
        if self._sel_shown:
            self._sel_shown = False
            self.out_q.put(Msg("pack_select", payload=None))

    def _grab_party(self, img) -> None:
        try:
            crops = crop_party(img)
            sc = brightness(crops)
            if crops and sc >= self._party_score:
                self._party, self._party_score = crops, sc
                self._party_frame = img.copy()
        except Exception:  # noqa: BLE001
            log.exception("인격 그림 자르기 실패")

    def _watch_screens(self, start_det, start_watch, end_det, end_watch, img, victory_det=None, victory_mem=None,
                       victory_end=None, floor_getter=None) -> None:
        """편성 확인 화면이 사라지면 '시작', 탐사 완료 화면이 나타나면 '끝' 신호를 UI 로 보낸다.
        (OCR 와 무관하고, 실패해도 본 루프에 영향 없음)"""
        if not self.auto_stopwatch:
            start_watch.reset()
            end_watch.reset()
            if victory_mem is not None:
                victory_mem.reset()
            if victory_end is not None:
                victory_end.reset()
            return
        try:
            if start_det.available:
                present = start_det.detect(img)
                if present:
                    self._grab_party(img)
                for kind, ago in start_watch.feed(present):
                    if kind == "start":
                        self._run_started_at = time.monotonic() - ago
                        self._end_done_until = 0.0  # 새 판이 시작됐으니 다음 끝 화면은 다시 받는다
                        if self._party:
                            self.out_q.put(Msg("party", payload=self._party))
                            self._names_for = self._party_frame
                        self._party, self._party_score, self._party_frame = None, 0.0, None
                        if self._bless and time.time() - self._bless[1] < 1500:  # 25분 안에 본 가호만 이번 판 것으로 본다
                            self.out_q.put(Msg("blessings", payload=self._bless[0]))
                        self._bless = None
                    elif kind == "cancel":
                        self._party, self._party_score, self._party_frame = None, 0.0, None
                    self.out_q.put(Msg("run_event", kind, payload=ago))
            if victory_det is not None and victory_mem is not None and victory_det.available:
                v_present = victory_det.detect(img)
                victory_mem.feed(v_present)
                if victory_end is not None:
                    # '전투 승리' 보상 화면이 나오면 바로 한 판이 끝난 것으로 보고 새 판을 시작한다
                    # (탐사 완료 화면까지 기다리지 않는다). 초반 층에서 나온 승리 화면은 일반 전투라 무시.
                    for kind, ago in victory_end.feed(v_present):
                        floor = floor_getter() if floor_getter is not None else None
                        if floor is not None and floor < 5:
                            continue
                        if time.monotonic() - getattr(self, "_run_started_at", -1e9) < EARLY_END_IGNORE:
                            continue
                        self._end_done_until = time.monotonic() + 600.0
                        self.out_q.put(Msg("run_event", kind, payload=ago))
            if end_det.available:
                for kind, ago in end_watch.feed(end_det.detect(img)):
                    if kind == "end" and time.monotonic() < self._end_done_until:
                        continue  # 이미 승리 화면에서 끝 처리를 했다
                    if kind == "end" and time.monotonic() - getattr(self, "_run_started_at", -1e9) < EARLY_END_IGNORE:
                        log.info("시작한 지 얼마 안 돼 나온 '탐사 완료' 신호는 오인식으로 보고 무시")
                        continue  # 시작 직후(가호·시작 기프트 고르는 중)에 끝으로 잘못 읽히는 걸 막는다
                    if kind == "end" and victory_mem is not None:
                        v = victory_mem.ago()  # 마지막 전투 '승리' 화면이 먼저 있었다면 그때를 끝으로 본다
                        if v is not None and v > ago:
                            ago = v
                    self.out_q.put(Msg("run_event", kind, payload=ago))
        except Exception:  # noqa: BLE001
            log.exception("시작/끝 화면 감지 실패")

    def run(self) -> None:
        analyzer: Optional[ScreenAnalyzer] = None
        try:
            ocr = self.ocr_factory()
            analyzer = ScreenAnalyzer(self.repo, ocr)
            self._post("ocr", "OCR 준비 완료")
        except OcrUnavailable as e:
            log.error("OCR 초기화 실패: %s", e)
            self._post("fatal", str(e))
        except Exception as e:  # noqa: BLE001
            log.exception("OCR 초기화 중 예외")
            self._post("fatal", f"OCR 초기화 오류: {e!r}")

        grabber = self.grabber_factory()
        self.probe = getattr(grabber, "peek", None)
        threading.Thread(target=self._sniff_loop, args=(lambda: analyzer is not None,), daemon=True, name="popup-sniffer").start()
        tracker = RunTracker(self.repo)
        start_det = StartScreenDetector()
        start_watch = StartWatcher(time.monotonic)
        end_det = EndScreenDetector()
        end_watch = EndWatcher(time.monotonic)
        victory_det = VictoryScreenDetector()
        victory_mem = VictoryMemory(time.monotonic)
        victory_end = EndWatcher(time.monotonic)
        geometry: Optional[Geometry] = None
        last_frame = None
        last_sig = None
        carry = None  # 쉬는 동안 화면이 바뀐 걸 발견해서 미리 찍어 둔 프레임

        while not self._halt.is_set():
            t0 = time.time()
            try:
                # ---- UI 명령 처리 ----
                while True:
                    try:
                        cmd = self.cmd_q.get_nowait()
                    except queue.Empty:
                        break
                    if cmd == "reset":
                        tracker.reset()
                        self._post("overlay", action=Action("hide"))
                        self._post("status", "새 판 초기화 완료, 1층 진입 대기 중")
                    elif cmd == "reload":
                        self.repo.reload()
                        self._post("overlay", action=tracker.current_show_action(), geometry=geometry)
                        tracker.visible = True
                        self._post("info", f"packs.json 다시 로드 (v{self.repo.version}, 팩 {len(self.repo.packs)}개)")
                    elif cmd == "sync":
                        res = sync_from_github(self.repo)
                        if res.error:
                            self._post("info", f"업데이트 실패: {res.error}")
                        elif res.updated:
                            self._post("info", f"업데이트 완료: v{res.version}, 팩 {res.pack_count}개, 새 아이콘 {res.downloaded_icons}개")
                        else:
                            self._post("info", f"이미 최신입니다 (v{res.version}, 팩 {res.pack_count}개)")
                    elif cmd == "schema":
                        if analyzer is None or last_frame is None:
                            self._post("info", "읽을 화면이 아직 없어요 (OCR 준비 / 게임 창 확인)")
                        else:
                            try:
                                cards = read_cards(last_frame, int(self.schema_n), analyzer.ocr.recognize, self.schema_floor)
                                self.out_q.put(Msg("schema_cards", payload=(cards, int(self.schema_n), None, False)))
                            except Exception as e:  # noqa: BLE001
                                log.exception("고난 카드 읽기 실패")
                                self._post("info", f"고난 카드를 읽지 못했어요: {e!r}")
                    elif cmd in ("pass_read", "box_read"):
                        if analyzer is None or last_frame is None:
                            self._post("info", "읽을 화면이 아직 없어요 (OCR 준비 / 게임 창 확인)")
                        else:
                            try:
                                from . import digitfont
                                digitfont.configure(self.diag_dir.parent)  # 배운 숫자 견본은 데이터 폴더에 둔다
                                if cmd == "pass_read":
                                    from .passscreen import read_pass
                                    rdp = read_pass(last_frame.image, analyzer.ocr.recognize)
                                    self._log_digit_read("패스 레벨", rdp.detail)
                                    self.out_q.put(Msg("jeongga_pass", payload=rdp))
                                else:
                                    from .inventoryscreen import read_selection_box
                                    rdb = read_selection_box(last_frame.image, analyzer.ocr.recognize)
                                    self._log_digit_read("자아 파편 선택 상자", rdb.detail or ("선택 상자 아이콘을 찾지 못함" if not rdb.found else ""))
                                    self.out_q.put(Msg("jeongga_boxes", payload=rdb))
                            except Exception as e:  # noqa: BLE001
                                log.exception("정가 계산기 화면 읽기 실패")
                                self._post("info", f"화면을 읽지 못했어요: {e!r}")
                    elif cmd == "diagnose":
                        if analyzer is None or last_frame is None:
                            self._post("info", "진단할 화면이 아직 없습니다 (OCR 준비/게임 창 확인)")
                        else:
                            res = analyzer.analyze_frame(last_frame)
                            path = save_diagnostics(last_frame, res, analyzer.trace, self.diag_dir)
                            recent = self._save_recent(path.name[: -len("_ocr.txt")])
                            self._post("info", f"진단 저장: {path.parent}" + (f" (최근 검사 프레임 {len(self._recent)}장 포함)" if recent else ""))

                # ---- 캡처 + 인식 ----
                sniffed = False
                if self._popup_q:  # 빠른 캡처 스레드가 챙겨 둔 팝업 프레임을 먼저 읽는다 (이미 사라졌어도 그 프레임으로)
                    frame, sniffed = self._popup_q.popleft(), True
                elif carry is not None:
                    frame, carry = carry, None
                else:
                    frame = grabber.grab()
                    self._mask(frame)
                if frame is None:
                    last_frame = None
                    self._clear_pack_select()
                    self._clear_shop()
                    act = tracker.force_hide()
                    if act:
                        self._post("overlay", action=act)
                    self._post("status", "게임 창을 찾는 중… (최소화되어 있지 않은지 확인)")
                elif analyzer is None:
                    self._post("status", "OCR 사용 불가 — 위 안내를 확인하세요")
                else:
                    last_frame = frame.image
                    if not sniffed:  # 지난 팝업 프레임은 편성·승리 화면 감시에 넣지 않는다 (시간 순서가 어긋난다)
                        self._watch_screens(start_det, start_watch, end_det, end_watch, frame.image, victory_det, victory_mem,
                                           victory_end, lambda: tracker.state.floor)
                    geometry = (frame.left, frame.top, frame.width, frame.height)
                    if self._names_for is not None:  # 방금 시작한 판의 인격 이름 (편성 화면 카드에서)
                        nf, self._names_for = self._names_for, None
                        try:
                            self.out_q.put(Msg("party_names", payload=analyzer.read_party_names(nf)))
                        except Exception:  # noqa: BLE001
                            log.exception("인격 이름 읽기 실패")
                    if self.auto_schema and not sniffed:
                        self._watch_schema(frame.image, tracker.state.floor, analyzer)
                    analyzer.hint_pack_id = tracker.state.pack_id
                    analyzer.hint_floor = tracker.state.floor
                    analyzer.hint_pack_ids = frozenset(tracker._packs_seen | ({tracker.state.pack_id} if tracker.state.pack_id else set()))
                    result = analyzer.analyze_frame(frame.image)
                    self._remember_checked(frame.image, result, analyzer)
                    if result.hot or result.is_shop_or_rest or getattr(analyzer, "popup_seen", False):
                        self._hot_until = time.time() + HOT_SECONDS  # 상점·쉼터에 있는 동안도 촘촘히 본다 (기프트를 사고 바로 닫는 유저가 많다)
                    if result.blessings:
                        self._bless = (list(result.blessings), time.time())
                    if result.observed:
                        self.out_q.put(Msg("observed", payload=(result.gift_source or "observe", set(result.observed))))
                    self._save_acquire_evidence(frame.image, result, tracker, analyzer)
                    self._save_unconfirmed_popup(frame.image, analyzer, tracker)
                    action = tracker.step(result)
                    self._eager = tracker.state.floor is None or bool(result.is_shop_or_rest)
                    for gid, im in (result.icons or {}).items():  # 일반 기프트 그림은 처음 볼 때 한 번 저장
                        try:
                            self.repo.save_user_icon(gid, im)
                        except Exception:  # noqa: BLE001
                            log.exception("기프트 그림 저장 실패")
                    route_ids = set(result.newly_acquired) | set(result.route_gifts)
                    if route_ids and result.gift_source:
                        self.out_q.put(Msg("gifts", result.gift_source, payload=(route_ids, tracker.state.floor)))
                    self._post_pack_select(result, tracker, geometry)
                    in_dungeon = tracker.state.floor is not None or tracker.state.pack_id is not None  # 상점은 던전 안에만 있다
                    self._post_shop(bool(result.is_shop_or_rest and in_dungeon), geometry)
                    if action is not None:
                        self._post("overlay", action=action, geometry=geometry)
                    self.out_q.put(Msg(
                        "status", f"{result.summary or '화면 대기 중'}  |  {tracker.status_text()}",
                        payload=(result.floor, result.pack_id) if result.is_dungeon_map else None,
                    ))
                    self._post("capture", f"캡처: {frame.source} ({frame.width}x{frame.height})")
            except Exception as e:  # noqa: BLE001
                log.exception("루프 오류")
                self._post("status", f"오류: {e!r}")
            last_sig = None
            if last_frame is not None:
                try:
                    last_sig = frame_signature(last_frame)
                except Exception:  # noqa: BLE001
                    last_sig = None
            carry = None if self._popup_q else self._rest(grabber, last_sig, t0)

        try:
            grabber.close()
        except Exception:  # noqa: BLE001
            pass
