"""시작 기프트 고르기(카드 3장 + '선택 N/3') 화면 -> 획득 팝업 3개 -> 시작 선택 기록. 실제 영상 프레임 재현 포함."""
import glob
import os
import pathlib
import re
import tempfile
import unittest

from geodeonbar.analyzer import choice_counter
from geodeonbar.startpick import CHAIN_SECONDS, IDLE_COMMIT_SECONDS, PendingStore, StartChoiceChain, StartPickConfirm

A, B, C, D = (f"gift_0000000{i}" for i in range(1, 5))
FRAMES = pathlib.Path(os.environ.get("TEMP", ".")) / "lmb_video_probe" / "fine"  # 사장님 영상 프레임 (저장소에 넣지 않았다)


class CounterTests(unittest.TestCase):
    def test_counter_reads_n_of_3(self):
        for text, n in [("선택|0/3", 0), ("선의 1/3", 1), ("선택 3/3", 3), ("선택 2 / 3", 2)]:
            self.assertEqual(choice_counter(text), n, text)
        self.assertEqual(choice_counter("선택|3"), -1)  # 숫자는 못 믿지만 카드 화면
        for text in ["", "선택하지 않음", "확인", "1/3", "선택 4/3", "획득 E.G.O 기프트"]:
            self.assertIsNone(choice_counter(text), text)


class ChainTests(unittest.TestCase):
    def test_popups_after_card_screen_are_start_picks(self):
        c = StartChoiceChain()
        self.assertEqual(c.feed(0, set(), False, False, 1.0), [])
        self.assertEqual(c.feed(3, set(), False, False, 5.0), [])
        self.assertEqual(c.feed(None, {A}, False, False, 6.0), [A])
        self.assertEqual(c.feed(None, {A}, False, False, 6.3), [])        # 같은 팝업이 여러 프레임
        self.assertEqual(c.feed(None, set(), False, False, 7.0), [])       # 미분류(전환) 프레임은 끼어도 된다
        self.assertEqual(c.feed(None, {B}, False, False, 8.0), [B])
        self.assertEqual(c.ids, [A, B])

    def test_popup_without_card_screen_is_not_a_pick(self):
        c = StartChoiceChain()
        self.assertEqual(c.feed(None, {A}, False, False, 1.0), [])

    def test_other_screen_or_old_or_disordered_breaks_chain(self):
        c = StartChoiceChain()
        c.feed(3, set(), False, False, 1.0)
        self.assertEqual(c.feed(None, set(), True, False, 2.0), [])       # 다른 화면
        self.assertEqual(c.feed(None, {A}, False, False, 3.0), [])
        c.feed(3, set(), False, False, 10.0)
        self.assertEqual(c.feed(None, {A}, False, False, 10.0 + CHAIN_SECONDS + 1), [])  # 너무 오래됨
        c.feed(3, set(), False, False, 100.0)
        self.assertEqual(c.feed(None, {B}, False, False, 99.0), [])       # 캡처 시각이 거꾸로
        c.feed(3, set(), False, False, 200.0)
        self.assertEqual(c.feed(None, {B}, False, False, None), [])       # 시각을 모른다

    def test_restart_from_zero_starts_new_round_and_new_run_clears(self):
        c = StartChoiceChain()
        c.feed(3, set(), False, False, 1.0); c.feed(None, {A, B}, False, False, 2.0)
        r0 = c.round
        c.feed(0, set(), False, False, 5.0)
        self.assertEqual((c.round, c.ids), (r0 + 1, []))
        self.assertEqual(c.feed(None, {C}, False, False, 6.0), [C])
        c.feed(None, set(), False, True, 7.0)  # 새 판
        self.assertEqual((c.round, c.ids), (0, []))


class IdleCommitPersistLogTests(unittest.TestCase):
    @staticmethod
    def _res(_unused=None, **kw):
        return ReferenceTimeTests._res(None, **kw)

    def _pick_popups(self, app, sp, c, popups=((15.0, A), (16.0, B), (17.0, C))):
        from geodeonbar.worker import start_pick_step
        out = []
        start_pick_step(sp, c, self._res(None, gift_source="startchoice", start_choice=3, panel_order=[A, B, C]), 14.0)
        for cap, g in popups:
            m, h = start_pick_step(sp, c, self._res(None, gift_source="acquire", route_gifts={g}), cap)
            out += m
            self.assertEqual(h, {g})   # 일반 저장은 미뤄 둔다
            for x in m:
                app._handle(x)
        return out

    def test_commit_after_10s_even_without_transition_screen(self):
        from geodeonbar.worker import start_pick_step
        app, _ = _ui(); c, sp = StartChoiceChain(), StartPickConfirm()
        self.assertEqual(self._pick_popups(app, sp, c), [])
        self.assertEqual(app.routes.start_group(), [])                          # 아직 임시 보관
        m, _h = start_pick_step(sp, c, self._res(None, gift_source="startchoice", start_choice=3, panel_order=[A, B, C]), 17.0 + IDLE_COMMIT_SECONDS - 0.5)
        self.assertEqual(m, [])                                                  # 9.5초: 아직
        m, _h = start_pick_step(sp, c, self._res(None, gift_source="startchoice", start_choice=3, panel_order=[A, B, C]), 17.0 + IDLE_COMMIT_SECONDS)
        for x in m:
            app._handle(x)
        self.assertEqual(app.routes.gifts[-1], [A, B, C])                        # 전환 화면 없이 10초 뒤 저장
        self.assertEqual(app.decks.decks[0].observed, [A, B, C])
        self.assertNotIn(1, app.routes.gifts)

    def test_zero_of_three_after_autosave_starts_new_round(self):
        from geodeonbar.worker import start_pick_step
        app, _ = _ui(); c, sp = StartChoiceChain(), StartPickConfirm()
        self._pick_popups(app, sp, c)
        m, _h = start_pick_step(sp, c, self._res(None), 20.0)                    # 전환 프레임: 저장
        for x in m:
            app._handle(x)
        self.assertEqual(app.routes.gifts[-1], [A, B, C])
        m, _h = start_pick_step(sp, c, self._res(None, gift_source="startchoice", start_choice=0, panel_order=[]), 40.0)
        self.assertIn("startpick_reset", [x.kind for x in m])                    # 새 회차
        for x in m:
            app._handle(x)
        self.assertEqual(app.routes.start_group(), [])                           # 앞 회차(자동 저장분)는 지워진다
        self.assertEqual(app.decks.decks[0].observed, [])
        self.assertEqual(c.round, 1)

    def test_pending_file_kept_until_ui_ack_then_deleted(self):
        from geodeonbar.worker import Msg, start_pick_step, sync_pending
        d = pathlib.Path(tempfile.mkdtemp())
        f = d / "startpick_pending.json"
        store = PendingStore(f)
        app, _ = _ui(); c, sp = StartChoiceChain(), StartPickConfirm()
        self._pick_popups(app, sp, c)
        sync_pending(store, c, c.round)
        self.assertTrue(f.exists())
        r0 = c.round
        m, _h = start_pick_step(sp, c, self._res(None), 30.0)   # 라운드 끝: 저장 메시지가 나간다
        sync_pending(store, c, r0)
        self.assertTrue(f.exists())                              # 아직 UI 가 확인하지 않았다: 지우지 않는다
        for x in m:
            app._handle(x)
        self.assertEqual(app.routes.gifts[-1], [A, B, C])
        sent = []
        app.worker = type("W", (), {"command": staticmethod(sent.append)})()
        app._flush_pending_ack()
        self.assertEqual(sent, ["startpick_ack"])                # UI 가 저장을 확인하고 나서 워커에 알린다
        store.ack(c.stash)                                       # 워커가 ack 를 받아 처리
        self.assertFalse(f.exists())
        app._flush_pending_ack()
        self.assertEqual(sent, ["startpick_ack"])                # 한 번만

    def _restore(self, store, chain):
        """Worker._restore_pending 을 그대로 호출한다."""
        import queue
        from types import SimpleNamespace
        from geodeonbar.worker import Worker
        w = SimpleNamespace(_pending_store=store, _startchain=chain, out_q=queue.Queue(), posted=[])
        w._post = lambda *a, **k: w.posted.append(a)
        Worker._restore_pending(w)
        return [w.out_q.get_nowait() for _ in range(w.out_q.qsize())], w

    def test_pending_old_or_broken_file_is_dropped(self):
        d = pathlib.Path(tempfile.mkdtemp())
        f = d / "p.json"
        f.write_text("{깨진 파일", encoding="utf-8")
        self.assertEqual(PendingStore(f).load(), [])
        f.write_text('{"t": 1, "items": [{"kind": "startpick_gift", "payload": ["gift_00000001", 0], "text": ""}]}', encoding="utf-8")
        self.assertEqual(PendingStore(f).load(), [])                              # 6시간 넘은 것은 복구하지 않는다

    def test_log_has_capture_and_judged_times(self):
        from geodeonbar.worker import start_pick_step
        app, _ = _ui(); c, sp = StartChoiceChain(), StartPickConfirm()
        with self.assertLogs("geodeonbar", level="INFO") as cm:
            self._pick_popups(app, sp, c)
            for x in start_pick_step(sp, c, self._res(None), 20.0)[0]:
                app._handle(x)
        text = "\n".join(cm.output)
        for word in ("자동 확정 보류", "팝업 기프트 보류", "저장(전환 화면)", "캡처=", "판정=", "처리 startpick_gift"):
            self.assertIn(word, text)


class ReleaseHeldTests(unittest.TestCase):
    def _late_card(self, app):
        from types import SimpleNamespace
        from geodeonbar.worker import start_pick_step
        res = ReferenceTimeTests._res
        c, sp = StartChoiceChain(), StartPickConfirm()
        start_pick_step(sp, c, res(None, gift_source="startchoice", start_choice=3, panel_order=[A, B, C]), 10.0)
        for cap, g in ((41.0, A), (42.0, B), (43.0, C)):
            msgs, hold = start_pick_step(sp, c, res(None, gift_source="acquire", route_gifts={g}), cap)
            for m in msgs:
                app._handle(m)

    def test_dismiss_after_floor_record_still_saves_all_three(self):
        app, _ = _ui()
        self._late_card(app)
        app.routes.observe(1, "pack_x", "팩")      # 카드가 열린 사이 1층 팩 기록이 생겼다
        self.assertTrue(app.routes.current)
        app._pick_ask_dismiss()
        self.assertEqual(sorted(app.routes.gifts.get(1, [])), sorted([A, B, C]))

    def test_late_hold_without_card_goes_to_floor_record(self):
        from geodeonbar.worker import Msg
        app, _ = _ui()
        app.routes.observe(1, "pack_x", "팩")
        app._handle(Msg("startpick_hold", payload=[A, B]))   # 카드가 없을 때 들어온 늦은 보류
        self.assertEqual(sorted(app.routes.gifts.get(1, [])), sorted([A, B]))


class ReferenceTimeTests(unittest.TestCase):
    def test_stale_card_frame_does_not_move_the_reference_back(self):
        c = StartChoiceChain()
        c.feed(3, set(), False, False, 100.0)
        c.feed(2, set(), False, False, 90.0)  # 늦게 처리된 옛 선택 프레임
        self.assertEqual(c.feed(None, {A}, False, False, 125.0), [A])      # 기준은 여전히 100초
        self.assertEqual(c.feed(None, {B}, False, False, 131.0), [])        # 100 + 30 초과
        self.assertEqual(c.take_late(), [B])

    def test_reference_is_not_extended_by_each_acquire(self):
        c = StartChoiceChain()
        c.feed(3, set(), False, False, 0.0)
        self.assertEqual(c.feed(None, {A}, False, False, 20.0), [A])
        self.assertEqual(c.feed(None, {B}, False, False, 40.0), [])         # A 가 20초에 받아졌어도 기준은 0초
        self.assertEqual(c.take_late(), [B])

    def test_confirm_state_ignores_stale_card_frame_and_asks_after_30s(self):
        from geodeonbar.startpick import EXPIRE
        self.assertEqual(EXPIRE, 30.0)
        s = StartPickConfirm()
        s.feed("startpick", [A, B, C], False, False, 100.0)
        s.feed("startpick", [D], False, False, 90.0)                       # 옛 프레임은 목록·기준 어디에도 못 들어간다
        self.assertEqual(s.feed("acquire", [], False, False, 120.0), ("auto", [A, B, C], 0, ""))
        s2 = StartPickConfirm()
        s2.feed("startpick", [A, B, C], False, False, 100.0)
        mode, ids, _m, why = s2.feed("acquire", [], False, False, 131.0)
        self.assertEqual((mode, ids), ("ask", [A, B, C]))

    def _res(self, **kw):
        from types import SimpleNamespace
        base = dict(gift_source="", start_choice=None, panel_order=[], panel_missed=0, blessings=None, newly_acquired=set(),
                    route_gifts=set(), is_dungeon_map=False, is_shop_or_rest=False, floor=None, pack_select=None)
        base.update(kw)
        return SimpleNamespace(**base)

    def test_late_acquire_asks_once_holds_general_save_and_attaches_to_pick(self):
        from geodeonbar.worker import Msg, start_pick_step
        c, sp = StartChoiceChain(), StartPickConfirm()
        app, shown = _ui()
        card = self._res(gift_source="startchoice", start_choice=3, panel_order=[A, B, C])
        sp_msgs, _h = start_pick_step(sp, c, card, 10.0)
        self.assertEqual(sp_msgs, [])
        asks, holds = 0, set()
        for cap, gid in ((41.0, A), (42.0, B), (43.0, C)):   # 캡처 간격 31초 이상 늦은 획득, 이어서 32·33초
            msgs, hold = start_pick_step(sp, c, self._res(gift_source="acquire", route_gifts={gid}), cap)
            asks += sum(1 for m in msgs if m.kind == "startpick_ask")
            holds |= hold
            self.assertEqual(hold, {gid})                      # 일반 저장(gifts 메시지)에서 빠지는 기프트
            self.assertNotIn("startpick_gift", [m.kind for m in msgs])
            for m in msgs:
                app._handle(m)
            # 워커처럼: 보류한 기프트는 일반 gifts 메시지로 보내지 않는다
            ids = {gid} - hold
            if ids:
                app._handle(Msg("gifts", "acquire", payload=(ids, None)))
        self.assertEqual(asks, 1)                              # 확인 요청은 한 번만 (32·33초에 다시 나오지 않는다)
        self.assertNotIn(1, app.routes.gifts)                  # 1층에 바로 저장되지 않았다
        self.assertEqual(app._pick_ask["ids"], [A, B, C])      # 카드는 한 번 뜬 목록 그대로 (1개로 덮이지 않는다)
        self.assertEqual(sorted(app._pick_ask["held"]), sorted([A, B, C]))
        app._pick_ask_confirm([A, B, C])
        self.assertEqual(app.routes.gifts[-1], [A, B, C])      # 카드의 기록이 시작 선택에 붙는다
        self.assertNotIn(1, app.routes.gifts)

    def test_late_acquire_dismiss_releases_held_to_normal_path(self):
        from geodeonbar.worker import start_pick_step
        c, sp = StartChoiceChain(), StartPickConfirm()
        app, _ = _ui()
        start_pick_step(sp, c, self._res(gift_source="startchoice", start_choice=3, panel_order=[A]), 10.0)
        msgs, hold = start_pick_step(sp, c, self._res(gift_source="acquire", route_gifts={A}), 50.0)
        for m in msgs:
            app._handle(m)
        app._pick_ask_dismiss()
        self.assertEqual(app.routes.gifts.get(1), [A])         # 무시해도 받은 기프트는 일반 경로로 남는다
        self.assertEqual(app.routes.start_group(), [])


def _ui():
    from types import SimpleNamespace
    from geodeonbar.decks import DeckStore
    from geodeonbar.repository import PackRepository
    from geodeonbar.routes import RouteLog
    from geodeonbar.ui import App
    root = pathlib.Path(__file__).resolve().parent.parent
    d = pathlib.Path(tempfile.mkdtemp())
    shown = []
    st = DeckStore(d / "decks.json")
    st.add("덱")
    fake = SimpleNamespace(routes=RouteLog(d / "routes.json", confirm=1), decks=st, _deck_win=None, _route_win=None,
                           repo=PackRepository(root / "LimbusOverlay"), info_var=SimpleNamespace(set=shown.append),
                           _refresh_routes=lambda keep=True: None, _pick_ask=None, _pick_round=None,
                           _synth_follow=lambda ids: None)
    fake._show_pick_card = lambda: shown.append("카드 표시")
    fake._hide_pick_card = lambda: None
    for name in ("_on_observed", "_on_start_choice_gift", "_apply_start_pick", "_ask_start_pick", "_reset_start_pick_round",
                 "_hold_late_gifts", "_release_held", "_on_bonus_gift", "_reset_bonus_round", "_flush_pending_ack", "_pick_ask_confirm", "_pick_ask_dismiss", "_handle"):
        setattr(fake, name, getattr(App, name).__get__(fake))
    fake._start_pick_note = App._start_pick_note
    return fake, shown


class UiTests(unittest.TestCase):
    def test_three_gifts_recorded_in_order_and_deck_and_no_duplicate_on_floor_one(self):
        from geodeonbar.worker import Msg
        app, shown = _ui()
        for i, g in enumerate([A, B, C]):
            app._handle(Msg("startpick_gift", payload=(g, 0)))
            self.assertIn(f"시작 선택 {i + 1}/3", shown[-1])
            app._handle(Msg("gifts", "acquire", payload=({g}, None)))  # 같은 팝업의 획득 메시지가 이어서 온다
        self.assertEqual(app.routes.gifts[-1], [A, B, C])
        self.assertNotIn(1, app.routes.gifts)  # 1층 기프트로 중복 기록되지 않는다
        self.assertEqual(app.decks.decks[0].observed, [A, B, C])

    def test_new_round_replaces_previous_pick(self):
        from geodeonbar.worker import Msg
        app, _ = _ui()
        app._handle(Msg("startpick_gift", payload=(A, 0)))
        app._handle(Msg("startpick_gift", payload=(B, 0)))
        for g in (C, D):
            app._handle(Msg("startpick_gift", payload=(g, 1)))
        self.assertEqual(app.routes.gifts[-1], [C, D])
        self.assertEqual(app.decks.decks[0].observed, [C, D])


class PanelThenPopupsTests(unittest.TestCase):
    """'선택한 E.G.O 기프트' 패널(startpick) 뒤에 팝업이 이어지는 실제 순서 (카드 숫자 없음): 1층에 먼저 적히면 안 된다."""

    @staticmethod
    def _res(**kw):
        return ReferenceTimeTests._res(None, **kw)

    def test_popups_after_panel_are_held_and_saved_as_start_pick(self):
        from geodeonbar.worker import start_pick_step
        app, _ = _ui(); c, sp = StartChoiceChain(), StartPickConfirm()
        m, h = start_pick_step(sp, c, self._res(gift_source="startpick", panel_order=[A, B, C], route_gifts={A, B, C}, observed={A, B, C}), 14.0)
        self.assertEqual(h, set())
        for cap, g in ((15.0, A), (15.4, B), (16.7, C)):
            m, h = start_pick_step(sp, c, self._res(gift_source="acquire", route_gifts={g}), cap)
            self.assertEqual(h, {g})                                   # 일반 저장(1층)은 첫 팝업부터 미룬다
            for x in m:
                app._handle(x)
        m, _h = start_pick_step(sp, c, self._res(), 18.0)             # 전환 화면
        for x in m:
            app._handle(x)
        self.assertEqual(app.routes.gifts.get(-1), [A, B, C])
        self.assertNotIn(1, app.routes.gifts)

    def test_confirm_moves_gifts_already_on_floor_one(self):
        app, shown = _ui()
        r = app.routes
        r.gifts[1] = [A, B, "gift_000000f1"]
        r.gifts[-1] = [C]
        app._apply_start_pick([A, B, C], 0)
        self.assertEqual(r.gifts[-1], [C, A, B])
        self.assertEqual(r.gifts[1], ["gift_000000f1"])               # 1층의 진짜 획득은 그대로
        self.assertEqual(r.last_moved, 2)
        self.assertIn("1층에 먼저 적혀 있던 2개는 시작 선택으로 옮겼어요", shown[-1])

    def test_confirm_keeps_other_floors_and_manual_list(self):
        app, _ = _ui()
        r = app.routes
        r.gifts[2] = [A]
        self.assertEqual(r.confirm_start_pick([A, B]), 1)             # 2층 기록은 건드리지 않는다
        self.assertEqual(r.gifts[2], [A])
        r2 = _ui()[0].routes
        r2.gifts[1] = [A]
        r2._start_manual = True
        self.assertEqual(r2.confirm_start_pick([A]), 0)
        self.assertEqual(r2.gifts[1], [A])

    def test_note_wording(self):
        from geodeonbar.ui import App
        n = App._start_pick_note(3, 3, 0, 2)
        self.assertIn("1층에 먼저 적혀 있던 2개", n)
        self.assertNotIn("이미 적혀", n)


@unittest.skipUnless(FRAMES.is_dir(), "영상 프레임 폴더가 없다")
class VideoReproTests(unittest.TestCase):
    """사장님 영상(1438x848) 프레임 -> 분석기(실제 윈도우 OCR) -> 연결 규칙 -> 실제 메시지 처리."""

    @classmethod
    def setUpClass(cls):
        from geodeonbar.ocr import OcrUnavailable, create_ocr
        try:
            cls.ocr = create_ocr()
        except OcrUnavailable as e:
            raise unittest.SkipTest(str(e))

    def _run(self, lo, hi):
        from PIL import Image
        from geodeonbar.analyzer import ScreenAnalyzer
        from geodeonbar.repository import PackRepository
        from geodeonbar.startpick import StartPickConfirm
        from geodeonbar.worker import Msg, start_pick_step
        root = pathlib.Path(__file__).resolve().parent.parent
        an = ScreenAnalyzer(PackRepository(root / "LimbusOverlay"), self.ocr)
        chain, sp = StartChoiceChain(), StartPickConfirm()
        app, shown = _ui()
        kinds, results, snaps = [], [], {}
        for p in sorted(glob.glob(str(FRAMES / "f*.png"))):
            t = float(re.search(r"f(\d+\.\d)", os.path.basename(p)).group(1))
            if not lo <= t <= hi:
                continue
            res = an.analyze_frame(Image.open(p).convert("RGB"))
            results.append((t, res))
            msgs, hold = start_pick_step(sp, chain, res, t)  # 워커와 같은 규칙
            for m in msgs:
                kinds.append(m.kind)
                app._handle(m)
            acq = ((set(res.newly_acquired) | set(res.route_gifts)) if res.gift_source == "acquire" else set()) - hold
            if acq:
                app._handle(Msg("gifts", "acquire", payload=(acq, res.floor)))
            snaps[t] = ({k: list(v) for k, v in app.routes.gifts.items()}, list(app.routes.unknown), list(app.decks.decks[0].observed))
        app.kinds, app.results, app.snaps, app.chain, app.sp = kinds, results, snaps, chain, sp
        return app, kinds

    def test_card_screen_is_detected_by_the_counter(self):
        from PIL import Image
        from geodeonbar.analyzer import ScreenAnalyzer
        from geodeonbar.repository import PackRepository
        root = pathlib.Path(__file__).resolve().parent.parent
        an = ScreenAnalyzer(PackRepository(root / "LimbusOverlay"), self.ocr)
        got = {t: an.analyze_frame(Image.open(FRAMES / f"f{t}.png").convert("RGB")).start_choice for t in ("003.0", "004.2", "010.5", "014.1")}
        self.assertEqual(got, {"003.0": 0, "004.2": 1, "010.5": 0, "014.1": 3})

    def test_card_frames_carry_the_chosen_gift_list(self):
        from PIL import Image
        from geodeonbar.analyzer import ScreenAnalyzer
        from geodeonbar.repository import PackRepository
        root = pathlib.Path(__file__).resolve().parent.parent
        an = ScreenAnalyzer(PackRepository(root / "LimbusOverlay"), self.ocr)
        r = an.analyze_frame(Image.open(FRAMES / "f014.1.png").convert("RGB"))  # 선택 3/3, 세 장 모두 골라진 화면
        self.assertEqual((r.gift_source, r.start_choice), ("startchoice", 3))
        self.assertEqual(r.panel_order, ["gift_00002389", "gift_00002381", "gift_000023b7"])  # 장식된 편자, 녹슨 입마개, 목공용 대못
        self.assertEqual(r.panel_missed, 0)
        r0 = an.analyze_frame(Image.open(FRAMES / "f010.5.png").convert("RGB"))  # 선택 0/3: 고른 카드 없음
        self.assertEqual((r0.start_choice, r0.panel_order), (0, []))

    def test_second_round_select_three_then_three_popups_saved(self):
        app, kinds = self._run(8.4, 21.0)
        self.assertIn("startpick_confirm", kinds)   # 카드 화면의 선택 3개 -> 바로 다음 획득 화면에서 자동 확정
        self.assertNotIn("startpick_ask", kinds)    # 확인 카드는 필요 없었다
        want = ["gift_00002389", "gift_00002381", "gift_000023b7"]
        self.assertEqual(app.routes.gifts[-1], want)
        self.assertNotIn(1, app.routes.gifts)
        self.assertEqual(app.decks.decks[0].observed, want)

    def test_whole_clip_new_round_replaces_first_round(self):
        app, kinds = self._run(0.0, 24.0)
        self.assertEqual(app.routes.gifts[-1], ["gift_00002389", "gift_00002381", "gift_000023b7"])

    def test_first_round_gifts_leave_no_trace_anywhere(self):
        """1회차 팝업(물리 간섭 보호장·모조발전기)은 실제로 받지 않았다: 어느 저장소에도 없어야 하고, 새 라운드(8.4초)에 바로 사라져야 한다."""
        app, kinds = self._run(0.0, 24.0)
        first = {"gift_0000238b", "gift_000023af"}

        def placed(snap):
            gifts, unknown, deck = snap
            return ({g for ids in gifts.values() for g in ids} | set(unknown) | set(deck)) & first

        for t, snap in sorted(app.snaps.items()):
            self.assertFalse(placed(snap), t)       # 1회차 팝업이 뜬 6.6·7.2초 직후부터 끝까지 어느 저장소에도 한 번도 없다
        want = {"gift_00002389", "gift_00002381", "gift_000023b7"}
        self.assertFalse(want & {g for ids in app.snaps[20.1][0].values() for g in ids})   # 2회차는 라운드가 끝나기 전엔 적지 않는다
        self.assertEqual(want, set(app.snaps[20.7][0][-1]))                                # 전환 프레임(20.7초)에서 한꺼번에 저장
        self.assertNotIn(1, app.routes.gifts)
        self.assertFalse(app.routes.current)
        self.assertFalse(any(r.newly_acquired & first for _t, r in app.results))
        self.assertNotIn("startpick_ask", kinds)

    def test_video_idle_commit_without_transition_frame(self):
        """영상을 마지막 팝업(20.1)·카드 3/3 프레임(20.4)에서 끊고, 전환 화면 없이 10초가 지난 카드 프레임만 이어 준다."""
        from geodeonbar.worker import start_pick_step
        app, kinds = self._run(8.4, 20.4)
        want = ["gift_00002389", "gift_00002381", "gift_000023b7"]
        self.assertFalse(app.routes.gifts.get(-1))                                # 저장 전
        last = ReferenceTimeTests._res(None, gift_source="startchoice", start_choice=3, panel_order=want)
        m, _h = start_pick_step(app.sp, app.chain, last, 20.1 + IDLE_COMMIT_SECONDS + 0.2)
        for x in m:
            app._handle(x)
        self.assertEqual(app.routes.gifts[-1], want)
        self.assertEqual(app.decks.decks[0].observed, want)

    def _frames(self, an, lo, hi):
        from PIL import Image
        for p in sorted(glob.glob(str(FRAMES / "f*.png"))):
            tt = float(re.search(r"f(\d+\.\d)", os.path.basename(p)).group(1))
            if lo <= tt <= hi:
                yield tt, an.analyze_frame(Image.open(p).convert("RGB"))

    def test_video_exit_after_7_2s_and_restart(self):
        """7.2초 직후 앱 종료 -> 재시작: 복구분은 자동 저장되지 않고 확인 카드로만 뜨고, 8.4초 0/3 에서 새 회차 메시지가 나와 버려진다."""
        from geodeonbar.analyzer import ScreenAnalyzer
        from geodeonbar.repository import PackRepository
        from geodeonbar.startpick import StartPickConfirm
        from geodeonbar.worker import Msg, start_pick_step, sync_pending
        root = pathlib.Path(__file__).resolve().parent.parent
        an = ScreenAnalyzer(PackRepository(root / "LimbusOverlay"), self.ocr)
        d = pathlib.Path(tempfile.mkdtemp())
        f = d / "startpick_pending.json"
        # --- 1차 실행: 0 ~ 7.2초
        store1 = PendingStore(f)
        c1, sp1 = StartChoiceChain(), StartPickConfirm()
        for tt, res in self._frames(an, 0.0, 7.2):
            r0 = c1.round
            start_pick_step(sp1, c1, res, tt)
            sync_pending(store1, c1, r0)
        self.assertTrue(f.exists())                              # 임시 보관분이 파일에 남았다
        # --- 앱 종료, 2차 실행
        store2 = PendingStore(f)
        c2, sp2 = StartChoiceChain(), StartPickConfirm()
        app, _ = _ui()
        msgs, w = IdleCommitPersistLogTests._restore(None, store2, c2)
        self.assertEqual([m.kind for m in msgs], ["startpick_ask"])      # 자동 저장(confirm/gift)이 아니라 확인 카드
        for m in msgs:
            app._handle(m)
        self.assertEqual(sorted(app._pick_ask["ids"]), ["gift_0000238b", "gift_000023af"])
        self.assertEqual(app.routes.start_group(), [])
        self.assertEqual(app.decks.decks[0].observed, [])
        self.assertTrue(f.exists())                              # UI 가 확인하기 전에는 파일이 남아 있다
        self.assertTrue(c2.restored)
        kinds = []
        for tt, res in self._frames(an, 7.5, 24.0):
            r0 = c2.round
            ms, hold = start_pick_step(sp2, c2, res, tt)
            sync_pending(store2, c2, r0)
            for m in ms:
                kinds.append((tt, m.kind))
                app._handle(m)
            if tt == 8.4:
                self.assertIn((8.4, "startpick_reset"), kinds)    # 복구분이 새 회차 인식을 막지 않는다
                self.assertIsNone(app._pick_ask)                  # 0/3 이 오면 복구분(카드)은 버려진다
                self.assertFalse(c2.restored)
                self.assertFalse(f.exists())                      # 새 회차: 복구분 파일도 지운다
            acq = ((set(res.newly_acquired) | set(res.route_gifts)) if res.gift_source == "acquire" else set()) - hold
            if acq:
                app._handle(Msg("gifts", "acquire", payload=(acq, res.floor)))
        first = {"gift_0000238b", "gift_000023af"}
        placed = {g for ids in app.routes.gifts.values() for g in ids} | set(app.routes.unknown) | set(app.decks.decks[0].observed)
        self.assertFalse(first & placed)                         # 1회차는 어디에도 남지 않는다
        self.assertEqual(app.routes.gifts[-1], ["gift_00002389", "gift_00002381", "gift_000023b7"])
        self.assertTrue(f.exists())                              # 정상 저장 뒤에도 UI ack 전까지는 파일이 있다
        sent = []
        app.worker = type("W", (), {"command": staticmethod(sent.append)})()
        app._flush_pending_ack()
        store2.ack(c2.stash)
        self.assertEqual(sent, ["startpick_ack"])
        self.assertFalse(f.exists())

    def test_video_restored_card_confirm_and_dismiss_ack(self):
        """복구 카드를 사용자가 확인(기록)하거나 무시한 뒤에만 파일이 지워진다."""
        from geodeonbar.startpick import StartPickConfirm
        from geodeonbar.worker import start_pick_step, sync_pending
        d = pathlib.Path(tempfile.mkdtemp())
        f = d / "startpick_pending.json"
        c1, sp1 = StartChoiceChain(), StartPickConfirm()
        store1 = PendingStore(f)
        card = ReferenceTimeTests._res(None, gift_source="startchoice", start_choice=3, panel_order=[A, B])
        start_pick_step(sp1, c1, card, 1.0)
        for cap, g in ((2.0, A), (3.0, B)):
            start_pick_step(sp1, c1, ReferenceTimeTests._res(None, gift_source="acquire", route_gifts={g}), cap)
        sync_pending(store1, c1, c1.round)
        for answer in ("confirm", "dismiss"):
            store = PendingStore(f)
            c = StartChoiceChain()
            app, _ = _ui()
            msgs, _w = IdleCommitPersistLogTests._restore(None, store, c)
            for m in msgs:
                app._handle(m)
            self.assertTrue(f.exists())
            if answer == "confirm":
                app._pick_ask_confirm([A, B])
                self.assertEqual(app.routes.gifts[-1], [A, B])
            else:
                app._pick_ask_dismiss()
                self.assertEqual(app.routes.start_group(), [])
            self.assertTrue(app._ack_pending)
            store.ack(c.stash)                                   # UI 확인 뒤 워커가 처리
            self.assertFalse(f.exists())
            store1._sig = None
            sync_pending(store1, c1, c1.round)                   # 다음 반복을 위해 파일을 다시 만든다 (1차 실행의 보관분)
            self.assertTrue(f.exists())

    def test_card_judgement_ignores_hover_and_counts_missing(self):
        from PIL import Image
        from geodeonbar.analyzer import ScreenAnalyzer
        from geodeonbar.repository import PackRepository
        root = pathlib.Path(__file__).resolve().parent.parent
        an = ScreenAnalyzer(PackRepository(root / "LimbusOverlay"), self.ocr)

        def read(t):
            return an.analyze_frame(Image.open(FRAMES / f"f{t}.png").convert("RGB"))

        r = read("004.2")   # 선택 1/3: 마우스오버 카드(모조발전기)는 뺀다
        self.assertEqual((r.start_choice, r.panel_order, r.panel_missed), (1, ["gift_0000238b"], 0))
        r = read("014.4")   # 선택 3/3인데 세 번째 카드 테두리가 꺼진 프레임: 대못은 못 읽은 칸으로 센다
        self.assertEqual((r.start_choice, r.panel_order, r.panel_missed), (3, ["gift_00002389", "gift_00002381"], 1))
        r = read("014.1")
        self.assertEqual((r.panel_order, r.panel_missed), (["gift_00002389", "gift_00002381", "gift_000023b7"], 0))

    def test_fallback_when_counter_button_is_hidden(self):
        from PIL import Image, ImageDraw
        from geodeonbar.analyzer import ScreenAnalyzer
        from geodeonbar.layout import compute_ocr_rois
        from geodeonbar.repository import PackRepository
        root = pathlib.Path(__file__).resolve().parent.parent
        an = ScreenAnalyzer(PackRepository(root / "LimbusOverlay"), self.ocr)
        im = Image.open(FRAMES / "f014.1.png").convert("RGB")
        ImageDraw.Draw(im).rectangle(tuple(compute_ocr_rois(*im.size).choice_count), fill=(0, 0, 0))  # 숫자 버튼 가림
        an.hint_floor = None
        r = an.analyze_frame(im)
        self.assertEqual((r.gift_source, r.start_choice), ("startchoice", -1))
        self.assertEqual(r.panel_order, ["gift_00002389", "gift_00002381", "gift_000023b7"])  # 딱지 3칸 폴백도 확정 경로까지 간다
        from geodeonbar.startpick import StartPickConfirm
        from geodeonbar.worker import start_pick_step
        sp, ch = StartPickConfirm(), StartChoiceChain()
        start_pick_step(sp, ch, r, 14.1)
        msgs, _h = start_pick_step(sp, ch, self._acq(), 15.0)
        self.assertEqual(msgs, [])                                   # 라운드가 끝났다고 알 때까지 저장을 미룬다
        msgs, _h = start_pick_step(sp, ch, ReferenceTimeTests._res(None), 16.0)         # 전환(미분류) 프레임: 라운드 끝
        self.assertEqual([m.kind for m in msgs], ["startpick_confirm", "startpick_gift"])  # 자동 확정 + 팝업 기록
        an.hint_floor = 3  # 이미 층에 들어간 뒤의 일반 선택 화면은 시작 선택으로 보지 않는다
        self.assertIsNone(an.analyze_frame(im).start_choice)

    def test_counter_path_also_requires_no_floor_hint(self):
        from PIL import Image
        from geodeonbar.analyzer import ScreenAnalyzer
        from geodeonbar.repository import PackRepository
        root = pathlib.Path(__file__).resolve().parent.parent
        an = ScreenAnalyzer(PackRepository(root / "LimbusOverlay"), self.ocr)
        im = Image.open(FRAMES / "f014.1.png").convert("RGB")
        an.hint_floor = None
        self.assertEqual(an.analyze_frame(im).start_choice, 3)
        an.hint_floor = 3
        r = an.analyze_frame(im)
        self.assertIsNone(r.start_choice)
        self.assertNotEqual(r.gift_source, "startchoice")

    @staticmethod
    def _acq():
        from types import SimpleNamespace
        return SimpleNamespace(gift_source="acquire", start_choice=None, panel_order=[], panel_missed=0, blessings=None,
                               newly_acquired=set(), route_gifts={"gift_00002389"}, is_dungeon_map=False, is_shop_or_rest=False,
                               floor=None, pack_select=None)


if __name__ == "__main__":
    unittest.main()
