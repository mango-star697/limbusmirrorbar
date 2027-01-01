"""시작 선택 기프트의 '확정' 판단.

시작 선택 화면 오른쪽 패널은 고르는 도중에도 바뀐다. 그래서 화면에 보이는 값을 바로 적지 않는다.
- 자동 저장(auto): 시작 선택 프레임 바로 다음 프레임이 획득 화면이고, 캡처 시각 순서가 맞고, 20초 안일 때만.
- 확인(ask): 순서·시각이 불확실하거나(만료·사이에 미분류/다른 화면이 낌·캡처 순서 뒤바뀜·시각 없음) 선택 화면에 다시 들어갔으면
  저장하지 않고 거던바 안의 확인 카드로 사용자에게 맡긴다 (조용히 버리지 않는다).
순서와 만료는 처리 시각이 아니라 프레임을 잡은 시각(cap)으로 판단한다. 판마다 자동 저장은 한 번."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

EXPIRE = 30.0  # 마지막 선택 화면을 잡은 시각(기준)에서 이 시간을 넘으면 자동 저장하지 않고 확인 카드로 맡긴다
SLOTS = 3
Outcome = Tuple[str, List[str], int, str]  # (mode "auto"/"ask", 칸 순서의 id, 못 읽은 칸 수, 사유)


class StartPickConfirm:
    def __init__(self) -> None:
        self.new_run()

    def new_run(self) -> None:
        """새 판: 대기 목록·자동 저장 기록·진입 기록을 모두 비운다."""
        self.done = False      # 이 판에서 자동 저장했다
        self._entered = False  # 이 판에서 선택 화면을 이미 본 적이 있다
        self.reset()

    def reset(self) -> None:
        self._counts: Dict[Tuple[str, ...], int] = {}
        self._last_at: Dict[Tuple[str, ...], int] = {}
        self._n = 0
        self._pick_cap: Optional[float] = None  # 선택 화면을 마지막으로 잡은 시각
        self._last_cap: Optional[float] = None  # 지금까지 받은 가장 늦은 캡처 시각
        self._pending = False
        self._adj = False        # 바로 앞 프레임이 시작 선택 화면이었는가
        self._reentry = False    # 선택 화면에 다시 들어왔다
        self._disorder = False   # 캡처 시각이 거꾸로 왔다 / 시각을 몰랐다

    def _best(self) -> Tuple[str, ...]:
        stable = [k for k, n in self._counts.items() if n >= 2]
        if stable:
            return max(stable, key=lambda k: self._last_at[k])
        return max(self._last_at, key=lambda k: self._last_at[k]) if self._last_at else ()

    def _finish(self, mode: str, reason: str) -> Outcome:
        ids = list(self._best())[:SLOTS]
        if mode == "auto":
            self.done = True
        self.reset()
        return mode, ids, max(0, SLOTS - len(ids)), reason

    def _stamp(self, cap: Optional[float]) -> None:
        if cap is None:
            self._disorder = True
            return
        if self._last_cap is not None and cap < self._last_cap:
            self._disorder = True
        else:
            self._last_cap = cap

    def feed(self, source: str, order: List[str], other: bool, new_run: bool, cap: Optional[float]) -> Optional[Outcome]:
        """프레임마다 부른다. source: 그 프레임의 화면 종류("startpick"/"acquire"/"" = 못 알아봄/그 밖),
        other: 선택·획득이 아닌 다른 화면으로 알아본 프레임인가, cap: 프레임을 잡은 시각(초, 단조 시계), 없으면 None."""
        if new_run:
            self.new_run()
        if source == "startpick":
            if cap is not None and self._pick_cap is not None and cap < self._pick_cap:
                return None  # 늦게 처리된 옛 선택 프레임: 기준 시각(마지막 선택 화면의 캡처 시각)을 덮지 못하게 버린다
            if not self._adj:
                if self._entered:  # 다시 들어왔다: 이전 목록은 버리고 새 목록은 확인을 거친다
                    saved_done = self.done
                    self.reset()
                    self.done = saved_done
                    self._reentry = True
                self._entered = True
            key = tuple(order)
            self._n += 1
            self._counts[key] = self._counts.get(key, 0) + 1
            self._last_at[key] = self._n
            self._stamp(cap)
            if cap is not None:
                self._pick_cap = cap  # 위에서 옛 프레임은 걸러서, 항상 가장 늦은 선택 화면의 시각이 된다
            self._pending, self._adj = True, True
            return None
        was_adj, self._adj = self._adj, False
        if not self._pending:
            return None
        if other:  # 선택 뒤에 다른 화면으로 넘어갔다: 맡긴다
            return self._finish("ask", "다른 화면으로 넘어가서 어느 목록인지 확실하지 않아요")
        if source == "acquire":
            self._stamp(cap)
            gap_ok = cap is not None and self._pick_cap is not None and 0 <= cap - self._pick_cap <= EXPIRE
            if self._reentry:
                return self._finish("ask", "선택 화면에 다시 들어와서 확실하지 않아요")
            if self._disorder or cap is None:
                return self._finish("ask", "화면을 잡은 시각 순서가 확실하지 않아요")
            if not was_adj:
                return self._finish("ask", "선택 화면과 획득 화면 사이에 알아보지 못한 화면이 있었어요")
            if not gap_ok:
                return self._finish("ask", "선택하고 획득까지 너무 오래 걸렸어요")
            if self.done:  # 판마다 자동 저장은 한 번
                return self._finish("ask", "이 판에서 이미 자동으로 기록했어요")
            return self._finish("auto", "")
        # 화면 종류를 못 알아본 프레임: 대기를 이어 가되 '바로 다음' 조건은 깨진다
        self._stamp(cap)
        if cap is not None and self._pick_cap is not None and cap - self._pick_cap > EXPIRE * 3:
            return self._finish("ask", "오래 지나서 확실하지 않아요")
        return None

CHAIN_SECONDS = 30.0
IDLE_COMMIT_SECONDS = 10.0  # 마지막 팝업을 잡은 지 이만큼 지나면 전환 화면이 안 와도 임시 보관분을 저장한다
PENDING_MAX_AGE = 6 * 3600  # 앱을 껐다 켰을 때 이보다 오래된 임시 보관분은 복구하지 않고 버린다


class PendingStore:
    """라운드가 끝나기 전 임시 보관분(저장을 미뤄 둔 시작 선택 메시지)을 파일에 같이 적어 둔다.
    앱을 꺼도 사라지지 않고, 다음 실행에서 load() 로 되살려 저장 경로로 보낸다."""

    def __init__(self, path) -> None:
        self.path = Path(path)
        self._sig = None

    def clear(self) -> None:
        """저장할 게 없어졌다(버림·새 판): 파일을 지운다."""
        self._sig = None
        try:
            self.path.unlink(missing_ok=True)
        except OSError:
            pass

    def ack(self, stash) -> None:
        """UI 가 저장을 마쳤다고 알렸다: 남은 임시 보관분이 없으면 파일을 지우고, 있으면 그 내용으로 다시 적는다."""
        if not stash:
            self.clear()
        else:
            self._sig = None
            self.sync(stash)

    def sync(self, stash) -> None:
        """임시 보관분이 있으면 파일에 적는다. 비었다고 파일을 지우지 않는다(저장 메시지를 UI 가 처리·확인하기 전에 지우면 안 된다)."""
        items = [{"kind": m.kind, "payload": m.payload, "text": m.text} for m in stash]
        if not items:
            return
        sig = json.dumps(items, ensure_ascii=False, default=list)
        if sig == self._sig:
            return
        self._sig = sig
        try:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"t": time.time(), "items": items}, ensure_ascii=False, default=list), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError:
            pass

    def load(self, now: Optional[float] = None) -> list:
        """[(kind, payload, text)] — 너무 오래됐거나 깨졌으면 파일을 지우고 빈 목록. 정상이면 파일은 그대로 둔다
        (UI 가 사용자 확인으로 저장·무시를 마친 뒤 ack 로 지운다)."""
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            if self.path.exists():
                self.clear()
            return []
        self._sig = None
        if not isinstance(raw, dict) or ((now or time.time()) - float(raw.get("t", 0) or 0)) > PENDING_MAX_AGE:
            self.clear()
            return []
        out = []
        for it in raw.get("items") or []:
            try:
                k, p = str(it["kind"]), it.get("payload")
            except (KeyError, TypeError, AttributeError):
                continue
            if k not in ("startpick_confirm", "startpick_gift"):
                continue
            if k == "startpick_gift" and isinstance(p, list) and len(p) == 2:
                p = (str(p[0]), int(p[1]))
            elif k == "startpick_confirm" and isinstance(p, list) and len(p) == 3:
                p = ([str(g) for g in p[0]], int(p[1]), str(p[2]))
            else:
                continue
            out.append((k, p, str(it.get("text", ""))))
        return out


class StartChoiceChain:
    """시작 기프트 고르기(카드 3장 + '선택 N/3') 화면을 본 뒤 이어지는 획득 팝업을 시작 선택 기프트로 본다.

    이 화면에서 고른 기프트는 곧바로 획득 팝업으로 하나씩 뜨므로, 팝업에 찍힌 기프트가 가장 확실한 확정이다.
    조건: 직전까지 카드 화면(start_choice 가 있는 프레임)이 보였고, 그 뒤 다른 화면이 끼지 않았고,
    캡처 시각으로 CHAIN_SECONDS 안일 것. (화면 종류를 못 알아본 프레임은 팝업이 넘어가는 순간이라 끼어도 이어 본다.)"""

    def __init__(self) -> None:
        self.new_run()

    def new_run(self) -> None:
        self._active = False
        self._cap: Optional[float] = None  # 기준 시각: 마지막 선택 화면의 캡처 시각 (획득마다 늘리지 않는다)
        self.ids: List[str] = []
        self.late: List[str] = []  # 기준에서 CHAIN_SECONDS 를 넘겨 뜬 팝업의 기프트 (자동 저장하지 않고 확인 카드로)
        self.asked = False  # 이 라운드에서 확인 요청을 이미 보냈다
        self.restored = False  # 지난 실행의 임시 보관분을 확인 카드로 띄워 둔 상태 (0/3 이 오면 버리고 새 회차로)
        self.last_popup: Optional[float] = None  # 마지막 팝업 프레임의 캡처 시각 (임시 보관분 자동 저장 기준)
        self.stash: list = []  # 라운드가 끝났다고 알 때까지 저장을 미뤄 둔 메시지 (확정·기프트)
        self.round = 0  # '선택 0/3' 으로 다시 시작한 횟수 (고르기가 처음부터 다시 시작되면 앞 줄은 버린다)

    def feed(self, start_choice: Optional[int], acquired, other: bool, new_run: bool, cap: Optional[float]) -> List[str]:
        """프레임마다 부른다. 이번 프레임에서 새로 시작 선택으로 확정된 기프트 id 목록을 돌려준다."""
        if new_run:
            self.new_run()
        if start_choice is not None:
            if cap is not None and self._cap is not None and cap < self._cap:
                return []  # 늦게 처리된 옛 선택 프레임은 기준 시각을 덮지 못한다
            if start_choice == 0 and (self.ids or self.restored):  # 3/3 까지 갔다가 0/3 으로 돌아왔다: 새 고르기 시작
                self.ids, self.round, self.asked, self.stash = [], self.round + 1, False, []  # 앞 라운드의 미뤄 둔 저장은 버린다
                self.restored = False
            self.late = []
            self._active, self._cap = True, cap
            return []
        if other:
            self._active = False
            return []
        if not self._active:
            return []
        if cap is None or self._cap is None or cap < self._cap:
            self._active = False  # 시각을 모르거나 순서가 거꾸로다: 잇지 않는다
            return []
        new = [g for g in sorted(acquired or ()) if g not in self.ids and g not in self.late]
        if cap - self._cap > CHAIN_SECONDS:  # 기준에서 너무 멀다: 자동 저장하지 않고 따로 모아 확인을 받는다
            self.late += new
            return []
        self.ids += new
        return new

    def take_late(self) -> List[str]:
        out, self.late = self.late, []
        return out
