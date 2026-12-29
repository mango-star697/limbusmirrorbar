from geodeonbar import jeongga as J


def test_required_and_shortfall():
    assert J.required_fragments("3성 인격") == 400 and J.required_fragments("2성 인격") == 150 and J.required_fragments("E.G.O") == 400
    assert J.shortfall("2성 인격", 100) == 50 and J.shortfall("2성 인격", 999) == 0
    assert J.min_boxes(100) == 34


def test_verification_example():
    assert J.add_exp(484, 9, 225) == (507, 4)
    assert (507 - 484) * J.boxes_per_level(True) == 69
    assert J.boxes_per_level(False) == 1


def test_schedules():
    it = J.run_exps("하드 나눠서", 3)
    assert [next(it) for _ in range(5)] == [75, 80, 95, 30, 30]
    it = J.run_exps("하드 몰아서", 3)
    assert [next(it) for _ in range(3)] == [225, 30, 30]
    it = J.run_exps("노멀", 2)
    assert [next(it) for _ in range(4)] == [45, 45, 30, 30]
    assert J.hard_all_at_once_ok(3) and not J.hard_all_at_once_ok(2)


def test_runs_for_levels():
    assert J.runs_for_levels(0, 9, "노멀", 0) == 0
    assert J.runs_for_levels(1, 9, "노멀", 0) == 1  # 1경험치만 더 필요
    assert J.runs_for_levels(23, 9, "하드 몰아서", 3) == 1  # 225 로 23레벨(221 필요)
    assert J.runs_for_levels(3, 0, "노멀", 0) == 1  # 30 = 3레벨


def test_status_by_boxes_example():
    # 100개 부족: 50상자 → 평균 가정 달성 예상, 100상자 → 확정
    assert J.plan("3성 인격", 300, 50, 1, 0, True, "노멀", 0).status == "expected"
    assert J.plan("3성 인격", 300, 50, 1, 0, True, "노멀", 0).headline == "보유 상자 개봉 시 달성 예상"
    assert J.plan("3성 인격", 300, 100, 1, 0, True, "노멀", 0).headline == "보유 상자로 확정 가능"
    assert J.plan("3성 인격", 400, 0, 1, 0, True, "노멀", 0).headline == "지금 정가 가능"


def test_more_runs_are_labeled_expected():
    p = J.plan("3성 인격", 300, 0, 484, 9, True, "하드 몰아서", 3)
    assert p.status == "more" and "예상" in p.headline and p.runs_expected is not None
    assert p.runs_confirmed >= p.runs_expected
    assert any("평균 2개 가정" in ln for ln in p.lines)
    assert not any(" · " in ln for ln in p.lines + [p.headline])


def test_multi_targets_share_sinner_fragments():
    r = J.multi_shortfall([("이상", "3성 인격"), ("이상", "2성 인격"), ("파우스트", "E.G.O")], {"이상": 500, "파우스트": 0})
    assert r == {"이상": (550, 500, 50), "파우스트": (400, 0, 400)}
    assert J.plan_shortfall(450, 450, 1, 0, True, "노멀", 0).headline == "보유 상자로 확정 가능"


def test_box_counts_min_avg_confirmed():
    assert J.box_counts(1050, 0) == ((350, 525, 1050), (350, 525, 1050))
    assert J.box_counts(100, 50) == ((34, 50, 100), (0, 0, 50))
    p = J.plan_shortfall(100, 50, 1, 0, True, "노멀", 0)
    assert p.status == "expected" and p.extra_boxes == (0, 0, 50)
