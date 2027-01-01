"""획득 팝업 머리판('E.G.O 기프트를 획득했습니다.')을 글자 읽기 없이 가볍게 알아보는 도구.

머리판은 팝업이 뜰 때마다 같은 자리에 같은 모양이라, 그 띠를 아주 작게 줄인 흑백 그림과 기준 그림의 상관 계수로 판단한다
(프레임 하나에 1밀리초 안팎). 팝업이 0.1~0.2초만 보였다 사라지는 경우를 잡으려고, 글자 읽기(OCR)와 따로 빠르게 훑는 데 쓴다.
기준 그림은 1438x848 화면의 팝업에서 잘라 낸 것이고, 화면 크기가 달라도 비율로 자르고 줄여서 같게 맞춘다."""
from __future__ import annotations

import base64

import numpy as np
from PIL import Image

from .frame import scale, to_px

_TW, _TH = 98, 10
_B64 = "UkBAQEA/Pz9AQEBAQEBAQEJCREFCQ0FAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBBQEJAQEBAQEBAQEBAP0A/QEBAQEBAQD9AQUJDQ0FDQ0BAQEBAQEBAQEBAQEBAQEBEOzo7Ozs7Ozs6Ojo6Ozs7Ojs9Ozw9Ozk6OjlGVFRHW15GXFxcXE5CWFdXWE1HdnZ2dmM6OkR2aURvSGd0dHR0QVp4SmRsSTo9hlM6OlhNOz1vTlhZWExuOjo6Ojk5OTk5OUQ8PDw7PDw8PD+Xmo07PEaLqo88PUedrH48PHrByHqPiWPEta3LdVaSkpKSaVSloqGykTw8scjJl8RTqJJ0c3NLxsqdsrlYZ6bGrHhJpHI9P7tfwcCyY7Q3Ozs7Ozs7Ozw7SkBAPz8/Pz8/Q8ZYSTs/poFKQz4/i3Mvrlk/OyynZZGLPa1dQcs3Zci3uLeAWreYmJh0Pz+jcIiExFSguri4t06rdpPGx1qPcTNcilGkcT8/u2DBQytouVA/Pz8/Pz8/Pj9FPDw8Ozs7OztAxbWVO0a/LpacUzuiVzySazs7Tsc/j4lixrWwzHlivmtsbFV6qKioqKQ7O1moqoPJXJmTk5OUY6GobK+3Xra7vby8dqNvOzy6XsFOO2jHaTs7Ozs7Ozs7O0I4Nzc3Nzc3OD3GPC42O7peUrdXOJJuN6dUN0GkjjGOiUJKSkpKO0x1dXV1U0mNjIyXeTI3lJyHdKFLf4mJiolAM40+cGUxfntXWZk/oX5ga8BcwWhkiLMsODc3Nzc3ODc3QTIzMzMzMzMyOMG6rktAVLe6xFJWR6mmiSkydporM4yIir+/v7+xd7Kzs7OqTLWLi5V0MzNbkJCRyUxxfX2EyzmCx67DrFKdrIeJykaZs56Nwlq9vbSysy5bMjIzMzMyMzI6JicmJiYmJiYlIB4eRS8mIi8hKkgmIyIeJiYpHSYmWVMwMTExMS8sMDAwMC82enp6elkmJSUiIiN5MSUkJC96KGQuXkldQWR7fHt7MCAbHiJxOyMaGjxrIlQjJiYmJyUlJTQdHR0cHBwcHBwcHBsbGxsbGxwcHBwcHBwcHBwcHBwbGxwcHBwcHBwcHBwcHBwcHBwcHR0dHR0dHR0dHR0dHR0dHRwcHB0cHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcJSgnJycnJycnJycnJycnJycnJycnKCcnJycnJycnJycnJycnJycnJycnJycnJycnJycnJycnJycnJycnJycnJycnJycnJycnJycnJycnKCcnJycnJycnJycnJycnJycnJyc="
_tmpl = None

PLAQUE_THRESHOLD = 0.75  # 이 이상이면 머리판이 보이는 것 (24초 영상: 팝업 프레임은 0.93 이상, 아닌 프레임의 최고 점수는 0.4)


def _feat(a: np.ndarray) -> np.ndarray:
    a = a.astype(np.float32).ravel()
    a = a - a.mean()
    return a / (float(np.linalg.norm(a)) + 1e-6)


def _template() -> np.ndarray:
    global _tmpl
    if _tmpl is None:
        raw = np.frombuffer(base64.b64decode(_B64), dtype=np.uint8).reshape(_TH, _TW)
        _tmpl = _feat(raw)
    return _tmpl


_REF = (1438.0, 848.0)  # 기준 그림을 잘라 낸 화면 크기


def plaque_box(width: int, height: int):
    """머리판 자리 (왼, 위, 오른, 아래). 잰 화면(1438x848)에서의 자리를 틀 규칙(frame.py)으로 옮긴다."""
    w0, h0 = _REF
    cx, ref_w = w0 / 2.0, h0 * 16.0 / 9.0
    box = (cx - ref_w * 0.165, h0 * 0.2358, cx + ref_w * 0.160, h0 * 0.2948)
    return to_px(box, width, height, _REF)


_VARIANTS = [(dw, dx, dy) for dw in (0.94, 1.0, 1.06) for dx in (-0.012, 0.0, 0.012) for dy in (-0.004, 0.0, 0.004)]


def plaque_score(img: Image.Image) -> float:
    """머리판 자리를 폭 ±6%, 가로 ±1.2%, 세로 ±0.4% 만큼 조금씩 바꿔 가며 견줘 가장 높은 점수를 돌려준다
    (팝업 크기·위치가 화면(관측 화면 위, 던전 맵 위 등)에 따라 조금씩 다르다)."""
    w, h = img.size
    l, t, r, b = plaque_box(w, h)
    if r - l < 8 or b - t < 4:
        return 0.0
    g = img.convert("L")
    k = scale(w, h, _REF)  # 잰 화면 대비 지금 크기 (흔들어 보는 폭도 같은 비율)
    ref_w, fh = _REF[1] * 16.0 / 9.0 * k, _REF[1] * k
    best = -1.0
    tm = _template()
    for dw, dx, dy in _VARIANTS:
        cxm = (l + r) / 2.0 + dx * ref_w
        half = (r - l) / 2.0 * dw
        ty = t + dy * fh
        box = (round(cxm - half), round(ty), round(cxm + half), round(ty + (b - t)))
        if box[0] < 0 or box[2] > w or box[1] < 0 or box[3] > h:
            continue
        a = np.asarray(g.crop(box).resize((_TW, _TH), Image.Resampling.BOX), dtype=np.float32)
        best = max(best, float(_feat(a) @ tm))
    return best


def has_popup(img: Image.Image) -> bool:
    return plaque_score(img) >= PLAQUE_THRESHOLD
