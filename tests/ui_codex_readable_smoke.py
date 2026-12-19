"""기프트 도감 가독성: 같은 창 크기에서 효과 본문 +20%, 문단 사이 반 줄, 원문 보존, 본문 패널 차콜, 긴 글은 본문 안 스크롤
(xvfb-run -a -s "-screen 0 1366x900x24" python tests/ui_codex_readable_smoke.py)"""
import pathlib, sys
import tkinter as tk
import tkinter.font as tkfont

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from geodeonbar import giftcatalog, synthui
from geodeonbar.repository import PackRepository
from geodeonbar.synthdata import SYNTH

repo = PackRepository(ROOT / "LimbusOverlay")
r = tk.Tk(); r.geometry("+1150+800")
w = synthui.SynthWindow(r, 1.0, alpha=0.9, rows=giftcatalog.from_repo(repo))
w.win.geometry("881x651+10+10")


def pump():
    for _ in range(10):
        r.update_idletasks(); r.update()


pump()
size0 = (w.win.winfo_width(), w.win.winfo_height())
w.q.set("훔쳐온 불꽃"); pump()
assert w.shown and w.shown[0]["name"] == "훔쳐온 불꽃"
assert (w.win.winfo_width(), w.win.winfo_height()) == size0, "글자를 키웠더니 창 크기가 달라졌다"

# 글자 크기: 본문 12pt = 기존 10pt 의 +20%, 제목은 그대로
assert w.fb == round(w.fs * 1.2) and w.fb >= w.fs + 2
assert tkfont.Font(font=w.txt.tag_cget("title", "font")).actual("size") == w.fs + 7
assert int(w.lb.font[1]) == w.fs + 1

# 원문 보존: 효과 문단이 데이터와 글자 하나 다르지 않고 그대로 들어 있다
row = next(x for x in SYNTH if x["name"] == "훔쳐온 불꽃")
shown = w.txt.get("1.0", "end")
for para in row["effect"].split("\n"):
    assert para.strip() in shown.replace("\n", "\x00").replace("\x00", "\n"), para[:20]
for para in [p for p in row["effect"].split("\n") if p.strip()]:  # 문단마다 간격 태그가 붙어 있다
    idx = w.txt.search(para.strip()[:20], "1.0")
    assert idx and "eff" in w.txt.tag_names(idx), para[:20]

# 간격: 한 문단 안(줄바꿈)은 촘촘, 문단 사이는 반 줄
eff_line = tkfont.Font(font=w._f_eff).metrics("linespace")
assert int(w.txt.tag_cget("eff", "spacing2")) == 0 and int(w.txt.tag_cget("eff", "spacing1")) == 0
half = int(w.txt.tag_cget("eff", "spacing3"))
assert abs(half - eff_line / 2) <= 1.5, (half, eff_line)

# 본문 패널은 짙은 차콜 (밝기 낮음), 긴 설명은 본문 안에서 스크롤
bg = w.txt.cget("bg"); rgb = tuple(int(bg[i:i + 2], 16) for i in (1, 3, 5))
assert max(rgb) < 50, bg
w.win.geometry("881x520+10+10"); pump()
assert w.txt.yview()[1] < 1.0, "창을 줄였는데 본문이 스크롤 되지 않는다"
w.txt.yview_moveto(1.0); pump()
assert w.txt.yview()[1] > 0.99
w.close()
r.destroy()
print("codex readable ok")
