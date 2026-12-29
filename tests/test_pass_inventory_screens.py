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
    # OCR 이 아무것도 못 읽어도 레벨 숫자는 글자 모양 맞춤으로 읽는다 (유료 여부는 글자라 그대로 미확인)
    assert r.xp == 9 and r.level == 484 and r.paid is None and r.is_pass_screen
    assert r.missing == ["유료 패스"]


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


def test_inventory_number_read_by_shape_when_ocr_fails():
    assert V.read_selection_box(INV, lambda img: "").count == 3594
    assert V.read_selection_box(INV, lambda img: "3594").count == 3594
    assert V.read_selection_box(INV, lambda img: "3591").count is None  # OCR 과 모양이 다르면 믿지 않는다


def test_digits_on_user_frames_1490():
    inv = Image.open(FIX / "inventory_digits_1490.webp").convert("RGB")
    pas = Image.open(FIX / "pass_digits_1490.webp").convert("RGB")
    assert V.read_selection_box(inv, lambda img: "").count == 3594
    assert P.read_pass(pas, lambda img: "").level == 484


def test_pass_level_ocr_disagreement_is_unread():
    outs = iter(["485", ""])
    pas = Image.open(FIX / "pass_digits_1490.webp").convert("RGB")
    r = P.read_pass(pas, lambda img: next(outs))
    assert r.level != 485  # OCR 과 모양이 다른데 신뢰도 차이가 크지 않으면 못 읽은 것으로 둔다 (기존 값 유지)
    assert "판정" in r.detail and "485" in r.detail


def test_inventory_unknown_digit_shape_is_none():
    import numpy as np
    from geodeonbar import digitfont as D

    assert D.read_digits(np.zeros((30, 40), dtype=bool)) is None
    blob = np.zeros((31, 14), dtype=bool)
    blob[:, :] = True  # 아무 숫자도 아닌 덩어리
    assert D.read_digits(blob) is None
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


def test_decide_rules():
    from geodeonbar import digitfont as D

    good = D.Shape(value=3594, conf=0.95)
    weak = D.Shape(value=3594, conf=0.55)
    none = D.Shape()
    assert D.decide("3594", 3594, good)[0] == 3594
    assert D.decide("", None, good)[0] == 3594
    assert D.decide("3591", 3591, D.Shape(value=3594, conf=0.99))[0] == 3594  # 모양 신뢰도가 OCR 보다 충분히 높음
    assert D.decide("3591", 3591, weak)[0] is None  # 비슷하면 기존 값 유지
    assert D.decide("0", 0, none)[0] is None  # OCR 만 0 이면 믿지 않는다 (0 으로 덮어쓰지 않는다)
    assert D.decide("12", 12, none)[0] == 12
    v, why = D.decide("", None, none)
    assert v is None and "기존 값 유지" in why and "OCR 원문" in why and "글자 모양" in why


def test_read_detail_records_ocr_shape_and_verdict():
    r = V.read_selection_box(INV, lambda img: "3591")
    assert "OCR 원문 '3591'" in r.detail and "글자 모양" in r.detail and "판정" in r.detail


def test_learns_missing_digit_after_two_consistent_samples(tmp_path):
    import numpy as np
    from geodeonbar import digitfont as D

    D.configure(tmp_path)
    try:
        m = np.zeros((31, 14), dtype=bool)  # 견본에 없는 모양(가로줄무늬) 하나
        m[::4, :] = True
        m[1::4, :] = True
        sh = D.read_shape(m)
        assert sh.value is None and sh.glyphs[0].digit is None
        D.learn(sh, "7")
        assert "7" not in D.learned_digits()  # 후보 1개
        D.learn(D.read_shape(m), "7")
        assert "7" in D.learned_digits()  # 같은 모양을 두 번 → 배움
        D.configure(tmp_path)
        assert "7" in D.learned_digits()  # 다시 불러와도 남는다
        assert D.read_shape(m).value == 7
        D.learn(D.read_shape(m), "12")  # 글자 수가 다르면 배우지 않는다
    finally:
        D.configure(tmp_path / "none")
