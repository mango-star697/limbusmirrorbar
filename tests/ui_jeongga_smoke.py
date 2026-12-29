"""정가 계산기 창 스모크: 읽기 결과 반영 · 잘못된 화면 · 못 읽은 값은 0/무료로 치지 않기."""
import pathlib
import sys
import tempfile
import tkinter as tk

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from geodeonbar import inventoryscreen as V, passscreen as P
from geodeonbar.jeonggaui import BOX_MISS, JeonggaWindow, PASS_WRONG
from PIL import Image

FIX = pathlib.Path(__file__).resolve().parent / "fixtures"
root = tk.Tk()
d = tempfile.mkdtemp()
calls = []
w = JeonggaWindow(root, pathlib.Path(d) / "j.json", 1.0, on_read_pass=lambda: calls.append("p"), on_read_boxes=lambda: calls.append("b"))
root.update()

# 패스: 모두 읽힘
outs = iter(["484", "LIMBUS PASS 사용 중"])
w.apply_pass(P.read_pass(Image.open(FIX / "pass_screen.png").convert("RGB"), lambda i: next(outs)))
assert w.pass_msg.get() == "Lv.484　경험치 9/10　유료 패스", w.pass_msg.get()
assert w.pass_link_txt.get() == "[수정]" and (w.level.get(), w.xp.get(), w.paid.get()) == ("484", "9", "paid")

# 일부만 읽힘: 유료 표시 못 읽음 → 이전 값 유지 + 확인 필요
w.paid.set("")
w.level.set("")
w.apply_pass(P.read_pass(Image.open(FIX / "pass_screen.png").convert("RGB"), lambda i: ""))
m = w.pass_msg.get()
assert "경험치 9/10" in m and "패스 레벨 확인 필요" in m and "유료 패스 확인 필요" in m, m
assert w.paid.get() == "" and w.level.get() == ""

# 다른 화면: 기존 값 유지
w.level.set("300")
w.apply_pass(P.read_pass(Image.open(FIX / "inventory_consumables.png").convert("RGB"), lambda i: ""))
assert w.pass_msg.get() == PASS_WRONG and w.pass_link_txt.get() == "[다시 읽기]" and w.level.get() == "300"
w._link_click()
assert calls == ["p"]

# 선택 상자
inv = Image.open(FIX / "inventory_consumables.png").convert("RGB")
w.apply_boxes(V.read_selection_box(inv, lambda i: "3594"))
assert w.boxes.get() == "3594"
w.apply_boxes(V.read_selection_box(Image.open(FIX / "pass_screen.png").convert("RGB"), lambda i: "0"))
assert w.boxes.get() == "3594" and w.box_msg.get() == BOX_MISS
w.apply_boxes(V.read_selection_box(inv, lambda i: ""))
assert w.boxes.get() == "3594" and w.box_msg.get() == BOX_MISS

# 계산
w.target.set("3성 인격"); w.owned.set("300"); w.boxes.set("50"); w.refresh()
assert w.head.get() == "보유 상자 개봉 시 달성 예상", w.head.get()
w.boxes.set("100"); w.refresh()
assert w.head.get() == "보유 상자로 확정 가능"
w.boxes.set("0"); w.level.set("484"); w.xp.set("9"); w.paid.set("paid"); w.mode.set("하드 몰아서"); w.remain.set("3"); w.refresh()
assert "예상" in w.head.get() and "거던 약" in w.head.get(), w.head.get()
w.remain.set("2"); w.refresh()
assert "3회일 때만" in w.detail.get()
w.mode.set("노멀"); w.paid.set(""); w.refresh()
assert "유료 여부" in w.detail.get()
w.close()
root.destroy()
print("OK")
