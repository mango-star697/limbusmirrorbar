"""진단 파일 보내기 (화면 없이 쓰는 부분): 진단 파일을 ZIP 하나로 묶고, 탐색기·메일 작성 창을 연다.
메일은 mailto: 로 받는 사람·제목·본문만 채운다 (첨부는 사용자가 ZIP 을 끌어다 놓는다)."""
from __future__ import annotations

import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from typing import Optional
from urllib.parse import quote

CONTACT_EMAIL = "manggu1885@gmail.com"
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


ISSUE_URL = "https://github.com/mango-star697/limbusmirrorbar/issues/new"


def issue_url(version: str) -> str:
    """GitHub 새 이슈 작성 화면 주소. 제목·본문에 현재 거던바 PC 버전과 적을 칸 두 개, 진단 ZIP 안내를 미리 채운다.
    (이슈는 공개되므로 게임 화면이 담긴 ZIP 은 올리지 않고 '진단 파일 보내기…' 로 보내 달라고 적는다.)"""
    title = f"[버그] 거던바 PC v{version}"
    body = (
        f"거던바 PC 버전: v{version}\n\n"
        "### 어떤 화면에서 발생했나요?\n\n\n"
        "### 어떤 문제가 있었나요?\n\n\n"
        "---\n"
        "게임 화면이 포함된 진단 ZIP은 거던바 PC의 ‘도구 → 진단 파일 보내기…’로 보내 주세요."
    )
    return f"{ISSUE_URL}?title={quote(title)}&body={quote(body)}"


def zip_files(out_dir) -> list:
    """전송용으로 만들어 둔 진단 ZIP 들."""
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


def open_url(url: str) -> bool:
    try:
        import webbrowser

        return bool(webbrowser.open(url))
    except Exception:  # noqa: BLE001
        return False


def mail_url(version: str) -> str:
    """받는 사람·제목이 채워지고, 본문에는 버전과 층·상황을 적을 줄이 있는 mailto: 주소."""
    subject = f"[거던바 PC] 진단 파일 (v{version})"
    body = (
        f"거던바 버전: {version}\r\n층: \r\n발생 상황: \r\n\r\n"
        "(탐색기에서 선택된 ZIP 파일을 이 메일에 끌어다 첨부해 주세요.)"
    )
    return f"mailto:{CONTACT_EMAIL}?subject={quote(subject)}&body={quote(body)}"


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


def open_mail(url: str) -> bool:
    """기본 메일 앱의 작성 창을 연다. 열 수 없으면 False (기본 메일 앱이 없을 때 등)."""
    try:
        if sys.platform == "win32":
            os.startfile(url)  # type: ignore[attr-defined]
            return True
        import webbrowser

        return bool(webbrowser.open(url))
    except OSError:
        return False
