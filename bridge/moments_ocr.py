"""In-memory Windows OCR for the Moments publishing adapter."""
import asyncio


class MomentsOCRError(RuntimeError):
    pass


class MomentsOCR:
    @staticmethod
    def _bgra_bytes(image):
        """PIL 图转 BGRA8 原始像素，直接喂 SoftwareBitmap，不再经解码器。"""
        raw = image.convert('RGBA').tobytes()
        buf = bytearray(raw)
        # PIL 只有 RGBA；Windows 要 BGRA，就地换首尾两个字节通道。
        buf[0::4], buf[2::4] = raw[2::4], raw[0::4]
        return bytes(buf)

    @classmethod
    def recognize(cls, image):
        from wechatauto.param import WxParam
        if not getattr(WxParam, 'ENABLE_OCR', True):
            return []

        from winsdk.windows.media.ocr import OcrEngine
        from winsdk.windows.graphics.imaging import (
            SoftwareBitmap, BitmapPixelFormat, BitmapAlphaMode)
        from winsdk.windows.security.cryptography import CryptographicBuffer

        async def run():
            engine = OcrEngine.try_create_from_user_profile_languages()
            if engine is None:
                raise RuntimeError('Windows OCR language unavailable')
            # 2026-12-15 实测：BitmapDecoder.create_async(InMemoryRandomAccessStream)
            # 在本机（winsdk + Python 3.12）永远不返回，8s 超时后整条朋友圈发表流程
            # 报 ocr_transport_error。改成 SoftwareBitmap 直接吃 BGRA 字节，绕开解码器，
            # 同一张图实测几百毫秒出结果，也不在临时目录留截图。
            buffer = CryptographicBuffer.create_from_byte_array(cls._bgra_bytes(image))
            bitmap = SoftwareBitmap.create_copy_from_buffer(
                buffer, BitmapPixelFormat.BGRA8, image.width, image.height,
                BitmapAlphaMode.PREMULTIPLIED)
            try:
                result = await engine.recognize_async(bitmap)
                lines = []
                for line in result.lines:
                    text = ''.join(line.text.split())
                    if not text or not line.words:
                        continue
                    # 用整行边界，避免中文被分成单字后只取到第一个字。
                    boxes = [word.bounding_rect for word in line.words]
                    x, y = min(r.x for r in boxes), min(r.y for r in boxes)
                    right = max(r.x + r.width for r in boxes)
                    bottom = max(r.y + r.height for r in boxes)
                    lines.append((text, int(x), int(y), int(right - x), int(bottom - y)))
                return lines
            finally:
                bitmap.close()

        # 失败交给发表流程显示具体错误，不能伪装成菜单没有文字。
        try:
            return asyncio.run(asyncio.wait_for(run(), timeout=8))
        except Exception as exc:
            raise MomentsOCRError('Moments OCR failed') from exc