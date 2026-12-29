import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from geodeonbar import updater  # noqa: E402
from geodeonbar.updater import ReleaseInfo, UpdateError  # noqa: E402

REPO = "someone/Geodeonbar"
PREFIX = f"https://github.com/{REPO}/releases/download/v0.2.0/"


def api_json(tag="v0.2.0", zip_url=None, sums_url=None):
    return json.dumps(
        {
            "tag_name": tag,
            "body": "notes",
            "html_url": "https://github.com/x",
            "assets": [
                {"name": updater.ASSET_ZIP, "browser_download_url": zip_url or PREFIX + updater.ASSET_ZIP},
                {"name": updater.ASSET_SUMS, "browser_download_url": sums_url or PREFIX + updater.ASSET_SUMS},
            ],
        }
    ).encode()


def make_zip(path: Path, files: dict):
    with zipfile.ZipFile(path, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)


class VersionTest(unittest.TestCase):
    def test_is_newer(self):
        self.assertTrue(updater.is_newer("v0.2.0", "0.1.0"))
        self.assertTrue(updater.is_newer("v1.0", "0.9.9"))
        self.assertFalse(updater.is_newer("v0.1.0", "0.1.0"))
        self.assertFalse(updater.is_newer("v0.0.9", "0.1.0"))  # 다운그레이드 차단
        self.assertFalse(updater.is_newer("latest", "0.1.0"))


class CheckTest(unittest.TestCase):
    def test_unset_repo(self):
        with self.assertRaises(UpdateError):
            updater.check_latest("", "0.1.0")
        with self.assertRaises(UpdateError):
            updater.check_latest("not a repo!", "0.1.0")

    def test_newer_and_same(self):
        with mock.patch.object(updater, "http_get", return_value=api_json()):
            info = updater.check_latest(REPO, "0.1.0")
            self.assertEqual(info.tag, "v0.2.0")
            self.assertIsNone(updater.check_latest(REPO, "0.2.0"))

    def test_foreign_download_url_rejected(self):
        evil = api_json(zip_url="https://evil.example.com/Geodeonbar-win64.zip")
        with mock.patch.object(updater, "http_get", return_value=evil):
            with self.assertRaises(UpdateError):
                updater.check_latest(REPO, "0.1.0")
        # 같은 github.com 이라도 다른 저장소면 거부
        other = api_json(zip_url="https://github.com/attacker/repo/releases/download/v9/Geodeonbar-win64.zip")
        with mock.patch.object(updater, "http_get", return_value=other):
            with self.assertRaises(UpdateError):
                updater.check_latest(REPO, "0.1.0")


class StageTest(unittest.TestCase):
    def tearDown(self):
        updater.cleanup_active()  # 성공 케이스가 만든 임시 폴더도 정리

    def run_stage(self, files, tamper_hash=False, drop_sums=False):
        tmp = Path(tempfile.mkdtemp())
        zsrc = tmp / "src.zip"
        make_zip(zsrc, files)
        digest = hashlib.sha256(zsrc.read_bytes()).hexdigest()
        if tamper_hash:
            digest = "0" * 64
        sums = "" if drop_sums else f"{digest}  {updater.ASSET_ZIP}\n"
        info = ReleaseInfo("v0.2.0", "", "", PREFIX + updater.ASSET_ZIP, PREFIX + updater.ASSET_SUMS)

        def fake_download(url, dest, limit, progress=None):
            Path(dest).write_bytes(zsrc.read_bytes())

        with mock.patch.object(updater, "http_download", fake_download), mock.patch.object(
            updater, "http_get", return_value=sums.encode()
        ):
            return updater.download_and_stage(info)

    def test_success(self):
        root, work = self.run_stage({"Geodeonbar/Geodeonbar.exe": b"MZ", "Geodeonbar/_internal/a.dll": b"x", "Geodeonbar/_internal/base_library.zip": b"z"})
        self.assertTrue((root / "Geodeonbar.exe").is_file())
        self.assertTrue(work.exists())

    def test_hash_mismatch_aborts_and_cleans(self):
        with self.assertRaises(UpdateError):
            self.run_stage({"Geodeonbar/Geodeonbar.exe": b"MZ"}, tamper_hash=True)

    def test_missing_sums_aborts(self):
        with self.assertRaises(UpdateError):
            self.run_stage({"Geodeonbar/Geodeonbar.exe": b"MZ"}, drop_sums=True)

    def test_zip_slip_blocked(self):
        with self.assertRaises(UpdateError):
            self.run_stage({"Geodeonbar/Geodeonbar.exe": b"MZ", "../../evil.txt": b"x"})
        with self.assertRaises(UpdateError):
            self.run_stage({"Geodeonbar/Geodeonbar.exe": b"MZ", "/abs/evil.txt": b"x"})

    def test_missing_internal_marker_aborts(self):
        """_internal 이 온전하지 않은 배포본은 받아 두지 않는다 (그러면 옛 파일을 지우는 단계에도 못 간다)."""
        with self.assertRaises(UpdateError):
            self.run_stage({"Geodeonbar/Geodeonbar.exe": b"MZ", "Geodeonbar/_internal/a.dll": b"x"})

    def test_incomplete_extraction_aborts_and_cleans(self):
        files = {"Geodeonbar/Geodeonbar.exe": b"MZ", "Geodeonbar/_internal/base_library.zip": b"z", "Geodeonbar/_internal/b.dll": b"bbbb"}
        real = updater.safe_extract

        def lossy(zp, dest):
            real(zp, dest)
            (Path(dest) / "Geodeonbar" / "_internal" / "b.dll").write_bytes(b"b")  # 풀다 만 것처럼 크기가 다르다

        with mock.patch.object(updater, "safe_extract", lossy):
            with self.assertRaises(UpdateError) as cm:
                self.run_stage(files)
        self.assertIn("b.dll", str(cm.exception))
        self.assertFalse(updater._ACTIVE)

    def test_missing_exe_aborts(self):
        with self.assertRaises(UpdateError):
            self.run_stage({"Geodeonbar/readme.txt": b"x"})


class ScriptTest(unittest.TestCase):
    def test_script_preserves_user_data_and_escapes(self):
        s = updater.build_update_script(Path(r"C:\Temp\it's\new"), Path(r"C:\Temp\it's"), Path(r"C:\Users\홍길동\Geodeonbar"), 4321)
        self.assertIn("Wait-Process -Id 4321", s)
        self.assertIn("it''s", s)  # 작은따옴표 이스케이프
        self.assertIn("홍길동", s)
        for keep in ("LimbusOverlay", "settings.json", "diagnostics"):
            self.assertIn(keep, s)

    def test_only_internal_is_mirrored_after_successful_copy(self):
        s = updater.build_update_script(Path(r"C:\Temp\new"), Path(r"C:\Temp"), Path(r"C:\Geodeonbar"), 1)
        mirrors = [ln for ln in s.splitlines() if "/MIR" in ln]
        self.assertEqual(len(mirrors), 1)
        self.assertIn("robocopy $isrc $idst /MIR", mirrors[0])  # 설치 폴더 전체($src $dst)가 아니라 _internal 끼리만
        self.assertNotIn("/PURGE", s)
        i_main = s.index("robocopy $src $dst /E")
        i_mir = s.index("/MIR")
        self.assertLess(i_main, i_mir)  # 먼저 일반 복사
        guard = s[s.index("$isrc ="):i_mir]
        self.assertIn("$code -lt 8", guard)  # 일반 복사가 실패했으면 지우지 않는다
        self.assertIn("base_library.zip", guard)  # 새 _internal 이 온전할 때만
        self.assertIn("'_internal'", s)


class CleanupTest(unittest.TestCase):
    def test_removes_only_old_stale_items(self):
        import os
        import time

        tmp = Path(tempfile.mkdtemp())
        old_dir = tmp / "geodeonbar_update_old"
        new_dir = tmp / "geodeonbar_update_new"
        old_ps = tmp / "geodeonbar_apply_1.ps1"
        other = tmp / "other_old_dir"
        for d in (old_dir, new_dir, other):
            d.mkdir()
            (d / "x.zip").write_bytes(b"x")
        old_ps.write_text("x")
        past = time.time() - 3 * 86400
        for p in (old_dir, old_ps, other):
            os.utime(p, (past, past))
        with mock.patch.object(updater.tempfile, "gettempdir", return_value=str(tmp)):
            n = updater.cleanup_stale()
        self.assertEqual(n, 2)
        self.assertFalse(old_dir.exists() or old_ps.exists())
        self.assertTrue(new_dir.exists())  # 최근 것(진행 중일 수 있음)은 보존
        self.assertTrue(other.exists())  # 우리 접두사가 아니면 건드리지 않음

    def test_stage_failure_leaves_no_temp_dir(self):
        tmp = Path(tempfile.mkdtemp())
        info = ReleaseInfo("v0.2.0", "", "", PREFIX + updater.ASSET_ZIP, PREFIX + updater.ASSET_SUMS)
        made = []
        real_mkdtemp = tempfile.mkdtemp

        def spy(*a, **k):
            d = real_mkdtemp(*a, dir=str(tmp), **k) if "dir" not in k else real_mkdtemp(*a, **k)
            made.append(d)
            return d

        def fake_download(url, dest, limit, progress=None):
            Path(dest).write_bytes(b"not a zip")

        with mock.patch.object(updater.tempfile, "mkdtemp", spy), mock.patch.object(
            updater, "http_download", fake_download
        ), mock.patch.object(updater, "http_get", return_value=("0" * 64 + "  " + updater.ASSET_ZIP).encode()):
            with self.assertRaises(UpdateError):
                updater.download_and_stage(info)
        self.assertEqual(len(made), 1)
        self.assertFalse(Path(made[0]).exists())


class ActiveCleanupTest(unittest.TestCase):
    def tearDown(self):
        updater.cleanup_active()

    def stage(self):
        return StageTest().run_stage({"Geodeonbar/Geodeonbar.exe": b"MZ", "Geodeonbar/_internal/base_library.zip": b"z"})

    def test_cleanup_active_removes_unapplied(self):
        root, work = self.stage()
        self.assertIn(work, updater._ACTIVE)
        updater.cleanup_active()  # 앱 종료 시
        self.assertFalse(work.exists())
        self.assertNotIn(work, updater._ACTIVE)

    def test_apply_hands_over_to_script(self):
        root, work = self.stage()
        with mock.patch.object(updater.subprocess, "Popen") as popen:
            updater.apply_and_restart(root, work, wait_start=0)
        self.assertTrue(popen.called)
        kw = popen.call_args.kwargs
        self.assertEqual(kw["creationflags"] & 0x00000008, 0)  # DETACHED_PROCESS 는 쓰지 않는다
        self.assertEqual(kw["stdin"], updater.subprocess.DEVNULL)
        self.assertNotIn(work, updater._ACTIVE)
        updater.cleanup_active()
        self.assertTrue(work.exists())  # 교체 스크립트가 쓰는 중이므로 종료 시 지우지 않는다
        import os
        script = Path(updater.tempfile.gettempdir()) / f"geodeonbar_apply_{os.getpid()}.ps1"
        self.assertTrue(script.exists())
        script.unlink()  # 실제로는 스크립트가 끝나며 스스로 삭제함 (Popen 을 가짜로 바꿔서 실행 안 됨)
        updater.discard(work)

    def test_apply_failure_removes_script(self):
        root, work = self.stage()
        with mock.patch.object(updater.subprocess, "Popen", side_effect=OSError("no powershell")):
            with self.assertRaises(OSError):
                updater.apply_and_restart(root, work, wait_start=0)
        import os
        self.assertFalse((Path(updater.tempfile.gettempdir()) / f"geodeonbar_apply_{os.getpid()}.ps1").exists())
        updater.discard(work)
        self.assertFalse(work.exists())


    def test_apply_aborts_when_script_never_starts(self):
        """스크립트가 시작 신호(update_log.txt)를 안 남기면 앱을 끄지 말고 오류를 내야 한다."""
        import os
        root, work = self.stage()
        proc = mock.MagicMock()
        proc.poll.return_value = None
        with tempfile.TemporaryDirectory() as app:
            with mock.patch.object(updater, "app_dir", return_value=Path(app)), \
                 mock.patch.object(updater.subprocess, "Popen", return_value=proc):
                with self.assertRaises(updater.UpdateError):
                    updater.apply_and_restart(root, work, wait_start=0.5)
        proc.kill.assert_called()
        self.assertFalse((Path(updater.tempfile.gettempdir()) / f"geodeonbar_apply_{os.getpid()}.ps1").exists())
        self.assertIn(work, updater._ACTIVE)  # 아직 우리가 정리할 책임이 있다
        updater.discard(work)

    def test_apply_ok_when_script_leaves_start_signal(self):
        import os
        root, work = self.stage()
        with tempfile.TemporaryDirectory() as app:
            def fake_popen(*a, **k):
                (Path(app) / "update_log.txt").write_text("started")
                return mock.MagicMock()
            with mock.patch.object(updater, "app_dir", return_value=Path(app)), \
                 mock.patch.object(updater.subprocess, "Popen", side_effect=fake_popen):
                updater.apply_and_restart(root, work, wait_start=2)
        self.assertNotIn(work, updater._ACTIVE)
        (Path(updater.tempfile.gettempdir()) / f"geodeonbar_apply_{os.getpid()}.ps1").unlink(missing_ok=True)
        updater.discard(work)


class SumsTest(unittest.TestCase):
    def test_parse(self):
        h = "a" * 64
        self.assertEqual(updater.parse_sums(f"{h}  Geodeonbar-win64.zip\n{h.upper()} *other.zip"), {"Geodeonbar-win64.zip": h, "other.zip": h})
        self.assertEqual(updater.parse_sums("garbage"), {})


if __name__ == "__main__":
    unittest.main(verbosity=2)


def test_prerelease_ordering():
    from geodeonbar import updater as u
    assert u.is_newer("v1.0.0", "1.0.0-rc.1")  # 정식판은 시험판을 대체한다
    assert not u.is_newer("1.0.0-rc.1", "1.0.0")
    assert u.is_newer("1.0.0-rc.2", "1.0.0-rc.1")
    assert u.is_newer("1.0.0-rc.1", "0.2.18") and not u.is_newer("0.2.18", "1.0.0-rc.1")
    assert u.is_newer("0.2.19", "0.2.18") and not u.is_newer("0.2.18", "0.2.18") and u.is_newer("0.3", "0.2.18")
