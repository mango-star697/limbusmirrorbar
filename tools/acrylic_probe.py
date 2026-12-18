"""Windows 11 아크릴(배경 블러) 시험 창. 거던바 본 프로그램과는 무관한 단독 스크립트입니다.

실행: python tools/acrylic_probe.py   (Windows 10 1803 이상, 11 권장)

창이 두 가지 방식으로 뜹니다. 각각 '배경은 흐리고 반투명 / 글자는 또렷' 한지, 클릭이 되는지 눈으로 확인해 주세요.
  A) 아크릴만: 창 배경이 아크릴인지 확인 (Tk 가 바탕을 칠해서 안 보일 수 있음)
  B) 아크릴 + 투명색(-transparentcolor): Tk 바탕색을 투명 처리해서 아크릴이 비치게 함
"""
import ctypes
import sys
import tkinter as tk
from ctypes import wintypes

KEY = "#010203"  # 투명 처리할 색 (실제 화면에서 쓰지 않는 색)


class ACCENT_POLICY(ctypes.Structure):
    _fields_ = [("AccentState", ctypes.c_int), ("AccentFlags", ctypes.c_int),
                ("GradientColor", ctypes.c_uint), ("AnimationId", ctypes.c_int)]


class WINCOMPATTRDATA(ctypes.Structure):
    _fields_ = [("Attribute", ctypes.c_int), ("Data", ctypes.c_void_p), ("SizeOfData", ctypes.c_size_t)]


def enable_acrylic(win: tk.Misc, rgb=(0x14, 0x1C, 0x24), alpha=0xB0) -> bool:
    """창 뒤를 흐리게(아크릴) 한다. 성공하면 True. 실패해도 예외를 밖으로 내보내지 않는다."""
    if sys.platform != "win32":
        return False
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        r, g, b = rgb
        accent = ACCENT_POLICY(4, 2, (alpha << 24) | (b << 16) | (g << 8) | r, 0)  # 4 = ACRYLICBLURBEHIND, 색은 AABBGGRR
        data = WINCOMPATTRDATA(19, ctypes.cast(ctypes.pointer(accent), ctypes.c_void_p), ctypes.sizeof(accent))
        fn = ctypes.windll.user32.SetWindowCompositionAttribute
        fn.argtypes = [wintypes.HWND, ctypes.POINTER(WINCOMPATTRDATA)]
        return bool(fn(hwnd, ctypes.byref(data)))
    except Exception as e:  # noqa: BLE001
        print("아크릴 실패:", e)
        return False


def make(title: str, keyed: bool, x: int) -> tk.Toplevel:
    w = tk.Toplevel()
    w.title(title)
    w.geometry(f"420x260+{x}+120")
    cv = tk.Canvas(w, bg=KEY if keyed else "#141c24", highlightthickness=0)
    cv.pack(fill="both", expand=True)
    cv.create_text(20, 24, anchor="w", fill="#eef3f8", font=("Malgun Gothic", 14, "bold"), text=title)
    cv.create_text(20, 64, anchor="w", fill="#eef3f8", font=("Malgun Gothic", 11), text="이 글자는 또렷해야 합니다 (불투명 100%)")
    cv.create_text(20, 90, anchor="w", fill="#a6c8e4", font=("Malgun Gothic", 11), text="배경이 흐리고 반투명하게 비치는지 확인")
    tk.Button(w, text="클릭 테스트", command=lambda: print(title, "클릭됨")).place(x=20, y=130)
    if keyed:
        w.wm_attributes("-transparentcolor", KEY)
    print(title, "아크릴 적용:", enable_acrylic(w))
    return w


if __name__ == "__main__":
    root = tk.Tk()
    root.withdraw()
    if sys.platform == "win32":
        print("Windows 빌드:", sys.getwindowsversion().build)
    a = make("A) 아크릴만", False, 60)
    b = make("B) 아크릴 + 투명색", True, 520)
    for w in (a, b):
        w.protocol("WM_DELETE_WINDOW", root.destroy)
    root.mainloop()
