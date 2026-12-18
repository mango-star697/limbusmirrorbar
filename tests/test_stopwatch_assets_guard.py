from geodeonbar.startscreen import StartScreenDetector


def test_start_threshold_rejects_loading_screen():
    # 로딩 화면(전투 팁)이 0.86 까지 나와서 편성 화면으로 오인식된 적이 있다 -> 기준은 그보다 충분히 높게
    assert StartScreenDetector().threshold >= 0.92
