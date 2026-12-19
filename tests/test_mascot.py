"""헤더 단테 상반신: 몸은 모든 장에서 똑같고(어깨 안 들썩), 불꽃만 장마다 다르며, 불꽃 끝이 가장자리에 닿아 잘리지 않는다."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from geodeonbar import mascot  # noqa: E402


def test_body_is_identical_and_only_flame_changes():
    fr = mascot.bust_frames()
    assert len(fr) == mascot.FRAMES and len({f.size for f in fr}) == 1
    a = [np.asarray(f).astype(int) for f in fr]
    top = mascot.PAD_TOP + mascot.FLAME_ROWS
    for x in a[1:]:
        assert (np.abs(x[top:] - a[0][top:]).sum() == 0), "어깨·몸이 장마다 달라서 들썩인다"
    assert any(np.abs(x[:top] - a[0][:top]).sum() > 0 for x in a[1:]), "불꽃이 움직이지 않는다"


def test_flame_tips_are_not_clipped():
    for f in mascot.bust_frames():
        alpha = np.asarray(f)[..., 3]
        assert alpha[0].max() == 0 and alpha[:, 0].max() == 0 and alpha[:, -1].max() == 0, "불꽃 끝이 가장자리에 닿아 잘린다"
        rows = np.where(alpha.max(axis=1) > 10)[0]
        assert rows.min() >= 1


def test_run_frames_file_is_gone():
    assert not (ROOT / "assets" / "dante_run.png").exists()
