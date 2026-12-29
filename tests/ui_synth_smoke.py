"""합성 기프트 효과 창 스모크 (xvfb-run -a python tests/ui_synth_smoke.py)"""
import sys
import tkinter as tk
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from geodeonbar import dwmglass
from geodeonbar.synthui import GLASS_MAX, SynthWindow, glass_body

root = tk.Tk()
got = []
w = SynthWindow(root, 1.0, alpha=0.8, topmost=True, on_prefs=lambda a, t: got.append((a, t)))
root.update()
assert w.lb.size() > 50
w.alpha.set(0.95)
w._apply()
assert got and got[-1] == (0.95, True), got
# 한글 조합처럼 값이 연달아 바뀌어도 목록은 다 모인 뒤 한 번만 다시 만든다
calls = []
_orig = w.refresh
w.refresh = lambda: (calls.append(1), _orig())[1]
for part in ("ㅈ", "지", "진", "진ㅎ", "진혼"):
    w.q.set(part); root.update()
assert not calls, "글자를 칠 때마다 바로 갱신하면 입력이 끊긴다"
import time
end = time.time() + 0.5
while time.time() < end:
    root.update(); time.sleep(0.01)
assert len(calls) == 1, calls
w.refresh = _orig
assert w.lb.size() >= 1 and "진혼" in w.lb.get(0)
txt = w.txt.get("1.0", "end")
assert "조합식" in txt and "재에서 재로" in txt and "화상 횟수 6" in txt, txt
w.q.set("zzzz없음")
w._q_refresh()
root.update()
assert "없어요" in w.txt.get("1.0", "end")
w.q.set("")
w.kw.set("출혈")
w.refresh()
assert w.lb.size() >= 1
w.lb.selection_clear(0, "end")
w.lb.selection_set(0)
w.show()
w.q.set("")
w.kw.set("전체")
w.refresh()
root.update()
assert w.sb1.lo == 0.0 and w.sb1.hi < 1.0  # 목록이 길면 스크롤바 손잡이가 생긴다
w.sb1._press(type("E", (), {"y": w.sb1.winfo_height() - 3})())  # 홈 아래쪽을 누르면 한 쪽 내려간다
root.update()
assert w.sb1.lo > 0.0, w.sb1.lo
# 먹은 기프트 자동 검색: 직접 검색 중이 아닐 때만 따라간다
w.q.set("")
root.update()
assert w.follow("진혼") and w.q.get() == "진혼" and w._manual is False
w.q.set("화상")  # 사람이 친 글자 (직접 검색)
assert w._manual is True and w.follow("출혈") is False and w.q.get() == "화상"
w.q.set("")  # 비우면 다시 따라간다
assert w._manual is False and w.follow("출혈") and w.q.get() == "출혈"
print("synth follow ok")
# 최소 크기에서도 검색칸과 분류 드롭다운이 겹치지 않는다 (좁으면 두 줄로)
for sc in (1.0, 1.4):
    wm = SynthWindow(root, sc)
    wm.win.geometry(f"{round(620 * sc)}x{round(380 * sc)}")
    root.update()
    root.update()
    fx = wm.cv.coords(wm._field)[0]
    assert fx + wm._fw[0] <= wm._drop[0] - 4, (sc, fx, wm._fw, wm._drop)
    assert wm._drop[2] <= wm.cv.winfo_width(), (sc, wm._drop)
    wm.close()
print("synth min layout ok")
# 유리 효과: 지원 안 하는 환경(여기: 리눅스)에서는 켜지지 않고, 지원하는 척 하면 켜진다
assert not dwmglass.supported() and not w.glass_ok and not w.glass.get()
w2 = SynthWindow(root, 1.0, glass=True)
root.update()
assert not w2.glass.get()  # 지원 안 하면 요청해도 꺼진 채
w2.close()
b = glass_body(10, 10, 9.0)
assert b.getpixel((0, 0))[3] == round(255 * GLASS_MAX) and b.getpixel((0, 0))[:3] == (20, 24, 29)
assert glass_body(10, 10, 0.0).getpixel((0, 0))[3] == 0
dwmglass.supported = lambda: True
dwmglass.enable = lambda _w: True
dwmglass.disable = lambda _w: None
saved = []
w3 = SynthWindow(root, 1.0, alpha=0.93, glass=True, glass_level=0.3, on_glass=lambda on, lv: saved.append((on, lv)))
root.update()
assert w3.glass.get() and w3.glass_ok
assert str(w3.cv.cget("bg")) == "#000000"  # 검정 = 유리로 비치는 바탕
w3._slide(type("E", (), {"x": w3._slider[1]})())  # 슬라이더 맨 오른쪽: 상한까지만
assert w3.glass_level.get() == GLASS_MAX and saved[-1] == (True, GLASS_MAX), saved
assert w3.alpha.get() == 0.93  # 일반 창 알파는 그대로
assert float(w3.win.attributes("-alpha")) == 1.0  # 유리 효과 중에는 창 전체 알파를 안 쓴다
w3._toggle_glass()  # 끄면 원래 색 · 알파 방식으로 돌아간다
root.update()
assert not w3.glass.get() and saved[-1][0] is False and str(w3.cv.cget("bg")) != "#000000"
assert abs(float(w3.win.attributes("-alpha")) - 0.93) < 0.01
w3.close()
w4 = SynthWindow(root, 1.0, glass=True)  # 유리 효과: 목록 · 글 영역 · 검색칸이 불투명 compat 색을 쓰지 않는다
root.update()
assert w4.glass.get() and w4.lb.sfx == "_rgba"
assert str(w4.lb.cget("bg")) == "#040608" and str(w4.txt.cget("bg")) == "#171b20" and str(w4.entry.cget("bg")) == "#080d11"
w4._toggle_glass()
assert str(w4.txt.cget("bg")) != "#040608" and w4.lb.sfx == "_compat"
w4.close()
print("synth glass ok")
# 위키 원본 그림: 제목 · 조합식 재료 앞에 그림이 들어간다 (이중 조합이면 안쪽 재료까지)
w5 = SynthWindow(root, 1.0)
root.update()
w5.q.set("생강꽃")
w5.refresh()
root.update()
imgs = [w5.txt.image_cget(n, "image") for n in w5.txt.image_names()]
assert len(imgs) >= 3, imgs  # 제목 1 + 위키 그림이 있는 재료들 (팩 기프트 재료는 앱에서 팩 그림으로 채운다)
none = SynthWindow(root, 1.0, icon_of=lambda n: None)  # 그림이 하나도 없어도 글은 그대로
none.q.set("생강꽃")
none.refresh()
root.update()
assert not none.txt.image_names() and "부치지 못한 편지(해진 우산 + 깨진 안경)" in none.txt.get("1.0", "end")
w5.close()
none.close()
print("synth icons ok")
# 전체 목록(일반 · 특수팩 · EX 까지): '부' 를 찾으면 EX 기프트 부가 맨 위, 설명 없는 기프트는 재료로 쓰이는 곳을 보여 준다
from geodeonbar import giftcatalog
from geodeonbar.repository import PackRepository
cat = giftcatalog.from_repo(PackRepository(Path(__file__).resolve().parent.parent / "LimbusOverlay"))
w6 = SynthWindow(root, 1.0, rows=cat)
w6.q.set("부"); w6.refresh(); root.update()
assert w6.shown[0]["name"] == "부" and w6.lb.get(0).startswith("EX 부")
from geodeonbar.giftcatalog import used_in
assert "EX" in w6.txt.get("1.0", "end")
assert ("합성 재료로 쓰이는 곳" in w6.txt.get("1.0", "end")) == bool(used_in("부", cat))  # 사용처가 없으면 섹션째 숨긴다
w6.q.set("생강꽃 가지"); w6.refresh(); root.update()
assert "생강꽃, 안경 그리고 전해진 편지" in w6.txt.get("1.0", "end")
w6.q.set(""); w6.kw.set("특수팩"); w6.refresh(); root.update()
assert w6.shown and all(r["kind"] == "특수팩" for r in w6.shown)
w6.close()
print("synth catalog ok")
w.close()
assert not w.alive()
print("ok")
