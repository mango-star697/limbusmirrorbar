import pathlib

from PIL import Image

from geodeonbar.analyzer import ScreenAnalyzer
from geodeonbar.layout import compute_ocr_rois
from geodeonbar.repository import PackRepository

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = PackRepository(ROOT / "LimbusOverlay")
FRAME = Image.open(ROOT / "tests" / "fixtures" / "ego_choice.jpg").convert("RGB")


def analyzer(texts):
    class A(ScreenAnalyzer):
        def _recognize(inner, frame, rect, name, boost=False):  # noqa: N805
            inner.trace[name] = texts.get(name, "")
            return texts.get(name, "")

    return A(REPO, None)


def test_choice_screen_is_hot():
    r = analyzer({"choice_tags": "획득 E.G.O 기프트 획득 E.G.O 기프트 획득 E.G.O 기프트"}).analyze_frame(FRAME)
    assert r.hot and "선택 화면" in r.summary
    assert not r.newly_acquired and not r.route_gifts


def test_garbled_tags_still_count():
    for t in ("oe | E.G.0   |프트  고", "획득 E.G.O 기프트", "E.G.O E.G.O"):
        r = analyzer({"choice_tags": t}).analyze_frame(FRAME)
        assert r.hot and "선택 화면" in r.summary, t
    r = analyzer({"choice_tags": "E.G.O 기프트 관측"}).analyze_frame(FRAME)
    assert "선택 화면" not in r.summary


def test_second_capture_rois_fit_too():
    f2 = Image.open(ROOT / "tests" / "fixtures" / "ego_choice2.jpg").convert("RGB")
    t = compute_ocr_rois(*f2.size).choice_tags
    assert 185 <= t.top <= 195 and 212 <= t.bottom <= 222


def test_acquire_popup_header_is_not_the_choice_screen():
    r = analyzer({"choice_tags": "E.G.O 기프트를 획득했습니다."}).analyze_frame(FRAME)
    assert "선택 화면" not in r.summary


def test_rois_sit_on_the_tags_and_button():
    rois = compute_ocr_rois(*FRAME.size)
    t, b = rois.choice_tags, rois.choice_skip
    assert 180 <= t.top <= 200 and 205 <= t.bottom <= 225 and t.left < 440 and t.right > 1030
    assert b.left < 980 and b.right > 1165 and 630 <= b.top <= 645 and b.bottom >= 712


def test_clear_diagnostics(tmp_path):
    from geodeonbar.diagnose import clear_diagnostics, count_diagnostics

    (tmp_path / "acquire").mkdir()
    for n in ("a_frame.png", "a_ocr.txt", "acquire/acq_1.png", "acquire/acq_1.txt"):
        (tmp_path / n).write_text("x")
    assert count_diagnostics(tmp_path) == 4
    assert clear_diagnostics(tmp_path) == 4
    assert count_diagnostics(tmp_path) == 0
    assert not any(p.is_file() for p in tmp_path.rglob("*"))
    assert clear_diagnostics(tmp_path / "none") == 0
