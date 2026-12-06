"""덱 메모/고난 화면: 아주 긴 안내 글을 넣어도 창 너비가 변하지 않고, 글자가 창 너비에 맞춰 줄바꿈된다."""
import sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings
from geodeonbar.ui import App

ROOT = Path(__file__).resolve().parents[1]
repo = PackRepository(ROOT / "LimbusOverlay")
d = Path(tempfile.mkdtemp())


class NoOcr:
    def recognize(self, img):
        return ""


class NoGrab:
    def grab(self):
        return None

    def close(self):
        pass


app = App(repo, Settings(path=d / "settings.json"), lambda: NoOcr(), lambda: NoGrab(), d)
app.root.update()
app.open_decks()
app.root.update()
w = app._deck_win
app.root.update_idletasks()
before = app.root.winfo_width()
long = "이 덱을 추천 기준으로 사용합니다. " * 12
w.say(long)
app.root.update()
app.root.update_idletasks()
after = app.root.winfo_width()
assert after == before, (before, after)
lb = w.msg_label
assert lb.winfo_width() <= before and int(str(lb.cget("wraplength"))) <= lb.winfo_width(), (lb.winfo_width(), lb.cget("wraplength"))
assert lb.winfo_reqheight() > 40, "여러 줄로 줄바꿈되어야 함"
w.close()
# 탭을 바꿔도 메인 창 너비가 달라지지 않는다 (고난 탭 글자 때문에 옆으로 늘어나던 문제)
widths = {}
for key in ("overlay", "deck", "schema", "tools"):
    app.tabs.select(key) if hasattr(app.tabs, "select") else app._on_tab(key)
    app.root.update()
    widths[key] = app.root.winfo_width()
assert len(set(widths.values())) == 1, widths
app.open_schema()
app.root.update()
sv = app._schema_win if hasattr(app, "_schema_win") else None
print("wrap ok", before)
app.root.destroy()
