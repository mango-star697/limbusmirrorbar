import zipfile

from geodeonbar import diagsend


def test_make_zip_and_old_zip_removed(tmp_path):
    diag = tmp_path / "diagnostics"
    (diag / "acquire").mkdir(parents=True)
    (diag / "a.png").write_bytes(b"1")
    (diag / "acquire" / "acq_1.txt").write_text("x", encoding="utf-8")
    assert diagsend.make_zip(tmp_path / "none", tmp_path, "1.0") is None
    old = tmp_path / "거던바_진단_0.0_old.zip"
    old.write_bytes(b"x")
    z = diagsend.make_zip(diag, tmp_path, "1.2.3")
    assert z.parent == tmp_path and z.name.startswith("거던바_진단_1.2.3_") and not old.exists()
    assert sorted(zipfile.ZipFile(z).namelist()) == ["a.png", "acquire/acq_1.txt"]
    assert sum(1 for f in diag.rglob("*") if f.is_file()) == 2  # 원본은 그대로


def test_no_mail_or_issue_page_openers():
    for gone in ("CONTACT_EMAIL", "ISSUE_URL", "issue_url", "mail_url", "open_mail", "open_url"):
        assert not hasattr(diagsend, gone), gone
