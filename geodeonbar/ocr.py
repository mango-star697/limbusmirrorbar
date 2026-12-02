"""OCR 백엔드. Windows 10/11 내장 OCR(Windows.Media.Ocr)을 사용한다.

한국어 OCR 이 동작하려면 Windows 에 한국어 언어 팩(OCR 포함)이 설치돼 있어야 한다.
(설정 > 시간 및 언어 > 언어 및 지역 > 한국어 > 언어 옵션) 한국어 Windows 는 보통 이미 설치돼 있다.
"""
from __future__ import annotations

import asyncio
import sys

from PIL import Image


class OcrUnavailable(RuntimeError):
    pass


class WindowsOcr:
    def __init__(self, lang: str = "ko"):
        if sys.platform != "win32":
            raise OcrUnavailable("Windows 내장 OCR 은 Windows 에서만 사용할 수 있습니다.")
        try:
            from winrt.windows.globalization import Language
            from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
            from winrt.windows.media.ocr import OcrEngine
            from winrt.windows.storage.streams import DataWriter
        except Exception as e:  # pragma: no cover - Windows 전용
            raise OcrUnavailable(f"winrt 모듈을 불러오지 못했습니다: {e!r}") from e

        self._SoftwareBitmap = SoftwareBitmap
        self._BitmapPixelFormat = BitmapPixelFormat
        self._DataWriter = DataWriter

        engine = None
        for tag in (lang, "ko-KR"):
            try:
                if OcrEngine.is_language_supported(Language(tag)):
                    engine = OcrEngine.try_create_from_language(Language(tag))
                    if engine is not None:
                        break
            except Exception:
                continue
        if engine is None:
            raise OcrUnavailable(
                "한국어 OCR 을 사용할 수 없습니다. Windows 설정 > 시간 및 언어 > 언어 및 지역에서 "
                "한국어 언어 팩(OCR 포함)을 설치해 주세요."
            )
        self.engine = engine

    @staticmethod
    async def _await(op):
        return await op

    def recognize(self, img: Image.Image) -> str:
        rgba = img.convert("RGBA")
        writer = self._DataWriter()
        writer.write_bytes(rgba.tobytes())
        sb = self._SoftwareBitmap.create_copy_from_buffer(
            writer.detach_buffer(), self._BitmapPixelFormat.RGBA8, rgba.width, rgba.height
        )
        result = asyncio.run(self._await(self.engine.recognize_async(sb)))
        lines = [ln.text for ln in result.lines]
        return "\n".join(lines) if lines else (result.text or "")


def create_ocr(lang: str = "ko") -> WindowsOcr:
    return WindowsOcr(lang)
