"""진입점: GUI 실행 / 스크린샷 진단(--image) / 셀프테스트(--selftest)."""
from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from . import __version__
from .paths import app_dir, data_dir


def _setup_logging() -> None:
    # --windowed exe 는 stdout/stderr 가 없다 -> 안전하게 막고 로그 파일로 남긴다
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    try:
        from logging.handlers import RotatingFileHandler  # 로그 파일이 끝없이 커지지 않게: 1MB 짜리 3개까지만 (지난 로그는 geodeonbar.log.1~2)
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(message)s",
            handlers=[RotatingFileHandler(str(app_dir() / "geodeonbar.log"), maxBytes=1_000_000, backupCount=2, encoding="utf-8")],
        )
    except OSError:
        logging.basicConfig(level=logging.INFO)


def _run_image(path: str) -> int:
    """스크린샷 1장을 분석해 ROI 이미지 + OCR 결과 txt 를 이미지 옆에 저장."""
    from PIL import Image

    from .analyzer import ScreenAnalyzer
    from .diagnose import format_report, save_diagnostics
    from .ocr import OcrUnavailable, create_ocr
    from .repository import PackRepository

    img = Image.open(path).convert("RGB")
    repo = PackRepository(data_dir())
    try:
        ocr = create_ocr()
    except OcrUnavailable as e:
        print(f"OCR 사용 불가: {e}")
        return 2
    analyzer = ScreenAnalyzer(repo, ocr)
    result = analyzer.analyze_frame(img)
    p = Path(path)
    out = save_diagnostics(img, result, analyzer.trace, p.parent, prefix=p.stem)
    print(format_report(result, analyzer.trace, img.size))
    print(f"저장됨: {out.parent}")
    return 0


def _selftest() -> int:
    """패키징(exe) 직후 필수 모듈이 들어갔는지 확인. 결과는 selftest.txt 에도 남긴다(창 없는 exe 용).

    OCR 언어팩 유무는 실패로 치지 않는다 (CI 러너에는 한국어 팩이 없음).
    """
    import io
    import traceback

    buf = io.StringIO()

    def out(msg: str) -> None:
        print(msg)
        buf.write(msg + "\n")

    code = 1
    try:
        code = _selftest_body(out)
    except Exception:  # noqa: BLE001
        out("selftest FAILED")
        out(traceback.format_exc())
    try:
        (app_dir() / "selftest.txt").write_text(buf.getvalue(), encoding="utf-8")
    except OSError:
        pass
    return code


def _selftest_body(print=print) -> int:  # noqa: A002
    from PIL import Image  # noqa: F401
    import numpy  # noqa: F401
    import mss  # noqa: F401
    import tkinter  # noqa: F401

    from .repository import PackRepository

    repo = PackRepository(data_dir())
    print(f"geodeonbar {__version__}: packs.json v{repo.version}, 팩 {len(repo.packs)}개")
    if not repo.packs:
        print("packs.json 을 불러오지 못했습니다")
        return 1
    if sys.platform == "win32":
        import winrt.windows.media.ocr  # noqa: F401
        import winrt.windows.globalization  # noqa: F401
        import winrt.windows.graphics.imaging  # noqa: F401
        import winrt.windows.storage.streams  # noqa: F401

        from .ocr import OcrUnavailable, create_ocr

        try:
            create_ocr()
            print("OCR: 사용 가능")
        except OcrUnavailable as e:
            print(f"OCR: 사용 불가 ({e})")
    print("selftest OK")
    return 0


def main(argv=None) -> int:
    if "--qt-hub" in (sys.argv[1:] if argv is None else argv):  # Qt 를 넣은 시험 exe 에서 허브 프로세스로 쓰인다
        from .qt.hub import main as hub_main
        return hub_main(sys.argv[1:] if argv is None else argv)
    ap = argparse.ArgumentParser(prog="Geodeonbar", description="거던바 PC")
    ap.add_argument("--image", metavar="PNG", help="스크린샷 1장을 분석하고 진단 파일을 이미지 옆에 저장")
    ap.add_argument("--selftest", action="store_true", help="패키징/모듈 점검")
    args = ap.parse_args(argv)

    _setup_logging()
    log = logging.getLogger("geodeonbar")

    try:
        if args.selftest:
            return _selftest()
        if args.image:
            return _run_image(args.image)

        from .capture import GameGrabber, enable_dpi_awareness

        enable_dpi_awareness()  # Tk 보다 먼저 (물리 픽셀 좌표 사용)

        from .ocr import create_ocr
        from .repository import PackRepository
        from .settings import Settings
        from .ui import App

        d = data_dir()
        repo = PackRepository(d)
        settings = Settings.load(d)
        app = App(
            repo,
            settings,
            ocr_factory=create_ocr,
            grabber_factory=lambda: GameGrabber(settings.window_titles, settings.monitor, settings.fallback_fullscreen, settings.process_names),
            diag_dir=app_dir() / "diagnostics",
        )
        app.run()
        return 0
    except Exception as e:  # noqa: BLE001
        log.exception("치명적 오류")
        try:  # 창 없는 exe 에서도 원인이 보이도록
            import tkinter
            from tkinter import messagebox

            r = tkinter.Tk()
            r.withdraw()
            messagebox.showerror("거던바 PC", f"실행 중 오류가 발생했습니다.\n{e!r}\n\n자세한 내용: {app_dir() / 'geodeonbar.log'}")
            r.destroy()
        except Exception:  # noqa: BLE001
            pass
        return 1
