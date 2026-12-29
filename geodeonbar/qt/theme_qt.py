"""PySide6 창 공통 테마: 세피아 다크 + 금색 포인트 (Tkinter 쪽 calcui 의 색을 그대로 쓴다), 둥근 카드, 마우스 오버, 스크롤바, 드롭다운."""
from __future__ import annotations

WIN_BG, CARD, INNER, CARD_LINE, GOLD, GOLD_LINE = "#14110d", "#241f19", "#17130f", "#3a3128", "#e0b866", "#8a6d2f"
TXT, SUB, BAD, OK = "#f0e6d2", "#a8997f", "#e07a5f", "#7fb069"

from pathlib import Path

ARROW = (Path(__file__).with_name("arrow.svg")).as_posix()

QSS = f"""
* {{ font-family: "Malgun Gothic", "Noto Sans CJK KR", "Segoe UI", sans-serif; color: {TXT}; }}
QWidget#win, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {WIN_BG}; border: none; }}
QFrame#card {{ background: {CARD}; border: 1px solid {CARD_LINE}; border-radius: 10px; }}
QLabel {{ background: transparent; }}
QLabel#sub {{ color: {SUB}; }}
QLabel#gold {{ color: {GOLD}; font-weight: bold; }}
QLabel#bad {{ color: {BAD}; }}
QLabel#ok {{ color: {OK}; }}
QLabel#title {{ color: {GOLD}; font-weight: bold; }}
QLabel#portrait {{ background: {INNER}; border-radius: 6px; }}
QLineEdit {{ background: {INNER}; border: 1px solid transparent; border-radius: 6px; padding: 5px 8px; selection-background-color: {GOLD_LINE}; }}
QLineEdit:hover {{ border-color: {CARD_LINE}; }}
QLineEdit:focus {{ border-color: {GOLD_LINE}; }}
QPushButton {{ background: {INNER}; border: 1px solid transparent; border-radius: 6px; padding: 6px 12px; }}
QPushButton:hover {{ background: #2e271f; border-color: {GOLD_LINE}; }}
QPushButton:pressed {{ background: #3a3128; }}
QPushButton[choice="true"]:checked {{ background: #4a3b22; color: {GOLD}; border-color: {GOLD_LINE}; }}
QPushButton#accent {{ color: {GOLD}; border-color: {GOLD_LINE}; }}
QComboBox {{ background: {INNER}; border: 1px solid transparent; border-radius: 6px; padding: 5px 10px; }}
QComboBox:hover {{ border-color: {GOLD_LINE}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{ image: url({ARROW}); width: 12px; height: 8px; }}
QComboBox QAbstractItemView {{ background: {CARD}; border: 1px solid {GOLD_LINE}; selection-background-color: #4a3b22; selection-color: {GOLD}; outline: none; padding: 4px; }}
QProgressBar {{ background: {CARD_LINE}; border: none; border-radius: 2px; max-height: 4px; min-height: 4px; }}
QProgressBar::chunk {{ background: {GOLD}; border-radius: 2px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {CARD_LINE}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {GOLD_LINE}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
"""
