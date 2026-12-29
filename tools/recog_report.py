"""인식 성적표: tests/fixtures/recog/labels.json 의 정답 화면을 돌려 인식이 얼마나 맞는지 표로 보여 준다.

실행: python tools/recog_report.py [--full]
- 그림 겹쳐 보기: 정답 기프트의 점수와 기준(popupart.ART_MIN) 통과 여부. --full 이면 다른 모든 기프트 중 최고 점수도 잰다(느림).
- 이름 읽기: 이 컴퓨터에 윈도우 글자 인식이 있으면 분석기를 그대로 돌려 정답과 같은 기프트를 확정했는지 본다(없으면 건너뜀).
- 틀린 기프트를 확정했거나(오인식) 다른 기프트가 그림 기준을 넘으면 종료 코드 1.
화면을 늘리려면 정답 이름과 함께 labels.json 에 한 줄만 더하면 된다 (이미지는 tests/fixtures/recog/ 에)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402

from geodeonbar import popupart  # noqa: E402
from geodeonbar.analyzer import ScreenAnalyzer  # noqa: E402
from geodeonbar.repository import PackRepository  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "recog"


def load_cases():
    return json.loads((FIX / "labels.json").read_text(encoding="utf-8"))["cases"]


def gift_by_name(repo, name):
    g = repo.match_gift_from_ocr(name, general=True)
    return g if g is not None and g.name == name else None


def all_icons(repo):
    cands = [*repo.general, *repo.hidden]
    for p in repo.packs:
        cands.extend(p.gifts)
    seen = {}
    for g in cands:
        k = g.name.rstrip("+")
        if k not in seen:
            ic = repo.load_gift_icon(g)
            if ic is not None:
                seen[k] = (g, ic)
    return seen


def make_ocr():
    try:
        from geodeonbar.ocr import create_ocr

        return create_ocr()
    except Exception:  # noqa: BLE001
        return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true", help="다른 모든 기프트와도 견줘 최고 점수를 잰다")
    args = ap.parse_args(argv)
    repo = PackRepository(ROOT / "LimbusOverlay")
    icons = all_icons(repo) if args.full else {}
    ocr = make_ocr()
    rows, art_pass, name_ok, name_wrong, rivals = [], 0, 0, 0, 0
    for c in load_cases():
        frame = Image.open(FIX / c["file"]).convert("RGB")
        gift = gift_by_name(repo, c["acquire"])
        art = popupart.score(frame, popupart.art_rect(*frame.size), repo.load_gift_icon(gift)) if gift is not None else None
        ok = art is not None and art >= popupart.ART_MIN
        art_pass += ok
        worst = ""
        if args.full and gift is not None:
            box = popupart.art_rect(*frame.size)
            top = max(((popupart.score(frame, box, ic), g.name) for k, (g, ic) in icons.items() if k != gift.name.rstrip("+")), default=(0.0, ""))
            worst = f"{top[0]:.2f} {top[1]}"
            rivals += top[0] >= popupart.ART_MIN
        read = "-"
        if ocr is not None and gift is not None:
            an = ScreenAnalyzer(repo, ocr)
            r = an.analyze_frame(frame)
            got = r.newly_acquired | r.route_gifts
            if gift.id in got:
                name_ok += 1
                read = "맞음"
            elif got:
                name_wrong += 1
                read = "틀림"
            else:
                read = "못 정함"
        rows.append((c["file"], c["acquire"], "-" if art is None else f"{art:.2f}", "통과" if ok else "미달", worst or "-", read))
    w = max(len(r[1]) for r in rows)
    print(f"{'화면':<34}{'정답':<{w + 2}}{'그림':<7}{'기준':<6}{'다른 기프트 최고':<22}이름 읽기")
    for f, n, a, ok, worst, read in rows:
        print(f"{f:<34}{n:<{w + 2}}{a:<7}{ok:<6}{worst:<22}{read}")
    n = len(rows)
    print(f"\n그림 기준 통과 {art_pass}/{n} · 다른 기프트가 기준을 넘은 것 {rivals}" + (f" · 이름 읽기 맞음 {name_ok}/{n} 틀림 {name_wrong}" if ocr is not None else " · 이름 읽기: 글자 인식이 없어 건너뜀"))
    return 1 if (rivals or name_wrong) else 0


if __name__ == "__main__":
    raise SystemExit(main())
