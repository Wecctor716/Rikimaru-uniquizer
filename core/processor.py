"""Сборка команд ffmpeg. Одна команда на все режимы: одиночный, пакетный и ZIP."""
import os
import random
import uuid
from datetime import datetime

from core import filters
from core.probe import probe_audio, probe_video
from core.realmeta import build_real_metadata_args
from utils.constants import CITIES_GPS
from utils.helpers import (
    get_random_date_last_week, get_random_device, get_random_ios_version,
    get_random_aperture, get_random_focal_length, get_random_altitude,
    get_gps_for_city, format_gps_coordinates, build_lens_model,
)

BITEXACT = ["-fflags", "+bitexact", "-flags:v", "+bitexact", "-flags:a", "+bitexact"]
QT_CONTAINER = ["-f", "mp4", "-brand", "qt  "]
DEFAULT_SAMPLE_RATE = 44100


def _legacy_metadata_args(random_time=True, random_device=True, random_focal=True,
                          random_aperture=True, random_ios=True, random_gps=True,
                          random_altitude=True, city=None):
    """Метаданные прежним способом (простые теги ffmpeg), когда режим iPhone выключен.

    city=None — случайный город из списка.
    """
    args = []
    date = get_random_date_last_week() if random_time else datetime.now()
    args += ["-metadata", f"creation_time={date.strftime('%Y-%m-%dT%H:%M:%S.000000Z')}"]
    args += ["-metadata", f"date={date.strftime('%Y:%m:%d %H:%M:%S')}"]

    if random_device:
        model = get_random_device()
        args += ["-metadata", "make=Apple", "-metadata", f"model={model}"]
        focal_35mm, real_focal = get_random_focal_length() if random_focal else ("26mm", 1.78)
        aperture = get_random_aperture() if random_aperture else 1.78
        args += ["-metadata", f"lens_model={build_lens_model(model, real_focal, aperture)}"]
        args += ["-metadata", f"focal_length_in_35mm_format={focal_35mm.replace('mm', '')}"]

    if random_ios:
        args += ["-metadata", f"software={get_random_ios_version()}"]

    if random_gps:
        if city is None:
            city = random.choice(list(CITIES_GPS.keys()))
        lat, lon = get_gps_for_city(city)
        altitude = get_random_altitude() if random_altitude else 143.902
        args += ["-metadata", f"location={format_gps_coordinates(lat, lon, altitude)}"]
        args += ["-metadata", f"location-eng={lat:+.6f}{lon:+.6f}"]
        args += ["-metadata", f"gps_altitude={altitude:.3f} m"]

    args += ["-metadata", "handler_name=SoundHandler"]
    args += ["-metadata", "handler_type=Metadata Tags"]
    return args


def _strip_encoder_traces():
    """Убирает теги кодировщика и метаданные исходника."""
    return ["-map_metadata", "-1",
            "-metadata", "encoder=", "-metadata:g", "encoder=",
            "-metadata:s:v", "encoder=", "-metadata:s:a", "encoder=",
            "-metadata:s:v", "compressor_name="]


class VideoProcessor:
    """Строит команды ffmpeg.

    settings — объект с полями .get() (снимок настроек окна, см. core.config).
    log — функция для сообщений пользователю.
    """

    def __init__(self, settings, log=None):
        self.s = settings
        self.log = log or (lambda text: None)
        self.meta_times = {}  # путь выходного файла -> момент съёмки (UTC)
        self.meta_cities = {}  # путь выходного файла -> город в метаданных
        self._city_deck = []
        self._batch_cities = {}  # номер копии -> город (стабилен при повторных попытках)

    # ------------------------------------------------------------ вспомогательное

    def _keep_timing(self):
        return bool(self.s.keep_timing.get())

    def _real_meta(self):
        return bool(self.s.real_metadata.get())

    def _city(self, force_unique=False, index=0):
        """Город для метаданных файла.

        При «Случайном городе» города берутся из перемешанной колоды: пока не
        пройдены все, в пакете и в ZIP ни один не повторяется.
        """
        if force_unique and index in self._batch_cities:
            return self._batch_cities[index]
        if not force_unique and not self.s.random_city.get():
            return self.s.selected_city.get()
        if not self._city_deck:
            self._city_deck = list(CITIES_GPS.keys())
            random.shuffle(self._city_deck)
        city = self._city_deck.pop()
        if force_unique:
            self._batch_cities[index] = city
        return city

    @staticmethod
    def _hevc_tag(codec):
        """Apple-совместимый тег hvc1 для HEVC (по умолчанию ffmpeg ставит hev1)."""
        return ["-tag:v", "hvc1"] if ("265" in codec or "hevc" in codec) else []

    @staticmethod
    def _lock_audio_length(path):
        """(частота, фильтр), возвращающий звуку исходную длину, или None.

        Что бы ни делали питч или темп, звук дополняется тишиной или
        подрезается до исходного числа семплов.
        """
        info = probe_audio(path)
        if not info:
            return None
        sr, n = info
        return sr, f"apad=whole_len={n},atrim=end_sample={n}"

    def _audio_args(self, input_path, index):
        """Аргументы -af. Пустой список, если звук не трогаем."""
        s = self.s
        if not (s.use_audio_pitch.get() or s.use_audio_processing.get()):
            return []
        if self._keep_timing():
            lock = self._lock_audio_length(input_path)
            if not lock:
                self.log("⚠️ Не удалось прочитать звук исходника: обработка звука пропущена, длительности сохранены")
                return []
            sr, tail = lock
        else:
            info = probe_audio(input_path)
            sr, tail = (info[0] if info else DEFAULT_SAMPLE_RATE), None
        af = filters.audio_filters(s, index, sr, tail)
        return ["-af", ",".join(af)] if af else []

    # ------------------------------------------------------------ команда

    def build_ffmpeg_command(self, output_path, index=0, boost=0, input_path=None,
                             pass_number=None, passlogfile=None, target_bitrate=None):
        """Команда для одного файла. boost > 0 усиливает правки (контроль различий).

        input_path — другой исходник вместо поля «Исходное видео» (видео из ZIP);
        все настройки окна применяются к нему так же.
        """
        s = self.s
        inp = input_path or s.input_file.get()
        if not inp or not output_path:
            raise ValueError("Укажите входной и выходной файлы")
        if not os.path.exists(inp):
            raise ValueError(f"Файл не найден: {inp}")

        cmd = ["ffmpeg", "-y"] + BITEXACT

        if s.use_trim.get():
            if self._keep_timing():
                self.log("ℹ️ Обрезка пропущена: включено сохранение длительностей")
            else:
                cmd += ["-ss", s.trim_val.get()]

        cmd += ["-i", inp]

        photos, dims = [], None
        overlay_on = bool(s.use_photo_overlay.get() and s.overlay_folder.get())
        if overlay_on or boost:
            video = probe_video(inp)
            dims = video[:2] if video else None

        vf = filters.video_filters(s, index, dims, boost)

        if overlay_on:
            photos = filters.pick_overlay_photos(s.overlay_folder.get())
            if not photos:
                self.log("⚠️ В папке нет фото JPG, PNG или WebP: наложение пропущено")
            elif not dims:
                self.log("⚠️ Не удалось прочитать размер видео: наложение пропущено")
                photos = []
        for p in photos:
            cmd += ["-loop", "1", "-i", p]

        if s.use_fps.get():
            cmd += ["-r", s.fps_val.get()]

        if photos:
            graph, label = filters.overlay_graph(s, vf, photos, dims)
            cmd += ["-filter_complex", graph, "-map", f"[{label}]", "-map", "0:a:0?"]
        elif vf:
            cmd += ["-vf", ",".join(vf)]

        codec = s.codec.get()
        cmd += ["-c:v", codec]
        if target_bitrate:
            cmd += ["-b:v", target_bitrate]
        else:
            cmd += ["-crf", s.crf.get()]
        cmd += ["-preset", s.preset.get()]
        if s.use_gop.get():
            cmd += ["-g", s.gop_size.get(), "-bf", s.b_frames.get(), "-refs", s.ref_frames.get()]
            if s.random_i_frames.get():
                cmd += ["-sc_threshold", str(random.randint(0, 100))]
        if s.limit_bitrate.get():
            max_br = int(s.max_bitrate.get()) * 1000
            cmd += ["-maxrate", f"{max_br}k", "-bufsize", f"{max_br * 2}k"]
        real = self._real_meta()
        if real:
            cmd += self._hevc_tag(codec)

        # Первый проход нужен только для анализа видеопотока. Метаданные и
        # аудио добавляются во второй проход, чтобы не тратить на них время.
        if pass_number == 1:
            cmd += ["-an", "-pass", "1", "-passlogfile", passlogfile,
                    "-f", "null", os.devnull]
            return cmd
        if pass_number == 2:
            cmd += ["-pass", "2", "-passlogfile", passlogfile]

        cmd += self._audio_args(inp, index)
        cmd += ["-c:a", "aac", "-b:a", s.audio_bitrate.get()]

        cmd += _strip_encoder_traces()
        cmd += ["-movflags", "+faststart+use_metadata_tags" if real else "+faststart+disable_chpl"]

        batch_copy = bool(s.batch_mode.get() and index > 0)
        # В пакетном режиме город является частью гарантии уникальности и не
        # зависит от состояния переключателя «Случайный город».
        city = self._city(force_unique=batch_copy, index=index)
        self.meta_cities[output_path] = city
        if real:
            on = bool(s.replace_metadata.get() or batch_copy)
            meta_args, note, utc = build_real_metadata_args(
                random_time=on and s.random_time.get(),
                random_device=on and s.random_device.get(),
                random_focal=s.random_focal.get(),
                random_aperture=s.random_aperture.get(),
                random_ios=on and s.random_ios.get(),
                random_gps=batch_copy or (on and s.random_gps.get()),
                random_altitude=s.random_altitude.get(),
                city=city)
            cmd += meta_args
            if batch_copy:
                cmd += ["-metadata", f"com.apple.quicktime.content.identifier={uuid.uuid4()}"]
            self.meta_times[output_path] = utc
            self.log("🏷️ Метаданные: " + note)
            cmd += BITEXACT + QT_CONTAINER
        elif s.replace_metadata.get() or batch_copy:
            cmd += _legacy_metadata_args(
                random_time=s.random_time.get(), random_device=s.random_device.get(),
                random_focal=s.random_focal.get(), random_aperture=s.random_aperture.get(),
                random_ios=s.random_ios.get(), random_gps=batch_copy or s.random_gps.get(),
                random_altitude=s.random_altitude.get(), city=city)
            if batch_copy:
                cmd += ["-metadata", f"content_identifier={uuid.uuid4()}"]
        return cmd + [output_path]
