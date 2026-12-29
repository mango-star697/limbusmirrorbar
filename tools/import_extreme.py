"""나무위키 '익스트림 테마팩' 기프트 문서 원문 -> geodeonbar/extremedata.py (등급 · 강화 여부 · 효과 · 얻는 팩 · 전용 키워드).
사용: python tools/import_extreme.py <문서 원문.txt>"""
from __future__ import annotations

import pprint
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from import_basic_kw import clean  # noqa: E402


def parse(text: str) -> dict:
    out: dict = {}
    for b in re.split(r"\n(?=\[anchor\()", text):
        m = re.match(r"\[anchor\(([^)]*)\)\]", b)
        if not m:
            continue
        name = m.group(1).strip()
        g = re.search(r"\|\| '''등급''' \|\|(\d+) \|\|", b)
        e = re.search(r"\|\| '''강화 여부''' \|\|([^|]*)\|\|", b)
        f = re.search(r"\|\| '''효과''' \|\|(.*?)\|\| '''언어별 표기'''", b, re.S)
        if not (g and f):
            print("건너뜀", name, file=sys.stderr)
            continue
        raw = re.sub(r"^<keepall>", "", f.group(1).strip()).rstrip().removesuffix("||").rstrip()
        lines = [x.rstrip() for x in clean(raw).split("\n")]
        while lines and not lines[0].strip():
            lines.pop(0)
        effect = "\n".join(x.strip() for x in lines if x.strip())
        pk = re.search(r"^'([^']+)' 팩 클리어\s*시 확정 획득", b, re.M)
        kw = []
        for km in re.finditer(r"^\|\|(?:<width=15%>)?\s*\[\[파일:[^\]]*\]\]\[br\]'''([^']+)'''\s*\|\|(.*?)\|\|\s*$", b, re.M):
            desc = clean(km.group(2)).strip()
            kw.append((km.group(1).strip(), "\n".join(x.strip() for x in desc.split("\n") if x.strip())))
        out[name] = {"grade": int(g.group(1)), "enh": e.group(1).strip() if e else "", "pack": pk.group(1) if pk else "", "effect": effect, "kw": kw}
    return out


def main() -> None:
    data = parse(Path(sys.argv[1]).read_text(encoding="utf-8"))
    dest = Path(__file__).resolve().parent.parent / "geodeonbar" / "extremedata.py"
    dest.write_text(
        '"""익스트림 테마팩 보스 처치로 확정 획득하는 기프트 정보: 등급 · 강화 가능 여부 · 효과 · 얻는 팩 · 전용 키워드. 나무위키 문서에서 옮겼다.\n'
        'tools/import_extreme.py 로 만든 파일이다. 효과 글은 위키 표기만 걷어 낸 원문 그대로다."""\n'
        "from __future__ import annotations\n\nfrom typing import Dict, Optional\n\n"
        f"EXTREME_GIFTS = {pprint.pformat(data, width=120, sort_dicts=False)}\n\n_BY_KEY: Optional[Dict[str, dict]] = None\n\n\n"
        "def _key(name: str) -> str:\n    return \"\".join(ch for ch in (name or \"\").lower() if ch not in \" \\t·.,:;：'\\\"!?()[]-\")\n\n\n"
        "def info(name: str) -> Optional[dict]:\n"
        '    """기프트 이름 -> {grade, enh, pack, effect, kw} (없으면 None)."""\n'
        "    global _BY_KEY\n    if _BY_KEY is None:\n        _BY_KEY = {_key(n): v for n, v in EXTREME_GIFTS.items()}\n"
        "    return _BY_KEY.get(_key(name))\n", encoding="utf-8")
    print(len(data), "개", dest)


if __name__ == "__main__":
    main()
