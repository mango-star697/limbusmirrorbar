import pathlib

import pytest
from PIL import Image

from geodeonbar import inventoryscreen as V
from geodeonbar import passscreen as P

FIX = pathlib.Path(__file__).resolve().parent / "fixtures"
PASS = Image.open(FIX / "pass_screen.webp").convert("RGB")
INV = Image.open(FIX / "inventory_consumables.webp").convert("RGB")


def test_pass_diamonds_nine_lit():
    assert P.count_lit(P.diamond_scores(PASS)) == 9


def test_pass_partial_reading_keeps_unread_unset():
    r = P.read_pass(PASS, lambda img: "")
    assert r.xp == 9 and r.level is None and r.paid is None and r.is_pass_screen
    assert r.missing == ["패스 레벨", "유료 패스"]


def test_pass_with_text():
    # 첫 호출 = 레벨 숫자 칸, 둘째 호출 = 'LIMBUS PASS 사용 중' 칸
    outs = iter(["484", "LIMBUS PASS 사용 중"])
    r = P.read_pass(PASS, lambda img: next(outs))
    assert (r.level, r.xp, r.paid) == (484, 9, True) and r.missing == []


def test_paid_never_defaults_to_free():
    assert P.parse_banner("LIMBUS PASS")[1] is None
    assert P.parse_banner("")[1] is None
    assert P.parse_banner("LIMBUS PASS 사용 중") == (True, True)


def test_other_screen_is_not_pass_screen():
    r = P.read_pass(INV, lambda img: "")
    assert not r.is_pass_screen and r.xp is None


def test_inventory_finds_selection_box_slot():
    score, hit = V.find_box_icon(INV)
    assert score > 0.9 and abs(hit[0] - 1126) <= 4 and abs(hit[1] - 462) <= 4


def test_inventory_reads_only_that_slot():
    r = V.read_selection_box(INV, lambda img: "3594")
    assert r.found and r.count == 3594


def test_inventory_missing_icon_is_not_zero():
    for img in (PASS, Image.open(FIX / "victory_screen.jpg").convert("RGB")):
        r = V.read_selection_box(img, lambda i: "0")
        assert not r.found and r.count is None


def test_inventory_unreadable_number_is_none():
    assert V.read_selection_box(INV, lambda img: "").count is None
    assert V.parse_count("3,594") == 3594 and V.parse_count("") is None


def test_inventory_scaled_window():
    small = INV.resize((960, 565), Image.LANCZOS)
    assert V.find_box_icon(small)[0] > 0.85


@pytest.mark.skipif(__import__("shutil").which("tesseract") is None, reason="tesseract 없음")
def test_with_tesseract():
    import subprocess
    import tempfile

    def ocr(img):
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            img.save(f.name)
        return subprocess.run(["tesseract", f.name, "-", "--psm", "8", "-c", "tessedit_char_whitelist=0123456789"],
                              capture_output=True, text=True).stdout

    assert V.read_selection_box(INV, ocr).count == 3594
