import json, tempfile, unittest
from pathlib import Path
from geodeonbar import decks as D
from geodeonbar.routes import RouteLog
from geodeonbar.sharecode import PackRef


def fresh():
    return RouteLog(Path(tempfile.mkdtemp()) / "routes.json", confirm=1)


class RouteTests(unittest.TestCase):
    def test_records_per_floor_and_persists(self):
        r = fresh()
        self.assertTrue(r.observe(1, "a", "A"))
        self.assertFalse(r.observe(1, "a", "A"))  # 같은 값은 변화 없음
        self.assertTrue(r.observe(2, "b", "B"))
        r2 = RouteLog(r.path, confirm=1)
        self.assertEqual({f: x.id for f, x in r2.current.items()}, {1: "a", 2: "b"})

    def test_gifts_before_first_floor_go_to_floor_one(self):
        r = fresh()
        self.assertTrue(r.add_before_first_floor({"gift_00000001"}))
        self.assertTrue(r.add_before_first_floor({"gift_00000002"}))  # 가호로 두 번째 선택
        self.assertFalse(r.add_before_first_floor({"gift_00000001"}))
        self.assertEqual(sorted(r.gifts[1]), ["gift_00000001", "gift_00000002"])  # 가호로 더 얻은 기프트 = 1층 기프트
        self.assertEqual(r.unknown, [])
        r.observe(1, "a", "A")  # 1층 팩이 정해진 뒤에는 이 경로로 넣지 않는다 (층 획득 경로가 맡는다)
        self.assertFalse(r.add_before_first_floor({"gift_00000003"}))

    def test_ignores_missing_floor_or_pack_and_out_of_range(self):
        r = fresh()
        for args in [(None, "a"), (3, None), (0, "a"), (16, "a")]:
            self.assertFalse(r.observe(*args))
        self.assertEqual(r.current, {})

    def test_duplicate_pack_on_other_floor_is_ignored(self):
        r = fresh()
        r.observe(1, "a", "A")
        self.assertFalse(r.observe(2, "a", "A"))
        self.assertEqual(list(r.current), [1])

    def test_same_floor_new_pack_overwrites(self):
        r = fresh()
        r.observe(3, "a", "A")
        self.assertTrue(r.observe(3, "c", "C"))
        self.assertEqual(r.current[3].id, "c")

    def test_new_run_archives_old(self):
        r = fresh()
        r.observe(1, "a", "A"); r.observe(2, "b", "B"); r.observe(3, "c", "C")
        r.observe(1, "x", "X")  # 1층부터 다시 -> 새 판
        self.assertEqual(len(r.history), 1)
        self.assertEqual({f: p.id for f, p in r.route(1).items()}, {1: "a", 2: "b", 3: "c"})
        self.assertEqual({f: p.id for f, p in r.current.items()}, {1: "x"})

    def test_floor_going_back_archives(self):
        r = fresh()
        r.observe(1, "a"); r.observe(5, "e")
        r.observe(2, "z")
        self.assertEqual(len(r.history), 1)

    def test_history_limited_to_10(self):
        r = fresh()
        for i in range(14):
            r.observe(1, f"p{i}", "P"); r.archive()
        self.assertEqual(len(r.history), 10)
        self.assertEqual(len(r.labels()), 11)

    def test_archive_empty_does_nothing(self):
        r = fresh()
        self.assertFalse(r.archive())

    def test_to_deck_full(self):
        route = {f: PackRef(f"p{f}", f"P{f}") for f in range(1, 16)}
        pl, note = RouteLog.to_deck(route, "x")
        self.assertEqual([p.id for p in pl.packs], [f"p{f}" for f in range(1, 16)])
        self.assertEqual(note, "")

    def test_to_deck_gap_in_first_four(self):
        route = {1: PackRef("a", "A"), 2: PackRef("b", "B"), 4: PackRef("d", "D"), 5: PackRef("e", "E")}
        pl, note = RouteLog.to_deck(route, "x")
        self.assertEqual([p.id for p in pl.packs], ["a", "b"])
        self.assertIn("3층", note)

    def test_to_deck_mid_incomplete_drops_late(self):
        route = {f: PackRef(f"p{f}", "P") for f in list(range(1, 9)) + [11, 12]}
        pl, note = RouteLog.to_deck(route, "x")
        self.assertEqual(len(pl.packs), 8)
        self.assertTrue(note)

    def test_broken_file_is_ignored(self):
        r = fresh()
        r.path.write_text("{not json", encoding="utf-8")
        r.load()
        self.assertEqual((r.current, r.history), ({}, []))

    def test_deck_store_add_list(self):
        r = fresh()
        for f in range(1, 5):
            r.observe(f, f"p{f}", f"P{f}")
        pl, _ = RouteLog.to_deck(r.current, "이번 판 기록")
        st = D.DeckStore(Path(tempfile.mkdtemp()) / "decks.json")
        st.add_list(pl)
        self.assertEqual([p.id for p in D.DeckStore(st.path).decks[0].packs], ["p1", "p2", "p3", "p4"])


class VoteTest(unittest.TestCase):
    def test_misread_floor_is_corrected(self):
        r = RouteLog(Path(tempfile.mkdtemp()) / "routes.json")  # 기본: 3번 읽혀야 적음
        r.observe(2, "p1", "오픈런")
        r.observe(2, "p1", "오픈런")
        self.assertEqual(r.route(), {})  # 두 번으로는 아직 안 적음
        for _ in range(4):
            r.observe(3, "p1", "오픈런")
        self.assertEqual({f: x.id for f, x in r.route().items()}, {3: "p1"})
        r.observe(2, "p1", "오픈런")  # 잘못 읽힌 쪽은 더 적게 읽혀 무시
        self.assertEqual(list(r.route()), [3])

    def test_wrong_early_record_moves(self):
        r = RouteLog(Path(tempfile.mkdtemp()) / "routes.json")
        for _ in range(3):
            r.observe(2, "p1", "오픈런")
        self.assertEqual(list(r.route()), [2])
        for _ in range(5):
            r.observe(3, "p1", "오픈런")
        self.assertEqual(list(r.route()), [3])
        self.assertEqual(r.history, [])


if __name__ == "__main__":
    unittest.main()


class MidRunStartTest(unittest.TestCase):
    """앱을 판 도중에 켜도 예전 판 기록과 섞이지 않는다."""

    def _make(self, d, items, t):
        import json
        path = Path(d) / "routes.json"
        path.write_text(json.dumps({"v": 1, "t": t, "current": items, "history": []}), encoding="utf-8")
        return RouteLog(path, confirm=1)

    def test_resume_same_run_keeps_records(self):
        import time, tempfile
        with tempfile.TemporaryDirectory() as d:
            r = self._make(d, [[1, "pack_a", "A"], [2, "pack_b", "B"]], time.time() - 600)
            r.observe(3, "pack_c", "C")
            self.assertEqual(sorted(r.current), [1, 2, 3])
            self.assertEqual(r.history, [])

    def test_old_file_goes_to_history(self):
        import time, tempfile
        with tempfile.TemporaryDirectory() as d:
            r = self._make(d, [[1, "pack_a", "A"], [2, "pack_b", "B"]], time.time() - 5 * 3600)
            r.observe(7, "pack_x", "X")
            self.assertEqual(sorted(r.current), [7])
            self.assertEqual(len(r.history), 1)

    def test_conflicting_floor_means_other_run(self):
        import time, tempfile
        with tempfile.TemporaryDirectory() as d:
            r = self._make(d, [[1, "pack_a", "A"], [5, "pack_b", "B"]], time.time() - 60)
            r.observe(5, "pack_z", "Z")  # 5층에 다른 팩이 적혀 있다
            self.assertEqual({f: p.id for f, p in r.current.items()}, {5: "pack_z"})
            self.assertEqual(len(r.history), 1)

    def test_known_pack_on_other_floor_means_other_run(self):
        import time, tempfile
        with tempfile.TemporaryDirectory() as d:
            r = self._make(d, [[1, "pack_a", "A"], [2, "pack_b", "B"]], time.time() - 60)
            r.observe(6, "pack_a", "A")
            self.assertEqual({f: p.id for f, p in r.current.items()}, {6: "pack_a"})
            self.assertEqual(len(r.history), 1)

    def test_check_happens_once(self):
        import time, tempfile
        with tempfile.TemporaryDirectory() as d:
            r = self._make(d, [[1, "pack_a", "A"]], time.time() - 60)
            r.observe(2, "pack_b", "B")
            r.observe(3, "pack_c", "C")
            self.assertEqual(sorted(r.current), [1, 2, 3])
            self.assertEqual(r.history, [])


class EntryBonusTests(unittest.TestCase):
    def test_entry_bonus_counts(self):
        from geodeonbar import blessings as BL
        lv = [0] * 10
        self.assertEqual(BL.entry_bonus(lv), (1, 1))
        lv[5], lv[9] = 1, 2
        self.assertEqual(BL.entry_bonus(lv), (2, 3))
        lv[5] = 2
        self.assertEqual(BL.entry_bonus(lv), (3, 3))
        self.assertIsNone(BL.entry_bonus([]))
        self.assertEqual(BL.entry_bonus_text(lv), "입장 보너스 기프트: 키워드 3등급 3개, 무작위 1등급 3개")


class AcquireHeaderAndRecentTests(unittest.TestCase):
    def test_choice_screen_tags_are_not_a_popup(self):
        from geodeonbar.analyzer import is_acquire_header
        self.assertFalse(is_acquire_header("획득 E.G.O 기프트\\n획득 E.G.O 기프트\\n획득 E.G.O 기프트"))
        self.assertFalse(is_acquire_header("획득E.G.O기프트 획득E.G.O기프트"))
        self.assertTrue(is_acquire_header("E.G.O 기프트를 획득했습니다."))
        self.assertTrue(is_acquire_header("훷특 E.G|0기프트\\n모조발전기\\nE.G.0기프트\\n간섭 보호장\\n티G.0 기프트를 획득했습니다."))
        self.assertTrue(is_acquire_header("0 기프트\\n티G.0 기프트를 획득했습니다."))
        self.assertFalse(is_acquire_header("2층 테마팩 선택"))

    def test_recent_frames_are_saved_with_log(self):
        import queue
        from types import SimpleNamespace
        from PIL import Image
        from geodeonbar.worker import Worker
        tmp = Path(tempfile.mkdtemp())
        w = Worker(None, None, None, queue.Queue(), diag_dir=tmp)
        an = SimpleNamespace(trace={"acquire_header": "E.G.O 기프트를 획득했습니다", "acquire_hold": "근거가 약함"}, popup_seen=True)
        res = SimpleNamespace(summary="테스트", newly_acquired=set(), route_gifts=set())
        for _ in range(3):
            w._remember_checked(Image.new("RGB", (64, 36), (10, 20, 30)), res, an)
        d = w._save_recent("diag_test")
        self.assertEqual(len(list(d.glob("*.jpg"))), 3)
        txt = (d / "recent.txt").read_text(encoding="utf-8")
        self.assertIn("획득했습니다", txt)
        self.assertIn("근거가 약함", txt)


class PopupSnifferTests(unittest.TestCase):
    def _popup_frame(self, w=1438, h=848):
        import numpy as np
        from PIL import Image
        from geodeonbar import popupplaque as PP
        raw = np.frombuffer(__import__("base64").b64decode(PP._B64), dtype=np.uint8).reshape(PP._TH, PP._TW)
        fr = Image.new("RGB", (w, h), (20, 18, 16))
        l, t, r, b = PP.plaque_box(w, h)
        fr.paste(Image.fromarray(raw, "L").convert("RGB").resize((r - l, b - t), Image.Resampling.BILINEAR), (l, t))
        return fr

    def test_plaque_score_separates_popup_from_other_screens(self):
        from PIL import Image
        from geodeonbar import popupplaque as PP
        self.assertGreater(PP.plaque_score(self._popup_frame()), 0.9)
        self.assertGreater(PP.plaque_score(self._popup_frame(1100, 650)), 0.85)  # 창 크기가 달라도
        self.assertLess(PP.plaque_score(Image.new("RGB", (1438, 848), (30, 30, 30))), 0.5)

    def test_sniffer_queues_a_flash_popup_once_per_popup(self):
        import queue, threading, time
        from types import SimpleNamespace
        from PIL import Image
        from geodeonbar.worker import Worker
        blank = Image.new("RGB", (1438, 848), (20, 18, 16))
        pop = self._popup_frame()
        seq = [blank] * 3 + [pop] * 12 + [blank] * 4 + [pop] * 2 + [blank] * 6

        class G:
            def __init__(self):
                self.i = 0
            def grab(self):
                im = seq[min(self.i, len(seq) - 1)]
                self.i += 1
                return SimpleNamespace(image=im, left=0, top=0, width=1438, height=848)
            def close(self):
                pass

        w = Worker(None, None, lambda: G(), queue.Queue(), diag_dir=Path(tempfile.mkdtemp()))
        t = threading.Thread(target=w._sniff_loop, args=(lambda: True,), daemon=True)
        t.start()
        time.sleep(1.6)
        w.stop()
        t.join(2)
        self.assertGreaterEqual(len(w._popup_q), 3)  # 긴 팝업에서 2장 + 짧은 팝업에서 1장 이상
        self.assertLessEqual(len(w._popup_q), 4)


class BugReportUrlTests(unittest.TestCase):
    def test_issue_url_has_version_and_notice(self):
        from urllib.parse import unquote, urlparse, parse_qs
        from geodeonbar import diagsend
        u = diagsend.issue_url("0.2.17")
        self.assertTrue(u.startswith("https://github.com/mango-star697/limbusmirrorbar/issues/new?"))
        q = parse_qs(urlparse(u).query)
        body = q["body"][0]
        self.assertIn("v0.2.17", body)
        self.assertIn("어떤 화면에서 발생했나요?", body)
        self.assertIn("어떤 문제가 있었나요?", body)
        self.assertTrue(body.rstrip().endswith("게임 화면이 포함된 진단 ZIP은 거던바 PC의 ‘도구 → 진단 파일 보내기…’로 보내 주세요."))


class StartManualTest(unittest.TestCase):
    def test_manual_start_gifts_are_not_overwritten_by_screen(self):
        """시작 기프트를 직접 3개 넘게 고친 뒤, 화면의 3칸 인식이 다시 3개로 덮어쓰지 않는다."""
        from geodeonbar.routes import START_KEY
        r = fresh()
        ids = [f"gift_0000{n:04d}" for n in range(1, 8)]
        r.see_start_gifts(START_KEY, ids[:3])
        r.set_start_group(ids)
        self.assertEqual(len(r.start_group()), 7)
        self.assertFalse(r.see_start_gifts(START_KEY, ids[:3]))
        self.assertEqual(len(r.start_group()), 7)


class SearchableChoiceTest(unittest.TestCase):
    def test_resolve_choice(self):
        from geodeonbar.routeui import resolve_choice
        vals = ["이 층의 팩", "일반 기프트", "낙화", "꿰뚫을 것", "베어낼 것"]
        self.assertEqual(resolve_choice("낙화", vals), "낙화")
        self.assertEqual(resolve_choice("꿰뚫", vals), "꿰뚫을 것")      # 앞부분만 쳐도
        self.assertEqual(resolve_choice("어낼 ", vals), "베어낼 것")     # 중간 글자·띄어쓰기 무시
        self.assertIsNone(resolve_choice("것", vals))                    # 둘 이상이면 정하지 않는다
        self.assertIsNone(resolve_choice("", vals))

    def test_make_searchable_filters_and_commits(self):
        import tkinter as tk
        from tkinter import ttk
        from geodeonbar.routeui import make_searchable
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        try:
            var = tk.StringVar(master=root)
            root.deiconify()
            cb = ttk.Combobox(root, textvariable=var, values=["이 층의 팩", "낙화", "꿰뚫을 것"], state="readonly")
            hits = []
            make_searchable(cb, var, ["이 층의 팩", "낙화", "꿰뚫을 것"], on_change=lambda: hits.append(var.get()))
            self.assertEqual(str(cb.cget("state")), "normal")
            cb.pack()
            root.update()
            cb.focus_force()
            root.update()
            var.set("꿰뚫")
            cb.event_generate("<<SearchRefilter>>")
            root.update()
            self.assertEqual(list(cb.cget("values")), ["꿰뚫을 것"])    # 칠 때마다 목록이 걸러진다
            cb.event_generate("<<SearchCommit>>")
            root.update()
            self.assertEqual(var.get(), "꿰뚫을 것")                    # 엔터로 목록의 값으로 맞춘다
            self.assertEqual(len(cb.cget("values")), 3)
        finally:
            root.destroy()


class ImeKeepTest(unittest.TestCase):
    def test_restore_korean_after_focus_returns(self):
        """다른 창에 갔다 오면 영문으로 돌아가던 문제: 한글로 떠났으면 돌아올 때 다시 한글로 맞춘다."""
        from types import SimpleNamespace
        from geodeonbar import imekeep
        import ctypes
        from ctypes import wintypes

        state = {"open": True, "conv": 1, "sent": 0}

        class Imm:
            ImmGetContext = staticmethod(lambda h: 7)
            ImmReleaseContext = staticmethod(lambda h, c: None)
            ImmGetOpenStatus = staticmethod(lambda c: state["open"])

            @staticmethod
            def ImmGetConversionStatus(c, conv, sent):
                conv._obj.value, sent._obj.value = state["conv"], state["sent"]
                return 1

            @staticmethod
            def ImmSetOpenStatus(c, v):
                state["open"] = bool(v)

            @staticmethod
            def ImmSetConversionStatus(c, conv, sent):
                state["conv"], state["sent"] = conv, sent

        api = (ctypes, wintypes, SimpleNamespace(GetFocus=lambda: 5), Imm)
        imekeep._saved = None
        imekeep.remember(api=api)            # 한글(켜짐)으로 떠남
        state["open"], state["conv"] = False, 0   # 돌아오니 Windows 가 영문으로 되돌림
        self.assertTrue(imekeep.restore(api=api))
        self.assertTrue(state["open"])
        self.assertEqual(state["conv"], 1)
        state["open"] = False
        imekeep.remember(api=api)            # 영문으로 두고 떠남 -> 기억 지움
        self.assertFalse(imekeep.restore(api=api))
        self.assertFalse(state["open"])


class StartPickConfirmTests(unittest.TestCase):
    A, B, C, D_, E, F = (f"gift_0000000{i}" for i in range(1, 7))

    def test_confirm_saves_pick_after_observe_in_one_row_of_six(self):
        r = fresh()
        self.assertTrue(r.see_start_gifts(0, [self.D_, self.E, self.F]))  # 관측 3개
        self.assertTrue(r.confirm_start_pick([self.A, self.B, self.C]))   # 시작 선택 3개
        self.assertEqual(r.start_group(), [self.D_, self.E, self.F, self.A, self.B, self.C])  # 관측 -> 시작 선택 순서, 6개
        self.assertEqual(r.gifts[-1], [self.A, self.B, self.C])

    def test_no_duplicates_and_partial_save(self):
        r = fresh()
        r.add_gifts(1, [self.A])                                   # 이미 1층에 적힌 기프트
        r.see_start_gifts(0, [self.D_])
        self.assertTrue(r.confirm_start_pick([self.A, self.D_, self.B]))  # D(관측)는 건너뛰고, 1층에 먼저 적힌 A는 시작 선택으로 옮긴다
        self.assertEqual(r.gifts[-1], [self.A, self.B])
        self.assertNotIn(1, r.gifts)
        self.assertEqual(r.last_moved, 1)
        self.assertFalse(r.confirm_start_pick([self.B]))            # 같은 것을 다시 확정해도 변화 없음
        self.assertTrue(r.confirm_start_pick([self.C, self.E]))     # 덜 읽힌 뒤 더 읽히면 덧붙임 (최대 3개까지)
        self.assertEqual(r.gifts[-1], [self.A, self.B, self.C])
        self.assertFalse(r.confirm_start_pick([self.F]))            # 최대 3개
        self.assertEqual(len(r.start_group()), 4)

    def test_manual_edit_is_never_overwritten_and_new_run_resets(self):
        r = fresh()
        r.confirm_start_pick([self.A])
        r.set_start_group([self.B, self.C])                          # 사용자가 직접 고침
        self.assertFalse(r.confirm_start_pick([self.D_, self.E, self.F]))
        self.assertEqual(r.start_group(), [self.B, self.C])
        r.clear_current()                                            # 새 판
        self.assertTrue(r.confirm_start_pick([self.D_]))
        self.assertEqual(r.start_group(), [self.D_])

    def test_acquire_after_confirm_does_not_duplicate(self):
        r = fresh()
        r.confirm_start_pick([self.A, self.B])
        self.assertFalse(r.add_before_first_floor({self.A, self.B}))  # 획득 팝업 경로가 같은 기프트를 1층에 또 적지 않는다
        self.assertTrue(r.add_before_first_floor({self.C}))           # 가호로 더 얻은 것은 1층
        self.assertEqual(r.gifts[1], [self.C])
