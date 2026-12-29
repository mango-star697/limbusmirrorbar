"""에고 기프트 아이콘(낱개 PNG 440장 + index.json)을 파일 하나(ego_icons.pack, 안은 zip 형식)로 묶는다.

* 같은 그림(바이트가 같은 PNG)은 한 번만 넣고, 이름 -> 그림 연결은 zip 안의 index.json 이 맡는다.
* PNG 는 픽셀이 완전히 같은 무손실 최적화(oxipng)만 한다. 그림 크기 · 색 · 투명도는 그대로이고, 합치기 전에 픽셀을 다시 비교해서 다르면 멈춘다.
* 그림은 무손실 WebP(exact)로 넣는다. 크기 · 색 · 투명도(투명한 곳의 색까지)가 원본과 픽셀 단위로 같고, 합치기 전에 다시 비교한다.
* 압축 방식은 STORED (WebP 는 이미 압축돼 있어서 zip 으로 또 줄지 않는다).

쓰는 법 (개발용, 앱 실행에는 필요 없음):
    pip install pillow numpy
    python tools/pack_ego_icons.py <낱개 PNG 폴더(index.json 포함)> <결과 .pack>
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image


def pack(src: Path, out: Path) -> None:
    meta = json.loads((src / "index.json").read_text(encoding="utf-8"))
    names, tiers = meta["names"], meta.get("tiers", {})  # tiers: 한글 이름 -> 등급(I~V, EX)
    by_hash: dict = {}
    mapping: dict = {}
    for name, rel in sorted(names.items()):
        raw = (src / rel).read_bytes()
        h = hashlib.sha256(raw).hexdigest()
        if h not in by_hash:
            im = Image.open(io.BytesIO(raw)).convert("RGBA")
            buf = io.BytesIO()
            im.save(buf, "WEBP", lossless=True, exact=True, quality=100, method=4)
            data = buf.getvalue()
            a = np.asarray(im)
            b = np.asarray(Image.open(io.BytesIO(data)).convert("RGBA"))
            if a.shape != b.shape or not np.array_equal(a, b):
                raise SystemExit(f"픽셀이 달라져서 멈춤: {rel}")
            by_hash[h] = (f"{h[:12]}.webp", data)
        mapping[name] = by_hash[h][0]
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        z.writestr("index.json", json.dumps({"names": mapping, "tiers": tiers}, ensure_ascii=False, sort_keys=True))
        for fname, data in by_hash.values():
            z.writestr(fname, data)
    print(f"이름 {len(mapping)}개 / 그림 {len(by_hash)}장 -> {out} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    pack(Path(sys.argv[1]), Path(sys.argv[2]))
