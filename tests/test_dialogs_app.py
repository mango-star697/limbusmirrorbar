"""앱 전체에서 확인·알림·자세히 보기 창: 배율이 켠 채 바뀐 경우 / 바꾼 뒤 새로 켠 경우, 창 하나 재사용, 최소화 복원 (Tk)."""
import re
import shutil
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent


class _G:
    def grab(self):
        from geodeonbar.capture import Frame
        return Frame(Image.new("RGB", (1280, 720), (30, 30, 30)), 0, 0, 1280, 720)

    def close(self):
        pass


class _O:
    def recognize(self, img):
        return ""


@pytest.fixture
def make_app(tmp_path, monkeypatch):
    """dpi 로 'Windows 배율이 그 값인 PC 에서 새로 켠' 앱을 만든다 (Tk 가 만들어지자마자 tk scaling 을 맞춘다)."""
    from geodeonbar import dialogs, ui, winutil
    from geodeonbar.repository import PackRepository
    from geodeonbar.settings import Settings

    apps = []
    monkeypatch.setattr(winutil, "window_dpi", lambda root: None)  # 시험 중에 실제 모니터 배율이 끼어들지 않게
    orig = tk.Tk.__init__

    def build(dpi, ui_scale=1.4):
        def init(self, *a, **k):
            orig(self, *a, **k)
            self.tk.call("tk", "scaling", dpi / 72.0)

        monkeypatch.setattr(tk.Tk, "__init__", init)
        data = tmp_path / f"d{len(apps)}"
        shutil.copytree(ROOT / "LimbusOverlay", data)
        st = Settings.load(data)
        st.ui_scale, st.ui_scale_user = ui_scale, True
        try:
            app = ui.App(PackRepository(data), st, lambda: _O(), lambda: _G(), tmp_path / f"diag{len(apps)}")
        except tk.TclError as e:
            pytest.skip(f"no display: {e}")
        monkeypatch.setattr(tk.Tk, "__init__", orig)
        app.root.geometry("+300+200")
        app.root.update()
        apps.append(app)
        return app

    yield build
    for a in apps:
        try:
            a.root.destroy()
        except tk.TclError:
            pass
    dialogs._open.clear()
    dialogs._main = dialogs._factor = None


def _tops(app):
    return [w for w in app.root.winfo_children() if w.winfo_class() == "Toplevel"]


def _geo(w):
    return tuple(int(g) for g in re.match(r"(\d+)x(\d+)", w.geometry()).groups())


def _ask_size(app):
    """확인창을 띄워 (너비, 높이, 글자 한 칸 px) 를 재고 닫는다."""
    from geodeonbar import dialogs
    out = {}

    def probe():
        w = _tops(app)[-1]
        app.root.update()
        text = [c for f in w.winfo_children() for c in f.winfo_children() if c.winfo_class() == "Text"][0]
        out["v"] = (*_geo(w), tkfont.Font(font=text.cget("font")).measure("0"))
        w.destroy()

    app.root.after(250, probe)
    dialogs.ask(app.root, "이번 판 기록 삭제", "이번 판 기록을 삭제할까요?\n\n기록한 테마팩, 획득 기프트, 편성 및 탐사 시간이 함께 삭제됩니다.\n(되돌릴 수 없어요)")
    return out["v"]


def test_scale_changed_while_running_and_fresh_launch_at_200_match(make_app):
    a = make_app(96)  # 100% 에서 켬
    w1, h1, z1 = _ask_size(a)
    a._perf_preview()  # 떠 있는 글 창도 배율을 따라야 한다
    big = _tops(a)[-1]
    a.root.update()
    tw1 = _geo(big)[0]
    assert a.set_monitor_dpi(192) is True  # 켠 채 200% 로 바뀜 (다른 배율 모니터로 옮기거나 Windows 배율 변경)
    a.root.update()
    w2, h2, z2 = _ask_size(a)
    from geodeonbar import dialogs
    lw, lh = dialogs.limits(a.root)  # 작은 화면(CI 1024x768)에선 창이 작업 영역 90% 로 막히므로 기대값도 그 안에서 본다
    cw, ch = round(lw * 0.9), round(lh * 0.9)
    assert z2 >= round(z1 * 1.9) and w2 >= min(round(w1 * 1.6), cw) and h2 >= min(round(h1 * 1.6), ch), ((w1, h1, z1), (w2, h2, z2), (lw, lh))
    assert _geo(big)[0] >= min(round(tw1 * 1.6), cw)  # 이미 떠 있던 글 창도 다시 짜졌다
    big.destroy()
    a.root.destroy()  # 앱을 끄고
    b = make_app(192)  # 200% 에서 새로 켬
    w3, h3, z3 = _ask_size(b)
    assert z3 == z2 and abs(w3 - w2) <= 0.05 * w2 and abs(h3 - h2) <= 0.05 * h2, ((w2, h2, z2), (w3, h3, z3))


@pytest.mark.parametrize("ui_scale", [1.0, 1.4])
def test_fresh_launch_at_200_follows_ui_scale(make_app, ui_scale):
    a = make_app(192, ui_scale)
    w, h, z = _ask_size(a)
    wa = a.root.winfo_screenwidth(), a.root.winfo_screenheight()
    assert w <= wa[0] and h <= wa[1] * 0.95
    base = max(8, round(10 * ui_scale))
    assert z == tkfont.Font(family="Malgun Gothic", size=base).measure("0")  # 본창과 같은 글꼴 크기


def test_detail_window_is_reused_for_both_buttons_and_restored_when_minimized(make_app):
    a = make_app(192)
    a._perf_preview()
    a.root.update()
    assert len(_tops(a)) == 1
    win = _tops(a)[0]
    assert win.title() == "저장되는 데이터"
    a._perf_policy()  # 다른 항목을 누르면 내용·제목만 바뀐다
    a.root.update()
    assert _tops(a) == [win] and win.title() == "개인정보·수집 항목 안내"
    box = [c for f in win.winfo_children() for c in f.winfo_children() if c.winfo_class() == "Text"][0]
    assert "수집" in box.get("1.0", "end")
    win.iconify()
    a.root.update()
    assert win.state() == "iconic"
    a._perf_preview()  # 최소화돼 있으면 복원
    a.root.update()
    assert win.state() == "normal" and _tops(a) == [win] and win.title() == "저장되는 데이터"
    for _ in range(3):  # 여러 번 눌러도 하나
        a._perf_policy()
        a._perf_preview()
    a.root.update()
    assert len(_tops(a)) == 1
    win.destroy()
    a.root.update()
    a._perf_policy()  # 닫은 뒤에는 다시 열린다
    a.root.update()
    assert len(_tops(a)) == 1 and _tops(a)[0] is not win and _tops(a)[0].title() == "개인정보·수집 항목 안내"


@pytest.mark.parametrize("opener", ["open_levelup", "open_jeongga", "open_synth"])
def test_tool_windows_open_once_and_restore_when_minimized(make_app, opener):
    a = make_app(192)
    a.settings.qt_tools = False  # 예전 Tkinter 창 경로
    getattr(a, opener)()
    a.root.update()
    wins = _tops(a)
    assert len(wins) == 1
    wins[0].iconify()
    a.root.update()
    for _ in range(3):
        getattr(a, opener)()
    a.root.update()
    assert _tops(a) == wins and wins[0].state() == "normal"


# ---------------- 마우스 휠 (도구 탭 등 스크롤 칸) ----------------
def _show_tab(app, key):
    for v in app._tab_scrolls.values():
        v.grid_remove()
    sf = app._tab_scrolls[key]
    sf.grid(row=0, column=0, sticky="nsew")
    sf.max_height = lambda: 500  # 칸 높이를 고정해서 (창 크기·화면 계산과 상관없이) 내용이 넘치는 상태를 만든다
    app.root.update()
    app.root.geometry(f"{app.root.winfo_width()}x{app.root.winfo_rooty() + 700}+20+20")  # 창을 키워 칸이 그 높이를 실제로 받게 한다
    app.root.update()
    sf.sync()
    app.root.update()
    app.root.update()
    return sf


def _walk(w):
    for c in w.winfo_children():
        yield c
        yield from _walk(c)


@pytest.fixture(autouse=True)
def _hit_test(monkeypatch):
    """winfo_containing 은 실제 화면에서 맨 위에 보이는 창을 돌려줘서, 다른 프로그램이 위에 있으면 시험이 흔들린다.
    그래서 시험에서는 우리 위젯의 좌표만으로 가장 안쪽 위젯을 찾는다 (실제 앱은 진짜 winfo_containing 을 쓴다)."""
    def containing(self, x, y, displayof=False):
        top = self.winfo_toplevel()
        best = None
        for w in [top, *_walk(top)]:
            try:
                if w.winfo_ismapped() and w.winfo_rootx() <= x < w.winfo_rootx() + w.winfo_width() and w.winfo_rooty() <= y < w.winfo_rooty() + w.winfo_height():
                    best = w
            except tk.TclError:
                pass
        return best

    monkeypatch.setattr(tk.Misc, "winfo_containing", containing)


def _reachable(app, w, sf):
    """w 의 한가운데에 포인터를 두면 실제로 w(나 그 안쪽)가 아래에 있고 그 칸(sf) 안인가 -- 창 밖으로 잘렸거나 다른 위젯이 덮은 것은 뺀다."""
    from geodeonbar.theme import inside

    cx, cy = w.winfo_rootx() + w.winfo_width() // 2, w.winfo_rooty() + w.winfo_height() // 2
    if not (sf.cv.winfo_rooty() <= cy < sf.cv.winfo_rooty() + sf.cv.winfo_height()):
        return False
    under = app.root.winfo_containing(cx, cy)
    return under is not None and inside(under, sf) and inside(under, w)


def _pick(app, sf):
    """포인터를 둘 수 있는 (글·버튼·체크박스) 위젯 하나."""
    sf.cv.yview_moveto(0)
    app.root.update_idletasks()
    for w in _walk(sf.inner):
        if w.winfo_class() in ("TLabel", "Label", "Button", "Checkbutton") and w.winfo_viewable() and _reachable(app, w, sf):
            return w
    raise AssertionError("포인터를 둘 수 있는 위젯이 없다")


def _wheel_over(app, w, delta=-120):
    """Windows 처럼 휠 이벤트가 '초점 위젯(여기서는 본창)'으로 오고, 포인터는 w 위에 있는 상황."""
    x, y = w.winfo_rootx() + w.winfo_width() // 2, w.winfo_rooty() + w.winfo_height() // 2
    app.root.event_generate("<MouseWheel>", delta=delta, rootx=x, rooty=y)
    app.root.update()


def test_wheel_scrolls_tools_tab_over_buttons_checks_labels_and_sliders_without_changing_values(make_app):
    a = make_app(96)
    sf = _show_tab(a, "tools")
    assert sf._scrollable, "도구 탭이 스크롤 되는 크기여야 시험이 된다"
    values = {id(s): s.scale.var.get() for s in (a.alpha_row, a.scale_row, a.ui_row)}
    seen = set()
    for w in _walk(sf.inner):
        if not w.winfo_viewable() or w.winfo_height() < 4:
            continue
        sf.cv.yview_moveto(0)
        a.root.update_idletasks()
        y_in = w.winfo_rooty() - sf.inner.winfo_rooty()
        sf.cv.yview_moveto(max(0, y_in - 60) / max(1, sf.inner.winfo_height()))  # 이 위젯이 칸 안에 보이도록 먼저 굴려 둔다
        a.root.update_idletasks()
        if not _reachable(a, w, sf):
            continue  # 칸 밖으로 잘렸거나 다른 위젯에 덮여 포인터가 갈 수 없는 위젯
        cx, cy = w.winfo_rootx() + w.winfo_width() // 2, w.winfo_rooty() + w.winfo_height() // 2
        pre = a.root.winfo_containing(cx, cy)
        before = sf.cv.yview()[0]
        _wheel_over(a, w, delta=-120 if sf.cv.yview()[1] < 0.999 else 120)  # 맨 아래면 위로 굴린다
        cls = w.winfo_class()
        assert sf.cv.yview()[0] != before, f"{cls} {w} 위에서 휠이 안 먹는다 (포인터 아래={pre}, 칸={sf.winfo_ismapped()}/{sf._scrollable})"
        seen.add(cls)
    assert {"Button", "Checkbutton", "Canvas", "TLabel"} <= seen, (seen, sf.cv.winfo_rooty(), sf.cv.winfo_height(), [(w.winfo_class(), w.winfo_rooty(), w.winfo_viewable()) for w in list(_walk(sf.inner))[:6]])  # 버튼·체크박스·슬라이더(캔버스)·글
    assert {id(s): s.scale.var.get() for s in (a.alpha_row, a.scale_row, a.ui_row)} == values  # 슬라이더 값은 그대로


def test_wheel_still_works_after_opening_and_closing_route_view(make_app):
    a = make_app(96)
    a.open_routes()
    a.root.update()
    a._route_win.close()
    a.root.update()
    sf = _show_tab(a, "tools")
    lab = _pick(a, sf)
    _wheel_over(a, lab)
    assert sf.cv.yview()[0] > 0  # 예전엔 unbind_all 이 모든 탭의 휠 핸들러를 지웠다


def test_hidden_tab_does_not_scroll_and_path_prefix_is_not_confused(make_app):
    from geodeonbar.theme import inside

    assert inside(".!a.!vscroll4.!frame", ".!a.!vscroll4") and not inside(".!a.!vscroll42", ".!a.!vscroll4")
    a = make_app(96)
    tools = _show_tab(a, "tools")
    other = a._tab_scrolls["deck"]
    other.cv.yview_moveto(0)
    lab = _pick(a, tools)
    _wheel_over(a, lab)
    assert tools.cv.yview()[0] > 0 and other.cv.yview()[0] == 0  # 보이는 탭만 스크롤


def test_wheel_over_combobox_list_or_text_is_left_to_the_widget(make_app):
    from geodeonbar.theme import wheel_taken

    a = make_app(96)
    tb = tk.Text(a.root)
    lb = tk.Listbox(a.root)
    assert wheel_taken(tb) and wheel_taken(lb)
    assert not wheel_taken(a.alpha_row.scale) and not wheel_taken(a.alpha_row.name)


def test_dialog_body_scrolls_with_wheel_even_when_focus_is_on_a_button(make_app, monkeypatch):
    from geodeonbar import dialogs

    a = make_app(96)
    monkeypatch.setattr(dialogs, "work_area", lambda win, x, y: (0, 0, 1280, 720))  # 작은 영역 -> 스크롤이 생긴다
    out = {}

    def probe():
        w = _tops(a)[-1]
        a.root.update()
        box = [c for f in w.winfo_children() for c in f.winfo_children() if c.winfo_class() == "Text"][0]
        btn = [b for f in w.winfo_children() for b in f.winfo_children() if b.winfo_class() == "Button"][0]
        btn.focus_force()
        a.root.update()
        out["before"] = box.yview()[0]
        btn.event_generate("<MouseWheel>", delta=-120)
        btn.event_generate("<MouseWheel>", delta=-120)
        a.root.update()
        out["after"] = box.yview()[0]
        box.event_generate("<MouseWheel>", delta=-120)  # 본문 위에서도 (두 번 굴러가지 않고 한 칸씩)
        a.root.update()
        out["after_box"] = box.yview()[0]
        w.destroy()

    a.root.after(300, probe)
    dialogs.ask(a.root, "개선된 거던바", "\n".join(f"{i}. 긴 본문 줄입니다." for i in range(200)))
    assert out["before"] == 0.0 and out["after"] > 0.0 and out["after_box"] > out["after"]
