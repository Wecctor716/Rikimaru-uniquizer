"""Обработка фото: размер, лёгкая обрезка, пересохранение без метаданных."""
import os
import random
import re

from PIL import Image, ImageOps

SAVE_FORMATS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}
_SIZE_RE = re.compile(r"^\s*(\d+)\s*[xXхХ×*]\s*(\d+)\s*$")  # допускаем кириллическую «х»


def parse_size(text):
    """«1080x1350» -> (1080, 1350). Пустая строка -> None. Иначе ValueError."""
    text = (text or "").strip()
    if not text:
        return None
    m = _SIZE_RE.match(text)
    if not m or int(m.group(1)) < 1 or int(m.group(2)) < 1:
        raise ValueError(f"Размер фото «{text}»: нужен формат ШxВ, например 1080x1350")
    return int(m.group(1)), int(m.group(2))


def process_photo(src, dst, target=None, remove_meta=True):
    """Сохраняет обработанную копию фото. Ошибки поднимаются наружу.

    target: (ширина, высота) или None. Фото вписывается в размер с чёрными полями.
    remove_meta: пиксели копируются в новый снимок, поэтому EXIF, GPS и профили
    не переносятся; без удаления EXIF сохраняется.
    """
    with Image.open(src) as opened:
        img = ImageOps.exif_transpose(opened)   # поворот по EXIF, пока он ещё есть
        exif = None if remove_meta else img.info.get("exif")
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        if remove_meta:
            clean = Image.new(img.mode, img.size)
            clean.paste(img)
            img = clean
        else:
            img.load()

    if target:
        img = ImageOps.pad(img, target, method=Image.Resampling.LANCZOS, color="black")

    crop = random.randint(1, 3)
    w, h = img.size
    if w > crop * 2 and h > crop * 2:
        img = img.crop((crop, crop, w - crop, h - crop))

    fmt = SAVE_FORMATS.get(os.path.splitext(dst)[1].lower(), "JPEG")
    opts = {}
    if fmt == "PNG":
        opts["optimize"] = True
    else:
        opts["quality"] = random.randint(88, 96)
        if fmt == "JPEG":
            opts["optimize"] = True
            if img.mode != "RGB":
                img = img.convert("RGB")
    if exif:
        opts["exif"] = exif
    img.save(dst, fmt, **opts)
