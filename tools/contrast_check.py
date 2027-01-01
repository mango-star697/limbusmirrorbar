"""Tokens.qml 의 글자색 명암비(WCAG)를 다시 계산한다. 본문 글자는 4.5:1 이상이어야 한다.

사용: python tools/contrast_check.py   (실패하면 종료 코드 1)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

TOKENS = Path(__file__).resolve().parent.parent / "geodeonbar" / "qml" / "Tokens.qml"
MIN = 4.5


def load() -> dict:
    return dict(re.findall(r'readonly property color (\w+):\s*"(#[0-9A-Fa-f]{6})"', TOKENS.read_text(encoding="utf-8")))


def lum(h: str) -> float:
    def ch(i: int) -> float:
        c = int(h[1 + i * 2: 3 + i * 2], 16) / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(0) + 0.7152 * ch(1) + 0.0722 * ch(2)


def ratio(a: str, b: str) -> float:
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def main() -> int:
    t = load()
    pairs = [(fg, bg) for fg in ("text", "sub", "gold", "champagne", "bad", "ok") for bg in ("card", "bg", "raised")]
    pairs += [("text", "rowHover"), ("champagne", "onTop"), ("sub", "raisedHoverTop"), ("text", "raisedHoverTop")]
    bad = 0
    for fg, bg in pairs:
        r = ratio(t[fg], t[bg])
        mark = "OK " if r >= MIN else "FAIL"
        if mark == "FAIL":
            bad += 1
        print(f"{mark} {fg:9s} {t[fg]} on {bg:14s} {t[bg]} = {r:5.2f}:1")
    # 글자가 아닌 경계선·손잡이: 눈에 띄려면 3:1 이상 (WCAG 비텍스트 대비)
    for fg, bg in (("fieldLine", "raised"), ("fieldLine", "card"), ("fieldLine", "bg"), ("bronze", "card")):
        r = ratio(t[fg], t[bg])
        mark = "OK " if r >= 3.0 else "FAIL"
        if mark == "FAIL":
            bad += 1
        print(f"{mark} {fg:9s} {t[fg]} on {bg:14s} {t[bg]} = {r:5.2f}:1  (경계선, 기준 3:1)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
