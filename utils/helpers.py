from datetime import datetime, timedelta, timezone
import random
import re
from .constants import (CITIES_GPS, APPLE_DEVICES, IOS_VERSIONS, CAMERA_SPECS,
                        CITY_TZ, IOS_MIN_MAJOR)


# ---- прежний режим метаданных (exiftool и простые теги ffmpeg) ----

def get_random_date_last_week():
    now = datetime.now()
    days_ago = random.randint(0, 7)
    return now - timedelta(days=days_ago, hours=random.randint(0, 23),
                          minutes=random.randint(0, 59), seconds=random.randint(0, 59))


def get_random_device():
    return random.choice(APPLE_DEVICES)


def get_random_ios_version(model=None):
    """Версия iOS. Если задана модель, берётся версия, на которой она могла выйти."""
    versions = IOS_VERSIONS
    if model:
        m = re.match(r"iPhone (\d+)", model)
        min_major = IOS_MIN_MAJOR.get(m.group(1), 17) if m else 17
        versions = [v for v in IOS_VERSIONS if int(v.split(".")[0]) >= min_major] or IOS_VERSIONS
    return random.choice(versions)


def get_random_aperture():
    return round(random.uniform(1.5, 2.8), 2)


def get_random_focal_length():
    focal_35mm = random.choice(list(CAMERA_SPECS.keys()))
    real_min, real_max = CAMERA_SPECS[focal_35mm]
    real_focal = round(random.uniform(real_min, real_max), 3)
    return focal_35mm, real_focal


def get_random_altitude():
    return round(random.uniform(0, 500), 3)


def get_gps_for_city(city_name):
    return CITIES_GPS.get(city_name, (40.7128, -74.0060))


def format_gps_coordinates(lat, lon, altitude):
    lat_deg = int(abs(lat))
    lat_min = int((abs(lat) - lat_deg) * 60)
    lat_sec = ((abs(lat) - lat_deg) * 60 - lat_min) * 60
    lat_dir = "N" if lat >= 0 else "S"

    lon_deg = int(abs(lon))
    lon_min = int((abs(lon) - lon_deg) * 60)
    lon_sec = ((abs(lon) - lon_deg) * 60 - lon_min) * 60
    lon_dir = "E" if lon >= 0 else "W"

    return f"{lat_deg} deg {lat_min}' {lat_sec:.2f}\" {lat_dir}, {lon_deg} deg {lon_min}' {lon_sec:.2f}\" {lon_dir}, {altitude:.3f} m Above Sea Level"


def make_even(num):
    return num if num % 2 == 0 else num - 1


def build_lens_model(model, real_focal, aperture):
    if "iPad" in model:
        return f"{model} camera {real_focal}mm f/{aperture}"
    return f"{model} back camera {real_focal}mm f/{aperture}"


# ---- реалистичные метаданные (QuickTime Keys, как у iPhone), основной режим ----

def get_random_utc_last_week():
    """Случайный момент за последнюю неделю, в UTC."""
    return datetime.now(timezone.utc) - timedelta(
        days=random.randint(0, 7), hours=random.randint(0, 23),
        minutes=random.randint(0, 59), seconds=random.randint(0, 59))


def to_city_time(utc_dt, city=None):
    """Местное время города (или времени компьютера, если город не задан)."""
    if city:
        try:
            from zoneinfo import ZoneInfo
            return utc_dt.astimezone(ZoneInfo(CITY_TZ.get(city, "UTC")))
        except Exception:
            pass
    return utc_dt.astimezone()


def jitter_gps(lat, lon, radius_deg=0.04):
    """Сдвиг от центра города, чтобы у всех копий не было одной точки."""
    return (round(lat + random.uniform(-radius_deg, radius_deg), 4),
            round(lon + random.uniform(-radius_deg, radius_deg), 4))


def format_iso6709(lat, lon, altitude):
    """Формат com.apple.quicktime.location.ISO6709: +55.7359+037.4988+143.934/"""
    return f"{lat:+08.4f}{lon:+09.4f}{altitude:+.3f}/"
