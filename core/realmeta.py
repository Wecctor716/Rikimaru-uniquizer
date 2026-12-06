"""Метаданные в той же структуре, что пишет настоящий iPhone.

Раньше Make, Model, GPS, объектив и дата записывались через exiftool в XMP и
UserData. В файле с iPhone XMP нет совсем: всё лежит в QuickTime Keys
(com.apple.quicktime.*), контейнер имеет бренд «qt», а даты в заголовках
хранятся в UTC. Здесь значения собираются в ключи для ffmpeg, так что файл
получается в одной и той же структуре с самого начала.
"""
import random
import struct
from datetime import datetime, timezone

import re

from utils.constants import CITY_ELEVATION, LENS_TABLE
from utils.helpers import (
    get_random_utc_last_week, to_city_time, get_random_device, get_random_ios_version,
    get_gps_for_city, jitter_gps, format_iso6709, build_lens_model,
)

KEY = "com.apple.quicktime."


def pick_lens(model, randomize=True):
    """Камера, которая действительно есть у модели: (эквивалент 35 мм, фокус мм, диафрагма)."""
    m = re.match(r"iPhone (\d+)", model)
    gen = m.group(1) if m else "ipad"
    table = LENS_TABLE.get(gen) or LENS_TABLE["16"]
    variant = "promax" if "Pro Max" in model else "pro" if "Pro" in model else "base"
    options = table.get(variant) or table.get("pro" if variant == "promax" else "base") or table["base"]
    if not randomize:
        options = options[:1]  # основная камера
    _, eq, real, f = random.choices(options, weights=[o[0] for o in options])[0]
    return eq, real, f


def realistic_altitude(city, wide=True):
    """Высота рядом с типичной для города: без 400 м в Сингапуре."""
    base = CITY_ELEVATION.get(city, 50)
    return round(max(0.5, base + (random.uniform(-8, 35) if wide else random.uniform(-2, 2))), 3)


def build_real_metadata_args(random_time=True, random_device=True, random_focal=True,
                             random_aperture=True, random_ios=True, random_gps=True,
                             random_altitude=True, city=None):
    """Возвращает (аргументы ffmpeg, краткое описание для журнала, момент съёмки в UTC)."""
    utc = get_random_utc_last_week() if random_time else datetime.now(timezone.utc)
    local = to_city_time(utc, city if random_gps else None)

    # creation_time ffmpeg не получает: в режиме Keys он попал бы в файл отдельной
    # записью, которой у iPhone нет. Даты в заголовках прописывает finalize_quicktime
    args = ["-metadata:s:v", "handler_name=VideoHandler",
            "-metadata:s:a", "handler_name=SoundHandler"]
    notes = [local.strftime("%Y-%m-%d %H:%M %z")]

    def key(name, value):
        args.extend(["-metadata", f"{KEY}{name}={value}"])

    model = None
    if random_device:
        model = get_random_device()
        key("make", "Apple")
        key("model", model)
        eq, real_focal, aperture = pick_lens(model, randomize=bool(random_focal or random_aperture))
        key("camera.lens_model", build_lens_model(model, real_focal, aperture))
        key("camera.focal_length.35mm_equivalent", eq)
        key("creationdate", local.strftime("%Y-%m-%dT%H:%M:%S%z"))
        key("full-frame-rate-playback-intent", "1")
        notes.append(model)

    if random_ios:
        key("software", get_random_ios_version(model))

    if random_gps and city:
        lat, lon = jitter_gps(*get_gps_for_city(city))
        altitude = realistic_altitude(city, wide=bool(random_altitude))
        key("location.ISO6709", format_iso6709(lat, lon, altitude))
        key("location.accuracy.horizontal", f"{random.uniform(3.5, 65.0):.6f}")
        notes.append(city)

    return args, " · ".join(notes), utc


MAC_EPOCH = 2082844800  # секунд между 1904-01-01 и 1970-01-01


def _set_dates(data, f, base, name, sizes, ts):
    """Записывает время создания и изменения во все боксы name. Возвращает их число."""
    count, i = 0, 0
    while True:
        i = data.find(name, i)
        if i < 0:
            break
        if i >= 4 and int.from_bytes(data[i - 4:i], "big") in sizes:
            width = 8 if data[i + 4] == 1 else 4
            f.seek(base + i + 8)
            f.write(ts.to_bytes(width, "big") * 2)
            count += 1
        i += 4
    return count


def _patch_ftyp(f, total):
    """ftyp как у файлов-эталонов: major qt, версия 0, совместимый бренд только qt.

    Размер заголовка сохраняется: лишнее место занимает бокс free (как в файлах
    с iPhone), поэтому смещения данных не меняются.
    """
    f.seek(0)
    head = f.read(8)
    if len(head) < 8:
        return False
    size, typ = struct.unpack(">I4s", head)
    if typ != b"ftyp" or size < 20 or size > total or (size - 16) % 4:
        return False
    rest = size - 20
    body = b"qt  " + b"\x00\x00\x00\x00"
    if rest == 0 or rest >= 8:
        out = struct.pack(">I4s", 20, b"ftyp") + body + b"qt  "
        if rest:
            out += struct.pack(">I4s", rest, b"free") + b"\x00" * (rest - 8)
    else:  # остаток меньше заголовка бокса: заполняем список брендов
        out = struct.pack(">I4s", size, b"ftyp") + body + b"qt  " * ((size - 16) // 4)
    f.seek(0)
    f.write(out)
    return True


def _fix_btrt(data, f, base):
    """Если средний битрейт в блоке btrt равен нулю, ставит его равным максимальному.

    В режиме CRF ffmpeg пишет avg=0, а у файлов-эталонов эти значения совпадают.
    Размер блока не меняется. Возвращает число исправленных блоков.
    """
    fixed, i = 0, 0
    while True:
        i = data.find(b"btrt", i)
        if i < 0:
            break
        if i >= 4 and i + 16 <= len(data) and int.from_bytes(data[i - 4:i], "big") == 20:
            peak, avg = data[i + 8:i + 12], data[i + 12:i + 16]
            if avg == b"\x00\x00\x00\x00" and peak != avg:
                f.seek(base + i + 12)
                f.write(peak)
                fixed += 1
        i += 4
    return fixed


def finalize_quicktime(path, utc=None):
    """Прописывает даты в заголовках и убирает последние следы кодировщика.

    Правки идут прямо в moov, размер файла и кадры не меняются. Читается
    только moov, поэтому большие файлы не загружаются в память.
    utc: момент съёмки (datetime в UTC); без него берётся текущее время.
    Возвращает словарь с числом изменённых записей.
    """
    utc = utc or datetime.now(timezone.utc)
    ts = int(utc.timestamp()) + MAC_EPOCH
    result = {"compressor": 0, "vendor": 0, "dates": 0, "ftyp": False, "bitrate": 0}
    with open(path, "r+b") as f:
        f.seek(0, 2)
        total = f.tell()
        result["ftyp"] = _patch_ftyp(f, total)
        pos = 0
        moov = None
        while pos + 8 <= total:
            f.seek(pos)
            size, typ = struct.unpack(">I4s", f.read(8))
            header = 8
            if size == 1:
                size = struct.unpack(">Q", f.read(8))[0]
                header = 16
            elif size == 0:
                size = total - pos
            if size < header:
                return result
            if typ == b"moov":
                moov = (pos + header, pos + size)
                break
            pos += size
        if not moov:
            return result

        f.seek(moov[0])
        data = f.read(moov[1] - moov[0])
        base = moov[0]

        # даты: фильм, дорожки, медиа (везде одно и то же время в UTC)
        result["dates"] = (_set_dates(data, f, base, b"mvhd", (108, 120), ts)
                           + _set_dates(data, f, base, b"tkhd", (92, 104), ts)
                           + _set_dates(data, f, base, b"mdhd", (32, 44), ts))

        result["bitrate"] = _fix_btrt(data, f, base)

        # имя кодировщика и vendor в описании видео
        i = 0
        while True:
            i = data.find(b"stsd", i)
            if i < 0:
                break
            entry = i + 4 + 8  # версия/флаги и счётчик записей
            if entry + 82 <= len(data):
                esize, etype = struct.unpack(">I4s", data[entry:entry + 8])
                if etype in (b"avc1", b"avc3", b"hvc1", b"hev1") and esize >= 86:
                    if any(data[entry + 50:entry + 82]):
                        f.seek(base + entry + 50)
                        f.write(b"\x00" * 32)
                        result["compressor"] += 1
                    if any(data[entry + 20:entry + 24]):
                        f.seek(base + entry + 20)
                        f.write(b"\x00" * 4)
                        result["vendor"] += 1
            i += 4
    return result
