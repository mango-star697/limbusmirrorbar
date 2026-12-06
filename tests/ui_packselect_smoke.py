"""팩 선택 화면 추천 테두리: 메시지를 받으면 추천 카드에만 테두리 창이 뜨고, 화면이 끝나면 사라진다."""
import sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from geodeonbar.repository import PackRepository
from geodeonbar.settings import Settings
from geodeonbar.sharecode import PackList, PackRef
from geodeonbar.ui import App
from geodeonbar.worker import Msg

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
a, b = repo.packs[0], repo.packs[1]
app.decks.decks.append(PackList("추천", [PackRef(a.pack_id, a.pack_name)]))
geo = (100, 50, 1333, 772)
entries = [((129, 205, 322, 556), b.pack_id), ((350, 205, 543, 556), a.pack_id), ((570, 205, 763, 556), None)]

app._handle(Msg("pack_select", payload=(1, entries), geometry=geo))
assert not app.reco_marks.visible, "추천 덱이 없으면 아무것도 안 뜸"
app.decks.set_reco(0)
app._handle(Msg("pack_select", payload=(1, entries), geometry=geo))
app.root.update()
assert app.reco_marks.visible and app.reco_marks.rect[:2] == (100, 50), app.reco_marks.rect
app._handle(Msg("pack_select", payload=(2, entries), geometry=geo))  # 2층이면 1층 칸 팩은 추천 아님
assert not app.reco_marks.visible
app._handle(Msg("pack_select", payload=(1, entries), geometry=geo))
assert app.reco_marks.visible
# 게임 창을 내리면 바로 숨고, 다시 올리면 돌아온다 / 창을 옮기면 같이 따라간다
app._follow_marks(None, False)
assert not app.reco_marks.visible
app._follow_marks(geo, True)
app.root.update()
assert app.reco_marks.visible and app.reco_marks.rect[:2] == (100, 50)
geo2 = (300, 80, 1333, 772)
app._follow_marks(geo2, True)
app.root.update()
assert app.reco_marks.rect[:2] == (300, 80), app.reco_marks.rect
app._handle(Msg("pack_select", payload=None))
assert not app.reco_marks.visible
app._follow_marks(geo2, True)  # 선택 화면이 끝난 뒤에는 되살아나지 않는다
assert not app.reco_marks.visible
print("pack select ui ok")
app.root.destroy()
