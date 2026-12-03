"""고난 화면 자동 입력 (xvfb-run -a python tests/ui_schemaauto_smoke.py)"""
import pathlib, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from geodeonbar import schema as S, schemaocr as O, ui
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings


class Dummy:
    def __init__(self, *a, **k):
        pass


def rows4():
    out = []
    for lv, ak, df, hp in [(1, 0, 3, 7.5), (2, 2, 0, 7.5), (2, 0, 0, 7.5), (1, 3, 0, 5)]:
        r = O.ReadCard(L=lv, Ak=ak, Df=df, hp=hp)
        r.raw = dict(Ak=ak, Df=df, hp=hp, tk=0, dm=0)
        r.name, r.snapped = "x", 1
        out.append(r)
    return out


d = pathlib.Path(tempfile.mkdtemp())
app = ui.App(PackRepository(ROOT / "LimbusOverlay"), Settings(path=d / "settings.json"), lambda: Dummy(), lambda: Dummy(), d)
app.root.update()
assert app.worker.auto_schema is True and app.auto_schema_chk.winfo_exists()
# 1) 고난 창이 닫혀 있어도 파일에 들어간다 (하드 3층)
app._on_schema_cards(rows4(), 4, 3, True)
st = S.load(d / "schema.json")
cards = st.cards("hard", "h3")
assert [c.L for c in cards] == [1, 2, 2, 1] and cards[0].Df == 3 and cards[3].Ak == 3, cards
assert st.mode == "hard" and st.page["hard"] == "h3"
assert "화면 인식" in app.info_var.get() and "입력" in app.info_var.get(), app.info_var.get()
# 2) 층을 모르면 넣지 않고 안내
app._on_schema_cards(rows4(), 4, None, True)
assert "층 확인 필요" in app.info_var.get()
# 3) 창이 열려 있으면 그 화면이 해당 모드/층으로 바뀌며 채워진다
app.open_schema(); app.root.update()
w = app._schema_win
app._on_schema_cards(rows4(), 4, 2, True)
app.root.update()
assert w.state.mode == "hard" and len(w.card_ui) == 4
assert w.card_ui[1]["vars"]["Ak"].get() == "2"
# 4) 층이 어긋났을 때: 층을 바꿔 '방금 읽은 값을 이 층에' (h3 로 바꾸고 다시 넣기)
w.state.page["hard"] = "h3"; w._rebuild_pages(); w._rebuild_cards()
w._refit_last(); app.root.update()
assert "이 층에 입력했어요" in w.read_msg.get(), w.read_msg.get()
assert w.card_ui[0]["vars"]["n"].get() == "강인함 IV", w.card_ui[0]["vars"]["n"].get()
# 5) 카드 수가 맞지 않으면 안내만
w.mode_var.set("main"); w._on_mode(); app.root.update()
w._refit_last()
assert "장인데" in w.read_msg.get(), w.read_msg.get()
# 6) 층을 몰라도(맵을 못 읽음/표 밖) 창이 열려 있고 카드 수가 같으면 지금 보는 층에 넣는다 (제약 계산기 하드 칸)
w.state.mode = "pre"; w.state.page["pre"] = "hard"; w.mode_var.set("pre"); w._on_mode(); app.root.update()
assert len(w.card_ui) == 4
app._on_schema_cards(rows4(), 4, None, True); app.root.update()
assert w.card_ui[0]["vars"]["Df"].get() == "3" and w.card_ui[1]["vars"]["L"].get() == "2", [u["vars"]["Df"].get() for u in w.card_ui]
assert "지금 보고 있는 층" in w.read_msg.get(), w.read_msg.get()
# 카드 수가 다르면 넣지 않고, 고난 창 안에도 안내가 나온다
app._on_schema_cards(rows4()[:3], 3, None, True); app.root.update()
assert "층을 몰라서" in w.read_msg.get(), w.read_msg.get()
# 7) 설정 끄기
app.auto_schema_var.set(False); app._on_auto_schema()
assert app.worker.auto_schema is False and app.settings.auto_schema is False
print("schema auto ui ok")
