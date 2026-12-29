"""위키 원본 E.G.O 기프트 아이콘 (assets/ego_icons/ego_icons.pack 하나로 묶여 있다).
이름 -> 그림 연결은 zip 안의 index.json(manifest 기준)만 쓴다. 같은 그림은 한 번만 들어 있고, 픽셀은 원본과 같다(tools/pack_ego_icons.py 가 확인).

* 일반 기프트: '이름', 강화형은 '이름+', '이름++'
* 합성(융합) 기프트도 같은 이름 표로 찾는다
화면에 맞춰 줄이는 것은 보여 줄 때 메모리에서만 한다."""
from __future__ import annotations

import io
from collections import OrderedDict
import json
import threading
import zipfile
from typing import Dict, Optional

from PIL import Image

from .stopwatch_assets import asset_path

_STRIP = " \t\r\n·•.,:;：'\"!?()[]-"
_index: Optional[Dict[str, str]] = None
_tiers: Dict[str, str] = {}
# 디코딩한 그림(256x256 RGBA 약 256KB)을 최근 것부터 이만큼만 쥐고 있는다. 444장을 다 훑어도 120MB 가 쌓이지 않게 하는 상한이다 (없는 그림(None)은 몇 바이트뿐이라 같이 센다).
CACHE_MAX = 128
_cache: "OrderedDict[str, Optional[Image.Image]]" = OrderedDict()
_lock = threading.Lock()


def _key(name: str) -> str:
    """띄어쓰기·구두점 차이는 무시하되 강화 표시(+)는 남긴다."""
    return "".join(ch for ch in (name or "").lower() if ch not in _STRIP)


def _open() -> Optional[zipfile.ZipFile]:
    try:
        return zipfile.ZipFile(asset_path("ego_icons/ego_icons.pack"))
    except (OSError, zipfile.BadZipFile):
        return None


def _load_index() -> Dict[str, str]:
    global _index
    with _lock:
        if _index is None:
            _index = {}
            z = _open()
            if z is not None:
                try:
                    with z:
                        raw = json.loads(z.read("index.json").decode("utf-8"))
                    _index = {_key(k): v for k, v in raw.get("names", {}).items()}
                    _tiers.update({_key(k): v for k, v in raw.get("tiers", {}).items()})
                except (KeyError, OSError, ValueError, zipfile.BadZipFile):
                    _index = {}
        return _index


def tier_of(name: str) -> str:
    """위키 기준 등급 ('I'~'V', 'EX'). 모르면 ''."""
    _load_index()
    return _tiers.get(_key(name.rstrip("+")), "")


def has(name: str) -> bool:
    return _key(name) in _load_index()


def load(name: str) -> Optional[Image.Image]:
    """원본 크기(256x256) 그림. 없으면 None."""
    k = _key(name)
    with _lock:
        if k in _cache:
            _cache.move_to_end(k)
            return _cache[k]
    img: Optional[Image.Image] = None
    member = _load_index().get(k)
    if member and "/" not in member and ".." not in member:
        z = _open()
        if z is not None:
            try:
                with z:
                    img = Image.open(io.BytesIO(z.read(member))).convert("RGBA")
            except (KeyError, OSError, zipfile.BadZipFile):
                img = None
    with _lock:
        _cache[k] = img
        _cache.move_to_end(k)
        while len(_cache) > CACHE_MAX:
            _cache.popitem(last=False)
    return img
