"""위키 원본 E.G.O 기프트 아이콘 (assets/ego_icons). 원본 PNG 는 손대지 않고, 이름 -> 파일 연결은 index.json(manifest 기준)만 쓴다.

* 일반 기프트: '이름', 강화형은 '이름+', '이름++'
* 합성(융합) 기프트: fusion/ 하위
화면에 맞춰 줄이는 것은 보여 줄 때 메모리에서만 하고, 파일은 그대로 둔다."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Optional

from PIL import Image

from .stopwatch_assets import asset_path

_STRIP = " \t\r\n·•.,:;：'\"!?()[]-"
_index: Optional[Dict[str, str]] = None
_cache: Dict[str, Optional[Image.Image]] = {}


def _key(name: str) -> str:
    """띄어쓰기·구두점 차이는 무시하되 강화 표시(+)는 남긴다."""
    return "".join(ch for ch in (name or "").lower() if ch not in _STRIP)


def _load_index() -> Dict[str, str]:
    global _index
    if _index is None:
        _index = {}
        try:
            raw = json.loads(asset_path("ego_icons/index.json").read_text(encoding="utf-8"))
            _index = {_key(k): v for k, v in raw.get("names", {}).items()}
        except (OSError, ValueError):
            pass
    return _index


def path_for(name: str) -> Optional[Path]:
    rel = _load_index().get(_key(name))
    if not rel or ".." in rel.replace("\\", "/").split("/"):
        return None
    p = asset_path("ego_icons/" + rel)
    return p if p.is_file() else None


def load(name: str) -> Optional[Image.Image]:
    """원본 크기(256x256) 그림. 없으면 None."""
    k = _key(name)
    if k in _cache:
        return _cache[k]
    img: Optional[Image.Image] = None
    p = path_for(name)
    if p is not None:
        try:
            img = Image.open(p).convert("RGBA")
        except OSError:
            img = None
    _cache[k] = img
    return img
