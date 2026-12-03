"""assets 폴더 경로 찾기 (exe로 빌드했을 때와 소스 실행 모두 대응)."""
from __future__ import annotations

import sys
from pathlib import Path

from .paths import app_dir


def asset_path(name: str) -> Path:
    """assets 폴더 안 파일 경로 (exe로 빌드했을 때와 소스 실행 모두 대응)."""
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", app_dir()))
        for cand in (base / "assets", app_dir() / "assets", app_dir() / "_internal" / "assets"):
            if (cand / name).is_file():
                return cand / name
        return base / "assets" / name
    return app_dir() / "assets" / name
