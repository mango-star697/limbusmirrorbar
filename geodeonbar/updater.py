"""프로그램(exe) 자체 업데이트: GitHub Releases 의 최신 빌드를 받아 해시를 검증하고 교체한다.

보안 원칙
* 정해진 저장소(UPDATE_REPO, 빌드 때 GitHub Actions 가 채움)의 릴리스만 사용
* 다운로드 URL 은 https://github.com/<repo>/releases/download/ 로 시작하는 것만 허용
* 같은 릴리스의 SHA256SUMS.txt 와 해시가 일치해야만 진행 (불일치/누락 시 중단)
* 현재보다 높은 버전일 때만 진행 (다운그레이드 차단)
* zip 압축 해제 시 경로 이탈(zip-slip)·과대 용량 차단
* 사용자 데이터(LimbusOverlay/, settings.json, diagnostics/)는 덮어쓰지 않음

주의: 해시는 같은 릴리스에서 받으므로 '저장소/릴리스 자체가 탈취된 경우'는 막지 못한다.
그 경우까지 확인하려면 `gh attestation verify Geodeonbar-win64.zip --repo <저장소>` 로 직접 검증할 것.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Optional, Tuple

from . import UPDATE_REPO, __version__
from .paths import _writable, app_dir

ASSET_ZIP = "Geodeonbar-win64.zip"
ASSET_SUMS = "SHA256SUMS.txt"
MAX_API = 2 * 1024 * 1024
MAX_SUMS = 64 * 1024
MAX_ZIP = 400 * 1024 * 1024
MAX_UNPACKED = 1200 * 1024 * 1024
UA = {"User-Agent": "Geodeonbar-PC-Updater", "Accept": "application/vnd.github+json"}
_REPO_RE = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")


class UpdateError(Exception):
    pass


# 이번 실행에서 만든, 아직 '교체 스크립트에 넘기지 않은' 임시 폴더들 (종료/실패 시 바로 지우기 위해 추적)
_ACTIVE: set = set()


@dataclass
class ReleaseInfo:
    tag: str
    notes: str
    html_url: str
    zip_url: str
    sums_url: str


# ---------------- 버전 ----------------
INTERNAL_DIR = "_internal"  # 프로그램 전용 폴더 (PyInstaller 가 만든다). 사용자 데이터는 여기에 두지 않는다
REQUIRED_IN_INTERNAL = "base_library.zip"  # 새 배포본이 온전한지 가르는 필수 파일


def parse_version(s: str) -> Tuple[int, ...]:
    nums = [int(x) for x in re.findall(r"\d+", s)]
    return tuple(nums) if nums else (0,)


def _release_key(s: str) -> Tuple[Tuple[int, ...], int, Tuple[int, ...]]:
    """1.0.0-rc.1 < 1.0.0 (시험판은 같은 숫자의 정식판보다 낮다). 숫자 부분 길이가 달라도 0 으로 채워 비교."""
    s = s.strip().lstrip("vV")
    core, _, pre = s.partition("-")
    nums = tuple(int(x) for x in re.findall(r"\d+", core)) or (0,)
    nums = nums + (0,) * (3 - len(nums)) if len(nums) < 3 else nums
    while len(nums) > 3 and nums[-1] == 0:
        nums = nums[:-1]
    return nums, (0 if pre else 1), tuple(int(x) for x in re.findall(r"\d+", pre))


def is_newer(remote: str, local: str) -> bool:
    return _release_key(remote) > _release_key(local)


# ---------------- 네트워크 (테스트에서 교체 가능) ----------------
def http_get(url: str, limit: int, timeout: float = 15.0) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise UpdateError("응답이 비정상적으로 큽니다.")
    return data


def http_download(url: str, dest: Path, limit: int, progress: Optional[Callable[[int, int], None]] = None) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": UA["User-Agent"]})
    done = 0
    with urllib.request.urlopen(req, timeout=30) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        if total > limit:
            raise UpdateError("파일이 비정상적으로 큽니다.")
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            done += len(chunk)
            if done > limit:
                raise UpdateError("파일이 비정상적으로 큽니다.")
            f.write(chunk)
            if progress:
                progress(done, total)


# ---------------- 확인 ----------------
def can_self_update() -> Optional[str]:
    """자동 업데이트가 불가능한 이유(없으면 None)."""
    if not getattr(sys, "frozen", False):
        return "소스로 실행 중이에요. 개선된 거던바 받기는 exe 버전에서만 돼요 (소스는 git pull 로 갱신하세요)."
    if sys.platform != "win32":
        return "개선된 거던바 받기는 Windows 에서만 돼요."
    if not _writable(app_dir()):
        return "거던바 폴더에 쓸 수 없어서 바꿀 수 없어요. 바탕화면 같은 쓰기 가능한 위치로 옮겨 주세요."
    return None


def check_latest(repo: Optional[str] = None, current: Optional[str] = None) -> Optional[ReleaseInfo]:
    repo = UPDATE_REPO if repo is None else repo
    current = __version__ if current is None else current
    if not repo or not _REPO_RE.fullmatch(repo):
        raise UpdateError("이 exe 는 받아올 저장소가 설정되지 않은 빌드예요. (GitHub Actions 로 빌드한 exe 에서만 돼요)")
    try:
        data = json.loads(http_get(f"https://api.github.com/repos/{repo}/releases/latest", MAX_API))
    except (OSError, ValueError) as e:
        raise UpdateError(f"GitHub 에 연결하지 못했어요: {e}") from e

    tag = str(data.get("tag_name", ""))
    if not tag:
        raise UpdateError("릴리스 정보를 읽지 못했습니다.")
    if not is_newer(tag, current):
        return None

    prefix = f"https://github.com/{repo}/releases/download/"
    urls = {a.get("name"): a.get("browser_download_url", "") for a in data.get("assets", [])}
    zip_url, sums_url = urls.get(ASSET_ZIP, ""), urls.get(ASSET_SUMS, "")
    if not zip_url or not sums_url:
        raise UpdateError(f"릴리스에 {ASSET_ZIP} / {ASSET_SUMS} 가 없습니다.")
    if not (zip_url.startswith(prefix) and sums_url.startswith(prefix)):
        raise UpdateError("허용되지 않은 다운로드 주소입니다.")
    return ReleaseInfo(tag, str(data.get("body") or ""), str(data.get("html_url") or ""), zip_url, sums_url)


# ---------------- 다운로드 + 검증 ----------------
def parse_sums(text: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for line in text.splitlines():
        m = re.fullmatch(r"\s*([0-9a-fA-F]{64})\s+\*?(.+?)\s*", line)
        if m:
            out[m.group(2)] = m.group(1).lower()
    return out


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_extract(zip_path: Path, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()
    total = 0
    with zipfile.ZipFile(zip_path) as z:
        for m in z.infolist():
            target = (root / m.filename).resolve()
            if target != root and root not in target.parents:
                raise UpdateError("압축 파일에 허용되지 않은 경로가 있습니다.")
            total += m.file_size
            if total > MAX_UNPACKED:
                raise UpdateError("압축 해제 용량이 비정상적으로 큽니다.")
        z.extractall(root)


def verify_extracted(zip_path: Path, root: Path, extracted: Path) -> None:
    """압축이 빠짐없이 풀렸는지 확인한다: zip 안의 모든 파일이 같은 크기로 있고, 실행에 꼭 필요한 파일이 있어야 한다.
    하나라도 어긋나면 UpdateError — 이때는 기존 설치본을 건드리지 않고 업데이트를 멈춘다."""
    with zipfile.ZipFile(zip_path) as z:
        for m in z.infolist():
            if m.is_dir():
                continue
            f = extracted / m.filename
            if not f.is_file() or f.stat().st_size != m.file_size:
                raise UpdateError(f"압축이 제대로 풀리지 않아서 업데이트를 멈췄어요. (빠졌거나 크기가 다른 파일: {m.filename})")
    if not (root / "Geodeonbar.exe").is_file():
        raise UpdateError("압축 파일에 Geodeonbar.exe 가 없습니다.")
    if not (root / INTERNAL_DIR / REQUIRED_IN_INTERNAL).is_file():
        raise UpdateError(f"압축 파일에 {INTERNAL_DIR}\\{REQUIRED_IN_INTERNAL} 가 없어서 업데이트를 멈췄어요.")


def discard(work: Path) -> None:
    """임시 폴더(받은 zip + 풀어 둔 파일)를 지우고 추적에서 뺀다."""
    _ACTIVE.discard(work)
    shutil.rmtree(work, ignore_errors=True)


def cleanup_active() -> None:
    """프로그램 종료 시: 아직 교체에 쓰이지 않은 임시 폴더를 모두 지운다."""
    for work in list(_ACTIVE):
        discard(work)


def download_and_stage(
    info: ReleaseInfo, progress: Optional[Callable[[int, int], None]] = None
) -> Tuple[Path, Path]:
    """(교체할 새 파일 폴더, 정리할 임시 폴더) 를 반환. 해시 검증을 통과해야만 반환한다."""
    work = Path(tempfile.mkdtemp(prefix="geodeonbar_update_"))
    _ACTIVE.add(work)
    try:
        zpath = work / ASSET_ZIP
        http_download(info.zip_url, zpath, MAX_ZIP, progress)
        sums = parse_sums(http_get(info.sums_url, MAX_SUMS).decode("utf-8", "replace"))
        expected = sums.get(ASSET_ZIP)
        if not expected:
            raise UpdateError("SHA256SUMS.txt 에 해당 파일의 해시가 없습니다.")
        actual = sha256_file(zpath)
        if actual != expected:
            raise UpdateError(f"받은 파일의 해시가 맞지 않아서 중단했어요. (변조되었거나 받다가 깨졌을 수 있어요)\n받은 파일: {actual}\n기대값: {expected}")
        extracted = work / "extracted"
        safe_extract(zpath, extracted)
        root = extracted / "Geodeonbar" if (extracted / "Geodeonbar").is_dir() else extracted
        verify_extracted(zpath, root, extracted)
        return root, work
    except BaseException:
        discard(work)
        raise


def cleanup_stale(max_age_hours: float = 24.0) -> int:
    """이전 업데이트가 비정상 종료돼 임시 폴더에 남은 찌꺼기(받은 zip, 풀어 둔 파일, 교체 스크립트) 정리."""
    tmp = Path(tempfile.gettempdir())
    now = time.time()
    removed = 0
    for pattern in ("geodeonbar_update_*", "geodeonbar_apply_*.ps1"):
        for p in tmp.glob(pattern):
            try:
                if now - p.stat().st_mtime <= max_age_hours * 3600:
                    continue
                if p.is_dir():
                    shutil.rmtree(p, ignore_errors=True)
                else:
                    p.unlink()
                removed += 1
            except OSError:
                pass
    return removed


# ---------------- 교체 + 재시작 ----------------
def _ps(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def build_update_script(src: Path, cleanup: Path, target: Path, pid: int) -> str:
    pid = int(pid)
    return "\n".join(
        [
            "$ErrorActionPreference = 'Continue'",
            f"$src = {_ps(str(src))}",
            f"$dst = {_ps(str(target))}",
            f"$work = {_ps(str(cleanup))}",
            "$log = Join-Path $dst 'update_log.txt'",
            "$err = Join-Path $dst 'update_error.txt'",
            "function L($m) { ('{0:HH:mm:ss} {1}' -f (Get-Date), $m) | Out-File -Append -Encoding utf8 $log }",
            "'' | Out-File -Encoding utf8 $log",
            f"L \"시작: 기다릴 프로세스 {pid} / 새 파일 $src / 바꿀 곳 $dst\"",
            f"try {{ Wait-Process -Id {pid} -Timeout 60 -ErrorAction Stop }} catch {{}}",
            f"if (Get-Process -Id {pid} -ErrorAction SilentlyContinue) {{ L '아직 안 꺼져서 강제 종료'; Stop-Process -Id {pid} -Force -ErrorAction SilentlyContinue; Start-Sleep -Seconds 1 }}",
            "$exe = Join-Path $dst 'Geodeonbar.exe'",
            # exe 가 완전히 풀릴 때까지(백신 검사 등 포함) 최대 30초 기다린다
            "$i = 0",
            "for (; $i -lt 30; $i++) { try { $fs = [IO.File]::Open($exe, 'Open', 'ReadWrite', 'None'); $fs.Close(); break } catch { Start-Sleep -Seconds 1 } }",
            "L \"exe 잠금 대기 $i 초\"",
            # 사용자 데이터는 덮어쓰지/지우지 않는다
            "$out = robocopy $src $dst /E /XD LimbusOverlay diagnostics /XF settings.json geodeonbar.log update_log.txt update_error.txt /R:5 /W:1 /NFL /NDL /NJH",
            "$code = $LASTEXITCODE",
            "L \"robocopy 종료코드 $code\"",
            "$out | Out-File -Append -Encoding utf8 $log",
            # 위 복사가 성공했고 새 배포본의 _internal 이 온전할 때만, 설치 폴더 전체가 아니라 _internal 끼리만 똑같이 맞춘다
            # (새 버전에 없어진 옛 파일을 지운다. 설정·덱·기록·팩 데이터·진단 파일은 _internal 밖이라 그대로)
            f"$isrc = Join-Path $src '{INTERNAL_DIR}'",
            f"$idst = Join-Path $dst '{INTERNAL_DIR}'",
            f"if (($code -lt 8) -and (Test-Path (Join-Path $isrc '{REQUIRED_IN_INTERNAL}')) -and (Test-Path $idst)) {{",
            "  $out2 = robocopy $isrc $idst /MIR /R:5 /W:1 /NFL /NDL /NJH",
            "  $code2 = $LASTEXITCODE",
            "  L \"_internal 정리 robocopy 종료코드 $code2\"",
            "  $out2 | Out-File -Append -Encoding utf8 $log",
            "  if ($code2 -ge 8) { $code = $code2 }",
            "} else { L '_internal 정리는 건너뜀' }",
            "if ($code -ge 8) {",
            "  \"바꾸기에 실패했어요 (robocopy $code). 새 파일은 $src 에 있어요. 자세한 내용은 update_log.txt\" | Out-File -Encoding utf8 $err",
            "} else {",
            "  Remove-Item -Force $err -ErrorAction SilentlyContinue",
            "  for ($j = 0; $j -lt 8 -and (Test-Path $work); $j++) {",
            "    Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue",
            "    if (Test-Path $work) { Start-Sleep -Seconds 1 }",
            "  }",
            "}",
            "Start-Process $exe",
            "Remove-Item -Force $PSCommandPath -ErrorAction SilentlyContinue",
            "",
        ]
    )


CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_PROCESS_GROUP = 0x00000200


def _powershell_exe() -> str:
    """PATH 에 의존하지 않고 시스템 PowerShell 의 전체 경로를 쓴다."""
    p = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    return str(p) if p.is_file() else "powershell"


def apply_and_restart(src: Path, cleanup: Path, wait_start: float = 8.0) -> None:
    """현재 프로세스가 끝나길 기다렸다가 파일을 교체하고 재시작하는 PowerShell 스크립트를 띄운다.

    스크립트가 실제로 시작됐는지(첫 줄에서 update_log.txt 를 만든다) 확인하고,
    시작하지 못했으면 앱을 끄지 않도록 UpdateError 를 낸다.
    """
    script = Path(tempfile.gettempdir()) / f"geodeonbar_apply_{os.getpid()}.ps1"
    script.write_text(build_update_script(src, cleanup, app_dir(), os.getpid()), encoding="utf-8-sig")
    log = app_dir() / "update_log.txt"
    log.unlink(missing_ok=True)  # 이번 실행의 시작 신호를 구분하기 위해 옛 기록은 지운다
    # DETACHED_PROCESS 는 콘솔 없이 PowerShell 을 띄워 바로 죽는 경우가 있어 쓰지 않는다.
    # 숨은 콘솔 + 별도 프로세스 그룹 + 표준 입출력 분리 로, 이 앱이 꺼져도 계속 실행된다.
    try:
        proc = subprocess.Popen(
            [_powershell_exe(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", str(script)],
            creationflags=CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
        )
    except Exception:
        script.unlink(missing_ok=True)  # 시작 못 한 스크립트는 남기지 않는다
        raise

    deadline = time.time() + wait_start
    started = wait_start <= 0
    code = None
    while not started and time.time() < deadline:
        if log.exists():
            started = True
            break
        try:
            code = proc.poll()
        except Exception:  # noqa: BLE001
            code = None
        if isinstance(code, int):  # 스크립트가 시작하자마자 끝났다
            break
        time.sleep(0.2)
    if not started:
        try:
            proc.kill()  # 늦게 시작해서 쓰고 있는 앱을 끄지 않도록
        except Exception:  # noqa: BLE001
            pass
        script.unlink(missing_ok=True)
        extra = f" (PowerShell 종료코드 {code})" if isinstance(code, int) else ""
        raise UpdateError(
            "바꾸기 도우미(PowerShell)가 시작되지 않았어요" + extra
            + ". 백신이나 보안 프로그램이 막고 있을 수 있어요. 받은 파일은 정리했고, 거던바는 그대로 쓸 수 있어요."
        )
    _ACTIVE.discard(cleanup)  # 이제부터 임시 폴더 삭제는 교체 스크립트가 맡는다
