import json
import zipfile
from pathlib import Path

from geodeonbar import egoicons

ZIP = Path(__file__).resolve().parent.parent / "assets" / "ego_icons" / "ego_icons.pack"


def test_zip_index_and_images():
    with zipfile.ZipFile(ZIP) as z:
        names = json.loads(z.read("index.json"))["names"]
        members = set(z.namelist())
    assert len(names) == 444  # 이름은 444개 (히든 기프트 4종 포함)
    assert len(members) - 1 == 269  # 같은 그림은 한 번만 들어 있다
    assert set(names.values()) <= members
    assert egoicons.load("지옥나비의 꿈").size == (256, 256)  # 원본 크기 그대로


def test_lookup_ignores_spacing_but_keeps_enhancement():
    assert egoicons.has("지옥나비의 꿈") and egoicons.has("지옥나비의꿈")
    assert egoicons.has("회중시계: 타입 L")  # 콜론 모양과 상관없이 찾는다
    assert egoicons.has("앙갚음 장부 : 번외")
    assert not egoicons.has("없는 기프트")
    assert egoicons.load("없는 기프트") is None


def test_general_gifts_prefer_wiki_icon_and_pack_gifts_untouched():
    from geodeonbar.repository import PackRepository

    r = PackRepository(Path(__file__).resolve().parent.parent / "LimbusOverlay")
    g = next(x for x in r.general if x.name == "지옥나비의 꿈")
    assert r.load_gift_icon(g).size == (256, 256)
    # 인식에 쓰는 팩 기프트 그림 목록은 이번 연결로 늘어나지 않는다
    assert all(x.icon for x in r._get_icon_vectors()[0])
