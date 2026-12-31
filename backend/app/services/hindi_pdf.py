"""Shape Hindi fields before placing them in ReportLab tables."""
import io
import os
import struct
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, features
from reportlab.platypus import Image as PDFImage

from app.config import settings

SIZE = 48


def _windows_text(text: str) -> Image.Image:
    """Use the Windows text shaper when the Pillow wheel has no RAQM."""
    import ctypes as c
    from ctypes import wintypes as w

    gdi = c.WinDLL("gdi32", use_last_error=True)

    def bind(name, result, *args):
        fn = getattr(gdi, name)
        fn.argtypes, fn.restype = args, result
        return fn

    handle = w.HANDLE
    dc = bind("CreateCompatibleDC", handle, handle)(None)
    select = bind("SelectObject", handle, handle, handle)
    delete = bind("DeleteObject", w.BOOL, handle)
    font = bitmap = None
    try:
        create = bind("CreateFontW", handle, *([c.c_int] * 13), w.LPCWSTR)
        font = create(-SIZE, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 4, 0, "Nirmala UI")
        if not font or not select(dc, font):
            raise OSError("Cannot select Nirmala UI")
        extent = w.SIZE()
        length = len(text.encode("utf-16-le")) // 2
        measure = bind("GetTextExtentPoint32W", w.BOOL, handle, w.LPCWSTR,
                       c.c_int, c.POINTER(w.SIZE))
        if not measure(dc, text, length, c.byref(extent)):
            raise OSError("Cannot measure Hindi field")
        width, height = extent.cx + SIZE, extent.cy + SIZE
        info = struct.pack("<IiiHHIIiiII", 40, width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
        bits = c.c_void_p()
        dib = bind("CreateDIBSection", handle, handle, c.c_char_p, w.UINT,
                   c.POINTER(c.c_void_p), handle, w.DWORD)
        bitmap = dib(dc, info, 0, c.byref(bits), None, 0)
        if not bitmap or not select(dc, bitmap):
            raise OSError("Cannot allocate certificate image")
        c.memset(bits, 255, width * height * 4)
        draw = bind("TextOutW", w.BOOL, handle, c.c_int, c.c_int, w.LPCWSTR, c.c_int)
        if not draw(dc, 8, 8, text, length):
            raise OSError("Cannot shape Hindi field")
        gdi.GdiFlush()
        return Image.frombytes("RGB", (width, height), c.string_at(bits, width * height * 4),
                               "raw", "BGRX")
    finally:
        bind("DeleteDC", w.BOOL, handle)(dc)
        if bitmap:
            delete(bitmap)
        if font:
            delete(font)


def render_text(text: str) -> Image.Image:
    if os.name == "nt" and not features.check("raqm"):
        image = _windows_text(text)
    else:
        font_file = settings.hindi_font_path or (
            "C:/Windows/Fonts/Nirmala.ttc" if os.name == "nt" else
            "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf"
        )
        if not features.check("raqm") or not Path(font_file).is_file():
            raise RuntimeError("Hindi certificates need a Devanagari font and Pillow RAQM")
        font = ImageFont.truetype(font_file, SIZE, layout_engine=ImageFont.Layout.RAQM)
        left, top, right, bottom = font.getbbox(text)
        image = Image.new("RGB", (right-left+8, bottom-top+8), "white")
        ImageDraw.Draw(image).text((4-left, 4-top), text, fill="black", font=font)
    bounds = image.convert("L").point(lambda value: 255-value).getbbox()
    if not bounds:
        raise ValueError("Empty certificate field")
    return image.crop(bounds)


def pdf_field(text: str):
    if not any("\u0900" <= ch <= "\u097f" for ch in text):
        return text
    image = render_text(" ".join(text.split()))
    buf = io.BytesIO()
    image.save(buf, "PNG")
    buf.seek(0)
    scale = min(10 / SIZE, 139 / image.width)
    return PDFImage(buf, width=image.width * scale, height=image.height * scale)
