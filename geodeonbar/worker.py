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
from .startpick import IDLE_COMMIT_SECONDS, PendingStore, StartChoiceChain, StartPickConfirm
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



def _stamp(cap) -> str:
    """로그용: 프레임을 잡은 시각(단조 시계 값과 벽시계 추정)과 판정한 시각. 녹화 영상과 대조하는 데 쓴다."""
    now_m, now_w = time.monotonic(), time.time()
    if cap is None:
        return f"캡처=없음 판정={time.strftime('%H:%M:%S', time.localtime(now_w))}.{int(now_w % 1 * 1000):03d}(mono {now_m:.3f})"
    cw = now_w - (now_m - cap)
    return (f"캡처={time.strftime('%H:%M:%S', time.localtime(cw))}.{int(cw % 1 * 1000):03d}(mono {cap:.3f}) "
            f"판정={time.strftime('%H:%M:%S', time.localtime(now_w))}.{int(now_w % 1 * 1000):03d}(mono {now_m:.3f})")


def start_pick_step(startpick, chain, result, cap, counter_is_start=True):
    """프레임 한 장의 분석 결과로 시작 선택 관련 (메시지 목록, 일반 저장을 보류할 기프트 집합)을 만든다.
    워커와 재현 테스트가 같은 규칙을 쓴다.
    - 카드 선택 화면(gift_source=startchoice)과 '선택한 E.G.O 기프트' 패널(startpick)은 둘 다 '선택 화면' 프레임이다.
    - 선택 화면 뒤 획득 화면이 분명하게 이어지면 자동 확정, 애매하면 확인 카드(한 번만), 그 뒤 팝업은 하나씩 시작 선택으로도 적는다.
    - 선택 화면 기준 30초를 넘겨 받은 기프트는 일반 저장(1층 등)을 보류한다: 확인 카드를 거친다.
    - counter_is_start=False 면 큰 카드 3장 + '선택 N/3' 화면(가호 보너스 보상 선택)은 시작 선택이 아니다: 이 화면은 다른 화면으로 보고
      (그 전까지 모인 시작 선택은 저장하고) 팝업은 bonus_step 이 따로 다룬다. 시작 선택은 '선택한 E.G.O 기프트' 패널 화면만 기준으로 한다.
      (예전 테스트·재현이 쓰던 기본값 True 는 그대로 둔다.)"""
    msgs, hold = [], set()
    if not counter_is_start and result.gift_source == "startchoice":
        import copy
        result = copy.copy(result)
        result.gift_source, result.start_choice, result.panel_order = "", None, []
        result.is_shop_or_rest = True  # '다른 화면' 표시: 시작 선택 연쇄를 끝낸다 (아래 other)
    stamp = _stamp(cap) if (result.gift_source in ("startchoice", "startpick", "acquire") or chain.stash or chain.ids) else ""
    other = (result.gift_source not in ("", "startpick", "startchoice", "acquire") or result.is_dungeon_map
             or result.is_shop_or_rest or result.floor is not None or bool(result.blessings)
             or result.pack_select is not None)
    new_run = bool(result.blessings)
    round0 = chain.round
    if result.start_choice == 0 and (chain.ids or chain.restored):  # 고르기가 0/3 에서 다시 시작: 지난 줄의 확정 상태는 비운다
        startpick.new_run()
    src = result.gift_source
    if src == "startchoice":
        # 팝업이 이어지는 동안 사이사이 보이는 카드 화면은 확정 판단에 다시 넣지 않는다
        src = "" if (chain.ids and result.start_choice != 0) else "startpick"
    conf = startpick.feed(src, result.panel_order, other, new_run, cap)
    acq = (set(result.newly_acquired) | set(result.route_gifts)) if result.gift_source == "acquire" else set()
    # '선택한 E.G.O 기프트' 패널(startpick)도 카드 화면처럼 선택 화면이다: 숫자는 모르지만(-1) 뒤따르는 팝업을 시작 선택으로 이어 본다
    sc = result.start_choice if result.start_choice is not None else (-1 if result.gift_source == "startpick" else None)
    gifts = chain.feed(sc, acq, other, new_run, cap)
    if chain.round != round0:  # 새 라운드(0/3): 지난 줄에서 적은 시작 선택·덱 메모를 바로 버린다 (미뤄 둔 것은 이미 버려졌다)
        log.info("시작선택 새 회차(0/3) 회차=%s 미뤄 둔 저장 버림 | %s", chain.round, stamp)
        msgs.append(Msg("startpick_reset", payload=chain.round, text=stamp))
    late = chain.take_late()
    ask = None
    if conf is not None:
        mode, ids, missed, why = conf
        if mode == "auto":
            chain.stash.append(Msg("startpick_confirm", payload=(ids, missed, why), text=stamp))  # 라운드가 끝났다고 알 때까지 저장을 미룬다
            log.info("시작선택 자동 확정 보류 목록=%s 못읽음=%s | %s", ids, missed, stamp)
        else:
            ask = (list(ids) + [g for g in late if g not in ids], missed, why)
            if not ask[0] and (chain.ids or chain.stash):
                ask = None  # 목록이 비었는데 같은 선택 화면의 팝업을 이미 모으는 중이다: '저장하지 않았어요' 안내는 곧 저장될 것과 어긋난다
    elif late and not chain.asked:
        ask = (list(late), 0, "선택 화면을 본 지 30초가 넘은 뒤에 받은 기프트라서 확실하지 않아요")
    if ask is not None and not chain.asked:
        chain.asked = True  # 이 라운드에서 확인 요청은 한 번만 (나중에 뜨는 늦은 팝업은 같은 카드에 합친다)
        log.info("시작선택 확인 요청 목록=%s 사유=%s | %s", ask[0], ask[2], stamp)
        msgs.append(Msg("startpick_ask", payload=ask, text=stamp))
    if late:
        hold |= set(late)
        log.info("시작선택 늦은 획득 일반 저장 보류 %s | %s", sorted(late), stamp)
        msgs.append(Msg("startpick_hold", payload=sorted(late), text=stamp))
    for gid in gifts:
        chain.stash.append(Msg("startpick_gift", payload=(gid, chain.round), text=stamp))
        log.info("시작선택 팝업 기프트 보류 %s 회차=%s | %s", gid, chain.round, stamp)
    if acq and (gifts or acq & set(chain.ids)) and cap is not None:
        chain.last_popup = cap
    if chain.stash:
        hold |= acq & (set(chain.ids) | set(gifts))  # 일반 저장(1층)도 같이 미룬다: 1회차처럼 끝내 확정 안 되면 어디에도 안 남는다
    idle = (chain.stash and chain.last_popup is not None and cap is not None and cap - chain.last_popup >= IDLE_COMMIT_SECONDS)
    if chain.stash and ((sc is None and result.gift_source != "acquire") or idle):
        # 선택 화면도 팝업도 아닌 프레임(전환·지도 등)이 나왔다 / 마지막 팝업 뒤 10초가 지났다: 라운드가 끝났다. 이제 저장한다
        log.info("시작선택 저장(%s) %s건 | %s", "10초 경과" if idle and not (sc is None and result.gift_source != "acquire") else "전환 화면",
                 len(chain.stash), stamp)
        msgs += chain.stash
        chain.stash = []
    return msgs, hold


def bonus_step(chain, result, cap):
    """큰 카드 3장 + '선택 N/3' 화면(가호 보너스 보상 선택)과 이어지는 팝업: 시작 선택이 아니라 1층 앞 획득 기프트다.
    마지막 라운드만 남긴다: 0/3 으로 다시 시작하면 앞 라운드는 버리고, 팝업은 라운드가 끝났다고 알 때까지 미뤄 둔다.
    (msgs, 일반 저장을 보류할 기프트 집합)을 돌려준다. 메시지: bonus_reset(회차) / bonus_gift(id, 회차)."""
    msgs, hold = [], set()
    card = result.gift_source == "startchoice"
    other = (result.gift_source not in ("", "startchoice", "acquire") or result.is_dungeon_map or result.is_shop_or_rest
             or result.floor is not None or bool(result.blessings) or result.pack_select is not None)
    acq = (set(result.newly_acquired) | set(result.route_gifts)) if result.gift_source == "acquire" else set()
    round0 = chain.round
    gifts = chain.feed(result.start_choice if card else None, acq, other, bool(result.blessings), cap)
    stamp = _stamp(cap) if (card or chain.stash or chain.ids) else ""
    if chain.round != round0:
        log.info("가호 보너스 선택 새 회차(0/3) 회차=%s | %s", chain.round, stamp)
        msgs.append(Msg("bonus_reset", payload=chain.round, text=stamp))
    chain.take_late()  # 기준에서 멀리 떨어져 받은 것은 일반 저장에 맡긴다
    for gid in gifts:
        chain.stash.append(Msg("bonus_gift", payload=(gid, chain.round), text=stamp))
        log.info("가호 보너스 선택 팝업 기프트 보류 %s 회차=%s | %s", gid, chain.round, stamp)
    if acq and gifts:
        chain.last_popup = cap
    if chain.stash:
        hold |= acq & set(chain.ids)
    idle = (chain.stash and chain.last_popup is not None and cap is not None and cap - chain.last_popup >= IDLE_COMMIT_SECONDS)
    if chain.stash and ((result.start_choice is None and result.gift_source != "acquire") or idle):
        log.info("가호 보너스 선택 저장 %s건 | %s", len(chain.stash), stamp)
        msgs += chain.stash
        chain.stash = []
    return msgs, hold


def screen_gift_step(startpick, startchain, bonuschain, result, cap):
    """워커가 프레임마다 쓰는 규칙 한 곳: 시작 선택('선택한 E.G.O 기프트' 패널)과 가호 보너스 선택(큰 카드 3장 화면)을 따로 다룬다. 재현 테스트도 이걸 쓴다."""
    sp_msgs, sp_hold = start_pick_step(startpick, startchain, result, cap, counter_is_start=False)
    bn_msgs, bn_hold = bonus_step(bonuschain, result, cap)
    return sp_msgs + bn_msgs, sp_hold | bn_hold


def sync_pending(store, chain, round0) -> None:
    """프레임 한 장을 처리한 뒤 임시 보관 파일을 맞춘다. 새 회차(0/3)면 버린 보관분·복구분을 파일에서도 지우고,
    아니면 보관분을 적는다 (저장으로 비워져도 UI 가 저장을 확인(ack)하기 전까지 파일은 지우지 않는다)."""
    if chain.round != round0:
        store.clear()
    else:
        store.sync(chain.stash)


def start_pick_messages(startpick, chain, result, cap) -> list:
    return start_pick_step(startpick, chain, result, cap)[0]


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
        self._startpick = StartPickConfirm()
        self._startchain = StartChoiceChain()
        self._bonuschain = StartChoiceChain()  # 가호 보너스 보상 선택(큰 카드 3장 화면)
        self._eager = True  # 판 시작 전이거나 상점·쉼터에 있으면 True (더 자주 본다)
        self._party = None  # 편성 화면이 떠 있는 동안 가장 밝게 잘린 인격 그림 12장
        self._party_score = 0.0
        self._party_frame = None  # 위 그림을 잘라 낸 편성 화면 (시작할 때 이름을 읽는 데 쓴다)
        self._names_for = None
        self._popup_q = collections.deque(maxlen=SNIFF_MAX_QUEUE)  # 빠른 캡처 스레드가 잡은 팝업 프레임 (본 루프가 하나씩 읽는다)
        self.sniff_enabled = True
        self._recent = collections.deque(maxlen=RECENT_MAX)  # 최근에 실제로 검사한 프레임(진단용): 시각·그림(JPEG)·읽은 글자
        self._bless = None  # (단계 10개, 본 시각): 편성 확인 감지로 시작을 잡았을 때 아직 못 넘긴 가호가 있으면 그때 넘긴다 (보조)
        self._bless_prev = None  # 직전 프레임에서 읽은 값 (같은 값이 연달아 읽혀야 안정된 값으로 본다)
        self._bless_sent = None  # 이번 가호 화면에서 이미 기록으로 보낸 값
        self._bless_visit_t = 0.0  # 마지막으로 가호 화면을 본 시각 (time.monotonic)
        self.diag_dir = Path(diag_dir) if diag_dir else Path("diagnostics")
        self._pending_store = PendingStore(self.diag_dir.parent / "startpick_pending.json")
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

    @staticmethod
    def _party_why(start_det, start_watch, present, events, seen0) -> str:
        try:
            if present:
                return "편성 확인 화면이 보여요"
            if events:
                return "편성 확인 화면이 사라져서 시작으로 판정했어요"
            if seen0:
                return f"편성 확인 화면이 사라지는 중이에요 ({getattr(start_watch, 'absent_n', '?')}/{getattr(start_watch, 'ABSENT_NEEDED', '?')}번 연속 안 보임)"
            sc, th = getattr(start_det, "last_score", None), getattr(start_det, "threshold", None)
            if sc is None:
                return "시작 감지 안 됨: 편성 확인 화면이 아니에요"
            if sc < 0:
                return "시작 감지 안 됨: 비교할 무늬가 없어요 (단색·암전 화면이거나 감지 영역이 그림보다 작음)"
            return f"시작 감지 안 됨: 편성 확인 화면이 아니에요 (점수 {sc:.2f} < 기준 {th})"
        except Exception:  # noqa: BLE001
            return "시작 감지 안 됨 (이유 계산 실패)"

    PARTY_LOG_GAP = 5.0  # 같은 상태가 이어지면 이 간격(초)마다 한 줄만 남긴다 (상태가 바뀌면 바로)

    def _log_party_watch(self, img, start_det, start_watch, present, why, force=False, sniffed=False) -> None:
        """편성 확인(시작) 감시 구간의 진단 한 줄. 동작은 바꾸지 않고 로그만 남긴다:
        프레임 시각, 캡처 출처·모니터, 창(게임 영역) 위치·크기와 분석 그림 크기, 검은 여백 제거 여부, 자동 스톱워치, 편성 감지 점수, 팝업 큐 건너뜀, 이유."""
        try:
            now = time.monotonic()
            state = (present, bool(start_watch.seen), why.split(" (")[0], self.auto_stopwatch, sniffed)
            if not force and state == getattr(self, "_party_log_state", None) and now - getattr(self, "_party_log_t", 0.0) < self.PARTY_LOG_GAP:
                return
            self._party_log_state, self._party_log_t = state, now
            fr = getattr(self, "_cur_frame", None)
            gr = getattr(self, "_cur_grabber", None)
            info = "프레임 없음"
            if fr is not None and img is not None:
                from .frame import bars
                bl, bt, br, bb = bars(img)
                trimmed = "예" if (bl or bt or br or bb) else "아니오"
                info = (f"출처={getattr(fr, 'source', '') or '?'} 모니터={getattr(gr, 'monitor', '?')} "
                        f"창=({fr.left},{fr.top},{fr.width}x{fr.height}) 분석그림={img.width}x{img.height} "
                        f"여백제거={trimmed}(왼{bl} 위{bt} 오른{br} 아래{bb}) 창에서={'예' if getattr(fr, 'from_window', True) else '아니오(모니터 전체)'}")
            score = getattr(start_det, "last_score", None)
            log.info("편성감시 t=%s(mono %.1f) %s 자동스톱워치=%s 점수=%s 기준=%s 팝업큐건너뜀=%s 보임=%s | %s",
                     time.strftime("%H:%M:%S"), now, info, "켜짐" if self.auto_stopwatch else "꺼짐",
                     "-" if score is None else f"{score:.2f}", getattr(start_det, "threshold", "-"),
                     "예" if sniffed else "아니오", present, why)
        except Exception:  # noqa: BLE001  로그 때문에 본 루프가 멈추면 안 된다
            log.debug("편성 감시 로그 실패", exc_info=True)

    BLESS_VISIT_GAP = 30.0  # 가호 화면이 이만큼 안 보이면 다음에 보이는 가호는 새 판의 것

    def _note_blessings(self, result) -> None:
        """가호 화면에서 읽은 값을 편성 확인 감지와 관계없이 바로 기록으로 보낸다.
        같은 값이 두 프레임 연달아 읽혀야 안정된 값으로 본다 (확인 팝업이 카드를 가려 한 프레임 엉뚱하게 읽힌 값은 건너뛴다).
        가호 화면에 처음 들어와 보낸 값은 '새 판'('new'), 같은 화면에서 값이 바뀌어 다시 보내는 값은 '고침'('update')."""
        lv = list(result.blessings or [])
        if not lv:
            return
        now = time.monotonic()
        new_visit = now - self._bless_visit_t > self.BLESS_VISIT_GAP
        self._bless_visit_t = now
        if new_visit:
            self._bless_prev, self._bless_sent = None, None
        self._bless = (lv, time.time())
        stable = self._bless_prev == lv
        self._bless_prev = lv
        if stable and lv != self._bless_sent:
            first = self._bless_sent is None
            self._bless_sent = lv
            self._bless = None  # 이미 넘겼다: 시작 이벤트가 늦게 와도 다시 넘기지 않는다
            log.info("시작 가호 기록 %s (%s)", lv, "새 판" if first else "고침")
            self.out_q.put(Msg("blessings", "new" if first else "update", payload=lv))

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
            self._log_party_watch(img, start_det, start_watch, None, "자동 스톱워치가 꺼져 있어 편성 감시를 하지 않아요")
            start_watch.reset()
            end_watch.reset()
            if victory_mem is not None:
                victory_mem.reset()
            if victory_end is not None:
                victory_end.reset()
            return
        try:
            if not start_det.available:
                self._log_party_watch(img, start_det, start_watch, None, "편성 확인 그림 파일(템플릿)을 못 불러와서 감지 못 해요")
            if start_det.available:
                present = start_det.detect(img)
                seen0 = getattr(start_watch, "seen", False)
                if present:
                    self._grab_party(img)
                events = start_watch.feed(present)
                why = self._party_why(start_det, start_watch, present, events, seen0)  # 로그용 (실패해도 본 동작에 영향 없음)
                self._log_party_watch(img, start_det, start_watch, present, why, force=bool(events))
                for kind, ago in events:
                    if kind == "start":
                        self._run_started_at = time.monotonic() - ago
                        self._end_done_until = 0.0  # 새 판이 시작됐으니 다음 끝 화면은 다시 받는다
                        if self._party:
                            self.out_q.put(Msg("party", payload=self._party))
                            self._names_for = self._party_frame
                        self._party, self._party_score, self._party_frame = None, 0.0, None
                        if self._bless and time.time() - self._bless[1] < 1500:  # 25분 안에 본 가호만 이번 판 것으로 본다 (이미 기록으로 넘긴 건 건너뛴다)
                            self.out_q.put(Msg("blessings", "late", payload=self._bless[0]))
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

    def _restore_pending(self) -> None:
        """지난 실행에서 라운드가 끝나기 전에 앱이 꺼져 저장 못 한 시작 선택을 되살려 저장 경로로 보낸다."""
        try:
            items = self._pending_store.load()
        except Exception:  # noqa: BLE001
            log.exception("임시 보관분 복구 실패")
            return
        ids: list = []
        for kind, payload, text in items:
            log.info("시작선택 지난 실행의 임시 보관분 복구 %s %s | 원래 %s", kind, payload, text)
            for g in (payload[0] if kind == "startpick_confirm" else [payload[0]]):
                if g not in ids:
                    ids.append(g)
        if ids:
            # 복구분은 자동 저장하지 않는다: 확인 카드로 띄운다. 0/3 이 오면(새 회차) 버려지고, 파일은 UI 가 확인한 뒤에만 지운다
            self._startchain.restored = True
            self.out_q.put(Msg("startpick_ask", payload=(ids, 0, "지난 실행에서 저장하지 못한 시작 선택이에요. 맞는지 확인해 주세요"),
                               text="복구 " + (items[0][2] if items else "")))
            self._post("info", f"지난 실행에서 저장하지 못한 시작 선택 {len(ids)}개를 확인 카드로 띄웠어요")
        elif items:
            self._pending_store.clear()

    def run(self) -> None:
        self._restore_pending()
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
                    if cmd == "startpick_ack":
                        self._pending_store.ack(self._startchain.stash)  # UI 가 저장을 확인했다
                    elif cmd == "reset":
                        self._pending_store.clear()
                        self._startpick.new_run()  # 가호 인식과 상관없이 선택·확정 상태를 비운다
                        self._startchain.new_run()
                        self._bonuschain.new_run()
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
                    self._cur_frame, self._cur_grabber = None, grabber
                    self._log_party_watch(None, start_det, start_watch, None, "시작 감지 안 됨: 게임 창 화면을 못 잡았어요 (창을 못 찾음/최소화)")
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
                    self._cur_frame, self._cur_grabber = frame, grabber
                    if sniffed:
                        self._log_party_watch(frame.image, start_det, start_watch, None, "팝업 큐에서 꺼낸 지난 프레임이라 편성 감시를 건너뜀", sniffed=True)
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
                    self._note_blessings(result)
                    if result.observed and result.gift_source != "startpick":  # 시작 선택은 확정 뒤에만 덱 메모에 붙인다
                        self.out_q.put(Msg("observed", payload=(result.gift_source or "observe",
                                                                  [g for g in result.panel_order if g in result.observed]
                                                                  + sorted(set(result.observed) - set(result.panel_order)))))
                    # 시작 선택 기프트는 '선택'으로 확정돼 획득 팝업이 이어질 때만 기록한다 (확정 메시지가 획득 메시지보다 먼저 가야 중복이 안 생긴다)
                    cap = getattr(frame, "captured_at", 0.0) or None  # 처리 시각이 아니라 프레임을 잡은 시각으로 앞뒤를 가린다
                    round0 = self._startchain.round
                    sp_msgs, sp_hold = screen_gift_step(self._startpick, self._startchain, self._bonuschain, result, cap)
                    sync_pending(self._pending_store, self._startchain, round0)
                    for m in sp_msgs:
                        self.out_q.put(m)  # 시작 선택 메시지는 획득("gifts") 메시지보다 먼저 가야 1층에 중복 기록되지 않는다
                    self._save_acquire_evidence(frame.image, result, tracker, analyzer)
                    self._save_unconfirmed_popup(frame.image, analyzer, tracker)
                    action = tracker.step(result)
                    self._eager = tracker.state.floor is None or bool(result.is_shop_or_rest)
                    for gid, im in (result.icons or {}).items():  # 일반 기프트 그림은 처음 볼 때 한 번 저장
                        try:
                            self.repo.save_user_icon(gid, im)
                        except Exception:  # noqa: BLE001
                            log.exception("기프트 그림 저장 실패")
                    route_ids = (set(result.newly_acquired) | set(result.route_gifts)) - sp_hold  # 확인 카드로 넘긴 늦은 획득은 일반 저장을 보류한다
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
