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
    return PackList(name, packs)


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
COMPACT_PREFIX = "GDS"  # 공용 명세의 GDB<숫자> 와 겹치지 않게 따로 둔다
COMPACT_TARGET = 50  # 공유 코드가 이 글자 수 안쪽이면 좋다 (넘으면 이름을 빼서라도 줄여 본다)
DEFAULT_COMPACT_NAME = "가져온 덱"


def encode_compact(pl: PackList, repo) -> Optional[str]:
    """GDS: 팩을 내 데이터(packs.json)의 순서 번호 한 바이트로 적어서 짧게 만든다.

    "GDS:" + base64url( [이름 바이트 수][이름 utf-8][팩 번호...][검사 1바이트] )
    같은 데이터 버전끼리만 맞는다. 데이터에 없는 팩이 있거나 번호가 255를 넘으면 None (GDB1 로 대신 만든다).
    """
    pl = validate(pl)
    order = {p.pack_id: i for i, p in enumerate(repo.packs)}
    if len(repo.packs) > 255:
        return None
    nums = []
    for ref in pl.packs:
        if ref.id not in order:
            return None
        nums.append(order[ref.id])

    def build(name: str) -> str:
        nb = name.encode("utf-8")
        body = bytes([len(nb)]) + nb + bytes(nums)
        body += bytes([zlib.crc32(body) & 0xFF])
        return f"{COMPACT_PREFIX}:" + base64.urlsafe_b64encode(body).decode("ascii").rstrip("=")

    code = build(pl.name)
    if len(code) > COMPACT_TARGET and pl.name != DEFAULT_COMPACT_NAME:
        shorter = build("")  # 이름이 길어서 넘으면 이름을 뺀다 (가져오는 쪽에서 기본 이름을 붙인다)
        if len(shorter) < len(code):
            return shorter
    return code


def _decode_compact(body: str, repo) -> PackList:
    if repo is None:
        raise ShareCodeError("CORRUPTED", "이 코드는 팩 데이터가 있어야 읽을 수 있어요.")
    if not _B64URL_RE.fullmatch(body):
        raise ShareCodeError("CORRUPTED", "코드에 올바르지 않은 문자가 있습니다.")
    try:
        data = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
    except ValueError as e:
        raise ShareCodeError("CORRUPTED", "코드를 해석하지 못했습니다.") from e
    if len(data) < 3:
        raise ShareCodeError("CORRUPTED", "코드가 너무 짧습니다.")
    main, check = data[:-1], data[-1]
    if zlib.crc32(main) & 0xFF != check:
        raise ShareCodeError("CORRUPTED", "코드가 깨졌거나 일부가 빠졌습니다.")
    nlen = main[0]
    if 1 + nlen > len(main):
        raise ShareCodeError("CORRUPTED", "코드가 깨졌습니다.")
    try:
        name = main[1:1 + nlen].decode("utf-8")
    except UnicodeDecodeError as e:
        raise ShareCodeError("CORRUPTED", "코드가 깨졌습니다.") from e
    packs: List[PackRef] = []
    for n in main[1 + nlen:]:
        if n >= len(repo.packs):
            raise ShareCodeError("INVALID_CONTENT", "내 데이터에 없는 팩 번호예요. '데이터 업데이트'를 해 보세요.")
        pk = repo.packs[n]
        packs.append(PackRef(pk.pack_id, pk.pack_name))
    return validate(PackList(name.strip() or DEFAULT_COMPACT_NAME, packs))


def decode(raw: str, repo=None) -> PackList:
    code = "".join(raw.translate(_INVISIBLE).split())  # 공백/줄바꿈/보이지 않는 문자 제거 (메신저가 줄바꿈 넣는 경우)
    if len(code) > MAX_CODE_CHARS:
        raise ShareCodeError("TOO_LARGE", "코드가 너무 깁니다.")
    cm = re.fullmatch(r"(?i)GDS:(.*)", code, flags=re.S)
    if cm:
        return _decode_compact(cm.group(1), repo)
    m = re.fullmatch(r"(?i)GDB(\d{1,3}):(.*)", code, flags=re.S)
    if not m:
        raise ShareCodeError("NOT_A_CODE", "거던바 공유 코드가 아닙니다.")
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
