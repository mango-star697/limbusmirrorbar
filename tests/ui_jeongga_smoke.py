"""정가 계산기 창 스모크: 읽기 결과 반영 · 잘못된 화면 · 못 읽은 값은 0/무료로 치지 않기 · 여러 대상 · 인격 그림/성급 목록."""
import pathlib
import sys
import tempfile
import tkinter as tk

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from PIL import Image

from geodeonbar import identitynames as IN, inventoryscreen as V, passscreen as P, personarity
from geodeonbar.jeonggaui import BOX_HINT, BOX_MISS, JeonggaWindow, PASS_HINT, PASS_WRONG

FIX = pathlib.Path(__file__).resolve().parent / "fixtures"
root = tk.Tk()
d = tempfile.mkdtemp()
calls = []
w = JeonggaWindow(root, pathlib.Path(d) / "j.json", 1.0, on_read_pass=lambda: calls.append("p"), on_read_boxes=lambda: calls.append("b"))
root.update()
pas = Image.open(FIX / "pass_screen.png").convert("RGB")
inv = Image.open(FIX / "inventory_consumables.png").convert("RGB")

# 패스: 모두 읽힘
outs = iter(["484", "LIMBUS PASS 사용 중"])
w.apply_pass(P.read_pass(pas, lambda i: next(outs)))
assert w.pass_msg.get() == "Lv.484　경험치 9/10　유료 패스", w.pass_msg.get()
assert w.pass_link_txt.get() == "[수정]" and (w.level.get(), w.xp.get(), w.paid.get()) == ("484", "9", "paid")
w.level.set("485")  # 읽은 뒤 직접 고치면 읽기 결과 문구는 사라진다
assert w.pass_msg.get() == PASS_HINT and w.pass_link_txt.get() == ""
w.level.set("")

# 일부만 읽힘: 유료 표시 못 읽음 → 이전 값 유지 + 확인 필요
w.paid.set("")
w.apply_pass(P.read_pass(pas, lambda i: ""))
m = w.pass_msg.get()
assert "경험치 9/10" in m and "패스 레벨 확인 필요" in m and "유료 패스 확인 필요" in m, m
assert w.paid.get() == "" and w.level.get() == ""

# 다른 화면: 기존 값 유지
w.level.set("300")
w.apply_pass(P.read_pass(inv, lambda i: ""))
assert w.pass_msg.get() == PASS_WRONG and w.pass_link_txt.get() == "[다시 읽기]" and w.level.get() == "300"
w._link_click()
assert calls == ["p"]

# 선택 상자
w.apply_boxes(V.read_selection_box(inv, lambda i: "3594"))
assert w.boxes.get() == "3594" and "3,594" in w.box_msg.get()
w.boxes.set("3000")
assert w.box_msg.get() == BOX_HINT  # 직접 고치면 이전 읽기 결과를 현재 값처럼 보이지 않는다
w.boxes.set("3594")
w.apply_boxes(V.read_selection_box(pas, lambda i: "0"))
assert w.boxes.get() == "3594" and w.box_msg.get() == BOX_MISS
w.apply_boxes(V.read_selection_box(inv, lambda i: ""))
assert w.boxes.get() == "3594" and w.box_msg.get() == BOX_MISS

# 성급별 인격 목록과 그림
assert all(len(personarity.RARITY[s]) == len(IN.NAMES[s]) for s in IN.SINNERS)
p3, p2 = w.personas_of("이상", "3성 인격"), w.personas_of("이상", "2성 인격")
assert len(p3) == 11 and len(p2) == 5 and not set(p3) & set(p2) and len(w.personas_of("이상", "E.G.O")) == 8
assert "LCE E.G.O:: 초롱" in p2 and "거미집 검지 아비" in p3

# 계산
w.targets[:] = [{"sinner": "이상", "kind": "3성 인격", "persona": ""}]
w._build_targets(); w.owned_vars["이상"].set("300"); w.boxes.set("50"); w.refresh()
assert w.head.get() == "보유 상자 개봉 시 달성 예상", w.head.get()
w.boxes.set("100"); w.refresh()
assert w.head.get() == "보유 상자로 확정 가능"
w.boxes.set("0"); w.level.set("484"); w.xp.set("9"); w.paid.set("paid"); w.mode.set("하드 몰아서"); w.remain.set("3"); w.refresh()
assert "예상" in w.head.get() and "거던 약" in w.head.get() and w.big.get().endswith("판"), (w.head.get(), w.big.get())
w.remain.set("2"); w.refresh()
assert "3회일 때만" in w.detail.get()
w.mode.set("노멀"); w.paid.set(""); w.refresh()
assert "유료 여부" in w.detail.get()

# 인격 그림: 고르면 그림, 해제하면 기본 사람 모양
w.paid.set("paid")
pcv = w.portraits[0]
def has_image(cv):
    return any(cv.type(i) == "image" for i in cv.find_all())
assert not has_image(pcv)
w._set(0, "persona", p3[0], rebuild=False)
assert has_image(w.portraits[0]), "인격 그림이 안 보임"
w._set(0, "persona", "", rebuild=False)
assert not has_image(w.portraits[0])
# 종류를 바꾸면 그 성급 목록으로 걸러지고 고른 인격이 해제된다
w._set(0, "persona", p3[0], rebuild=False)
w._set(0, "kind", "2성 인격")
assert w.targets[0]["persona"] == "" and not has_image(w.portraits[0])
w._set(0, "persona", p2[0], rebuild=False)
assert has_image(w.portraits[0])
w._set(0, "kind", "E.G.O")
assert w.targets[0]["persona"] == "" and not has_image(w.portraits[0])
eg = w.personas_of("이상", "E.G.O")
assert "오감도" not in eg, "기본 지급 E.G.O 는 대상이 아니다"
w._set(0, "persona", eg[1], rebuild=False)
assert has_image(w.portraits[0]), "E.G.O 그림이 안 보임"
w.add_target()
assert w.targets[1]["kind"] == "E.G.O" and w.targets[1]["sinner"] == "이상"
w._set(1, "persona", eg[2], rebuild=False)
assert eg[1] in w._taken(1) and eg[2] in w._taken(0)
w.remove_target(1)
assert "명령 : 용해" not in w.personas_of("파우스트", "E.G.O") and "눈부시지 않은 영광" not in w.personas_of("그레고르", "E.G.O")
w._set(0, "grade", "HE")
assert w.personas_of("이상", "E.G.O", "HE") == ["차원찢개", "엄숙한 애도", "흉탄"] and w.targets[0]["persona"] == ""
w._set(0, "kind", "3성 인격")
assert w.targets[0]["grade"] == ""

# 여러 개 정가: 같은 수감자는 필요량을 합치고, 파편은 수감자마다 따로
w.add_target()
assert len(w.targets) == 2 and list(w.owned_vars) == ["이상"]
w._set(1, "sinner", "파우스트")
assert list(w.owned_vars) == ["이상", "파우스트"]
w.owned_vars["이상"].set("400"); w.owned_vars["파우스트"].set("100"); w.boxes.set("0"); w.mode.set("노멀"); w.refresh()
assert w.h_short.get() == "300개", w.h_short.get()
assert [v.get() for v, _t in w.box_vars] == ["100개", "150개", "300개"], [v.get() for v, _t in w.box_vars]
w.remove_target(1); assert len(w.targets) == 1 and list(w.owned_vars) == ["이상"]

# 반응형: 좁으면 세로, 넓으면 좌우
w._on_width(500); assert w.right.grid_info()["row"] == 1
w._on_width(1100); assert w.right.grid_info()["column"] == 1
w.close()
w2 = JeonggaWindow(root, pathlib.Path(d) / "j.json", 1.0)  # 저장된 대상 목록이 되살아난다
assert w2.targets == [{"sinner": "이상", "kind": "3성 인격", "persona": "", "grade": ""}] and w2.owned_by["이상"] == "400"
w2.close()
root.destroy()
print("OK")
