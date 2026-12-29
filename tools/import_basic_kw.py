"""나무위키 '기본 7키워드 기프트' 문서 원문 -> geodeonbar/basickwdata.py (키워드 · 등급 · 강화 여부 · 효과만).
사용: python tools/import_basic_kw.py <문서 원문.txt>"""
from __future__ import annotations

import pprint
import re
import sys
from pathlib import Path

KEYWORDS = ("화상", "출혈", "진동", "파열", "침잠", "호흡", "충전")


def clean(s: str) -> str:
    """위키 문법을 걷어 내고 글만 남긴다 (글 내용은 바꾸지 않는다)."""
    s = re.sub(r"\[\*[^\]]*\]", "", s)  # 각주
    s = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", s)  # 링크 -> 보이는 글
    s = re.sub(r"\[br\]", "\n", s)
    for _ in range(6):  # {{{#색 글}}}, {{{+2 글}}}, {{{-1 글}}} 겹쳐 있어도 안쪽부터
        s = re.sub(r"\{\{\{(?:#[0-9A-Za-z]+|[+-]\d)\s+([^{}]*)\}\}\}", r"\1", s)
    s = s.replace("'''", "").replace("''", "")
    return s


def parse(text: str) -> dict:
    out: dict = {}
    sec = ""
    blocks = re.split(r"\n(?=\[anchor\()", text)
    for b in blocks:
        h = re.search(r"^=== (\S+) ===$", b, re.M)
        m = re.match(r"\[anchor\(([^)]*)\)\]", b)
        if not m:
            if h:
                sec = h.group(1)
            continue
        if h:  # 다음 구역 제목은 이 블록 끝에 붙어 있다: 이 기프트는 지금 구역, 다음 블록부터 새 구역
            b, nxt = b[:h.start()], h.group(1)
        else:
            nxt = sec
        name = m.group(1).strip()
        g = re.search(r"\|\| '''등급''' \|\|(\d+) \|\|", b)
        e = re.search(r"\|\| '''강화 여부''' \|\|([^|]*)\|\|", b)
        f = re.search(r"\|\| '''효과''' \|\|(.*?)\|\| '''언어별 표기'''", b, re.S)
        if not (g and f):
            print("건너뜀", name, file=sys.stderr)
            sec = nxt
            continue
        raw = f.group(1)
        raw = re.sub(r"^<keepall>", "", raw.strip())
        raw = raw.rstrip().removesuffix("||").rstrip()
        lines = []
        for ln in raw.split("\n"):
            mm = re.match(r"\s*\*\s*(.*)$", ln)
            if mm and not ln.strip().startswith("* ["):
                body = mm.group(1)
                # 단계 표시: '''기본 효과''' / {{{+2 '''+'''}}} / ++ 뒤에 [br] 로 본문이 이어진다
                sm = re.match(r"(?:'''기본 효과'''|\{\{\{\+2 '''(\+{1,3})'''\}\}\})(?:\[br\])?(.*)$", body)
                if sm:
                    lines.append("* 기본 효과" if sm.group(1) is None else "* " + sm.group(1))
                    rest = clean(sm.group(2)).strip()
                    if rest:
                        lines.extend(x.strip() for x in rest.split("\n") if x.strip())
                    continue
            c = clean(ln).strip()
            if c:
                lines.extend(x.strip() for x in c.split("\n") if x.strip())
        out[name] = {"sec": sec, "grade": int(g.group(1)), "enh": (e.group(1).strip() if e else ""), "effect": "\n".join(lines)}
        sec = nxt
    return out


FIXES = {"억류된 찬송": {"enh": "가능"}}  # 문서 원문의 오기 (단계가 +/++ 까지 있는데 '불가'로 적혀 있다)


def main() -> None:
    data = parse(Path(sys.argv[1]).read_text(encoding="utf-8"))
    for n, fix in FIXES.items():
        data[n].update(fix)
    dest = Path(__file__).resolve().parent.parent / "geodeonbar" / "basickwdata.py"
    body = pprint.pformat(data, width=120, sort_dicts=False)
    dest.write_text(
        '"""기본 7키워드 기프트(화상 · 출혈 · 진동 · 파열 · 침잠 · 호흡 · 충전) 정보: 키워드 · 등급 · 강화 가능 여부 · 효과. 나무위키 \'기본 7키워드 기프트\' 문서에서 옮겼다.\n'
        "tools/import_basic_kw.py 로 만든 파일이다. 효과 글은 위키 표기만 걷어 낸 원문 그대로다.\"\"\"\n"
        "from __future__ import annotations\n\nfrom typing import Dict, Optional\n\n"
        f"BASIC_GIFTS = {body}\n\n_BY_KEY: Optional[Dict[str, dict]] = None\n\n\n"
        "def _key(name: str) -> str:\n    return \"\".join(ch for ch in (name or \"\").lower() if ch not in \" \\t·.,:;：'\\\"!?()[]-\")\n\n\n"
        "def info(name: str) -> Optional[dict]:\n"
        '    """기프트 이름 -> {sec, grade, enh, effect} (없으면 None). 강화형(+)은 기본형 것을 쓴다."""\n'
        "    global _BY_KEY\n    if _BY_KEY is None:\n        _BY_KEY = {_key(n): v for n, v in BASIC_GIFTS.items()}\n"
        "    return _BY_KEY.get(_key(name.rstrip(\"+\")))\n",
        encoding="utf-8")
    print(len(data), "개", dest)


if __name__ == "__main__":
    main()
