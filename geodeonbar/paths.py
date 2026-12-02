"""실행 위치 / 데이터 폴더 처리."""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path


def app_dir() -> Path:
    """exe(또는 소스) 가 있는 폴더."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _writable(d: Path) -> bool:
    try:
        d.mkdir(parents=True, exist_ok=True)
        probe = d / ".write_test"
        probe.write_text("x")
        probe.unlink()
        return True
    except OSError:
        return False


def data_dir() -> Path:
    """packs.json + icons/ 가 들어 있는 폴더.

    기본은 exe 옆 `LimbusOverlay/`. 쓰기 권한이 없으면(예: Program Files)
    %LOCALAPPDATA%/Geodeonbar/LimbusOverlay 로 복사해서 사용한다.
    """
    seed = app_dir() / "LimbusOverlay"
    if _writable(seed):
        return seed
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    alt = base / "Geodeonbar" / "LimbusOverlay"
    if not (alt / "packs.json").exists() and (seed / "packs.json").exists():
        shutil.copytree(seed, alt, dirs_exist_ok=True)
    alt.mkdir(parents=True, exist_ok=True)
    return alt
