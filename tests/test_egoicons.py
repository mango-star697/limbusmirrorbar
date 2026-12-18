import hashlib
import json
from pathlib import Path

from geodeonbar import egoicons

ROOT = Path(__file__).resolve().parent.parent / "assets" / "ego_icons"


def test_index_files_exist_and_original_untouched():
    names = json.loads((ROOT / "index.json").read_text(encoding="utf-8"))["names"]
    assert len(names) == 434
    for rel in names.values():
        assert (ROOT / rel).is_file(), rel
    assert egoicons.load("지옥나비의 꿈").size == (256, 256)  # 원본 크기 그대로


def test_lookup_ignores_spacing_but_keeps_enhancement():
    assert egoicons.path_for("지옥나비의 꿈") == egoicons.path_for("지옥나비의꿈")
    assert egoicons.path_for("회중시계: 타입 L") is not None  # 파일명 콜론 치환(：)과 상관없이 찾는다
    assert egoicons.path_for("없는 기프트") is None


def test_general_gifts_prefer_wiki_icon_and_pack_gifts_untouched(tmp_path):
    from geodeonbar.repository import PackRepository

    r = PackRepository(Path(__file__).resolve().parent.parent / "LimbusOverlay")
    g = next(x for x in r.general if x.name == "지옥나비의 꿈")
    assert r.load_gift_icon(g).size == (256, 256)
    # 인식에 쓰는 팩 기프트 그림 목록은 이번 연결로 늘어나지 않는다
    assert all(x.icon for x in r._get_icon_vectors()[0])
