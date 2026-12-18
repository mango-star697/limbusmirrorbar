"""유리 효과 실기기 테스트 창 (Windows 전용, 도감과는 무관한 단독 도구).

실행: python tools/glass_probe.py   (저장소 폴더에서)

창을 '항상 위'로 띄운 채 게임이나 다른 창을 클릭해도 뒤 화면이 흐리게 비치는지, 글자는 선명한지 확인하는 용도다.
방식 4가지를 버튼으로 바꿔 가며 비교한다.
  A. 지금 도감이 쓰는 방식  DwmSetWindowAttribute(DWMWA_SYSTEMBACKDROP_TYPE = 아크릴)       [Windows 11 22H2+]
  B. SetWindowCompositionAttribute  AccentState 3 (ACCENT_ENABLE_BLURBEHIND)               [비공개 API]
  C. SetWindowCompositionAttribute  AccentState 4 (ACCENT_ENABLE_ACRYLICBLURBEHIND) + 색조  [비공개 API]
  D. 끄기
  E. 직접 만든 유리: 창 뒤 화면을 캡처해서 흐리게 + 어두운 색조를 얹은 그림을 배경으로 깐다 (Windows 효과를 쓰지 않아서 포커스와 무관)
     - 이 창만 화면 캡처에서 빼는 SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE) 를 써서 '창 뒤' 화면을 얻는다 [Windows 10 2004+]
     - 약 4회/초로 다시 그린다. 창을 옮기거나 뒤 화면이 바뀌면 그 주기로 따라간다.
DwmEnableBlurBehindWindow 는 Windows 8 부터 흐림이 생기지 않아서 쓰지 않는다.
"""
from __future__ import annotations

import pathlib
import sys
import time
import tkinter as tk

from PIL import Image, ImageFilter, ImageGrab, ImageTk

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
root.geometry("560x420+200+160")
root.configure(bg="black")  # DWM 에서는 검정(알파 0)이 투명으로 취급돼 뒤 화면이 비친다
root.attributes("-topmost", True)

mode = tk.StringVar(value="D")
tint = tk.IntVar(value=96)  # 0~255 (C: 색조 알파 / E: 어두운 막 진하기)
blur = tk.IntVar(value=14)  # E: 흐림 정도
build = sys.getwindowsversion().build

bar = tk.Frame(root, bg="black")
bar.pack(side="top", anchor="w", padx=10, pady=(8, 0))
cv = tk.Canvas(root, bg="black", highlightthickness=0, bd=0)
cv.pack(side="top", fill="both", expand=True)
ctl = tk.Frame(root, bg="black")
ctl.pack(side="bottom", fill="x", padx=10, pady=(0, 8))

t_build = cv.create_text(14, 14, anchor="nw", fill="#d9c27a", font=("Malgun Gothic", 10), text=f"Windows 빌드 {build}")
t_main = cv.create_text(14, 40, anchor="nw", fill="white", font=("Malgun Gothic", 14, "bold"),
                        text="글자가 선명한가요?  가나다라마바사 ABC 123 진혼 · 화상")
t_focus = cv.create_text(14, 74, anchor="nw", fill="#9fd4ff", font=("Malgun Gothic", 11), text="")
t_state = cv.create_text(14, 102, anchor="nw", fill="#cccccc", font=("Malgun Gothic", 9), width=520, text="")
t_help = cv.create_text(14, 150, anchor="nw", fill="#aaaaaa", font=("Malgun Gothic", 9), width=520,
                        text="확인: 이 창을 둔 채 게임/다른 창을 클릭해도 뒤가 흐리게 비치나요? 단색으로 바뀌면 그 방식은 안 되는 거예요.")
bg_id = cv.create_image(0, 0, anchor="nw")
cv.tag_lower(bg_id)
_photo = None


def hwnd_of() -> int:
    root.update_idletasks()
    return ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()


def affinity(on: bool) -> int:
    return int(ctypes.windll.user32.SetWindowDisplayAffinity(hwnd_of(), 0x11 if on else 0))


def fake_glass() -> None:
    """창 뒤 화면을 캡처 -> 흐리게 -> 어두운 막을 얹어 캔버스 배경으로. (E 모드에서만 약 4회/초)"""
    global _photo
    if mode.get() != "E":
        return
    try:
        x, y, w, h = cv.winfo_rootx(), cv.winfo_rooty(), cv.winfo_width(), cv.winfo_height()
        if w > 8 and h > 8:
            im = ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True).convert("RGB")
            small = im.resize((max(1, w // 4), max(1, h // 4)), Image.BILINEAR)
            small = small.filter(ImageFilter.GaussianBlur(max(1, blur.get() / 4)))
            im = small.resize((w, h), Image.BILINEAR)
            veil = Image.new("RGB", (w, h), (16, 16, 20))
            im = Image.blend(im, veil, min(1.0, tint.get() / 255.0))
            _photo = ImageTk.PhotoImage(im)
            cv.itemconfigure(bg_id, image=_photo)
    except Exception as e:  # noqa: BLE001
        cv.itemconfigure(t_state, text=f"E 캡처 실패: {e!r}")
    root.after(250, fake_glass)


def apply(m: str) -> None:
    hwnd = hwnd_of()
    mode.set(m)
    # 먼저 모두 끈다
    accent(hwnd, 0)
    dwmglass.disable(root)
    affinity(False)
    cv.itemconfigure(bg_id, image="")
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
    elif m == "E":
        if build < 19041:
            msg = "E 는 Windows 10 2004(빌드 19041) 이상에서만 돼요."
        else:
            rc = affinity(True)
            msg = f"E 직접 만든 유리: WDA_EXCLUDEFROMCAPTURE 반환 {rc} · 흐림 {blur.get()} · 막 진하기 {tint.get()}"
            fake_glass()
    else:
        msg = "D 끔"
    cv.itemconfigure(t_state, text=msg)


def on_slide(_v=None) -> None:
    if mode.get() in ("C", "E"):
        if mode.get() == "C":
            apply("C")
        else:
            cv.itemconfigure(t_state, text=f"E 직접 만든 유리 · 흐림 {blur.get()} · 막 진하기 {tint.get()}")


for key, text in (("A", "A 지금 방식"), ("B", "B 블러(3)"), ("C", "C 아크릴(4)"), ("E", "E 직접 만든 유리"), ("D", "끄기")):
    tk.Button(bar, text=text, command=lambda k=key: apply(k), bg="#222", fg="white", relief="flat", padx=10, pady=4).pack(side="left", padx=4)
tk.Scale(ctl, from_=0, to=255, orient="horizontal", variable=tint, command=on_slide, length=250, label="색조/막 진하기 (C·E)",
         bg="black", fg="#d9c27a", troughcolor="#222", highlightthickness=0).pack(side="left", padx=(4, 12))
tk.Scale(ctl, from_=2, to=40, orient="horizontal", variable=blur, command=on_slide, length=200, label="흐림 정도 (E)",
         bg="black", fg="#d9c27a", troughcolor="#222", highlightthickness=0).pack(side="left")


def tick() -> None:
    fg = root.focus_displayof() is not None
    cv.itemconfigure(t_focus, text=f"{'활성(포커스 있음)' if fg else '비활성(다른 창을 클릭함)'}  ·  {time.strftime('%H:%M:%S')}")
    root.after(500, tick)


tick()
root.mainloop()
