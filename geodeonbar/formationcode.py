"""림버스 컴퍼니 '편성 코드' 읽기/쓰기 (게임의 편성 복사·붙여넣기 코드).

구조: 비트열 → 바이트(앞 비트부터) → base64 글자 → gzip → base64 = 코드 (항상 'H4sI' 로 시작).
비트열 = 머리 1비트 + 12칸 × 46비트. 칸마다 [인격 7][칸 종류 4][E.G.O 5개 × 7].
인격 번호 = 7비트 값 (0이면 비어 있음). 인격 ID = 10000 + 칸(1~12)×100 + 값, E.G.O ID = 20000 + 칸×100 + 값.
(해석 출처: R894/LimbusTeamCodes, 실제 코드 3개로 확인.)
"""
from __future__ import annotations

import base64
import binascii
import re
import zlib
from dataclasses import dataclass, field
from typing import List

from . import identityids

SLOTS = 12
EGOS = 5
SLOT_BITS = 7 + 4 + EGOS * 7  # 46
TOTAL_BITS = 1 + SLOTS * SLOT_BITS  # 553
_GZIP_HEAD = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\x0a"  # 게임이 만드는 코드와 같은 머리
_CODE_RE = re.compile(r"[A-Za-z0-9+/]+={0,2}")


class FormationError(ValueError):
    """코드를 읽을 수 없을 때. 메시지는 그대로 사용자에게 보여줄 수 있다."""


@dataclass
class Slot:
    identity: int = 0  # 7비트 값 (0 = 비어 있음)
    kind: int = 0  # 4비트 칸 종류 (편성 순서로 보임. 그대로 보관만 한다)
    egos: List[int] = field(default_factory=lambda: [0] * EGOS)


@dataclass
class Formation:
    header: int = 0
    slots: List[Slot] = field(default_factory=lambda: [Slot() for _ in range(SLOTS)])


def clean(raw: str) -> str:
    """붙여넣은 글자에서 코드만 남긴다 (공백·줄바꿈 제거)."""
    return "".join((raw or "").split())


def decode(raw: str) -> Formation:
    code = clean(raw)
    if not code.startswith("H4sI") or not _CODE_RE.fullmatch(code) or len(code) > 2000:
        raise FormationError("게임 편성 코드가 아니에요")
    try:
        inner = zlib.decompress(base64.b64decode(code, validate=True), 16 + zlib.MAX_WBITS)
        data = base64.b64decode(inner, validate=True)
    except (binascii.Error, zlib.error, ValueError):
        raise FormationError("코드가 깨졌거나 일부가 빠졌어요") from None
    if len(data) * 8 < TOTAL_BITS:
        raise FormationError("코드가 짧아요. 끝까지 복사했는지 확인해 주세요")
    bits = "".join(f"{b:08b}" for b in data)
    f = Formation(header=int(bits[0]))
    p = 1
    for i in range(SLOTS):
        v = bits[p:p + SLOT_BITS]
        p += SLOT_BITS
        f.slots[i] = Slot(int(v[:7], 2), int(v[7:11], 2), [int(v[11 + 7 * k:18 + 7 * k], 2) for k in range(EGOS)])
    return f


def encode(f: Formation) -> str:
    bits = [str(f.header & 1)]
    for s in f.slots:
        bits.append(f"{s.identity & 127:07b}{s.kind & 15:04b}" + "".join(f"{e & 127:07b}" for e in (list(s.egos) + [0] * EGOS)[:EGOS]))
    b = "".join(bits)
    b += "0" * (-len(b) % 8)
    data = bytes(int(b[i:i + 8], 2) for i in range(0, len(b), 8))
    inner = base64.b64encode(data)
    co = zlib.compressobj(9, zlib.DEFLATED, -15)
    body = co.compress(inner) + co.flush()
    tail = (zlib.crc32(inner) & 0xFFFFFFFF).to_bytes(4, "little") + (len(inner) & 0xFFFFFFFF).to_bytes(4, "little")
    return base64.b64encode(_GZIP_HEAD + body + tail).decode("ascii")


def identity_id(slot: int, value: int) -> int:
    """slot 은 0~11. 값이 0이면 0."""
    return 10000 + (slot + 1) * 100 + value if value else 0


def identity_title(slot: int, value: int) -> str:
    """게임 데이터 기준 이름. 번호표에 없으면 '인격 #번호'."""
    if not value:
        return ""
    return identityids.TABLE.get(slot + 1, {}).get(value) or f"인격 #{value}"


def _norm(text: str) -> str:
    return re.sub(r"[\W_]+", "", text or "").lower()  # 괄호·점·콜론 같은 글자 차이는 무시


def names(f: Formation) -> List[str]:
    """12칸의 인격 이름. 사용자가 쓰는 이름 목록(identitynames)과 맞는 게 있으면 그 이름으로 보여준다."""
    from . import identitynames as IN

    out = []
    for i, s in enumerate(f.slots):
        t = identity_title(i, s.identity)
        if t:
            nt = _norm(t)
            for cand in IN.options(i):
                if _norm(cand) == nt:
                    t = cand
                    break
        out.append(t)
    return out


def from_names(party_names: List[str]) -> "Formation | None":
    """편성 화면에서 읽은 12칸 이름으로 코드를 만든다 (E.G.O 는 비움). 모르는 이름이 있으면 None."""
    if len(party_names) != SLOTS:
        return None
    f = Formation()
    for i, name in enumerate(party_names):
        n = _norm(name)
        if not n:
            return None
        hit = 0
        for v, t in identityids.TABLE.get(i + 1, {}).items():
            if _norm(t) == n:
                hit = v
                break
        if not hit:
            return None
        f.slots[i].identity = hit
    return f
