"""Windows 11 시스템 백드롭(DWM) 디자인 시험 — 본 프로그램과 무관한 단독 스크립트 (설정 파일 안 건드림).

실행: python tools/backdrop_probe.py   (tools/probe_assets 폴더의 PNG 를 같이 씁니다)

확인할 것
 1) 제목줄만 반투명(검정 계열)이고 제목 글자·최소화/최대화/닫기 아이콘은 흰색으로 또렷한가
 2) 본문은 어두운 차콜 계열이고, 아래 "본문 불투명도" 슬라이더로 농도가 바뀌는가 (제목줄은 안 바뀌어야 함)
 3) 버튼·검색창이 GPT 의 RGBA 에셋 모양(반투명, 번쩍임 없음)으로 나오고 글자는 선명한가
 4) "본문 유리" 를 꺼 보면 본문이 완전 불투명으로 바뀌는가
 5) 창 이동·크기 조절·최소화·최대화·닫기가 정상인가
"""
import ctypes
import os
import sys
import tkinter as tk
import traceback


def _report(exc_type, exc, tb):
    """오류가 나면 창이 그냥 닫히지 않게, 파일로 남기고 상자로 보여 준다."""
    text = "".join(traceback.format_exception(exc_type, exc, tb))
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "backdrop_probe_error.txt"), "w",
                  encoding="utf-8") as f:
            f.write(f"python {sys.version}\n{text}")
    except OSError:
        pass
    try:
        from tkinter import messagebox

        r = tk.Tk()
        r.withdraw()
        messagebox.showerror("backdrop_probe 오류", text[-1500:])
    except Exception:  # noqa: BLE001
        pass


sys.excepthook = _report

if sys.platform != "win32":
    raise SystemExit("Windows 전용 시험 스크립트입니다.")

try:
    from PIL import Image, ImageTk
except ImportError:  # requirements.txt 에 있는 Pillow 가 이 파이썬에 없으면 한 번만 설치한다
    import subprocess

    subprocess.check_call([sys.executable, "-m", "pip", "install", "Pillow>=10.0"])
    from PIL import Image, ImageTk

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "probe_assets")

dwm = ctypes.windll.dwmapi
user32 = ctypes.windll.user32

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_CAPTION_COLOR = 35
DWMWA_TEXT_COLOR = 36
DWMWA_SYSTEMBACKDROP_TYPE = 38
DWMWA_MICA_EFFECT = 1029
COLOR_DEFAULT = 0xFFFFFFFF

CHARCOAL = (20, 24, 29)  # 어두운 차콜 (본문 틴트)
INK = "#eef3f8"
SOFT = "#a9bbcd"
GOLD = "#f4dbab"
FONT = "Malgun Gothic"


class MARGINS(ctypes.Structure):
    _fields_ = [("l", ctypes.c_int), ("r", ctypes.c_int), ("t", ctypes.c_int), ("b", ctypes.c_int)]


class ACCENT_POLICY(ctypes.Structure):
    _fields_ = [("AccentState", ctypes.c_int), ("AccentFlags", ctypes.c_int), ("GradientColor", ctypes.c_uint),
                ("AnimationId", ctypes.c_int)]


class WCAD(ctypes.Structure):
    _fields_ = [("Attribute", ctypes.c_int), ("Data", ctypes.c_void_p), ("SizeOfData", ctypes.c_size_t)]


def accent_tint(hwnd: int, rgb, alpha: int, state_id: int = 4) -> int:
    """ACCENT_ENABLE_ACRYLICBLURBEHIND(4): 틴트 색 + 농도(alpha 0~255)를 직접 준다. 글자에는 영향 없음."""
    r, g, b = rgb
    pol = ACCENT_POLICY(state_id, 2, (alpha << 24) | (b << 16) | (g << 8) | r, 0)
    data = WCAD(19, ctypes.cast(ctypes.pointer(pol), ctypes.c_void_p), ctypes.sizeof(pol))
    return user32.SetWindowCompositionAttribute(hwnd, ctypes.byref(data))


def nine(name: str, w: int, h: int, m: int = 9) -> Image.Image:
    """2x PNG 를 9-slice 로 늘여 (w,h) 로 만든다 (모서리는 그대로)."""
    src = Image.open(os.path.join(ASSETS, name)).convert("RGBA")
    W, H = src.size
    mm = m * 2
    tw, th = w * 2, h * 2
    out = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    xs, ys = [0, mm, W - mm, W], [0, mm, H - mm, H]
    xt, yt = [0, mm, tw - mm, tw], [0, mm, th - mm, th]
    for j in range(3):
        for i in range(3):
            piece = src.crop((xs[i], ys[j], xs[i + 1], ys[j + 1]))
            size = (xt[i + 1] - xt[i], yt[j + 1] - yt[j])
            if size[0] > 0 and size[1] > 0:
                out.paste(piece.resize(size, Image.LANCZOS), (xt[i], yt[j]))
    return out.resize((w, h), Image.LANCZOS)


root = tk.Tk()
root.title("C) DWM 백드롭 시험")
root.geometry("680x520+160+120")
root.minsize(520, 420)
root.configure(bg="#000000")
root.update_idletasks()
HWND = user32.GetParent(root.winfo_id()) or root.winfo_id()
BUILD = sys.getwindowsversion().build

cv = tk.Canvas(root, bg="#000000", highlightthickness=0, bd=0)
cv.pack(fill="both", expand=True)

state = {"glass": True, "mode": "overlay", "opacity": 0.85, "log": f"Windows build {BUILD}"}
keep = {}  # PhotoImage 참조 유지


def set_attr(attr: int, value: int, unsigned: bool = False) -> int:
    v = ctypes.c_uint(value) if unsigned else ctypes.c_int(value)
    return dwm.DwmSetWindowAttribute(HWND, attr, ctypes.byref(v), ctypes.sizeof(v))


def extend_frame(on: bool) -> int:
    k = -1 if on else 0
    m = MARGINS(k, k, k, k)
    return dwm.DwmExtendFrameIntoClientArea(HWND, ctypes.byref(m))


def apply_backdrop(kind: int, name: str) -> None:
    rc = [set_attr(DWMWA_USE_IMMERSIVE_DARK_MODE, 1), extend_frame(state["glass"])]
    if BUILD >= 22621:
        rc.append(set_attr(DWMWA_SYSTEMBACKDROP_TYPE, kind))
    else:
        rc.append(set_attr(DWMWA_MICA_EFFECT, 1 if kind != 1 else 0))
    rc.append(set_attr(DWMWA_TEXT_COLOR, 0xFFFFFF, True))
    say(f"재질: {name} / build {BUILD} / 결과코드 {rc}")


def apply_caption(mode: str) -> None:
    val = {"기본": COLOR_DEFAULT, "검정": 0x000000}[mode]
    say(f"제목줄 색: {mode} / 결과코드 {set_attr(DWMWA_CAPTION_COLOR, val, True)}")


def toggle_glass() -> None:
    state["glass"] = not state["glass"]
    say(f"본문 유리: {'켬' if state['glass'] else '끔(완전 불투명)'} / 결과코드 {extend_frame(state['glass'])}")
    redraw_body()


# ---------- 본문 바탕 (차콜 틴트, 불투명도 = 슬라이더) ----------
body_item = cv.create_image(0, 0, anchor="nw")
cv.tag_lower(body_item)


def redraw_body() -> None:
    w, h = max(cv.winfo_width(), 2), max(cv.winfo_height(), 2)
    if state["mode"] == "accent" and state["glass"]:
        a = 0  # 오버레이는 끄고, 틴트는 아크릴 자체로
        rc = accent_tint(HWND, CHARCOAL, round(255 * state["opacity"]))
        if rc == 0:
            say("본문 방식: 아크릴 틴트(SetWindowCompositionAttribute) 실패 — 결과 0")
    else:
        a = 255 if not state["glass"] else round(255 * state["opacity"])
    img = Image.new("RGBA", (w, h), CHARCOAL + (a,))
    keep["body"] = ImageTk.PhotoImage(img)
    cv.itemconfigure(body_item, image=keep["body"])


cv.bind("<Configure>", lambda _e: redraw_body())

# ---------- 글자 ----------
cv.create_text(28, 34, text="C) DWM 시스템 백드롭", anchor="w", fill=INK, font=(FONT, 16, "bold"))
cv.create_text(28, 68, text="이 글자는 또렷해야 합니다 (불투명 100%)", anchor="w", fill=INK, font=(FONT, 11))
cv.create_text(28, 92, text="제목줄은 검정 반투명, 본문은 차콜 + 아래 슬라이더로 농도 조절", anchor="w", fill=SOFT,
               font=(FONT, 10))

# ---------- 버튼 (GPT RGBA 에셋) ----------
BW, BH = 104, 34
for n in ("normal", "hover", "pressed"):
    keep[f"b_{n}"] = ImageTk.PhotoImage(nine(f"glass_button_{n}_rgba.webp", BW, BH))


def make_button(x: int, y: int, label: str, command) -> None:
    tag = f"btn{x}_{y}"
    img = cv.create_image(x, y, anchor="nw", image=keep["b_normal"], tags=(tag,))
    cv.create_text(x + BW // 2, y + BH // 2, text=label, fill=INK, font=(FONT, 10), tags=(tag,))
    cv.tag_bind(tag, "<Enter>", lambda _e: cv.itemconfigure(img, image=keep["b_hover"]))
    cv.tag_bind(tag, "<Leave>", lambda _e: cv.itemconfigure(img, image=keep["b_normal"]))
    cv.tag_bind(tag, "<ButtonPress-1>", lambda _e: cv.itemconfigure(img, image=keep["b_pressed"]))

    def release(_e):
        cv.itemconfigure(img, image=keep["b_hover"])
        command()

    cv.tag_bind(tag, "<ButtonRelease-1>", release)


def row_label(y: int, text: str) -> None:
    cv.create_text(28, y + BH // 2, text=text, anchor="w", fill=SOFT, font=(FONT, 10))


row_label(128, "재질")
make_button(110, 128, "아크릴", lambda: apply_backdrop(3, "아크릴"))
make_button(222, 128, "마이카", lambda: apply_backdrop(2, "마이카"))
make_button(334, 128, "없음", lambda: apply_backdrop(1, "없음"))
row_label(172, "제목줄")
make_button(110, 172, "기본(검정 계열)", lambda: apply_caption("기본"))
make_button(222, 172, "순검정", lambda: apply_caption("검정"))
row_label(216, "본문 유리")
make_button(110, 216, "켜기/끄기", toggle_glass)
clicks = {"n": 0}
make_button(222, 216, "클릭 테스트", lambda: (clicks.__setitem__("n", clicks["n"] + 1),
                                          cv.itemconfigure(click_txt, text=f"클릭 {clicks['n']}회")))
def toggle_mode() -> None:
    state["mode"] = "accent" if state["mode"] == "overlay" else "overlay"
    if state["mode"] == "overlay":
        accent_tint(HWND, CHARCOAL, 0, 0)  # 틴트 해제
    say(f"본문 방식: {'아크릴 틴트(새 방식)' if state['mode'] == 'accent' else '오버레이(이전 방식)'}")
    redraw_body()


row_label(216 + 44, "")
make_button(446, 216, "본문 방식 전환", toggle_mode)
click_txt = cv.create_text(340, 233, text="클릭 0회", anchor="w", fill=INK, font=(FONT, 10))

# ---------- 검색창 (GPT RGBA 에셋) ----------
IW, IH = 300, 34
keep["i_normal"] = ImageTk.PhotoImage(nine("glass_input_normal_rgba.webp", IW, IH))
keep["i_focus"] = ImageTk.PhotoImage(nine("glass_input_focus_rgba.webp", IW, IH))
row_label(264, "검색창")
inp = cv.create_image(110, 264, anchor="nw", image=keep["i_normal"])
entry = tk.Entry(root, bg="#101922", fg=INK, insertbackground="#9bc2e2", relief="flat", bd=0, highlightthickness=0,
                 font=(FONT, 10))
cv.create_window(110 + 12, 264 + IH // 2, window=entry, anchor="w", width=IW - 24)
entry.bind("<FocusIn>", lambda _e: cv.itemconfigure(inp, image=keep["i_focus"]))
entry.bind("<FocusOut>", lambda _e: cv.itemconfigure(inp, image=keep["i_normal"]))

# ---------- 본문 불투명도 슬라이더 (제목줄과 무관) ----------
SX, SY, SW = 110, 330, 300
row_label(SY - 36, "본문 불투명도")
cv.create_line(SX, SY + 8, SX + SW, SY + 8, fill="#465463", width=3, capstyle="round")
fill_line = cv.create_line(SX, SY + 8, SX, SY + 8, fill="#9bc2e2", width=3, capstyle="round")
knob = cv.create_oval(0, 0, 0, 0, fill=INK, outline="")
pct = cv.create_text(SX + SW + 20, SY + 8, text="", anchor="w", fill=INK, font=(FONT, 10))


def draw_slider() -> None:
    x = SX + SW * state["opacity"]
    cv.coords(fill_line, SX, SY + 8, x, SY + 8)
    cv.coords(knob, x - 7, SY + 1, x + 7, SY + 15)
    cv.itemconfigure(pct, text=f"{round(state['opacity'] * 100)}%")


def drag(e) -> None:
    state["opacity"] = min(max((e.x - SX) / SW, 0.0), 1.0)
    draw_slider()
    redraw_body()


for t in (knob, fill_line):
    cv.tag_bind(t, "<B1-Motion>", drag)
    cv.tag_bind(t, "<Button-1>", drag)
cv.bind("<B1-Motion>", lambda e: drag(e) if SY - 6 < e.y < SY + 24 else None)

log_item = cv.create_text(28, 400, text="", anchor="nw", fill=GOLD, font=(FONT, 9), width=620)


def say(msg: str) -> None:
    state["log"] = msg
    cv.itemconfigure(log_item, text=msg)


draw_slider()
apply_backdrop(3, "아크릴")
apply_caption("기본")
redraw_body()
root.report_callback_exception = _report
root.mainloop()
