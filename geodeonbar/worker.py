"""캡처 → 인식 → 상태 갱신 루프 (백그라운드 스레드). UI 와는 큐로만 통신한다."""
from __future__ import annotations

import logging
import queue
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, Tuple

from .analyzer import ScreenAnalyzer
from .capture import mask_overlay
from .diagnose import save_diagnostics
from .ocr import OcrUnavailable
from .repository import PackRepository
from .schemadata import POOL
from .schemaocr import detect_card_count, read_cards
from .startscreen import (
    EndScreenDetector, EndWatcher, StartScreenDetector, StartWatcher, VictoryMemory, VictoryScreenDetector,
)
from .sync import sync_from_github
from .tracker import Action, RunTracker

log = logging.getLogger("geodeonbar")

Geometry = Tuple[int, int, int, int]  # left, top, width, height (화면 좌표)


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
            self.out_q.put(Msg("pack_select", payload=(floor, entries), geometry=geometry))
        elif self._sel_shown:
            self._sel_absent += 1
            if self._sel_absent >= self.SEL_ABSENT_NEEDED:
                self._sel_shown = False
                self.out_q.put(Msg("pack_select", payload=None))

    def _clear_pack_select(self) -> None:
        """게임 창이 사라졌을 때처럼 즉시 지워야 할 때."""
        if self._sel_shown:
            self._sel_shown = False
            self.out_q.put(Msg("pack_select", payload=None))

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
                for kind, ago in start_watch.feed(start_det.detect(img)):
                    if kind == "start":
                        self._end_done_until = 0.0  # 새 판이 시작됐으니 다음 끝 화면은 다시 받는다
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
                        self._end_done_until = time.monotonic() + 600.0
                        self.out_q.put(Msg("run_event", kind, payload=ago))
            if end_det.available:
                for kind, ago in end_watch.feed(end_det.detect(img)):
                    if kind == "end" and time.monotonic() < self._end_done_until:
                        continue  # 이미 승리 화면에서 끝 처리를 했다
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
                        self._post("status", "새 판 초기화 완료 · 1층 진입 대기 중")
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
                    elif cmd == "diagnose":
                        if analyzer is None or last_frame is None:
                            self._post("info", "진단할 화면이 아직 없습니다 (OCR 준비/게임 창 확인)")
                        else:
                            res = analyzer.analyze_frame(last_frame)
                            path = save_diagnostics(last_frame, res, analyzer.trace, self.diag_dir)
                            self._post("info", f"진단 저장: {path.parent}")

                # ---- 캡처 + 인식 ----
                frame = grabber.grab()
                if frame is not None and self.mask_provider is not None:
                    try:
                        mr = self.mask_provider()
                        if mr:
                            mask_overlay(frame, mr)
                    except Exception:  # noqa: BLE001
                        log.exception("오버레이 가리기 실패")
                if frame is None:
                    last_frame = None
                    self._clear_pack_select()
                    act = tracker.force_hide()
                    if act:
                        self._post("overlay", action=act)
                    self._post("status", "게임 창을 찾는 중… (최소화되어 있지 않은지 확인)")
                elif analyzer is None:
                    self._post("status", "OCR 사용 불가 — 위 안내를 확인하세요")
                else:
                    last_frame = frame.image
                    self._watch_screens(start_det, start_watch, end_det, end_watch, frame.image, victory_det, victory_mem,
                                       victory_end, lambda: tracker.state.floor)
                    geometry = (frame.left, frame.top, frame.width, frame.height)
                    if self.auto_schema:
                        self._watch_schema(frame.image, tracker.state.floor, analyzer)
                    result = analyzer.analyze_frame(frame.image)
                    action = tracker.step(result)
                    self._post_pack_select(result, tracker, geometry)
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
            elapsed = time.time() - t0
            self._halt.wait(max(0.2, self.interval - elapsed))

        try:
            grabber.close()
        except Exception:  # noqa: BLE001
            pass
