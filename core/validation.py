"""Проверка настроек до запуска: понятные сообщения вместо ошибок ffmpeg."""
import os
import re

from core.filters import num
from core.photo import parse_size
from utils.constants import CITIES_GPS

_BITRATE_RE = re.compile(r"^\d+k$", re.I)


def _int(value, name, lo=None, hi=None):
    v = num(value, name, lo, hi)
    if v != int(v):
        raise ValueError(f"«{name}»: нужно целое число")
    return int(v)


def validate(s, mode="single"):
    """Список ошибок настроек (пустой, если всё в порядке). mode: single, batch, zip."""
    errors = []

    def check(fn, *args):
        try:
            fn(*args)
        except ValueError as e:
            errors.append(str(e))

    g = lambda name: getattr(s, name).get()

    if mode in ("single", "batch", "zip"):
        check(_int, g("crf"), "CRF", 0, 51)
        if not _BITRATE_RE.match(str(g("audio_bitrate")).strip()):
            errors.append("«Битрейт звука»: формат 128k")
        if g("target_size_enabled"):
            check(num, g("target_size_mb"), "Целевой размер, МБ", 0.1, 100000)
        if g("use_gop"):
            for key, name in (("gop_size", "GOP"), ("b_frames", "B-кадры"), ("ref_frames", "Опорные кадры")):
                check(_int, g(key), name, 0, 600)
        if g("limit_bitrate"):
            check(_int, g("max_bitrate"), "Предел битрейта", 1, 500)
        if g("use_scale"):
            check(_int, g("scale_w"), "Ширина", 16, 8192)
            check(_int, g("scale_h"), "Высота", 16, 8192)
        if g("use_fps"):
            check(num, g("fps_val"), "FPS", 1, 240)
        if g("use_trim") and not g("keep_timing"):
            check(num, g("trim_val"), "Обрезка, с", 0, 36000)
        if g("use_brightness"):
            check(num, g("brightness_val"), "Яркость", -1, 1)
        if g("use_contrast"):
            check(num, g("contrast_val"), "Контраст", -1000, 1000)
        if g("use_saturation"):
            check(num, g("saturation_val"), "Насыщенность", 0, 3)
        if g("use_gamma"):
            check(num, g("gamma_val"), "Гамма", 0.1, 10)
        if g("use_hue"):
            check(num, g("hue_val"), "Оттенок", -360, 360)
        if g("use_noise"):
            check(_int, g("noise_strength"), "Шум", 0, 100)
        if g("use_audio_pitch"):
            check(num, g("pitch_val"), "Питч", 0.5, 2)
        if g("use_color_time"):
            check(num, g("color_deviation_z"), "Отклонение цвета", 0, 0.5)
            check(num, g("color_interval"), "Интервал цвета, с", 0.02, 60)
            if not any(g(k) for k in ("use_gamma_time", "use_brightness_time", "use_contrast_time",
                                      "use_saturation_time", "use_hue_time")):
                errors.append("«Цвет по времени»: отметьте хотя бы один параметр")
        if g("use_audio_processing"):
            check(num, g("audio_strength"), "Сила обработки аудио", 0, 0.10)
        if g("use_noise_texture"):
            check(num, g("noise_opacity"), "Непрозрачность шума, %", 0, 10)
        if g("use_photo_overlay"):
            if not g("overlay_folder") or not os.path.isdir(g("overlay_folder")):
                errors.append("«Фото поверх видео»: выберите существующую папку с фотографиями")
            check(num, g("overlay_zoom"), "Зум фото, %", 10, 400)
            check(num, g("overlay_interval"), "Интервал фото, с", 0.02, 60)
            check(num, g("overlay_opacity"), "Прозрачность фото, %", 0, 100)
        if g("use_diff_control"):
            check(_int, g("min_diff_bits"), "Мин. разница, биты", 1, 64)
            check(_int, g("copy_attempts"), "Попыток на копию", 1, 10)

    if mode == "batch":
        try:
            batch_count = _int(g("batch_count"), "Количество копий", 1, 10000)
            if batch_count > len(CITIES_GPS):
                errors.append(
                    f"Для разных городов можно создать не больше {len(CITIES_GPS)} копий за пакет"
                )
        except ValueError as e:
            errors.append(str(e))
        if not g("batch_folder"):
            errors.append("Выберите папку результата для пакетного режима")

    if mode == "zip":
        check(parse_size, g("photo_target_size"))

    return errors
