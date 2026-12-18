"""유리 효과 실기기 테스트 창 (Windows 전용, 도감과는 무관한 단독 도구).

실행: python tools/glass_probe.py   (저장소 폴더에서)

창을 '항상 위'로 띄운 채 게임이나 다른 창을 클릭해도 뒤 화면이 흐리게 비치는지, 글자는 선명한지 확인하는 용도다.
방식 4가지를 버튼으로 바꿔 가며 비교한다.
  A. 지금 도감이 쓰는 방식  DwmSetWindowAttribute(DWMWA_SYSTEMBACKDROP_TYPE = 아크릴)       [Windows 11 22H2+]
  B. SetWindowCompositionAttribute  AccentState 3 (ACCENT_ENABLE_BLURBEHIND)               [비공개 API]
  C. SetWindowCompositionAttribute  AccentState 4 (ACCENT_ENABLE_ACRYLICBLURBEHIND) + 색조  [비공개 API]
  D. 끄기
DwmEnableBlurBehindWindow 는 Windows 8 부터 흐림이 생기지 않아서 쓰지 않는다.
"""
from __future__ import annotations

import pathlib
import sys
import time
import tkinter as tk

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

if sys.platform != "win32":
    sys.exit("이 도구는 Windows 에서만 동작해요.")

import ctypes
from ctypes import wintypes

from geodeonbar import dwmglass

WCA_ACCENT_POLICY = 19


class ACCENT_POLICY(ctypes.Structure):
    _fields_ = [("AccentState", ctypes.c_int), ("AccentFlags", ctypes.c_int),
                ("GradientColor", ctypes.c_uint), ("AnimationId", ctypes.c_int)]


class WCA_DATA(ctypes.Structure):
    _fields_ = [("Attribute", ctypes.c_int), ("Data", ctypes.c_void_p), ("SizeOfData", ctypes.c_size_t)]


def accent(hwnd: int, state: int, tint_abgr: int = 0) -> int:
    """AccentState: 0 끔 · 3 블러 · 4 아크릴. tint_abgr 는 0xAABBGGRR (AA 가 클수록 색조가 진해진다)."""
    pol = ACCENT_POLICY(state, 2 if state == 4 else 0, tint_abgr, 0)
    data = WCA_DATA(WCA_ACCENT_POLICY, ctypes.cast(ctypes.pointer(pol), ctypes.c_void_p), ctypes.sizeof(pol))
    fn = ctypes.windll.user32.SetWindowCompositionAttribute
    fn.argtypes = [wintypes.HWND, ctypes.POINTER(WCA_DATA)]
    return int(fn(hwnd, ctypes.byref(data)))


root = tk.Tk()
root.title("유리 효과 테스트")
root.geometry("520x360+200+160")
root.configure(bg="black")  # DWM 에서는 검정(알파 0)이 투명으로 취급돼 뒤 화면이 비친다
root.attributes("-topmost", True)

mode = tk.StringVar(value="D")
tint = tk.IntVar(value=96)  # 0~255
state_var = tk.StringVar(value="")
focus_var = tk.StringVar(value="")

build = sys.getwindowsversion().build
tk.Label(root, text=f"Windows 빌드 {build}", bg="black", fg="#d9c27a", font=("Malgun Gothic", 10)).pack(anchor="w", padx=14, pady=(12, 0))
tk.Label(root, text="글자가 선명한가요?  가나다라마바사 ABC 123 진혼 · 화상", bg="black", fg="white",
         font=("Malgun Gothic", 14, "bold")).pack(anchor="w", padx=14, pady=(8, 2))
tk.Label(root, textvariable=focus_var, bg="black", fg="#9fd4ff", font=("Malgun Gothic", 11)).pack(anchor="w", padx=14)
tk.Label(root, textvariable=state_var, bg="black", fg="#bbbbbb", font=("Malgun Gothic", 9),
         justify="left", wraplength=480).pack(anchor="w", padx=14, pady=(4, 8))


def hwnd_of() -> int:
    root.update_idletasks()
    return ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()


def apply(m: str) -> None:
    hwnd = hwnd_of()
    mode.set(m)
    # 먼저 모두 끈다
    accent(hwnd, 0)
    dwmglass.disable(root)
    msg = ""
    if m == "A":
        ok = dwmglass.enable(root)
        msg = f"A 시스템 아크릴: {'켜짐' if ok else '실패(Windows 11 22H2 미만이거나 호출 실패)'}"
    elif m in ("B", "C"):
        c, dwm, h = dwmglass._handles(root)  # 클라이언트 영역으로 흐림이 비치게 프레임을 확장
        dwmglass._set(c, dwm, h, dwmglass._DARK, 1)
        rc_f = dwmglass._frame(c, dwm, h, -1)
        a = int(tint.get())
        rc = accent(hwnd, 3 if m == "B" else 4, (a << 24) | 0x101010 if m == "C" else 0)
        msg = f"{m} SetWindowCompositionAttribute 반환 {rc} · 프레임 확장 {rc_f}" + (f" · 색조 알파 {a}" if m == "C" else "")
    else:
        msg = "D 끔"
    state_var.set(msg)


def on_tint(_v=None) -> None:
    if mode.get() == "C":
        apply("C")


bar = tk.Frame(root, bg="black")
bar.pack(anchor="w", padx=10)
for key, text in (("A", "A 지금 방식"), ("B", "B 블러(3)"), ("C", "C 아크릴(4)"), ("D", "끄기")):
    tk.Button(bar, text=text, command=lambda k=key: apply(k), bg="#222", fg="white", relief="flat", padx=10, pady=4).pack(side="left", padx=4)
tk.Scale(root, from_=0, to=255, orient="horizontal", variable=tint, command=on_tint, length=300, label="C 색조 진하기 (알파)",
         bg="black", fg="#d9c27a", troughcolor="#222", highlightthickness=0).pack(anchor="w", padx=14, pady=(8, 0))
tk.Label(root, text="확인: 이 창을 둔 채 게임/다른 창을 클릭해도 뒤가 흐리게 비치나요? 단색으로 바뀌면 그 방식은 안 되는 거예요.",
         bg="black", fg="#999", font=("Malgun Gothic", 9), wraplength=480, justify="left").pack(anchor="w", padx=14, pady=(6, 0))


def tick() -> None:
    fg = root.focus_displayof() is not None
    focus_var.set(f"{'활성(포커스 있음)' if fg else '비활성(다른 창을 클릭함)'}  ·  {time.strftime('%H:%M:%S')}")
    root.after(500, tick)


tick()
root.mainloop()
