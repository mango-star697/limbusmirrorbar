"""기프트 도감 드롭다운: 화면의 글자·화살표를 실제로 눌러 열리고, 고르면 바뀌고, 전체 보기는 검색어를 유지한다.
(xvfb-run -a python tests/ui_synth_drop_smoke.py)"""
import sys
import time
import tkinter as tk
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from geodeonbar import giftcatalog
from geodeonbar.repository import PackRepository
from geodeonbar.synthui import SynthWindow

root = tk.Tk()
cat = giftcatalog.from_repo(PackRepository(ROOT / "LimbusOverlay"))
w = SynthWindow(root, 1.0, rows=cat)


def pump(sec=0.3):
    end = time.time() + sec
    while time.time() < end:
        root.update()
        time.sleep(0.01)


pump(0.5)
cv = w.cv


def click(item):
    x1, y1, x2, y2 = cv.bbox(item)
    x, y = int((x1 + x2) / 2), int((y1 + y2) / 2)
    cv.event_generate("<Motion>", x=x, y=y)
    cv.update()
    cv.event_generate("<ButtonPress-1>", x=x, y=y)
    cv.event_generate("<ButtonRelease-1>", x=x, y=y)
    pump(0.4)


def drop_items():
    ids = cv.find_withtag("drop")
    text = [i for i in ids if cv.type(i) == "text"][0]
    arrow = [i for i in ids if cv.type(i) == "image"][-1]
    return text, arrow


text_id, arrow_id = drop_items()
assert cv.itemcget(text_id, "text") == "필터: 전체", cv.itemcget(text_id, "text")

# 글자를 한 번 누르면 열리고 계속 열려 있다
click(text_id)
assert w._popup is not None, "글자를 눌러도 목록이 안 열린다"
pump(0.6)
assert w._popup is not None, "열린 목록이 바로 닫힌다"
# 한 번 더 누르면 닫힌다
click(drop_items()[0])
assert w._popup is None
# 화살표도 마찬가지
click(drop_items()[1])
assert w._popup is not None
pump(0.6)
assert w._popup is not None

# 목록 모양: 맨 위 전체 보기, 종류 묶음, 키워드 묶음
lst = [c for c in w._popup.winfo_children()[0].winfo_children() if c.winfo_class() == "Canvas"][0]
items = lst.items
assert items[0] == "전체 보기"
assert items[1] == "종류" and items[2:7] == ["일반", "합성", "히든", "특수팩", "EX"], items[:8]
k = items.index("키워드")
assert "화상" in items[k + 1:] and "출혈" in items[k + 1:] and k == 7
assert lst.heads == {1, k}

# 제목 줄은 눌러도 아무 일 없다
lst.sel = 0
before = w.kw.get()
lst._index_at = lambda y: 1
e = type("E", (), {"y": 5})()
lst._click(e)
assert w.kw.get() == before and w._popup is not None

# 검색어를 넣어 두고 화상을 고른다 (실제 클릭)
w.q.set("")
w.refresh()
all_n = len(w.shown)
w.q.set("불")
w._q_refresh()
pump(0.3)
n_q = len(w.shown)
lst._index_at = type(lst)._index_at.__get__(lst)
lst.update()
ys = lst._layout()[1]
idx = items.index("화상")
y = (ys[idx] + ys[idx + 1]) / 2 - lst.top
lst.event_generate("<Motion>", x=40, y=int(y))
lst.event_generate("<Button-1>", x=40, y=int(y))
pump(0.4)
assert w.kw.get() == "화상" and w._popup is None
assert cv.itemcget(drop_items()[0], "text") == "필터: 화상"
assert w.shown and all(r["keyword"] == "화상" for r in w.shown)
assert len(w.shown) <= n_q and w.count.get() == f"{len(w.shown)}개"
n_fire = len(w.shown)

# 다시 열어 전체 보기 -> 검색어는 그대로, 필터만 풀림
click(drop_items()[0])
assert w._popup is not None
lst = [c for c in w._popup.winfo_children()[0].winfo_children() if c.winfo_class() == "Canvas"][0]
lst.update()
ys = lst._layout()[1]
y = (ys[0] + ys[1]) / 2 - lst.top
lst.event_generate("<Motion>", x=40, y=int(y))
lst.event_generate("<Button-1>", x=40, y=int(y))
pump(0.4)
assert w.kw.get() == "전체" and w.q.get() == "불", (w.kw.get(), w.q.get())
assert cv.itemcget(drop_items()[0], "text") == "필터: 전체"
assert len(w.shown) == n_q >= n_fire

# 바깥쪽(빈 곳) 클릭은 열린 목록을 닫는다
click(drop_items()[1])
assert w._popup is not None
cv.event_generate("<ButtonPress-1>", x=3, y=3)
pump(0.2)
assert w._popup is None
w.close()
print("synth drop ok", all_n, n_q, n_fire)
