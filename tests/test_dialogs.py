"""확인·알림·글 창(dialogs): 글자 크기 1.0x/1.4x × 화면 배율 100/150/200% 에서 크기·위치·버튼·스크롤·단일 창을 확인한다."""
import re
import tkinter as tk
import tkinter.font as tkfont

import pytest

from geodeonbar import dialogs

LONG = "\n".join(f"{i}. 새 기능 설명이 아주 길게 이어집니다. 긴 본문은 버튼을 가리지 않고 본문만 스크롤돼야 해요." for i in range(1, 160))
COMBOS = [(sc, pct) for sc in (1.0, 1.4) for pct in (100, 150, 200)]


@pytest.fixture
def root():
    try:
        r = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    r.geometry("+200+150")
    yield r
    for w in list(dialogs._open.values()):
        try:
            w.destroy()
        except tk.TclError:
            pass
    dialogs._open.clear()
    dialogs._main = dialogs._factor = None
    r.destroy()


def _scale(root, sc, pct):
    """앱의 _apply_ui_scale 과 같은 방식으로 글꼴·tk scaling 을 맞춘다."""
    pf = pct / 100.0
    root.tk.call("tk", "scaling", pf * 96 / 72.0)
    base = max(8, round(10 * sc))
    for name in ("TkDefaultFont", "TkTextFont"):
        tkfont.nametofont(name).configure(family="Malgun Gothic", size=base)
    dialogs.configure(root, lambda: sc * pf)
    return base, sc * pf


def _geo(win):
    m = re.match(r"(\d+)x(\d+)([+-]\d+)([+-]\d+)", win.geometry())
    w, h, x, y = (int(g) for g in m.groups())
    return x, y, w, h


def _top(root):
    return [w for w in root.winfo_children() if w.winfo_class() == "Toplevel"][-1]


def _run_modal(root, fn, check):
    """모달 창을 띄우고(fn), 뜬 뒤에 check(win) 를 실행한 다음 창을 닫는다. fn 의 반환값을 돌려준다."""
    out = {}

    def probe():
        win = _top(root)
        try:
            root.update()
            out["info"] = check(win)
        except BaseException as e:  # 검사가 실패해도 모달 창은 닫아서 테스트가 멈추지 않게 한다
            out["err"] = e
        finally:
            if win.winfo_exists():
                win.destroy()

    root.after(300, probe)
    out["ret"] = fn()
    if "err" in out:
        raise out["err"]
    return out


@pytest.mark.parametrize("sc,pct", COMBOS)
def test_ask_follows_font_size_and_screen_scale_and_stays_in_work_area(root, sc, pct):
    base, p = _scale(root, sc, pct)
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    wa = dialogs.work_area(root, 0, 0)

    def check(win):
        x, y, w, h = _geo(win)
        assert wa[0] <= x and x + w <= wa[2] and wa[1] <= y and y + h <= wa[3]
        assert w <= (wa[2] - wa[0]) * dialogs.FILL + 2 and h <= (wa[3] - wa[1]) * dialogs.FILL + 2
        text = [c for f in win.winfo_children() for c in f.winfo_children() if c.winfo_class() == "Text"][0]
        assert int(tkfont.Font(font=text.cget("font")).cget("size")) == base  # 본창과 같은 글자 크기
        btns = [b for f in win.winfo_children() for b in f.winfo_children() if b.winfo_class() == "Button"]
        assert [b.cget("text") for b in btns] == ["아니요", "예"]
        for b in btns:  # 버튼은 항상 창 안
            assert b.winfo_rooty() + b.winfo_height() <= win.winfo_rooty() + win.winfo_height() + 1
        return w

    res = _run_modal(root, lambda: dialogs.ask(root, "이번 판 기록 삭제", "이번 판 기록을 삭제할까요?\n\n기록한 테마팩, 획득 기프트, 편성 및 탐사 시간이 함께 삭제됩니다.\n(되돌릴 수 없어요)"), check)
    assert res["ret"] is False  # 창을 닫으면 취소


def test_dialog_grows_with_scale(root):
    widths = {}
    for sc, pct in ((1.0, 100), (1.4, 100), (1.4, 200)):
        _scale(root, sc, pct)
        widths[(sc, pct)] = _run_modal(root, lambda: dialogs.ask(root, "t", "이번 판 기록을 삭제할까요?\n(되돌릴 수 없어요)"), lambda win: _geo(win)[2:])["info"]
    assert widths[(1.0, 100)][0] < widths[(1.4, 100)][0] < widths[(1.4, 200)][0]
    assert widths[(1.0, 100)][1] < widths[(1.4, 100)][1] < widths[(1.4, 200)][1]


@pytest.mark.parametrize("sc,pct", COMBOS)
def test_long_body_scrolls_and_buttons_stay_inside(root, sc, pct, monkeypatch):
    _scale(root, sc, pct)
    wa = (0, 0, 1280, 720)  # 작은 작업 영역으로 줄여서 넘치는 경우를 만든다
    monkeypatch.setattr(dialogs, "work_area", lambda win, x, y: wa)

    def check(win):
        x, y, w, h = _geo(win)
        assert wa[0] <= x and x + w <= wa[2] and wa[1] <= y and y + h <= wa[3], (x, y, w, h)
        text = [c for f in win.winfo_children() for c in f.winfo_children() if c.winfo_class() == "Text"][0]
        sbs = [c for f in win.winfo_children() for c in f.winfo_children() if c.winfo_class() == "TScrollbar"]
        assert sbs and sbs[0].winfo_ismapped()  # 스크롤바가 생겼다
        assert text.yview()[1] < 1.0  # 본문은 일부만 보인다
        btns = [b for f in win.winfo_children() for b in f.winfo_children() if b.winfo_class() == "Button"]
        assert len(btns) == 2
        for b in btns:
            assert b.winfo_ismapped() and b.winfo_rooty() + b.winfo_height() <= win.winfo_rooty() + win.winfo_height() + 1
        return True

    res = _run_modal(root, lambda: dialogs.ask(root, "개선된 거던바", LONG, ok_text="예", cancel_text="아니요", default_ok=True), check)
    assert res["info"] is True


def test_dialog_centers_on_main_window_but_is_pushed_inside_work_area(root, monkeypatch):
    _scale(root, 1.4, 150)
    wa = (0, 0, 1600, 900)
    monkeypatch.setattr(dialogs, "work_area", lambda win, x, y: wa)
    root.geometry("300x300+700+300")
    root.update()

    def centered(win):
        x, y, w, h = _geo(win)
        cx, cy = root.winfo_rootx() + root.winfo_width() // 2, root.winfo_rooty() + root.winfo_height() // 2
        assert abs((x + w // 2) - cx) <= 2 and abs((y + h // 2) - cy) <= 2  # 본창 가운데
        return True

    assert _run_modal(root, lambda: dialogs.notice(root, "t", "안내"), centered)["info"]
    root.geometry("300x300+1550+850")  # 본창이 화면 끝에 걸쳤다
    root.update()

    def inside(win):
        x, y, w, h = _geo(win)
        assert x + w <= wa[2] and y + h <= wa[3] and x >= wa[0] and y >= wa[1], (x, y, w, h)
        return True

    assert _run_modal(root, lambda: dialogs.notice(root, "t", "안내\n" * 5), inside)["info"]


def test_default_is_no_enter_and_esc_cancel(root):
    _scale(root, 1.4, 100)
    for ev, default_ok, want in (("<Return>", False, False), ("<Escape>", False, False), ("<Return>", True, True), ("<Escape>", True, False)):
        root.after(250, lambda e=ev: (_top(root).event_generate(e)))
        assert dialogs.ask(root, "t", "정말 지울까요?", default_ok=default_ok) is want


def test_same_window_opens_only_once_and_second_call_raises_it(root):
    _scale(root, 1.4, 100)
    a = dialogs.text_window(root, "수집 항목 자세히 보기", "내용 " * 50, key="policy")
    b = dialogs.text_window(root, "개인정보·수집 항목 안내", "내용 " * 50, key="policy")
    assert a is b
    assert len([w for w in root.winfo_children() if w.winfo_class() == "Toplevel"]) == 1
    assert dialogs.raise_open("policy") and dialogs.is_open("policy")
    a.destroy()
    root.update()
    assert not dialogs.is_open("policy")
    c = dialogs.text_window(root, "x", "새로", key="policy")  # 닫은 뒤에는 다시 열린다
    assert c is not a and dialogs.is_open("policy")


def test_consent_dialog_opens_once_and_keeps_buttons_visible(root, monkeypatch):
    from geodeonbar.telemetry_ui import ConsentDialog

    _scale(root, 1.4, 200)
    got = []
    d1 = ConsentDialog(root, got.append)
    d2 = ConsentDialog(root, got.append)  # 다시 눌러도 하나만
    root.update()
    assert d2.win is d1.win
    assert len([w for w in root.winfo_children() if w.winfo_class() == "Toplevel"]) == 1
    x, y, w, h = _geo(d1.win)
    wa = dialogs.work_area(root, 0, 0)
    assert wa[0] <= x and x + w <= wa[2] and wa[1] <= y and y + h <= wa[3]
    for b in (d1.yes, d1.no):
        assert b.winfo_rooty() + b.winfo_height() <= d1.win.winfo_rooty() + d1.win.winfo_height() + 1
    assert d1.var.get() is False and str(d1.yes["state"]) == "disabled"
    d1._finish(False)
    assert got == [False]  # 두 번째 호출은 on_done 을 부르지 않는다


def test_consent_body_scrolls_in_small_work_area(root, monkeypatch):
    from geodeonbar.telemetry_ui import ConsentDialog

    _scale(root, 1.4, 200)
    monkeypatch.setattr(dialogs, "work_area", lambda win, x, y: (0, 0, 900, 520))
    d = ConsentDialog(root, lambda a: None)
    root.update()
    x, y, w, h = _geo(d.win)
    assert x + w <= 900 and y + h <= 520
    for b in (d.yes, d.no):  # 작은 영역에서도 체크·버튼은 보인다
        assert b.winfo_ismapped() and b.winfo_rooty() + b.winfo_height() <= d.win.winfo_rooty() + d.win.winfo_height() + 1
    d._finish(False)
