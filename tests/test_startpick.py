"""시작 선택 기프트 확정(StartPickConfirm)·확인 카드·덱 순서 호환·UI 메시지 연결 테스트."""
import json
import pathlib
import tempfile
import unittest

from geodeonbar.decks import DeckStore
from geodeonbar.startpick import EXPIRE, StartPickConfirm

A, B, C, D, E, F = (f"gift_0000000{i}" for i in range(1, 7))


def sp(s, order, cap):
    return s.feed("startpick", order, False, False, cap)


def acq(s, cap):
    return s.feed("acquire", [], False, False, cap)


def blank(s, cap):
    return s.feed("", [], False, False, cap)  # 화면 종류를 못 알아본 프레임


class ConfirmStateTests(unittest.TestCase):
    def test_clean_transition_saves_automatically_once(self):
        s = StartPickConfirm()
        sp(s, [A, B], 10.0); sp(s, [A, B, C], 11.0); sp(s, [A, B, C], 12.0)
        self.assertEqual(acq(s, 13.0), ("auto", [A, B, C], 0, ""))
        self.assertIsNone(acq(s, 14.0))  # 대기 중인 게 없다

    def test_last_stable_list_wins(self):
        s = StartPickConfirm()
        for t, o in enumerate([[A, B, C], [A, B, C], [D, E, F], [D, E, F], [D]]):
            sp(s, o, 10.0 + t)
        self.assertEqual(acq(s, 20.0)[:3], ("auto", [D, E, F], 0))

    def test_partial_and_zero_read_report_missed(self):
        s = StartPickConfirm()
        sp(s, [A], 1.0)
        self.assertEqual(acq(s, 2.0)[:3], ("auto", [A], 2))
        s2 = StartPickConfirm()
        sp(s2, [], 1.0)
        self.assertEqual(acq(s2, 2.0)[:3], ("auto", [], 3))

    def test_expired_goes_to_ask_not_silent_drop(self):
        s = StartPickConfirm()
        sp(s, [A, B, C], 0.0)
        mode, ids, missed, why = acq(s, EXPIRE + 1)
        self.assertEqual((mode, ids), ("ask", [A, B, C]))
        self.assertTrue(why)

    def test_unclassified_frame_between_asks(self):
        s = StartPickConfirm()
        sp(s, [A, B, C], 1.0); sp(s, [A, B, C], 2.0)
        self.assertIsNone(blank(s, 3.0))
        self.assertEqual(acq(s, 4.0)[:2], ("ask", [A, B, C]))

    def test_other_screen_in_between_asks_once(self):
        s = StartPickConfirm()
        sp(s, [A, B, C], 1.0)
        got = s.feed("observe", [D, E, F], True, False, 2.0)
        self.assertEqual(got[:2], ("ask", [A, B, C]))
        self.assertIsNone(acq(s, 3.0))  # 이미 맡겼다

    def test_capture_time_order_not_processing_order(self):
        s = StartPickConfirm()
        sp(s, [A, B, C], 10.0)
        # 처리는 나중이지만 캡처 시각이 선택 화면보다 앞선 획득 프레임 (빠른 캡처 큐에서 늦게 처리된 경우)
        self.assertEqual(acq(s, 9.0)[:2], ("ask", [A, B, C]))
        s2 = StartPickConfirm()
        sp(s2, [A, B, C], 10.0); sp(s2, [A, B, C], 12.0)
        self.assertEqual(s2.feed("acquire", [], False, False, 11.0)[0], "ask")  # 캡처가 거꾸로 온 획득
        s3 = StartPickConfirm()
        sp(s3, [A, B, C], 10.0)
        self.assertEqual(s3.feed("acquire", [], False, False, None)[0], "ask")  # 시각을 모른다

    def test_reentry_always_asks(self):
        s = StartPickConfirm()
        sp(s, [A, B, C], 1.0); sp(s, [A, B, C], 2.0)
        blank(s, 3.0)                     # 선택 화면을 벗어났다가
        sp(s, [D], 4.0)                   # 다시 들어옴 (이전 목록 버림)
        mode, ids, missed, why = acq(s, 5.0)
        self.assertEqual((mode, ids, missed), ("ask", [D], 2))
        self.assertIn("다시", why)

    def test_second_auto_in_same_run_is_not_automatic(self):
        s = StartPickConfirm()
        sp(s, [A, B, C], 1.0)
        self.assertEqual(acq(s, 2.0)[0], "auto")
        sp(s, [D, E, F], 5.0)             # 같은 판에서 다시 선택 화면
        self.assertEqual(acq(s, 6.0)[0], "ask")

    def test_new_run_clears_everything(self):
        s = StartPickConfirm()
        sp(s, [A, B, C], 1.0)
        self.assertEqual(acq(s, 2.0)[0], "auto")
        s.new_run()
        self.assertFalse(s.done)
        self.assertIsNone(acq(s, 3.0))
        sp(s, [D, E, F], 4.0)
        self.assertEqual(acq(s, 5.0)[:3], ("auto", [D, E, F], 0))
        s.feed("", [], False, True, 6.0)  # 가호 화면(새 판)
        sp(s, [A], 7.0)
        self.assertEqual(acq(s, 8.0)[0], "auto")


class RealSampleTests(unittest.TestCase):
    """실제 게임 프레임(1.484:1 시작 선택 화면)을 분석기로 읽어 확정 규칙에 넣는다."""

    @classmethod
    def setUpClass(cls):
        from PIL import Image
        from geodeonbar.analyzer import ScreenAnalyzer
        from geodeonbar.repository import PackRepository
        root = pathlib.Path(__file__).resolve().parent.parent
        fx = root / "tests" / "fixtures" / "r1484_startpick.webp"
        if not fx.exists():
            raise unittest.SkipTest("실캡처 프레임이 없어 건너뜀")
        cls.img = Image.open(fx).convert("RGB")
        cls.blank = Image.new("RGB", cls.img.size, (8, 8, 8))

        class An(ScreenAnalyzer):
            def _recognize(self, frame, rect, name, boost=False):
                return "선택한 E.G.O 기프트" if name == "gp_start_header" and max(frame.getextrema()[0]) > 40 else ""

        cls.an = An(PackRepository(root / "LimbusOverlay"), None)

    def _frame(self, s, img, cap):
        r = self.an.analyze_frame(img)
        other = r.gift_source not in ("", "startpick") or r.is_dungeon_map or r.is_shop_or_rest
        return r, s.feed(r.gift_source, r.panel_order, other, False, cap)

    def test_pick_then_popup_saves_three_real_gifts_automatically(self):
        s = StartPickConfirm()
        for t in range(3):
            r, got = self._frame(s, self.img, 50.0 + t)
            self.assertEqual(r.gift_source, "startpick"); self.assertIsNone(got)
        mode, ids, missed, _w = s.feed("acquire", [], False, False, 54.0)
        self.assertEqual((mode, missed), ("auto", 0))
        self.assertEqual(sorted(ids), ["gift_00002353", "gift_0000235c", "gift_000023ae"])

    def test_unclassified_real_frame_between_asks_with_real_list(self):
        s = StartPickConfirm()
        self._frame(s, self.img, 50.0); self._frame(s, self.img, 51.0)
        r, got = self._frame(s, self.blank, 52.0)
        self.assertEqual(r.gift_source, ""); self.assertIsNone(got)
        mode, ids, missed, _w = s.feed("acquire", [], False, False, 53.0)
        self.assertEqual(mode, "ask")
        self.assertEqual(sorted(ids), ["gift_00002353", "gift_0000235c", "gift_000023ae"])

class DeckOrderTests(unittest.TestCase):
    def test_order_kept_roundtrip_copy_cap(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "decks.json"
            s = DeckStore(path)
            s.add("덱")
            ids = [D, E, F, A, B, C]  # 관측 -> 시작 선택
            self.assertTrue(s.set_observed(0, ids))
            self.assertEqual(DeckStore(path).decks[0].observed, ids)
            s2 = DeckStore(path)
            s2.duplicate(0)
            self.assertEqual(s2.decks[1].observed, ids)
            s.set_observed(0, ids + ["gift_00000007"])
            self.assertEqual(s.decks[0].observed, ids)  # 7개 -> 6개
            self.assertTrue(s.set_observed(0, sorted(ids)))  # 같은 ID 집합이어도 순서가 다르면 저장
            self.assertEqual(DeckStore(path).decks[0].observed, sorted(ids))
            self.assertTrue(s.set_observed(0, ids))
            self.assertFalse(s.set_observed(0, ids))

    def test_legacy_sorted_data_loads(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "decks.json"
            s = DeckStore(path)
            s.add("옛 덱")
            s.save()
            raw = json.loads(path.read_text(encoding="utf-8"))
            raw["decks"][0]["o"] = [A, B, C]  # 예전에 정렬돼 저장된 형식
            path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
            s2 = DeckStore(path)
            self.assertEqual(s2.decks[0].observed, [A, B, C])
            self.assertTrue(s2.set_observed(0, [D, E, F, A, B, C]))
            self.assertEqual(s2.decks[0].observed, [D, E, F, A, B, C])


class RealFrameTests(unittest.TestCase):
    def test_startpick_frame_reports_order_and_missed(self):
        from PIL import Image
        from geodeonbar.analyzer import ScreenAnalyzer
        from geodeonbar.repository import PackRepository
        root = pathlib.Path(__file__).resolve().parent.parent
        fx = root / "tests" / "fixtures" / "r1484_startpick.webp"
        if not fx.exists():
            self.skipTest("실캡처 프레임이 없어 건너뜀")
        img = Image.open(fx).convert("RGB")

        class An(ScreenAnalyzer):
            def _recognize(self, frame, rect, name, boost=False):
                return "선택한 E.G.O 기프트" if name == "gp_start_header" else ""

        res = An(PackRepository(root / "LimbusOverlay"), None).analyze_frame(img)
        self.assertEqual(res.gift_source, "startpick")
        self.assertEqual(sorted(res.panel_order), ["gift_00002353", "gift_0000235c", "gift_000023ae"])
        self.assertEqual(res.panel_missed, 0)
        s = StartPickConfirm()
        s.feed(res.gift_source, res.panel_order, False, False, 100.0)
        mode, ids, missed, _w = s.feed("acquire", [], False, False, 101.0)
        self.assertEqual((mode, ids, missed), ("auto", res.panel_order, 0))


class RoutePersistenceTests(unittest.TestCase):
    def test_manual_flag_survives_restart(self):
        from geodeonbar.routes import RouteLog
        path = pathlib.Path(tempfile.mkdtemp()) / "routes.json"
        r = RouteLog(path, confirm=1)
        r.confirm_start_pick([A])
        r.set_start_group([B, C])
        r2 = RouteLog(path, confirm=1)
        r2.load()
        self.assertEqual(r2.confirm_start_pick([D, E, F]), 0)  # 다시 켜도 수동 목록에 붙지 않는다
        self.assertEqual(r2.start_group(), [B, C])
        r2.clear_current()
        r3 = RouteLog(path, confirm=1)
        r3.load()
        self.assertEqual(r3.confirm_start_pick([D]), 1)

    def test_legacy_routes_file_without_flag_loads(self):
        from geodeonbar.routes import RouteLog
        path = pathlib.Path(tempfile.mkdtemp()) / "routes.json"
        path.write_text(json.dumps({"v": 2, "t": 1, "current": [], "detail": {"gifts": {"-1": [A]}}, "history": []}), encoding="utf-8")
        r = RouteLog(path, confirm=1)
        r.load()
        self.assertEqual(r.confirm_start_pick([B]), 1)


class UiGlueTests(unittest.TestCase):
    def test_note_distinguishes_read_and_added(self):
        from geodeonbar.ui import App
        self.assertIn("읽지 못", App._start_pick_note(0, 0, 3))
        n = App._start_pick_note(3, 1, 0)
        self.assertIn("3개를 읽", n); self.assertIn("새로 기록한 건 1개", n)
        self.assertIn("못 읽은 칸 1개", App._start_pick_note(2, 2, 1))
        self.assertIn("새로 기록한 건 0개", App._start_pick_note(3, 0, 0))

    def _fake(self):
        from types import SimpleNamespace
        from geodeonbar.ui import App
        path = pathlib.Path(tempfile.mkdtemp()) / "decks.json"
        st = DeckStore(path)
        st.add("덱")
        fake = SimpleNamespace(decks=st, info_var=SimpleNamespace(set=lambda s: None), _deck_win=None)
        return App._on_observed.__get__(fake), st

    def test_deck_memo_order_observe_then_pick_six(self):
        on, st = self._fake()
        on(("startpick", [A, B, C]))   # 확정이 관측보다 먼저 와도
        on(("observe", [D, E, F]))
        self.assertEqual(st.decks[0].observed, [D, E, F, A, B, C])  # 관측 -> 시작 선택 (피티가 재현한 순서)
        on(("observe", [D, E, F]))
        self.assertEqual(st.decks[0].observed, [D, E, F, A, B, C])

    def test_pick_then_observe_sets_same_ids_still_reordered(self):
        on, st = self._fake()
        st.set_observed(0, [A, B, C, D, E, F])  # 예전 정렬 저장
        on(("observe", [D, E, F])); on(("startpick", [A, B, C]))
        self.assertEqual(st.decks[0].observed, [D, E, F, A, B, C])  # ID 집합이 같아도 순서가 바뀌어 저장


class MessagePathTests(unittest.TestCase):
    """실제 메시지 처리(App._handle)·확인 카드 동작·새 판 명령 경로."""

    def _app(self):
        from types import SimpleNamespace
        from geodeonbar.routes import RouteLog
        from geodeonbar.ui import App
        d = pathlib.Path(tempfile.mkdtemp())
        shown = []
        st = DeckStore(d / "decks.json")
        st.add("덱")
        fake = SimpleNamespace(routes=RouteLog(d / "routes.json", confirm=1), decks=st, _deck_win=None, _route_win=None,
                               info_var=SimpleNamespace(set=shown.append), _refresh_routes=lambda keep=True: None,
                               worker=SimpleNamespace(command=lambda c: shown.append(("cmd", c))), _run_difficulty="x",
                               _pick_ask=None, cards=[])
        fake._show_pick_card = lambda: fake.cards.append(list(fake._pick_ask["ids"]))
        fake._hide_pick_card = lambda: fake.cards.append("hide")
        for name in ("_on_observed", "_apply_start_pick", "_ask_start_pick", "_pick_ask_confirm", "_pick_ask_dismiss", "_new_run", "_handle"):
            setattr(fake, name, getattr(App, name).__get__(fake))
        fake._start_pick_note = App._start_pick_note
        return fake, shown

    def test_auto_message_keeps_both_notes(self):
        from geodeonbar.worker import Msg
        app, shown = self._app()
        app._handle(Msg("startpick_confirm", payload=([A, B], 1, "")))
        text = shown[-1]
        self.assertIn("2개를 읽", text); self.assertIn("새로 기록한 건 2개", text); self.assertIn("못 읽은 칸 1개", text)
        self.assertIn("덱에 저장했어요", text)
        self.assertEqual(app.routes.gifts[-1], [A, B])
        self.assertEqual(app.decks.decks[0].observed, [A, B])

    def test_ask_does_not_save_until_confirmed(self):
        from geodeonbar.worker import Msg
        app, shown = self._app()
        app._handle(Msg("startpick_ask", payload=([A, B, C], 0, "시각 순서가 확실하지 않아요")))
        self.assertEqual(app.cards[-1], [A, B, C])              # 카드(확인 버튼)가 뜬다
        self.assertIn("확인이 필요", shown[-1])                  # 조용히 넘어가지 않는다
        self.assertEqual(app.routes.start_group(), [])           # 아직 저장 안 됨
        self.assertEqual(app.decks.decks[0].observed, [])
        app._pick_ask_confirm([A, B, C])                         # 기록 버튼
        self.assertEqual(app.routes.start_group(), [A, B, C])
        self.assertEqual(app.decks.decks[0].observed, [A, B, C])
        self.assertIn("새로 기록한 건 3개", shown[-1])
        self.assertIsNone(app._pick_ask)

    def test_ask_remove_some_then_confirm(self):
        from geodeonbar.worker import Msg
        app, shown = self._app()
        app._handle(Msg("startpick_ask", payload=([A, B, C], 0, "x")))
        app._pick_ask_confirm([A, C])                            # B 체크를 풀어 뺐다
        self.assertEqual(app.routes.start_group(), [A, C])
        self.assertIn("빼 둔 1개", shown[-1])

    def test_ask_remove_all_or_dismiss_saves_nothing_and_says_so(self):
        from geodeonbar.worker import Msg
        app, shown = self._app()
        app._handle(Msg("startpick_ask", payload=([A, B], 1, "x")))
        app._pick_ask_confirm([])
        self.assertEqual(app.routes.start_group(), [])
        self.assertIn("모두 빼서", shown[-1])
        app._handle(Msg("startpick_ask", payload=([A, B], 1, "x")))
        app._pick_ask_dismiss()
        self.assertEqual(app.routes.start_group(), [])
        self.assertEqual(app.decks.decks[0].observed, [])
        self.assertIn("무시", shown[-1])
        self.assertIsNone(app._pick_ask)

    def test_ask_with_zero_read_only_notifies(self):
        from geodeonbar.worker import Msg
        app, shown = self._app()
        app._handle(Msg("startpick_ask", payload=([], 3, "다른 화면으로 넘어갔어요")))
        self.assertIn("읽지 못해서 저장하지 않았어요", shown[-1])
        self.assertTrue(all(c == "hide" for c in app.cards))

    def test_new_run_clears_pending_ask_and_flags(self):
        app, shown = self._app()
        app._pick_ask = {"ids": [A], "missed": 2, "why": "x"}
        app.routes.confirm_start_pick([A])
        app.routes.set_start_group([B, C])  # 직접 고침 (1층 기록은 아직 없다)
        self.assertFalse(app.routes.current)
        app._new_run()
        self.assertIsNone(app._pick_ask)
        self.assertEqual(app.routes.start_group(), [])
        self.assertEqual(app.routes.confirm_start_pick([D]), 1)
        self.assertIn(("cmd", "reset"), shown)
        self.assertEqual(app.cards[-1], "hide")

    def test_new_run_with_floor_records_archives_and_resets(self):
        app, _ = self._app()
        app.routes.observe(1, "pack_x", "팩")
        app.routes.set_start_group([B])
        self.assertTrue(app.routes.new_run())
        self.assertEqual(app.routes.start_group(), [])
        self.assertEqual(app.routes.confirm_start_pick([C]), 1)


class PickCardTests(unittest.TestCase):
    def test_card_shows_list_and_buttons(self):
        import tkinter as tk
        from geodeonbar.pickcard import PickCard
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("화면 없음")
        try:
            got = []
            card = PickCard(root, [(A, "가"), (B, "나"), (C, "다")], "사유", lambda ids: got.append(("ok", ids)), lambda: got.append("skip"))
            self.assertEqual([c.cget("text") for c in card.checks], ["가", "나", "다"])
            card.vars[1].set(False)  # 하나 빼기
            card.ok_btn.invoke()
            card.skip_btn.invoke()
            self.assertEqual(got, [("ok", [A, C]), "skip"])
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()