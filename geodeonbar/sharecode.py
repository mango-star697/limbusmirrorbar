"""팩 리스트 공유 코드 (GDB1). 명세: sharecode_spec/SPEC.md

코드 = "GDB1:" + base64url( zlib(JSON) || CRC32(zlib 스트림, 4바이트 big-endian) )  (패딩 없음)
JSON = {"v":1,"n":"덱 이름","p":[{"i":"pack_xxxxxxxx","t":"팩 이름"}, ...]}

낯선 사람이 준 코드를 읽는 코드이므로 모든 입력을 엄격히 검증한다 (크기 상한, 항목 형식, 압축 폭탄 방지).
"""
from __future__ import annotations

import base64
import json
import re
import struct
import zlib
from dataclasses import dataclass, field
from typing import Any, List, Optional, Tuple

from . import packregistry, skilltargets

PREFIX = "GDB1"
MAX_CODE_CHARS = 6000
MAX_JSON_BYTES = 32 * 1024
MAX_LIST_NAME = 30
MAX_PACK_NAME = 40
MAX_PACKS = 100
_ID_RE = re.compile(r"[A-Za-z0-9_]{1,40}")
_B64URL_RE = re.compile(r"[A-Za-z0-9_-]+")
_INVISIBLE = dict.fromkeys(map(ord, "​‌‍⁠﻿"), None)


class ShareCodeError(ValueError):
    """kind: NOT_A_CODE | UNSUPPORTED_VERSION | CORRUPTED | TOO_LARGE | INVALID_CONTENT"""

    def __init__(self, kind: str, message: str = ""):
        super().__init__(message or kind)
        self.kind = kind


@dataclass(frozen=True)
class PackRef:
    id: str
    name: str = ""


@dataclass
class PackList:
    name: str
    packs: List[PackRef] = field(default_factory=list)
    observed: List[str] = field(default_factory=list)  # 덱 메모에만 붙는 관측한 E.G.O 기프트 id (공유 코드에는 아직 안 실림)
    formation: str = ""  # 게임 편성 코드(인격 구성). 덱 메모에만 보관하고 그대로 복사해 준다
    skills: List[Any] = field(default_factory=list)  # 수감자별 (1,2,3)스킬 목표 개수 12칸(안 정하면 None) 또는 빈 리스트. 모바일 GDB3 와 같은 값


# ---------------------------------------------------------------- 검증
def _has_control(s: str) -> bool:
    return any(ord(c) < 0x20 or 0x7F <= ord(c) <= 0x9F for c in s)


def validate(pl: PackList) -> PackList:
    name = pl.name.strip()
    if not (1 <= len(name) <= MAX_LIST_NAME) or _has_control(name):
        raise ShareCodeError("INVALID_CONTENT", "리스트 이름이 올바르지 않습니다.")
    if not (1 <= len(pl.packs) <= MAX_PACKS):
        raise ShareCodeError("INVALID_CONTENT", "팩 개수가 올바르지 않습니다.")
    seen, packs = set(), []
    for p in pl.packs:
        t = p.name.strip()
        if not _ID_RE.fullmatch(p.id) or len(t) > MAX_PACK_NAME or _has_control(t):
            raise ShareCodeError("INVALID_CONTENT", "팩 항목이 올바르지 않습니다.")
        if p.id in seen:  # 중복은 첫 항목만 유지
            continue
        seen.add(p.id)
        packs.append(PackRef(p.id, t))
    return PackList(name, packs, skills=list(pl.skills))


# ---------------------------------------------------------------- 인코딩
def _wrap(raw_json: bytes) -> str:
    z = zlib.compress(raw_json, 9)
    body = z + struct.pack(">I", zlib.crc32(z) & 0xFFFFFFFF)
    return f"{PREFIX}:" + base64.urlsafe_b64encode(body).decode("ascii").rstrip("=")


def encode(pl: PackList) -> str:
    pl = validate(pl)
    obj = {"v": 1, "n": pl.name, "p": [{"i": p.id, "t": p.name} for p in pl.packs]}
    return _wrap(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


# ---------------------------------------------------------------- 디코딩
COMPACT_PREFIX = "GDB2"  # 짧은 코드. 팩을 고정 번호표(packregistry)의 번호로 적는다
LEGACY_COMPACT_PREFIX = "GDS"  # 0.1.35~0.1.39 가 만든 코드. 구조는 GDB2 와 같고 검사 1바이트만 CRC32 하위 1바이트다
# 안드로이드판이 GDB2 를 읽게 되기 전까지는 짧은 코드를 GDS 로 만든다 (옛 안드로이드판도 읽는다). 읽게 되면 False 로 되돌린다.
EMIT_LEGACY_GDS = True
GDS_MAX_INDEX = 127  # GDS 는 팩 번호를 1바이트로만 적는다
COMPACT_TARGET = 50  # 공유 코드가 이 글자 수 안쪽이면 좋다 (넘으면 이름을 빼서라도 줄여 본다)
DEFAULT_COMPACT_NAME = "가져온 덱"


def _crc8(data: bytes) -> int:
    """CRC-8 (다항식 0x07, 초깃값 0). 다른 언어에서도 같게 구현할 수 있게 일부러 단순하게 둔다."""
    c = 0
    for b in data:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x07) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


def _put_index(out: bytearray, n: int) -> None:
    if n < 0x80:
        out.append(n)
    else:
        out.append(0x80 | (n & 0x7F))
        out.append(n >> 7)


def _check_byte(legacy: bool, data: bytes) -> int:
    return (zlib.crc32(data) & 0xFF) if legacy else _crc8(data)


def encode_compact(pl: PackList, repo=None, legacy: Optional[bool] = None) -> Optional[str]:
    """짧은 코드: "<접두사>:" + base64url( [이름 바이트 수][이름 utf-8][팩 번호...][검사 1바이트] )  (패딩 없음)

    번호는 packregistry 의 위치. 0~127 은 1바이트, 128~16383 은 2바이트(LEB128: 하위 7비트|0x80, 그다음 상위).
    접두사/검사: GDS = CRC32 하위 1바이트 (번호가 모두 127 이하일 때만), GDB2 = CRC-8.
    legacy=None 이면 EMIT_LEGACY_GDS 를 따르되 GDS 로 적을 수 없으면 GDB2 로 만든다.
    번호표에 없는 팩이 있으면 None (GDB1 로 대신 만든다).
    """
    pl = validate(pl)
    order = {pid: i for i, pid in enumerate(repo.registry if repo is not None else packregistry.BUILTIN)}
    nums = []
    for ref in pl.packs:
        if ref.id not in order:
            return None
        nums.append(order[ref.id])
    use_gds = (EMIT_LEGACY_GDS if legacy is None else legacy) and max(nums) <= GDS_MAX_INDEX
    prefix = LEGACY_COMPACT_PREFIX if use_gds else COMPACT_PREFIX

    def build(name: str) -> str:
        nb = name.encode("utf-8")
        body = bytearray([len(nb)]) + nb
        for n in nums:
            _put_index(body, n)
        body.append(_check_byte(use_gds, bytes(body)))
        return f"{prefix}:" + base64.urlsafe_b64encode(bytes(body)).decode("ascii").rstrip("=")

    code = build(pl.name)
    if len(code) > COMPACT_TARGET and pl.name != DEFAULT_COMPACT_NAME:
        shorter = build("")  # 이름이 길어서 넘으면 이름을 뺀다 (가져오는 쪽에서 기본 이름을 붙인다)
        if len(shorter) < len(code):
            return shorter
    return code


def _decode_compact(body: str, repo, legacy: bool = False) -> PackList:
    registry = repo.registry if repo is not None else packregistry.BUILTIN
    if not _B64URL_RE.fullmatch(body):
        raise ShareCodeError("CORRUPTED", "코드에 올바르지 않은 문자가 있습니다.")
    try:
        data = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
    except ValueError as e:
        raise ShareCodeError("CORRUPTED", "코드를 해석하지 못했습니다.") from e
    if len(data) < 3:
        raise ShareCodeError("CORRUPTED", "코드가 너무 짧습니다.")
    main, check = data[:-1], data[-1]
    if _check_byte(legacy, main) != check:
        raise ShareCodeError("CORRUPTED", "코드가 깨졌거나 일부가 빠졌습니다.")
    nlen = main[0]
    if 1 + nlen > len(main):
        raise ShareCodeError("CORRUPTED", "코드가 깨졌습니다.")
    try:
        name = main[1:1 + nlen].decode("utf-8")
    except UnicodeDecodeError as e:
        raise ShareCodeError("CORRUPTED", "코드가 깨졌습니다.") from e
    rest = main[1 + nlen:]
    nums, i = [], 0
    while i < len(rest):
        n = rest[i]
        i += 1
        if n & 0x80:
            if i >= len(rest) or rest[i] == 0 or rest[i] & 0x80:
                raise ShareCodeError("CORRUPTED", "코드가 깨졌습니다.")
            n = (n & 0x7F) | (rest[i] << 7)
            i += 1
        nums.append(n)
    packs: List[PackRef] = []
    for n in nums:
        if n >= len(registry):
            raise ShareCodeError("UNSUPPORTED_VERSION", "내 앱보다 새로운 팩이 들어 있는 코드예요. 앱을 업데이트해 주세요.")
        pid = registry[n]
        pk = repo.get_pack_by_id(pid) if repo is not None else None
        packs.append(PackRef(pid, pk.pack_name if pk else ""))
    return validate(PackList(name.strip() or DEFAULT_COMPACT_NAME, packs))


# ---------------------------------------------------------------- GDB3 (안드로이드판) — 읽기만 지원
def _crc16_ccitt_false(data: bytes) -> int:
    """CRC-16/CCITT-FALSE: 다항식 0x1021, 초깃값 0xFFFF, 반전 없음. '123456789' -> 0x29B1"""
    c = 0xFFFF
    for b in data:
        c ^= b << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
    return c


def _get_uleb(data: bytes, i: int) -> Tuple[int, int]:
    n, shift = 0, 0
    while True:
        if i >= len(data) or shift > 28:
            raise ShareCodeError("CORRUPTED", "코드가 깨졌습니다.")
        b = data[i]
        i += 1
        n |= (b & 0x7F) << shift
        if not b & 0x80:
            return n, i
        shift += 7


def _decode_gdb3(body: str, repo) -> PackList:
    """GDB3: [플래그][이름 길이][이름][팩 개수][팩 항목 x P][관측][스킬] + CRC-16.
    덱 메모에는 이름과 팩 목록만 쓰므로 층/목표 기프트/관측/스킬은 길이만큼 건너뛴다. 명세: 안드로이드판 GDB3 제안서"""
    registry = repo.registry if repo is not None else packregistry.BUILTIN
    if not _B64URL_RE.fullmatch(body):
        raise ShareCodeError("CORRUPTED", "코드에 올바르지 않은 문자가 있습니다.")
    try:
        data = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
    except ValueError as e:
        raise ShareCodeError("CORRUPTED", "코드를 해석하지 못했습니다.") from e
    if len(data) < 6:
        raise ShareCodeError("CORRUPTED", "코드가 너무 짧습니다.")
    main, crc = data[:-2], int.from_bytes(data[-2:], "big")
    if _crc16_ccitt_false(main) != crc:
        raise ShareCodeError("CORRUPTED", "코드가 깨졌거나 일부가 빠졌습니다.")
    flags = main[0]
    if flags & 0xF0 or (flags & 0x03) == 3:
        raise ShareCodeError("UNSUPPORTED_VERSION", "더 새로운 버전의 코드예요. 앱을 업데이트해 주세요.")
    i = 1
    nlen = main[i]
    i += 1
    if nlen > 90 or i + nlen >= len(main):
        raise ShareCodeError("CORRUPTED", "코드가 깨졌습니다.")
    try:
        name = main[i:i + nlen].decode("utf-8")
    except UnicodeDecodeError as e:
        raise ShareCodeError("CORRUPTED", "코드가 깨졌습니다.") from e
    i += nlen
    count = main[i]
    i += 1
    if not 1 <= count <= MAX_PACKS:
        raise ShareCodeError("CORRUPTED", "코드가 깨졌습니다.")
    packs: List[PackRef] = []
    for _ in range(count):
        num, i = _get_uleb(main, i)
        if i >= len(main):
            raise ShareCodeError("CORRUPTED", "코드가 깨졌습니다.")
        targets = main[i] >> 4
        i += 1 + 2 * targets  # 층/목표 기프트는 건너뜀
        if i > len(main):
            raise ShareCodeError("CORRUPTED", "코드가 깨졌습니다.")
        if num >= len(registry):
            raise ShareCodeError("UNSUPPORTED_VERSION", "내 앱보다 새로운 팩이 들어 있는 코드예요. 앱을 업데이트해 주세요.")
        pid = registry[num]
        pk = repo.get_pack_by_id(pid) if repo is not None else None
        packs.append(PackRef(pid, pk.pack_name if pk else ""))
    if flags & 0x04:  # 관측 기프트
        if i >= len(main):
            raise ShareCodeError("CORRUPTED", "코드가 깨졌습니다.")
        k = main[i]
        i += 1
        for _ in range(k):
            _, i = _get_uleb(main, i)
    skills: list = []
    if flags & 0x08:  # 스킬 개수 8바이트: 수감자 12명 x 5비트 (조합 번호 + 1, 0 은 미설정)
        if i + 8 > len(main):
            raise ShareCodeError("CORRUPTED", "코드가 깨졌습니다.")
        bits = int.from_bytes(main[i:i + 8], "big")
        i += 8
        skills = skilltargets.clean([
            skilltargets.COMBOS[v - 1] if 1 <= v <= len(skilltargets.COMBOS) else None
            for v in (((bits >> (5 * (skilltargets.COUNT - 1 - k))) & 0x1F) for k in range(skilltargets.COUNT))
        ])
    if i != len(main):
        raise ShareCodeError("CORRUPTED", "코드가 깨졌습니다.")
    return validate(PackList(name.strip() or DEFAULT_COMPACT_NAME, packs, skills=skills))


def _put_uleb(out: bytearray, n: int) -> None:
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return


def encode_gdb3(pl: PackList, repo=None) -> Optional[str]:
    """모바일 GDB3 코드 (스킬 목표가 들어갈 수 있는 형식). 팩은 번호표 번호로, 층·목표 기프트·관측은 비워 둔다.
    번호표에 없는 팩이 있으면 None."""
    pl = validate(pl)
    order = {pid: i for i, pid in enumerate(repo.registry if repo is not None else packregistry.BUILTIN)}
    skills = skilltargets.clean(pl.skills)
    name = pl.name.encode("utf-8")
    if len(name) > 90 or len(pl.packs) > 255:
        return None
    body = bytearray([2 | (0x08 if skills else 0), len(name)])  # 낮은 2비트 2 = 15층까지
    body += name
    body.append(len(pl.packs))
    for ref in pl.packs:
        if ref.id not in order:
            return None
        _put_uleb(body, order[ref.id])
        body.append(0)  # 층 0, 목표 기프트 0개
    if skills:
        bits = 0
        for c in skills:
            bits = (bits << 5) | (skilltargets.COMBOS.index(c) + 1 if c is not None else 0)
        body += bits.to_bytes(8, "big")
    crc = _crc16_ccitt_false(bytes(body))
    return "GDB3:" + base64.urlsafe_b64encode(bytes(body) + crc.to_bytes(2, "big")).decode("ascii").rstrip("=")


def decode(raw: str, repo=None) -> PackList:
    code = "".join(raw.translate(_INVISIBLE).split())  # 공백/줄바꿈/보이지 않는 문자 제거 (메신저가 줄바꿈 넣는 경우)
    if len(code) > MAX_CODE_CHARS:
        raise ShareCodeError("TOO_LARGE", "코드가 너무 깁니다.")
    cm = re.fullmatch(r"(?i)(GDS|GDB2):(.*)", code, flags=re.S)
    if cm:
        return _decode_compact(cm.group(2), repo, legacy=cm.group(1).upper() == "GDS")
    m = re.fullmatch(r"(?i)GDB(\d{1,3}):(.*)", code, flags=re.S)
    if not m:
        raise ShareCodeError("NOT_A_CODE", "거던바 공유 코드가 아닙니다.")
    if m.group(1) == "3":
        return _decode_gdb3(m.group(2), repo)
    if m.group(1) != "1":
        raise ShareCodeError("UNSUPPORTED_VERSION", "더 새로운 버전의 코드예요. 앱을 업데이트해 주세요.")
    body = m.group(2)
    if not _B64URL_RE.fullmatch(body):
        raise ShareCodeError("CORRUPTED", "코드에 올바르지 않은 문자가 있습니다.")
    try:
        data = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
    except ValueError as e:
        raise ShareCodeError("CORRUPTED", "코드를 해석하지 못했습니다.") from e
    if len(data) <= 4:
        raise ShareCodeError("CORRUPTED", "코드가 너무 짧습니다.")
    z, crc = data[:-4], struct.unpack(">I", data[-4:])[0]
    if zlib.crc32(z) & 0xFFFFFFFF != crc:
        raise ShareCodeError("CORRUPTED", "코드가 깨졌거나 일부가 빠졌습니다.")

    d = zlib.decompressobj()
    try:
        out = d.decompress(z, MAX_JSON_BYTES + 1)
    except zlib.error as e:
        raise ShareCodeError("CORRUPTED", "압축을 풀지 못했습니다.") from e
    if len(out) > MAX_JSON_BYTES:
        raise ShareCodeError("TOO_LARGE", "내용이 너무 큽니다.")
    if not d.eof or d.unused_data:
        raise ShareCodeError("CORRUPTED", "압축 데이터가 올바르지 않습니다.")
    return _parse(out)


def _parse(raw_json: bytes) -> PackList:
    try:
        obj = json.loads(raw_json.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError) as e:
        raise ShareCodeError("INVALID_CONTENT", "내용을 읽지 못했습니다.") from e
    if not isinstance(obj, dict):
        raise ShareCodeError("INVALID_CONTENT", "내용 형식이 올바르지 않습니다.")
    if obj.get("v") != 1 or isinstance(obj.get("v"), bool):
        raise ShareCodeError("UNSUPPORTED_VERSION", "지원하지 않는 내용 버전입니다.")
    n, p = obj.get("n"), obj.get("p")
    if not isinstance(n, str) or not isinstance(p, list) or len(p) > MAX_PACKS:
        raise ShareCodeError("INVALID_CONTENT", "내용 형식이 올바르지 않습니다.")
    packs: List[PackRef] = []
    for item in p:
        if not isinstance(item, dict) or not isinstance(item.get("i"), str):
            raise ShareCodeError("INVALID_CONTENT", "팩 항목 형식이 올바르지 않습니다.")
        t = item.get("t", "")
        if not isinstance(t, str):
            raise ShareCodeError("INVALID_CONTENT", "팩 항목 형식이 올바르지 않습니다.")
        packs.append(PackRef(item["i"], t))
    return validate(PackList(n, packs))  # 알 수 없는 추가 키는 무시 (앞으로의 확장 대비)


# ---------------------------------------------------------------- 가져온 팩을 내 데이터와 연결
def resolve_packs(repo, pl: PackList) -> Tuple[List[Any], List[PackRef]]:
    """id 로 먼저, 없으면 팩 이름(공백/기호 무시)으로 찾는다. (찾은 팩들, 못 찾은 항목들) 반환."""
    from .repository import normalize

    by_id = {p.pack_id: p for p in repo.packs}
    by_name = {normalize(p.pack_name): p for p in repo.packs}
    found, missing = [], []
    for ref in pl.packs:
        pack: Optional[Any] = by_id.get(ref.id) or (by_name.get(normalize(ref.name)) if ref.name else None)
        (found if pack else missing).append(pack or ref)
    return found, missing
