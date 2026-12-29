"""수감자별 스킬 목표: 모바일(v1.2.0) 공유 코드와 같은 값을 읽고 쓰는지, 덱 저장, 상점 오버레이 그림, 워커 신호."""
import pathlib
import queue
import tempfile

import pytest

from geodeonbar import decks as D
from geodeonbar import sharecode as sc
from geodeonbar import skilltargets as ST
from geodeonbar.repository import PackRepository

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = PackRepository(ROOT / "LimbusOverlay")
# 안드로이드 저장소 ShareCodecTest 의 실제 코드 (v1: 팩 5개·스킬 없음, v3: 15팩 루트 + 스킬)
V1 = "GDB3:Ag3qsIDsoLjsmKgg642xBQAABQARACoAdwDGCA"
V3 = ("GDB3:DhfqsbDrr7jsp5Eg7Lac7ZiIIOujqO2KuA8AEd1EAyI9zjV2CSOUwpukDRSkexAlHSYVixM2q8nN-3PdFhc9FBkoAcozkxw5vUJwvEuwHxqbbyIraSQMISU8NklnOK-"
      "MKB29Qisu9wkKTX0PA6pG4UjLRgrDALVAAAAKTVA")


def test_combos_match_mobile():
    assert len(ST.COMBOS) == 28 and ST.COMBOS[0] == (0, 0, 6) and ST.COMBOS.index((3, 2, 1)) + 1 == 21
    assert all(sum(c) == 6 for c in ST.COMBOS)
    assert ST.valid((3, 2, 1)) and ST.valid((0, 0, 6)) and not ST.valid((3, 2, 0)) and not ST.valid((7, 0, -1)) and not ST.valid((3, 2))


def test_clean_keeps_zero_goals_and_unset_apart():
    out = ST.clean([(0, 0, 6), None, [3, 2, 1], (9, 9, 9)])
    assert len(out) == 12 and out[0] == (0, 0, 6) and out[1] is None and out[2] == (3, 2, 1) and out[3] is None
    assert ST.clean([]) == [] and ST.clean([None] * 12) == [] and ST.clean(None) == []


def test_mobile_vector_without_skills_reencodes_byte_exact():
    pl = sc.decode(V1, REPO)
    assert pl.name == "가져온 덱" and len(pl.packs) == 5 and pl.skills == []
    assert sc.encode_gdb3(pl, REPO) == V1


def test_mobile_vector_with_skills():
    pl = sc.decode(V3, REPO)
    assert pl.name == "거미집 출혈 루트" and len(pl.packs) == 15
    s = pl.skills
    assert s[0] == (3, 2, 1) and s[1] == (2, 2, 2) and s[2] == (4, 1, 1) and s[3] is None and s[11] == (1, 2, 3)  # 안드로이드 테스트의 기대값
    again = sc.decode(sc.encode_gdb3(pl, REPO), REPO)
    assert again.skills == s and [p.id for p in again.packs] == [p.id for p in pl.packs]


def test_deck_roundtrip_keeps_sinners_and_goals(tmp_path):
    st = D.DeckStore(tmp_path / "d.json")
    i = st.add("덱")
    st.decks[i].packs = [D.ref_of(p) for p in REPO.packs[:4]]
    goals = [None] * 12
    goals[0], goals[4], goals[11] = (3, 2, 1), (0, 0, 6), (6, 0, 0)
    st.set_skills(i, goals)
    code = st.export_code(i, REPO)
    assert code.startswith("GDB3:")
    j = st.import_code(code, REPO)
    assert st.skills(j) == st.skills(i) and st.skills(j)[4] == (0, 0, 6) and st.skills(j)[1] is None
    assert st.export_code(j, REPO) == code  # 불러왔다 다시 내보내도 같다
    assert D.DeckStore(tmp_path / "d.json").skills(j)[11] == (6, 0, 0)  # 저장 파일로도 유지


def test_old_deck_file_opens_with_no_goals(tmp_path):
    (tmp_path / "d.json").write_text('{"v":1,"selected":0,"decks":[{"n":"옛 덱","p":[]}]}', encoding="utf-8")
    st = D.DeckStore(tmp_path / "d.json")
    assert st.skills(0) == [] and st.reco_skills() == []
    st.decks[0].packs = [D.ref_of(p) for p in REPO.packs[:3]]
    assert not st.export_code(0, REPO).startswith("GDB3:")  # 목표가 없으면 예전 짧은 코드 그대로


def test_set_skills_drops_invalid_rows(tmp_path):
    st = D.DeckStore(tmp_path / "d.json")
    i = st.add("덱")
    st.set_skills(i, [(3, 2, 0)] + [None] * 11)
    assert st.skills(i) == []


def test_render_marks_only_chosen_sinners_below_portraits():
    import numpy as np

    from geodeonbar.overlay_render import KEY, render_skill_targets, shop_slot_rects

    size = (1444, 851)
    skills = [None] * 12
    skills[2], skills[7] = (4, 1, 1), (0, 0, 6)
    img = render_skill_targets(size, skills)
    assert img.size == size
    rects = shop_slot_rects(size)
    assert all(r[1] >= round(851 * 0.944) for r in rects)  # 초상화(아래 끝 0.944) 아래

    def drawn(r):
        return bool((np.array(img.crop(r)) != np.array(KEY)).any())

    assert [k for k, r in enumerate(rects) if drawn(r)] == [2, 7]
    assert not drawn((0, 0, size[0], rects[0][1] - 1))  # 위쪽(클릭 영역)은 비어 있다


def test_worker_posts_shop_enter_and_leave_with_hysteresis():
    from geodeonbar.worker import Worker

    w = Worker.__new__(Worker)
    w.out_q = queue.Queue()
    geo = (0, 0, 1280, 720)
    w._post_shop(True, geo)
    w._post_shop(True, geo)  # 같은 상태·같은 위치면 다시 알리지 않는다
    msgs = [w.out_q.get_nowait() for _ in range(w.out_q.qsize())]
    assert [(m.kind, m.payload) for m in msgs] == [("shop", True)] and msgs[0].geometry == geo
    w._post_shop(False, geo)  # 한 번 못 읽은 건 거두지 않는다
    assert w.out_q.empty()
    w._post_shop(True, geo)
    w._post_shop(False, geo)
    w._post_shop(False, geo)  # 두 번 이어지면 거둔다
    m = w.out_q.get_nowait()
    assert (m.kind, m.payload) == ("shop", False) and w.out_q.empty()
    w._post_shop(True, geo)
    w.out_q.get_nowait()
    w._clear_shop()  # 게임 창이 사라졌을 때
    assert w.out_q.get_nowait().payload is False
