"""원본 저장소(dbsyhz/Geodeonbar)의 최신 packs.json / 아이콘을 내려받아 갱신. 원본 syncFromGitHub 의 포팅."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

from .repository import PackRepository, parse_config

RAW_BASES = [
    "https://raw.githubusercontent.com/dbsyhz/Geodeonbar/main/app/src/main/assets/LimbusOverlay",
    "https://raw.githubusercontent.com/dbsyhz/Geodeonbar/master/app/src/main/assets/LimbusOverlay",
]
UA = {"User-Agent": "Geodeonbar-PC"}
MAX_JSON_BYTES = 5 * 1024 * 1024
MAX_ICON_BYTES = 2 * 1024 * 1024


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


def _fetch_packs() -> Optional[Tuple[str, bytes]]:
    for base in RAW_BASES:
        raw = _get(f"{base}/packs.json")
        if raw:
            return base, raw
    return None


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

    newer = r_version > repo.version
    if newer:
        repo.data_dir.mkdir(parents=True, exist_ok=True)
        repo.json_file.write_bytes(raw)

    downloaded = 0
    seen = set()
    for pack in r_packs:
        for gift in pack.gifts:
            rel = gift.icon
            if not rel or rel in seen:
                continue
            seen.add(rel)
            local = repo.safe_icon_path(rel)
            if local is None or local.suffix.lower() != ".png":
                continue  # icons/ 밖으로 나가는 경로, PNG 아닌 파일은 무시
            if local.exists():
                continue
            url = f"{base}/icons/{urllib.parse.quote(Path(rel).name)}"
            data = _get(url, timeout=10.0, limit=MAX_ICON_BYTES)
            if data and not data.startswith(b"\x89PNG\r\n\x1a\n"):
                data = None  # PNG 시그니처 확인
            if data and len(data) > 100:
                local.parent.mkdir(parents=True, exist_ok=True)
                local.write_bytes(data)
                downloaded += 1

    if newer or downloaded:
        repo.reload()
        return SyncResult(True, repo.version, len(repo.packs), downloaded)
    return SyncResult(False, repo.version, len(repo.packs), 0)
