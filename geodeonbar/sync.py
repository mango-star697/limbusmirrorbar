"""원본 저장소(dbsyhz/Geodeonbar)의 최신 packs.json / 아이콘을 내려받아 갱신. 원본 syncFromGitHub 의 포팅."""
from __future__ import annotations

import io
import json
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

from PIL import Image

from . import packregistry
from .repository import PackRepository, parse_config

RAW_BASES = [  # 원본(dbsyhz) 과 우리 저장소 중 더 새로운 쪽(버전 -> 팩 개수 순)을 쓴다
    "https://raw.githubusercontent.com/dbsyhz/Geodeonbar/main/app/src/main/assets/LimbusOverlay",
    "https://raw.githubusercontent.com/dbsyhz/Geodeonbar/master/app/src/main/assets/LimbusOverlay",
    "https://raw.githubusercontent.com/mango-star697/limbusmirrorbar/main/LimbusOverlay",
]
UA = {"User-Agent": "Geodeonbar-PC"}
MAX_JSON_BYTES = 5 * 1024 * 1024
MAX_ICON_BYTES = 2 * 1024 * 1024
COVER_MAX_SIZE = (120, 222)  # 팩 표지는 작게 줄여서 저장 (원본 195x360, 팩마다 130KB)


@dataclass
class PackUpdate:
    version: int
    new_packs: int  # 지금 폴더에 없는 팩 개수
    pack_count: int
    names: list


@dataclass
class SyncResult:
    updated: bool
    version: int
    pack_count: int
    downloaded_icons: int
    error: str = ""


def _get(url: str, timeout: float = 8.0, limit: int = MAX_JSON_BYTES) -> Optional[bytes]:
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            if r.status != 200:
                return None
            data = r.read(limit + 1)
            return data if len(data) <= limit else None  # 비정상적으로 큰 응답은 버림
    except (urllib.error.URLError, TimeoutError, OSError):
        return None


def _download(job) -> bool:
    """아이콘/표지 1개 내려받기. 표지는 작게 줄여서 저장한다."""
    url, local, kind = job
    data = _get(url, timeout=10.0, limit=MAX_ICON_BYTES)
    if not data or not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) <= 100:
        return False  # PNG 시그니처 확인
    try:
        local.parent.mkdir(parents=True, exist_ok=True)
        if kind == "cover":
            im = Image.open(io.BytesIO(data)).convert("RGBA")
            im.thumbnail(COVER_MAX_SIZE, Image.LANCZOS)
            im.quantize(colors=128, method=Image.FASTOCTREE, dither=Image.NONE).save(local, optimize=True)
        else:
            local.write_bytes(data)
        return True
    except (OSError, ValueError):
        return False


def _fetch_packs() -> Optional[Tuple[str, bytes]]:
    """받을 수 있는 저장소를 모두 보고, 가장 새로운 packs.json 을 고른다 (팩이 더 많은 쪽 — 새 팩은 맨 끝에만 붙으므로 — , 같으면 버전이 높은 쪽, 그래도 같으면 앞 저장소)."""
    best = None
    best_key = None
    for base in RAW_BASES:
        raw = _get(f"{base}/packs.json")
        if not raw:
            continue
        try:
            version, packs = parse_config(json.loads(raw.decode("utf-8")))
        except (ValueError, KeyError, UnicodeDecodeError):
            continue
        if not packs:
            continue
        key = (len(packs), version)
        if best_key is None or key > best_key:
            best, best_key = (base, raw), key
    return best


def check_pack_update(repo: PackRepository) -> Optional[PackUpdate]:
    """새 팩/새 버전이 있는지만 본다 (아무것도 저장하지 않는다). 없거나 연결이 안 되면 None."""
    got = _fetch_packs()
    if got is None:
        return None
    try:
        version, packs = parse_config(json.loads(got[1].decode("utf-8")))
    except (ValueError, KeyError, UnicodeDecodeError):
        return None
    have = {p.pack_id for p in repo.packs}
    fresh = [p for p in packs if p.pack_id not in have]
    if not fresh and version <= repo.version:
        return None
    return PackUpdate(version, len(fresh), len(packs), [p.pack_name for p in fresh][:5])


def _sync_registry(repo: PackRepository, base: str) -> None:
    """원본에 pack_registry.json 이 있으면, 지금 번호표를 그대로 두고 뒤로만 늘어난 경우에만 받아 둔다."""
    raw = _get(f"{base}/pack_registry.json")
    if not raw:
        return
    try:
        order = packregistry.parse(json.loads(raw.decode("utf-8")))
    except (ValueError, UnicodeDecodeError):
        return
    if order and packregistry.extends(order, repo.registry) and len(order) > len(repo.registry):
        try:
            (repo.data_dir / "pack_registry.json").write_bytes(raw)
        except OSError:
            return
        repo.registry = order


def sync_from_github(repo: PackRepository) -> SyncResult:
    got = _fetch_packs()
    if got is None:
        return SyncResult(False, repo.version, len(repo.packs), 0, error="GitHub 에 연결하지 못했습니다.")
    base, raw = got
    try:
        remote = json.loads(raw.decode("utf-8"))
        r_version, r_packs = parse_config(remote)
    except (ValueError, KeyError):
        return SyncResult(False, repo.version, len(repo.packs), 0, error="받은 packs.json 형식이 올바르지 않습니다.")
    if not r_packs:
        return SyncResult(False, repo.version, len(repo.packs), 0, error="받은 packs.json 이 비어 있습니다.")

    have = {p.pack_id for p in repo.packs}
    newer = r_version > repo.version or any(p.pack_id not in have for p in r_packs)  # 버전이 같아도 새 팩이 있으면 받는다
    if newer:
        repo.data_dir.mkdir(parents=True, exist_ok=True)
        repo.json_file.write_bytes(raw)

    _sync_registry(repo, base)  # 공유 코드용 팩 번호표 (원본에 없으면 건너뜀)

    # 받을 파일 목록: (주소, 저장 위치, 종류) - 이미 있는 건 건너뜀
    jobs = []
    seen = set()
    for pack in r_packs:
        for gift in pack.gifts:
            rel = gift.icon
            if not rel or rel in seen:
                continue
            seen.add(rel)
            local = repo.safe_icon_path(rel)
            if local is None or local.suffix.lower() != ".png" or local.exists():
                continue  # icons/ 밖으로 나가는 경로, PNG 아닌 파일, 이미 있는 파일은 건너뜀
            jobs.append((f"{base}/icons/{urllib.parse.quote(Path(rel).name)}", local, "icon"))
        rel = pack.pack_image
        if rel and rel not in seen:
            seen.add(rel)
            local = repo.safe_cover_path(rel)
            if local is not None and local.suffix.lower() == ".png" and not local.exists():
                jobs.append((f"{base}/pack_icons/{urllib.parse.quote(Path(rel).name)}", local, "cover"))

    with ThreadPoolExecutor(max_workers=6) as pool:
        downloaded = sum(1 for ok in pool.map(_download, jobs) if ok)

    if newer or downloaded:
        repo.reload()
        return SyncResult(True, repo.version, len(repo.packs), downloaded)
    return SyncResult(False, repo.version, len(repo.packs), 0)
