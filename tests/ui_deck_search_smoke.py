"""덱 메모 팩 고르기 검색 스모크 (xvfb-run -a python tests/ui_deck_search_smoke.py)."""
import pathlib, sys, tempfile, time
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from geodeonbar import decks as D, ui
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings


class Dummy:
    def __init__(self, *a, **k):
        pass


d = pathlib.Path(tempfile.mkdtemp())
repo = PackRepository(ROOT / "LimbusOverlay")
app = ui.App(repo, Settings(path=d / "settings.json"), lambda: Dummy(), lambda: Dummy(), d)
app.open_decks(); app.root.update()
w = app._deck_win


def pump(sec=0.3):
    end = time.time() + sec
    while time.time() < end:
        app.root.update()
        time.sleep(0.01)


def shown(pk):
    return [pid for pid, c in pk.cards.items() if c.winfo_manager() == "grid"]


w._new(); pump(0.1)
deck = w.deck
for i in range(4):
    p = next(p for p in repo.packs if (i + 1) in p.floors and p.pack_id not in {r.id for r in deck.packs})
    D.set_slot(deck, i, D.ref_of(p))
w.refresh(); pump(0.1)

w._pick_mid(); pump(0.5)
pk = w._picker
total = len(shown(pk))
assert total == len(pk.packs) > 50, total
by = {p.pack_id: p.pack_name for p in repo.packs}
for q, want in (("워살", ["워프특급 살인사건", "워프특급 살인사건 BokGak"]), ("ㅈㅊㅌㅊ", ["절차탁춘", "절차탁춘 BokGak"]),
                ("정기", ["LCB 정기검진", "LCB 정기검진 BokGak"]), ("5", ["5호선"])):
    pk.q.set(q); pump(0.1)
    got = [by[i] for i in shown(pk)]
    assert sorted(got) == sorted(want), (q, got)
    assert "검색 결과" in pk.find_var.get(), pk.find_var.get()
pk.q.set("ㅋㅋㅋㅋㅋㅋㅋ"); pump(0.1)
assert shown(pk) == [] and "맞는 팩이 없어요" in pk.find_var.get()
# 검색 결과에서 고르고, 검색어를 지워도 고른 팩은 그대로
pk.q.set("절차탁춘"); pump(0.1)
first = shown(pk)[0]
pk._click(next(p for p in pk.packs if p.pack_id == first)); pump(0.1)
assert pk.selected == [first]
pk.q.set(""); pump(0.1)
assert len(shown(pk)) == total and pk.selected == [first]
print("OK")

# 시작 선택 + 별빛 관측 기프트가 덱 메모에 같이 붙고 서로 덮어쓰지 않는다
from geodeonbar.worker import Msg
g = [x.id for x in repo.general[:6]]
app._handle(Msg("observed", payload=("startpick", {g[0], g[1], g[2]})))
app._handle(Msg("observed", payload=("observe", {g[3], g[4], g[5]})))
assert sorted(app.decks.decks[app.decks.selected].observed) == sorted(g), app.decks.decks[app.decks.selected].observed
app._handle(Msg("observed", payload=("observe", {g[3], g[4], g[0]})))  # 관측 쪽만 바꿔 고름
assert sorted(app.decks.decks[app.decks.selected].observed) == sorted([g[0], g[1], g[2], g[3], g[4]])
print("OBS OK")
