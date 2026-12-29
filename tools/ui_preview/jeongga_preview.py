"""정가 계산기 UI 리디자인 시안 (미리보기 전용, 본 프로그램에는 연결하지 않음).
JeonggaWindow 를 이어받아 계산(refresh/_show), 저장, 화면 읽기, 데이터 구조는 그대로 쓰고 화면 구성만 다시 그렸다.
반투명 유리 질감은 Tkinter 에서 실제 블러가 안 되므로 미리 렌더링한 그라데이션 + 상단 하이라이트 이미지로 재현한다."""
from __future__ import annotations

import sys
import tkinter as tk
from functools import lru_cache
from pathlib import Path
from typing import Callable, Optional

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageTk  # noqa: E402

from geodeonbar import egodata, identityimgs  # noqa: E402
from geodeonbar import identitynames as IN  # noqa: E402
from geodeonbar import jeongga as J  # noqa: E402
from geodeonbar import screenfit  # noqa: E402
from geodeonbar.jeonggaui import SINNERS, JeonggaWindow, _int  # noqa: E402
from geodeonbar.theme import FONT, apply_titlebar  # noqa: E402
from geodeonbar.widgets import PillSelect  # noqa: E402

# 색 (요청서 값)
BG = "#0E0C09"
CARD = "#292219"
SUBBG = "#211C15"
GOLD = "#C9A227"
GOLD_HI = "#E6C580"
TXT = "#E8E0D2"
SUB = "#BCAE94"
BAD = "#D48272"
LINE = "#4A402A"
S = 3  # 안티앨리어싱용 확대 배수


def _hex(c: str, a: int = 255):
    c = c.lstrip("#")
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), a)


def _mix(c1: str, c2: str, t: float) -> str:
    a, b = _hex(c1), _hex(c2)
    return "#%02x%02x%02x" % tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _grad(w: int, h: int, top, bot) -> Image.Image:
    g = Image.linear_gradient("L").resize((w, h))
    a, b = Image.new("RGBA", (w, h), top), Image.new("RGBA", (w, h), bot)
    return Image.composite(b, a, g)


@lru_cache(maxsize=512)
def glass(w: int, h: int, r: int = 12, top: str = "#211C15", bot: str = "#211C15", line: str = LINE, glow: float = 0.0,
          dashed: bool = False, alpha: int = 255, hl: bool = False, radial: float = 0.0, rcx: float = 0.3) -> Image.Image:
    """유리질감 판: 세로 그라데이션 + 상단 하이라이트 + 얇은 테두리 (+ 안쪽 광원)."""
    W, H, R = w * S, h * S, r * S
    img = _grad(W, H, _hex(top, alpha), _hex(bot, alpha))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, W - 1, H - 1), R, fill=255)
    hl_on = hl
    hl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    hh = 1  # 윗부분 안쪽 여백 안에서만 빛나게 (내용 칸과 색 차이가 안 나게)
    hl.paste(_grad(W, hh, (255, 236, 190, 34), (255, 236, 190, 0)), (0, 0))
    if hl_on:
        img = Image.alpha_composite(img, hl)
    d = ImageDraw.Draw(img)
    if hl_on:
        d.line((R, S + 1, W - R, S + 1), fill=(255, 238, 200, 70), width=S)  # 윗면 반사선
    if glow > 0:  # 안쪽 광원 (선택/강조)
        gl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(gl).rounded_rectangle((0, 0, W - 1, H - 1), R, outline=_hex(GOLD, min(255, int(255 * glow * 2.2))), width=4 * S)
        gl = gl.filter(ImageFilter.GaussianBlur(5 * S))  # 테두리 안쪽으로만 번지는 광원 (가운데 색은 그대로)
        img = Image.alpha_composite(img, gl)
    border = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(border)
    if dashed:
        step = 9 * S
        pts = [(x, 0) for x in range(R, W - R, step * 2)]
        for x in range(R, W - R, step * 2):
            bd.line((x, 1, min(x + step, W - R), 1), fill=_hex(line), width=S)
            bd.line((x, H - 2, min(x + step, W - R), H - 2), fill=_hex(line), width=S)
        for y in range(R, H - R, step * 2):
            bd.line((1, y, 1, min(y + step, H - R)), fill=_hex(line), width=S)
            bd.line((W - 2, y, W - 2, min(y + step, H - R)), fill=_hex(line), width=S)
        for box, a0 in (((0, 0, 2 * R, 2 * R), 180), ((W - 2 * R, 0, W - 1, 2 * R), 270), ((0, H - 2 * R, 2 * R, H - 1), 90),
                        ((W - 2 * R, H - 2 * R, W - 1, H - 1), 0)):
            bd.arc(box, a0, a0 + 90, fill=_hex(line), width=S)
    else:
        bd.rounded_rectangle((0, 0, W - 1, H - 1), R, outline=_hex(line), width=S)
    img = Image.alpha_composite(img, border)
    if radial > 0:  # 핵심 결과 카드 전용: 아주 은은한 황금색 방사형 빛
        layer = Image.new("RGBA", (W, H), _hex(GOLD, 0))
        cx, cy = W * rcx, H * 0.5
        ImageDraw.Draw(layer).ellipse((cx - W * 0.36, cy - H * 0.75, cx + W * 0.36, cy + H * 0.75), fill=_hex(GOLD, int(255 * radial * 1.6)))
        layer = layer.filter(ImageFilter.GaussianBlur(W * 0.12))
        img = Image.alpha_composite(img, layer)
    img.putalpha(ImageChops.multiply(img.getchannel("A"), mask))
    return img.resize((w, h), Image.Resampling.LANCZOS)


@lru_cache(maxsize=256)
def seg_sel(w: int, h: int, r: int = 8) -> Image.Image:
    """세그먼트 선택 칸: 금빛 그라데이션 + 내부 광원."""
    return glass(w, h, r, "#3A2F18", "#3A2F18", GOLD, glow=0.08)


@lru_cache(maxsize=64)
def shard_icon(px: int, color=GOLD_HI) -> Image.Image:
    """자아 파편 모양 (작은 다면체 결정). 실제 게임 아이콘 에셋이 오면 이 함수만 교체한다."""
    N = px * 4
    im = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = N / 2
    top, mid, bot = (c, N * .06), (N * .88, N * .40), (c, N * .96)
    left = (N * .12, N * .40)
    d.polygon([top, mid, bot, left], fill=_hex("#B88F2E"))
    d.polygon([top, (c, N * .40), left], fill=_hex("#F0D99A"))
    d.polygon([top, mid, (c, N * .40)], fill=_hex("#D8B45A"))
    d.polygon([left, (c, N * .40), bot], fill=_hex("#9C7522"))
    d.polygon([mid, (c, N * .40), bot], fill=_hex("#7E5C18"))
    d.line([top, mid, bot, left, top], fill=_hex("#FFF1C4", 160), width=max(1, N // 40))
    return im.resize((px, px), Image.Resampling.LANCZOS)


@lru_cache(maxsize=64)
def box_icon(px: int) -> Image.Image:
    """선택 상자 모양 (뚜껑 달린 상자)."""
    N = px * 4
    im = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((N * .10, N * .42, N * .90, N * .90), N * .06, fill=_hex("#7A5C1E"), outline=_hex("#E6C580"), width=max(2, N // 32))
    d.rounded_rectangle((N * .06, N * .22, N * .94, N * .46), N * .06, fill=_hex("#B88F2E"), outline=_hex("#F0D99A"), width=max(2, N // 32))
    d.rectangle((N * .44, N * .22, N * .56, N * .90), fill=_hex("#F0D99A", 210))
    d.ellipse((N * .43, N * .50, N * .57, N * .64), fill=_hex("#2A2113"), outline=_hex("#F0D99A"), width=max(1, N // 40))
    return im.resize((px, px), Image.Resampling.LANCZOS)


@lru_cache(maxsize=32)
def plus_icon(px: int, color: str) -> Image.Image:
    N = px * 4
    im = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    t = N // 9
    d.rounded_rectangle((N * .46 - t // 2, N * .16, N * .46 + t // 2 + t // 2, N * .84), t // 2, fill=_hex(color))
    d.rounded_rectangle((N * .16, N * .46 - t // 2, N * .84, N * .46 + t // 2 + t // 2), t // 2, fill=_hex(color))
    return im.resize((px, px), Image.Resampling.LANCZOS)


@lru_cache(maxsize=32)
def ui_icon(name: str, px: int) -> Image.Image:
    return Image.open(REPO / "assets" / "ui" / "2x" / name).convert("RGBA").resize((px, px), Image.Resampling.LANCZOS)


@lru_cache(maxsize=128)
def sinner_icon(slot: int, px: int) -> Image.Image:
    """수감자 아이콘: 기본 인격 그림의 얼굴 쪽을 원형으로 잘라 금테를 두른다."""
    src = identityimgs.load(slot, IN.BASE)
    N = px * 4
    out = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    if src is not None:
        w, h = src.size
        side = min(w, round(h * 0.62))
        sq = src.crop(((w - side) // 2, 0, (w - side) // 2 + side, side)).resize((N, N), Image.Resampling.LANCZOS).convert("RGBA")
        m = Image.new("L", (N, N), 0)
        ImageDraw.Draw(m).ellipse((N * .04, N * .04, N * .96, N * .96), fill=255)
        out.paste(sq, (0, 0), m)
    ImageDraw.Draw(out).ellipse((N * .04, N * .04, N * .96, N * .96), outline=_hex(GOLD, 200), width=max(3, N // 18))
    return out.resize((px, px), Image.Resampling.LANCZOS)


class _Img:
    """Tk 가 이미지를 지우지 않게 붙들어 두는 보관함."""
    keep: list = []

    @classmethod
    def tk(cls, im: Image.Image) -> ImageTk.PhotoImage:
        ph = ImageTk.PhotoImage(im)
        cls.keep.append(ph)
        if len(cls.keep) > 600:
            del cls.keep[:200]
        return ph



@lru_cache(maxsize=128)
def persona_icon(kind: str, sinner: str, persona: str, px: int) -> Optional[Image.Image]:
    """고른 인격/E.G.O 그림의 위쪽(얼굴 쪽)을 둥글게 잘라 금테를 두른 작은 그림."""
    from geodeonbar import egoimgs
    try:
        src = egoimgs.load(sinner, persona) if kind == "E.G.O" else identityimgs.load(SINNERS.index(sinner), persona)
    except Exception:  # noqa: BLE001
        src = None
    if src is None:
        return None
    w, h = src.size
    side = min(w, round(h * 0.7)) if kind != "E.G.O" else min(w, h)
    sq = src.crop(((w - side) // 2, 0, (w - side) // 2 + side, side)).resize((px * 3, px * 3), Image.Resampling.LANCZOS).convert("RGBA")
    m = Image.new("L", (px * 3, px * 3), 0)
    ImageDraw.Draw(m).ellipse((3, 3, px * 3 - 4, px * 3 - 4), fill=255)
    out = Image.new("RGBA", (px * 3, px * 3), (0, 0, 0, 0))
    out.paste(sq, (0, 0), m)
    ImageDraw.Draw(out).ellipse((3, 3, px * 3 - 4, px * 3 - 4), outline=_hex(GOLD, 220), width=4)
    return out.resize((px, px), Image.Resampling.LANCZOS)


class _Style:
    def configure(self, **kw) -> None:
        self.__dict__.update(kw)


class HeroCard(tk.Canvas):
    """핵심 결과 카드: 글자를 캔버스에 직접 그려서 배경의 은은한 황금빛 방사형 그라데이션이 비치게 한다."""

    def __init__(self, master, app):
        super().__init__(master, bg=BG, highlightthickness=0, bd=0, height=180)
        self.app, self._refs = app, []
        self.bind("<Configure>", lambda e: self.render(e.width))

    def render(self, w: Optional[int] = None) -> None:
        a = self.app
        w = w or self.winfo_width()
        if w < 80:
            return
        self.delete("all")
        self._refs = []
        pad, s = 20, a.s
        y = pad
        cap = self.create_text(pad, y, text="추가 거울 던전 예상 횟수", fill=SUB, font=a.f, anchor="nw")
        # 고른 인격/E.G.O 그림을 오른쪽 위에 겹쳐 놓는다
        icons = []
        for t in a.targets:
            if t["persona"]:
                ic = persona_icon(t["kind"], t["sinner"], t["persona"], round(40 * s))
                if ic is not None:
                    icons.append(ic)
        x = w - pad
        for ic in reversed(icons[:5]):
            ph = _Img.tk(ic)
            self._refs.append(ph)
            self.create_image(x, pad - 4, image=ph, anchor="ne")
            x -= round(ic.width * 0.72)
        y = self.bbox(cap)[3] + 4
        st = getattr(a.big_lb, "font", (FONT, a.f[1] + 24, "bold"))
        big = self.create_text(pad, y, text=a.big.get(), fill=getattr(a.big_lb, "fg", GOLD_HI), font=st, anchor="nw")
        y = self.bbox(big)[3] + 2
        sub = a.sub.get()
        if sub:
            t = self.create_text(pad, y, text=sub, fill=SUB, font=a.fs, anchor="nw", width=w - 2 * pad)
            y = self.bbox(t)[3] + 2
        note = a.note.get()
        if note:
            y += 8
            t = self.create_text(pad + 12, y + 10, text="ⓘ  " + note, fill=SUB, font=a.fs, anchor="nw", width=w - 2 * pad - 24)
            b = self.bbox(t)
            self.create_rectangle(pad, y, w - pad, b[3] + 10, fill="#15120D", outline="#2A2319", tags="gbox")
            self.tag_raise(t)
            y = b[3] + 10
        h = y + pad
        if int(self.cget("height")) != h:
            self.configure(height=h)
        self._bg = _Img.tk(glass(w, h, 12, "#231D15", "#231D15", _mix(LINE, GOLD, 0.5), radial=0.12, rcx=0.22))
        self.create_image(0, 0, image=self._bg, anchor="nw", tags="bg")
        self.tag_lower("bg")


class GlassCard(tk.Canvas):
    """유리 카드: 내용은 .body. 마우스를 올리면 테두리와 밝기가 바뀐다."""

    def __init__(self, master, pad=16, radius=12, hover=True, glow=0.0, top="#211C15", bot="#211C15", line=LINE, bg=BG, dashed=False,
                 on_click: Optional[Callable] = None, radial: float = 0.0):
        super().__init__(master, bg=bg, highlightthickness=0, bd=0, height=10)
        self.radial = radial
        self.pad, self.radius, self.glow, self.top, self.bot, self.line, self.dashed = pad, radius, glow, top, bot, line, dashed
        self.hover_on, self._hov = hover, False
        self.body = tk.Frame(self, bg=_mix(top, bot, 0.5))
        self._win = self.create_window(pad, pad, window=self.body, anchor="nw")
        self._img = None
        self.bind("<Configure>", lambda e: self._redraw(e.width, e.height))
        self.body.bind("<Configure>", lambda _e: self._fit())
        self.after(40, self._poll)
        for w in (self, self.body):
            w.bind("<Enter>", self._chk, add="+")
            w.bind("<Leave>", self._chk, add="+")
            if on_click:
                w.bind("<Button-1>", lambda _e: on_click(), add="+")

    def _poll(self) -> None:
        try:
            self._fit()
            self.after(150, self._poll)
        except tk.TclError:
            pass

    def _fit(self) -> None:
        h = self.body.winfo_reqheight() + 2 * self.pad
        if int(self.cget("height")) != h:
            self.configure(height=h)

    def _chk(self, _e=None) -> None:
        self.after(8, self._hover_now)

    def _hover_now(self) -> None:
        try:
            x, y = self.winfo_pointerxy()
            w = self.winfo_containing(x, y)
        except (tk.TclError, KeyError):
            return
        on = False
        while w is not None:
            if w is self:
                on = True
                break
            w = getattr(w, "master", None)
        if on != self._hov and self.hover_on:
            self._hov = on
            self._redraw(self.winfo_width(), self.winfo_height())

    def set_glow(self, g: float) -> None:
        if g != self.glow:
            self.glow = g
            self._redraw(self.winfo_width(), self.winfo_height())

    def _redraw(self, w: int, h: int) -> None:
        if w < 8 or h < 8:
            return
        line = _mix(self.line, GOLD, 0.55) if self._hov else self.line
        top, bot = self.top, self.bot
        im = glass(w, h, self.radius, top, bot, line, self.glow, self.dashed, radial=self.radial)
        self._img = _Img.tk(im)
        self.delete("bgimg")
        self.create_image(0, 0, image=self._img, anchor="nw", tags="bgimg")
        self.tag_lower("bgimg")
        self.itemconfigure(self._win, width=max(1, w - 2 * self.pad))
        col = _mix(top, bot, 0.5)
        self.body.configure(bg=col)
        self._tint(self.body, col)

    def _tint(self, parent, col) -> None:
        for ch in parent.winfo_children():
            if isinstance(ch, (tk.Frame, tk.Label)) and not getattr(ch, "keep_bg", False):
                try:
                    ch.configure(bg=col)
                except tk.TclError:
                    pass
            if isinstance(ch, tk.Frame):
                self._tint(ch, col)
            elif isinstance(ch, tk.Canvas) and getattr(ch, "tint_bg", False):
                ch.configure(bg=col)



class ThinBar(tk.Canvas):
    """얇은 스크롤바(Canvas): 트랙은 배경색, 손잡이는 세피아 골드. 스크롤 중이거나 마우스를 올렸을 때만 보인다."""
    W = 6

    def __init__(self, master, target: tk.Canvas, track=BG, thumb="#665334", hot=GOLD):
        super().__init__(master, width=self.W, bg=track, highlightthickness=0, bd=0)
        self.target, self.track, self.thumb, self.hot = target, track, thumb, hot
        self.first, self.last, self._hov, self._drag, self._job, self._shown = 0.0, 1.0, False, None, None, False
        self.wheel_owner = False
        self.bind("<Enter>", lambda _e: self._h(True))
        self.bind("<Leave>", lambda _e: self._h(False))
        self.bind("<Button-1>", self._press)
        self.bind("<B1-Motion>", self._move)
        self.bind("<ButtonRelease-1>", lambda _e: setattr(self, "_drag", None))
        self.bind("<Configure>", lambda _e: self.draw())
        target.bind("<Enter>", lambda _e: self.reveal(), add="+")  # 마우스를 올리면 표시

    def set(self, first, last) -> None:
        moved = abs(float(first) - self.first) > 1e-6
        self.first, self.last = float(first), float(last)
        self.draw()
        if moved:
            self.reveal()

    def scrollable(self) -> bool:
        return self.last - self.first < 0.999

    def reveal(self) -> None:
        if not self.scrollable():
            self._hide()
            return
        if not self._shown:
            self._shown = True
            self.place(relx=1.0, x=-self.W - 3, y=6, relheight=1.0, height=-12, anchor="ne")
            tk.Misc.lift(self)
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(1100, self._idle)

    def _idle(self) -> None:
        self._job = None
        if not self._hov and self._drag is None:
            self._hide()
        else:
            self._job = self.after(600, self._idle)

    def _hide(self) -> None:
        if self._shown:
            self._shown = False
            self.place_forget()

    def _h(self, on: bool) -> None:
        self._hov = on
        self.draw()
        if on:
            self.reveal()

    def _span(self):
        h = max(1, self.winfo_height())
        y0, y1 = self.first * h, self.last * h
        if y1 - y0 < 28:
            y1 = y0 + 28
        return y0, min(y1, h), h

    def draw(self) -> None:
        self.delete("all")
        if not self.scrollable() or self.winfo_height() < 10:
            return
        y0, y1, _h = self._span()
        col = self.hot if (self._hov or self._drag is not None) else self.thumb
        self.create_line(self.W / 2, y0 + 3, self.W / 2, max(y0 + 4, y1 - 3), width=self.W - 1, fill=col, capstyle="round")

    def _press(self, e) -> None:
        y0, y1, h = self._span()
        if y0 <= e.y <= y1:
            self._drag = e.y - y0
        else:
            self.target.yview_moveto(max(0.0, (e.y - (y1 - y0) / 2) / h))
            self._drag = (y1 - y0) / 2
        self.draw()

    def _move(self, e) -> None:
        if self._drag is not None:
            self.target.yview_moveto(max(0.0, min(1.0, (e.y - self._drag) / max(1, self.winfo_height()))))


class Segment(tk.Canvas):
    """세그먼트 컨트롤: 홈이 파인 트랙 위에 선택 칸만 금빛으로 빛난다."""

    def __init__(self, master, options, variable: tk.StringVar, command: Optional[Callable] = None, font=None, height=36, bg=CARD):
        super().__init__(master, height=height, bg=bg, highlightthickness=0, bd=0, cursor="hand2")
        self.tint_bg = True
        self.options, self.var, self.command, self.font, self.hh = list(options), variable, command, font, height
        self.hover = -1
        self._img = self._img2 = None
        self.bind("<Configure>", lambda _e: self.draw())
        self.bind("<Button-1>", self._click)
        self.bind("<Motion>", self._move)
        self.bind("<Leave>", lambda _e: self._set_hover(-1))
        variable.trace_add("write", lambda *_: self.draw())

    def _idx(self, x) -> int:
        w = max(1, self.winfo_width())
        return max(0, min(len(self.options) - 1, int(x / (w / len(self.options)))))

    def _click(self, e) -> None:
        self.var.set(self.options[self._idx(e.x)][1])
        if self.command:
            self.command()

    def _move(self, e) -> None:
        self._set_hover(self._idx(e.x))

    def _set_hover(self, i: int) -> None:
        if i != self.hover:
            self.hover = i
            self.draw()

    def draw(self) -> None:
        self.delete("all")
        w, h = self.winfo_width(), self.hh
        if w < 20:
            return
        n = len(self.options)
        self._img = _Img.tk(glass(w, h, 10, "#17130E", "#17130E", "#3A3022"))
        self.create_image(0, 0, image=self._img, anchor="nw")
        cw = (w - 6) / n
        for i, (label, val) in enumerate(self.options):
            x0 = 3 + cw * i
            on = val == self.var.get()
            if on:
                self._img2 = _Img.tk(seg_sel(round(cw), h - 6, 8))
                self.create_image(round(x0), 3, image=self._img2, anchor="nw")
            elif i == self.hover:
                self.create_rectangle(x0 + 3, 6, x0 + cw - 3, h - 6, fill="#1D1913", outline="")
            self.create_text(x0 + cw / 2, h / 2, text=label, font=self.font, fill=GOLD_HI if on else SUB)


class RoundButton(tk.Canvas):
    def __init__(self, master, text, command, font=None, accent=False, height=34, bg=CARD, icon: Optional[Image.Image] = None, width=130):
        super().__init__(master, height=height, width=width, bg=bg, highlightthickness=0, bd=0, cursor="hand2")
        self.tint_bg = True
        self.text, self.command, self.font, self.accent, self.hh, self.icon = text, command, font, accent, height, icon
        self._hov = False
        self._img = self._ic = None
        self.bind("<Configure>", lambda _e: self.draw())
        self.bind("<Button-1>", lambda _e: self.command())
        self.bind("<Enter>", lambda _e: self._h(True))
        self.bind("<Leave>", lambda _e: self._h(False))
        self.wheel_owner = False

    def _h(self, on):
        self._hov = on
        self.draw()

    def draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.hh
        if w < 8:
            return
        if self.accent:
            top = bot = "#3A2F18" if self._hov else "#33291A"
            line = GOLD
        else:
            top = bot = "#201B14"
            line = _mix(LINE, GOLD, .6) if self._hov else LINE
        self._img = _Img.tk(glass(w, h, 8, top, bot, line))
        self.create_image(0, 0, image=self._img, anchor="nw")
        fg = GOLD_HI if (self.accent or self._hov) else TXT
        if self.icon is not None:
            self._ic = _Img.tk(self.icon)
            tw = self.font and len(self.text) * (self.font[1] + 3) or 40
            self.create_image(w / 2 - tw / 2 - 4, h / 2, image=self._ic, anchor="e")
            self.create_text(w / 2 - tw / 2 + 2, h / 2, text=self.text, fill=fg, font=self.font, anchor="w")
        else:
            self.create_text(w / 2, h / 2, text=self.text, fill=fg, font=self.font)


class RoundEntry(tk.Canvas):
    """둥근 입력칸 (어두운 반투명 느낌, 포커스 시 금색 테두리)."""

    def __init__(self, master, var, width_chars=8, font=None, bg=CARD, height=36, justify="right"):
        super().__init__(master, height=height, bg=bg, highlightthickness=0, bd=0)
        self.tint_bg = True
        self.hh = height
        self.entry = tk.Entry(self, textvariable=var, width=width_chars, bg="#17130E", fg=TXT, insertbackground=GOLD_HI, relief="flat", bd=0,
                              highlightthickness=0, justify=justify, font=font)
        self.entry.keep_bg = True
        self._win = self.create_window(10, height // 2, window=self.entry, anchor="w")
        self._focus = False
        self._img = None
        self.configure(width=round(width_chars * (font[1] if font else 11) * 0.95) + 26)
        self.bind("<Configure>", lambda e: self._draw(e.width))
        self.entry.bind("<FocusIn>", lambda _e: self._f(True))
        self.entry.bind("<FocusOut>", lambda _e: self._f(False))
        self.wheel_owner = False

    def _f(self, on):
        self._focus = on
        self._draw(self.winfo_width())

    def _draw(self, w):
        if w < 20:
            return
        self.delete("bgimg")
        self._img = _Img.tk(glass(w, self.hh, 8, "#17130E", "#17130E", GOLD if self._focus else "#4A402A", hl=False))
        self.create_image(0, 0, image=self._img, anchor="nw", tags="bgimg")
        self.tag_lower("bgimg")
        self.itemconfigure(self._win, width=max(10, w - 20))

    def focus_set(self):
        self.entry.focus_set()

    def select_range(self, a, b):
        self.entry.select_range(a, b)


class GoldBar(tk.Canvas):
    """진행 막대: 홈 + 금빛 그라데이션."""

    def __init__(self, master, height=10, bg=CARD):
        super().__init__(master, height=height, bg=bg, highlightthickness=0, bd=0)
        self.tint_bg = True
        self.hh, self.frac = height, 0.0
        self._i1 = self._i2 = None
        self.bind("<Configure>", lambda _e: self.set(self.frac))

    def set(self, frac: float) -> None:
        self.frac = max(0.0, min(1.0, frac))
        self.delete("all")
        w, h = self.winfo_width(), self.hh
        if w < 8:
            return
        self._i1 = _Img.tk(glass(w, h, h // 2, "#120F0A", "#1A150E", "#2C251A", hl=False))
        self.create_image(0, 0, image=self._i1, anchor="nw")
        fw = round((w - 2) * self.frac)
        if fw >= h:
            g = _grad(fw * 2, (h - 2) * 2, _hex("#8E6E24"), _hex(GOLD_HI))
            g = g.rotate(90, expand=True).resize((fw, h - 2))
            m = Image.new("L", (fw, h - 2), 0)
            ImageDraw.Draw(m).rounded_rectangle((0, 0, fw - 1, h - 3), (h - 2) // 2, fill=255)
            g.putalpha(m)
            self._i2 = _Img.tk(g)
            self.create_image(1, 1, image=self._i2, anchor="nw")


class Preview(JeonggaWindow):
    """계산/저장/읽기 메서드는 JeonggaWindow 그대로. 화면 틀과 부품만 새로 그린다."""

    def __init__(self, parent: tk.Misc, path, scale: float = 1.0, size=(1180, 840), on_read_pass=None, on_read_boxes=None, on_close=None):
        import json
        from geodeonbar import personarity  # noqa: F401
        self.path = Path(path)
        self.on_read_pass, self.on_read_boxes, self.on_close = on_read_pass, on_read_boxes, on_close
        s = max(0.8, float(scale))
        self.s = s
        fs = max(10, round(10.5 * s))
        self.f, self.fb, self.fh = (FONT, fs), (FONT, fs, "bold"), (FONT, fs + 2, "bold")
        self.fs = (FONT, fs)
        win = tk.Toplevel(parent)
        self.win = win
        win.title("정가 계산기 (시안)")
        apply_titlebar(win)
        win.configure(bg=BG)
        w, h = screenfit.clamp_size(win, round(size[0] * s), round(size[1] * s))
        win.geometry(f"{w}x{h}")
        win.minsize(round(420 * s), 360)
        win.protocol("WM_DELETE_WINDOW", self.close)

        st = self._load()
        raw = st.get("targets")
        if not isinstance(raw, list) or not raw:
            raw = [{"sinner": SINNERS[0], "kind": J.TARGETS[0], "persona": ""}]
        self.targets = []
        for t in raw[:12]:
            if isinstance(t, dict):
                self.targets.append({"sinner": t.get("sinner") if t.get("sinner") in SINNERS else SINNERS[0],
                                     "kind": t.get("kind") if t.get("kind") in J.TARGETS else J.TARGETS[0],
                                     "persona": str(t.get("persona", "")), "grade": t.get("grade") if t.get("grade") in egodata.GRADES else ""})
        self.targets = self.targets or [{"sinner": SINNERS[0], "kind": J.TARGETS[0], "persona": "", "grade": ""}]
        for t in self.targets:
            if t["persona"] not in self.personas_of(t["sinner"], t["kind"], t["grade"]):
                t["persona"] = ""
        saved = st.get("owned")
        self.owned_by = {k: str(v) for k, v in saved.items()} if isinstance(saved, dict) else {}
        self.owned_vars = {}
        self.boxes = tk.StringVar(value=str(st.get("boxes", 0)))
        self.level = tk.StringVar(value=str(st.get("level", "")))
        self.xp = tk.StringVar(value=str(st.get("xp", "")))
        self.paid = tk.StringVar(value=st.get("paid", ""))
        self.remain = tk.StringVar(value=str(st.get("remain", 3)))
        self.mode = tk.StringVar(value=st.get("mode", J.MODES[0]))
        self.need_txt = tk.StringVar()
        from geodeonbar.jeonggaui import BOX_HINT, PASS_HINT
        self.pass_msg = tk.StringVar(value=PASS_HINT)
        self.pass_link_txt = tk.StringVar()
        self._link_mode = ""
        self.box_msg = tk.StringVar(value=BOX_HINT)
        self.head, self.detail, self.note = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self._photos, self.portraits = [], []
        self._layout_wide = None
        self._read_boxes_val = None
        self._read_pass_val = None
        self._cards = []

        # --- 새 틀: 왼쪽은 스크롤, 오른쪽 결과는 고정 ---
        self.right_w = round(400 * s)
        self.left_host = tk.Frame(win, bg=BG)
        self.right = tk.Frame(win, bg=BG)
        from geodeonbar.calcui import CalcScroll
        self.sc = CalcScroll(self.left_host)
        self.sc.on_width = lambda _w: None
        self.sc.sb.destroy()  # Windows 기본 스크롤바 제거 (스크롤 기능은 유지), 얇은 Canvas 스크롤바로 교체
        self.sc.sb = ThinBar(self.left_host, self.sc.cv)
        self.sc.sb.pack = lambda *a, **k: None
        self.sc.sb.pack_forget = lambda *a, **k: None
        self.sc.cv.configure(yscrollcommand=self.sc.sb.set)
        self.root = self.sc.root
        self.root.configure(bg=BG)
        self.sc.cv.configure(bg=BG)
        self.root.columnconfigure(0, weight=1)
        self.left = tk.Frame(self.root, bg=BG)
        self.left.grid(row=1, column=0, sticky="new", padx=(26, 24), pady=(0, 20))
        self._header()
        self._build_left()
        self._build_right()
        win.bind("<Configure>", self._on_win, add="+")
        self._on_win()
        for v in (self.boxes, self.level, self.xp, self.paid):
            v.trace_add("write", lambda *_: self._edited())
        self.refresh()

    # ---- 반응형: 넓으면 결과 고정, 좁으면 세로 ----
    def _on_win(self, _e=None) -> None:
        width = self.win.winfo_width()
        wide = width >= round(900 * min(1.0, self.s))
        if wide == self._layout_wide:
            return
        self._layout_wide = wide
        self.left_host.pack_forget()
        self.right.pack_forget()
        self.right.grid_forget()
        if wide:
            self.right.pack(side="right", fill="y", padx=(0, 26), pady=(20, 20))
            self.right.configure(width=self.right_w)
            self.right.pack_propagate(False)
            self.left_host.pack(side="left", fill="both", expand=True)
        else:
            self.right.pack_propagate(True)
            self.left_host.pack(fill="both", expand=True)
            self.right.pack(in_=self.left, fill="x", pady=(10, 0))
            self.right.lift()

    def _header(self) -> None:
        hd = tk.Frame(self.root, bg=BG)
        hd.grid(row=0, column=0, sticky="ew", padx=(26, 24), pady=(22, 4))
        tf = tk.Frame(hd, bg=BG)
        tf.pack(side="left")
        tk.Label(tf, text="정가 계산기", fg=TXT, bg=BG, font=(FONT, self.f[1] + 13, "bold")).pack(anchor="w")
        tk.Label(tf, text="E.G.O SHARD EXCHANGE PLANNER", fg=SUB, bg=BG, font=(FONT, max(8, self.f[1] - 2))).pack(anchor="w", pady=(0, 2))
        rs = RoundButton(hd, "초기화", self.reset, self.fs, bg=BG, height=32, icon=ui_icon("icon_reset_ivory.webp", 14), width=96)
        rs.pack(side="right", anchor="n")
        rs.keep_bg = True

    # ---- 부품 ----
    def _title(self, master, text: str, no: str = "") -> None:
        f = tk.Frame(master, bg=BG)
        f.pack(fill="x", pady=(14, 8))
        f.keep_bg = True
        if no:
            tk.Label(f, text=no, fg=_mix(GOLD, BG, 0.25), bg=BG, font=(FONT, self.f[1] + 1, "bold")).pack(side="left", padx=(2, 8))
        tk.Label(f, text=text, fg=GOLD_HI, bg=BG, font=(FONT, self.f[1] + 3, "bold")).pack(side="left")
        ln = tk.Canvas(f, height=2, bg=BG, highlightthickness=0, bd=0)
        ln.pack(side="left", fill="x", expand=True, padx=(12, 2))
        ln.bind("<Configure>", lambda e, ln=ln: (ln.delete("all"), ln.__setattr__("_g", _Img.tk(_grad(max(2, e.width), 1, _hex("#5A4A2C"), _hex(BG)).rotate(90, expand=True).resize((max(2, e.width), 1)).transpose(Image.Transpose.FLIP_LEFT_RIGHT))),
                                                  ln.create_image(0, 1, image=ln._g, anchor="nw")))

    def _card(self, master, **kw) -> GlassCard:
        kw.setdefault("hover", False)
        c = GlassCard(master, **kw)
        c.pack(fill="x", pady=(0, 10))
        return c

    def _row(self, master, pady=5) -> tk.Frame:
        r = tk.Frame(master, bg=master.cget("bg"))
        r.pack(fill="x", pady=pady)
        return r

    def _lbl(self, master, text="", fg=TXT, font=None, var=None, bg=None, **kw) -> tk.Label:
        return tk.Label(master, text=text, textvariable=var, fg=fg, bg=bg or master.cget("bg"), font=font or self.f, **{"anchor": "w", **kw})

    def _entry(self, master, var, width=8, font=None, fg=TXT):
        return RoundEntry(master, var, width, font or (FONT, self.f[1] + 2), bg=master.cget("bg"), height=round(36 * self.s))

    def _seg(self, master, opts, var, cmd, pady=0) -> Segment:
        sg = Segment(master, opts, var, cmd, self.f, height=round(36 * self.s), bg=master.cget("bg"))
        sg.pack(fill="x", pady=pady)
        return sg

    def _icon_label(self, master, im: Image.Image, **kw) -> tk.Label:
        ph = _Img.tk(im)
        lb = tk.Label(master, image=ph, bg=master.cget("bg"), bd=0)
        lb.image = ph
        return lb

    # ---- 왼쪽 ----
    def _build_left(self) -> None:
        L = self.left
        self._title(L, "정가 대상", "01")
        self.tbox = tk.Frame(L, bg=BG)
        self.tbox.pack(fill="x")
        self.add_btn = GlassCard(L, pad=3, radius=12, hover=True, dashed=True, top="#171410", bot="#171410", line="#5A4B2E", on_click=self.add_target)
        self.add_btn.pack(fill="x", pady=(0, 6))
        inner = tk.Frame(self.add_btn.body, bg="#1C170F")
        inner.pack(pady=14)
        self.add_ic = _Img.tk(plus_icon(18, GOLD_HI))
        tk.Label(inner, image=self.add_ic, bg="#1C170F", cursor="hand2").pack(side="left", padx=(0, 8))
        tk.Label(inner, text="정가 대상 추가", fg=GOLD_HI, bg="#1C170F", font=self.fb, cursor="hand2").pack(side="left")
        for w in inner.winfo_children():
            w.bind("<Button-1>", lambda _e: self.add_target())

        self._title(L, "보유 자원", "02")
        self.obox = tk.Frame(L, bg=BG)
        self.obox.pack(fill="x")
        bc = self._card(L)
        b = bc.body
        r = self._row(b, 0)
        self._icon_label(r, box_icon(24)).pack(side="left", padx=(0, 10))
        self._lbl(r, "자아 파편 선택 상자", TXT, self.fb).pack(side="left")
        self._entry(r, self.boxes, 8).pack(side="right")
        r = self._row(b, (10, 0))
        RoundButton(r, "화면에서 읽기", self._read_boxes, self.f, bg=b.cget("bg"), height=round(34 * self.s)).pack(side="right")
        self._lbl(r, var=self.box_msg, fg=SUB, font=self.fs, justify="left", wraplength=round(330 * self.s)).pack(side="left", fill="x")

        self._title(L, "림버스 패스", "03")
        b = self._card(L).body
        r = self._row(b, 0)
        self._lbl(r, "Lv.", SUB).pack(side="left", padx=(0, 6))
        self.level_entry = self._entry(r, self.level, 5)
        self.level_entry.pack(side="left")
        self._lbl(r, "   EXP", SUB).pack(side="left", padx=(0, 6))
        self._entry(r, self.xp, 3).pack(side="left")
        self._lbl(r, "  / 10", SUB).pack(side="left")
        r = self._row(b, (12, 0))
        RoundButton(r, "화면에서 읽기", self._read_pass, self.f, bg=b.cget("bg"), height=round(34 * self.s)).pack(side="right")
        self._seg(r, [("무료", "free"), ("유료", "paid")], self.paid, self.refresh).pack_configure(side="left", fill="x", expand=True, padx=(0, 12))
        r = self._row(b, (10, 0))
        self._lbl(r, var=self.pass_msg, fg=SUB, font=self.fs, justify="left", wraplength=round(360 * self.s)).pack(side="left")
        self.pass_link = self._lbl(r, var=self.pass_link_txt, fg=GOLD_HI, font=self.fs, cursor="hand2")
        self.pass_link.pack(side="left", padx=(6, 0))
        self.pass_link.bind("<Button-1>", lambda _e: self._link_click())

        self._title(L, "주간 보너스", "04")
        b = self._card(L).body
        r = self._row(b, 0)
        self._lbl(r, "남은 횟수", SUB).pack(side="left", padx=(0, 12))
        self._seg(r, [(str(i), str(i)) for i in range(4)], self.remain, self.refresh).pack_configure(side="left", fill="x", expand=True)
        self._seg(self._row(b, (10, 0)), [(m, m) for m in J.MODES], self.mode, self.refresh)
        self._build_targets()

    # ---- 오른쪽: 결과 대시보드 ----
    def _build_right(self) -> None:
        R = self.right
        tk.Label(R, text="정가 계산 결과", fg=GOLD_HI, bg=BG, font=(FONT, self.f[1] + 3, "bold"), anchor="w").pack(fill="x", pady=(0, 10))
        self.big = tk.StringVar()
        self.sub = tk.StringVar()
        self.big_lb = _Style()
        self.hero = HeroCard(R, self)
        self.hero.pack(fill="x", pady=(0, 10))

        row = tk.Frame(R, bg=BG)
        row.pack(fill="x", pady=(0, 12))
        row.columnconfigure((0, 1), weight=1, uniform="m")
        self.h_short, self.h_extra = tk.StringVar(), tk.StringVar()
        for col, (t, v, ic) in enumerate((("부족한 파편", self.h_short, shard_icon(22)), ("추가 필요 상자 (평균)", self.h_extra, box_icon(22)))):
            c = GlassCard(row, pad=14, radius=12, hover=True)
            c.grid(row=0, column=col, sticky="nsew", padx=(0, 6) if col == 0 else (6, 0))
            top = tk.Frame(c.body, bg=c.body.cget("bg"))
            top.pack(fill="x")
            self._icon_label(top, ic).pack(side="left", padx=(0, 8))
            self._lbl(top, t, SUB, self.fs).pack(side="left")
            self._lbl(c.body, var=v, fg=TXT if col == 0 else GOLD_HI, font=(FONT, self.f[1] + 9, "bold")).pack(fill="x", pady=(8, 0))

        tk.Label(R, text="상자 개봉 결과별 추가 필요량", fg=GOLD_HI, bg=BG, font=(FONT, self.f[1] + 1, "bold"), anchor="w").pack(fill="x", pady=(2, 8))
        row = tk.Frame(R, bg=BG)
        row.pack(fill="x")
        row.columnconfigure((0, 1, 2), weight=1, uniform="b")
        self.box_vars = []
        for col, (name, per) in enumerate((("최소", J.BOX_MAX), ("평균", J.BOX_AVG), ("확정", J.BOX_MIN))):
            mid = name == "평균"
            c = GlassCard(row, pad=12, radius=10, hover=True, top="#261F15" if mid else "#211C15", bot="#261F15" if mid else "#211C15",
                          line=GOLD if mid else LINE)
            c.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 5, 0 if col == 2 else 5))
            self._lbl(c.body, name, GOLD_HI if mid else TXT, self.fb).pack(fill="x")
            self._lbl(c.body, f"{per}개 / 상자", SUB, (FONT, max(8, self.f[1] - 2))).pack(fill="x")
            v, t = tk.StringVar(), tk.StringVar()
            self._lbl(c.body, var=v, fg=GOLD_HI if mid else TXT, font=(FONT, self.f[1] + (6 if mid else 4), "bold")).pack(fill="x", pady=(8, 0))
            self._lbl(c.body, var=t, fg=SUB, font=(FONT, max(8, self.f[1] - 2))).pack(fill="x")
            self.box_vars.append((v, t))
        self.box_note = tk.StringVar()
        self._lbl(R, var=self.box_note, fg=SUB, font=self.fs, justify="left").pack(fill="x", pady=(10, 0))

    # ---- 정가 대상 카드 ----
    def _build_targets(self) -> None:
        for w in self.tbox.winfo_children():
            w.destroy()
        self.portraits = []
        self._photos = []
        PW, PH = round(108 * self.s), round(135 * self.s)  # 77x96 의 약 1.4배 (비율 0.8 유지)
        for i, t in enumerate(self.targets):
            card = GlassCard(self.tbox, pad=14, radius=12, hover=True)
            card.pack(fill="x", pady=(0, 10))
            cbg = card.body.cget("bg")
            row = tk.Frame(card.body, bg=cbg)
            row.pack(fill="x")
            frame = tk.Frame(row, bg=_mix(GOLD, "#000000", 0.55), padx=1, pady=1)
            frame.pack(side="left", anchor="n", padx=(0, 16))
            frame.keep_bg = True
            pv = tk.Canvas(frame, width=PW, height=PH, bg="#191713", highlightthickness=0, bd=0)
            pv.pack()
            pv.keep_bg = True
            self.portraits.append(pv)
            info = tk.Frame(row, bg=cbg)
            info.pack(side="left", fill="x", expand=True)

            top = tk.Frame(info, bg=cbg)
            top.pack(fill="x")
            name = t["persona"] or ("E.G.O 선택" if t["kind"] == "E.G.O" else "인격 선택")
            self._lbl(top, name, TXT if t["persona"] else SUB, (FONT, self.f[1] + 4, "bold"), justify="left", wraplength=round(250 * self.s)).pack(side="left", fill="x", expand=True)
            if len(self.targets) > 1:
                ci = _Img.tk(ui_icon("icon_close_ivory.webp", 14))
                x = tk.Label(top, image=ci, bg=cbg, cursor="hand2", bd=0)
                x.image = ci
                x.pack(side="right", anchor="n", padx=(6, 0))
                x.bind("<Button-1>", lambda _e, i=i: self.remove_target(i))
                cg = _Img.tk(ui_icon("icon_close_gold.webp", 14))
                x.bind("<Enter>", lambda _e, x=x, cg=cg: (x.configure(image=cg), setattr(x, "image", cg)))
                x.bind("<Leave>", lambda _e, x=x, ci=ci: (x.configure(image=ci), setattr(x, "image", ci)))

            kv = tk.StringVar(value=t["kind"])
            self._seg(info, [("E.G.O" if k == "E.G.O" else k.replace(" 인격", ""), k) for k in J.TARGETS], kv,
                      lambda i=i, kv=kv: self._set(i, "kind", kv.get()), pady=(6, 6))
            if t["kind"] == "E.G.O":
                gv = tk.StringVar(value=t.get("grade", ""))
                self._seg(info, [("전체", "")] + [(g, g) for g in egodata.grades_of(t["sinner"])], gv,
                          lambda i=i, gv=gv: self._set(i, "grade", gv.get()), pady=(0, 8))
            sel = tk.Frame(info, bg=cbg)
            sel.pack(fill="x")
            sv = tk.StringVar(value=t["sinner"])
            kw = dict(font=self.f, bg=cbg, fill="#17130E", line="#4A402A", fg=TXT, accent=GOLD_HI, editable=False, flat=True, height=round(36 * self.s))
            PillSelect(sel, sv, SINNERS, lambda v: v, width=round(124 * self.s), on_change=lambda i=i, sv=sv: self._set(i, "sinner", sv.get()), **kw).pack(side="left", padx=(0, 8))
            pv_var = tk.StringVar(value=t["persona"])
            PillSelect(sel, pv_var, [""] + [n for n in self.personas_of(t["sinner"], t["kind"], t.get("grade", "")) if n == t["persona"] or n not in self._taken(i)],
                       lambda v: v or "선택 안 함", width=120, placeholder="E.G.O 선택" if t["kind"] == "E.G.O" else "인격 선택",
                       on_change=lambda i=i, v=pv_var: self._set(i, "persona", v.get()), **kw).pack(side="left", fill="x", expand=True)
            cr = tk.Frame(info, bg=cbg)
            cr.pack(fill="x", pady=(6, 0))
            self._lbl(cr, f"{J.required_fragments(t['kind']):,}", GOLD_HI, (FONT, self.f[1] + 4, "bold")).pack(side="right")
            self._icon_label(cr, shard_icon(20)).pack(side="right", padx=(0, 6))
            self._lbl(cr, "필요 파편", SUB, self.f).pack(side="right", padx=(0, 8))
            self._paint_portrait(i)
        self._build_owned()

    def _paint_portrait(self, i: int) -> None:
        from geodeonbar import egoimgs
        cv = self.portraits[i]
        t = self.targets[i]
        cv.delete("all")
        img = None
        if t["persona"]:
            try:
                img = (egoimgs.load(t["sinner"], t["persona"]) if t["kind"] == "E.G.O" else identityimgs.load(SINNERS.index(t["sinner"]), t["persona"]))
            except Exception:  # noqa: BLE001
                img = None
        W, H = int(cv.cget("width")), int(cv.cget("height"))
        if img is not None:
            im = img.convert("RGB")
            im.thumbnail((W, H), Image.Resampling.LANCZOS)  # 줄이기만 한다 (늘리지 않고, 비율 유지)
            ph = ImageTk.PhotoImage(im)
            self._photos.append(ph)
            cv.create_image(W // 2, H // 2, image=ph, anchor="center")

    # ---- 수감자별 자원 카드 ----
    def _build_owned(self) -> None:
        for w in self.obox.winfo_children():
            w.destroy()
        self.owned_vars, self.o_need, self.o_lack, self.o_bar, self.o_lackl, self._o_need_lbl = {}, {}, {}, {}, {}, {}
        for sinner in dict.fromkeys(t["sinner"] for t in self.targets):
            c = GlassCard(self.obox, pad=12, radius=12, hover=True)
            c.pack(fill="x", pady=(0, 8))
            b = c.body
            cbg = b.cget("bg")
            v = tk.StringVar(value=self.owned_by.get(sinner, "0"))
            v.trace_add("write", lambda *_a, sn=sinner, v=v: (self.owned_by.__setitem__(sn, v.get()), self.refresh()))
            self.owned_vars[sinner] = v
            top = tk.Frame(b, bg=cbg)
            top.pack(fill="x")
            self._icon_label(top, sinner_icon(SINNERS.index(sinner), 34)).pack(side="left", padx=(0, 10))
            self._lbl(top, f"{sinner} 자아 파편", TXT, (FONT, self.f[1] + 1, "bold")).pack(side="left")
            need, lack = tk.StringVar(), tk.StringVar()
            self.o_need[sinner], self.o_lack[sinner] = need, lack
            lk = self._lbl(top, var=lack, fg=BAD, font=(FONT, self.f[1] + 2, "bold"))
            lk.pack(side="right")
            self.o_lackl[sinner] = lk
            nv = tk.StringVar()
            need.trace_add("write", lambda *_a, need=need, nv=nv: nv.set("필요 " + need.get().replace("/", "").strip()))
            self._lbl(top, var=nv, fg=SUB, font=self.f).pack(side="right", padx=(0, 14))
            bar = GoldBar(b, height=8, bg=cbg)
            bar.pack(fill="x", pady=(8, 6))
            self.o_bar[sinner] = bar
            r = tk.Frame(b, bg=cbg)
            r.pack(fill="x")
            self._lbl(r, "현재 보유", SUB, self.f).pack(side="left", padx=(0, 10))
            e = RoundEntry(r, v, 8, self.f, bg=cbg, height=round(30 * self.s))
            e.pack(side="left")

    # ---- 결과 표시 (계산은 원본 _show 그대로, 모양만 다듬는다) ----
    def _show(self, p, runs: bool, note: str = "") -> None:
        super()._show(p, runs, note)
        cur = self.big.get()
        if cur.endswith(" 판"):
            self.big_lb.configure(font=(FONT, self.f[1] + 24, "bold"), fg=GOLD_HI)
        elif cur == "-":
            self.big_lb.configure(font=(FONT, self.f[1] + 24, "bold"), fg=_mix(SUB, BG, 0.45))
        else:
            self.big_lb.configure(font=(FONT, self.f[1] + 10, "bold"), fg=GOLD_HI)
        self.hero.render()
