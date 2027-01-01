"""진단 파일 ZIP 만들기 (화면 없이 쓰는 부분): 진단 파일을 ZIP 하나로 묶고 탐색기에서 그 파일을 보여 준다.
메일 작성 창이나 웹 페이지는 열지 않는다 (ZIP 을 어떻게 전달할지는 사용자가 정한다)."""
from __future__ import annotations

import subprocess
import sys
import time
import zipfile
from pathlib import Path
from typing import Optional

ZIP_PREFIX = "거던바_진단_"


def make_zip(diag_dir, out_dir, version: str) -> Optional[Path]:
    """diag_dir 안의 파일(하위 폴더 포함)을 out_dir/거던바_진단_<버전>_<시각>.zip 하나로 묶는다. 파일이 없으면 None.
    예전에 만든 같은 이름 꼴의 ZIP 은 지운다 (쌓이지 않게)."""
    base, out = Path(diag_dir), Path(out_dir)
    files = [f for f in base.rglob("*") if f.is_file()] if base.is_dir() else []
    if not files:
        return None
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob(ZIP_PREFIX + "*.zip"):
        try:
            old.unlink()
        except OSError:
            pass
    dest = out / f"{ZIP_PREFIX}{version}_{time.strftime('%Y%m%d_%H%M%S')}.zip"
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(f, f.relative_to(base).as_posix())
    return dest


def zip_files(out_dir) -> list:
    """만들어 둔 진단 ZIP 들."""
    base = Path(out_dir)
    return sorted(base.glob(ZIP_PREFIX + "*.zip")) if base.is_dir() else []


def clear_zips(out_dir) -> int:
    n = 0
    for z in zip_files(out_dir):
        try:
            z.unlink()
            n += 1
        except OSError:
            pass
    return n


def reveal_in_explorer(path) -> bool:
    """탐색기를 열고 그 파일을 선택해 둔다. 윈도우가 아니면 폴더만 연다. 열었으면 True."""
    p = Path(path)
    try:
        if sys.platform == "win32":
            subprocess.Popen(["explorer", f"/select,{p}"])
            return True
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(p)])
            return True
        subprocess.Popen(["xdg-open", str(p.parent)])
        return True
    except OSError:
        return False


def open_folder(path) -> bool:
    return reveal_in_explorer(path)
