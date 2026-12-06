"""Рабочий конвейер: одиночное видео, пакет копий, ZIP-архив.

Не зависит от tkinter: окно передаёт снимок настроек и функции log/progress.
Все методы run_* блокирующие, их вызывают из рабочего потока.
"""
import os
import shutil
import tempfile
import uuid
import zipfile

from core.metadata import MetadataManager
from core.photo import parse_size, process_photo
from core.processor import VideoProcessor
from core.runner import FFmpegRunner, probe_duration
from core.vhash import distance, video_hash
from utils.constants import PHOTO_EXTENSIONS, VIDEO_EXTENSIONS


class Pipeline:
    def __init__(self, settings, log=None, progress=None):
        self.s = settings
        self._log = log or (lambda text: None)
        self._progress = progress or (lambda frac, speed="": None)
        self.processor = VideoProcessor(settings, self._log)
        self.metadata = MetadataManager(settings, self.processor)
        self.runner = FFmpegRunner()
        self._accepted = []  # отпечатки принятых копий пакета

    # ------------------------------------------------------------ управление

    @property
    def cancelled(self):
        return self.runner.cancelled

    def cancel(self):
        self.runner.cancel()

    def log(self, text):
        self._log(text)

    # ------------------------------------------------------------ один файл

    def _encode(self, cmd, duration, lo=0.0, hi=1.0):
        """Запускает ffmpeg; прогресс файла переводится в диапазон lo…hi общего."""
        def on_progress(frac, speed):
            self._progress(lo + (hi - lo) * frac, speed)

        code, tail = self.runner.run(cmd, duration, on_progress)
        if code != 0 and not self.cancelled:
            self.log("❌ ffmpeg завершился с ошибкой:")
            for line in tail[-6:]:
                self.log("   " + line)
        return code == 0

    def _finish(self, path):
        self.metadata.apply_exiftool_postprocessing(path, self.log)

    def _attempt_path(self, output, n):
        stem, ext = os.path.splitext(output)
        return f"{stem}.~try{n}{ext or '.mp4'}"

    def _encode_video(self, output, index, duration, lo, hi, source_path=None):
        """Кодирует видео, при включённом контроле различий повторяет попытки.

        Возвращает True, если итоговый файл записан. Принятый отпечаток
        копии запоминается для сравнения со следующими копиями пакета.
        source_path — исходник вместо поля «Исходное видео» (видео из ZIP).
        """
        s = self.s
        src = source_path or s.input_file.get()
        control = bool(s.use_diff_control.get())
        measure = control or bool(s.use_videohash.get())
        if not measure:
            if not self._encode_target_size(output, index, duration, lo, hi, src):
                return False
            self._finish(output)
            return True

        min_bits = int(s.min_diff_bits.get()) if control else 0
        attempts = int(s.copy_attempts.get()) if control else 1
        source = video_hash(src, duration)
        if source is None:
            self.log("⚠️ Не удалось прочитать кадры исходника: сравнение пропущено")
            ok = self._encode_target_size(output, index, duration, lo, hi, src)
            if ok:
                self._finish(output)
            return ok

        refs = [("исходник", source)] + [(f"копия {i + 1}", h) for i, h in enumerate(self._accepted)]
        best = None  # (расстояние, путь, отпечаток)
        span = (hi - lo) / attempts
        for n in range(1, attempts + 1):
            if self.cancelled:
                break
            path = self._attempt_path(output, n)
            if attempts > 1:
                self.log(f"🔁 Попытка {n}/{attempts}" + (f", усиление {n - 1}" if n > 1 else ""))
            attempt_lo = lo + span * (n - 1)
            attempt_hi = lo + span * n
            if bool(s.target_size_enabled.get()):
                encoded = self._encode_target_size(
                    path, index, duration, attempt_lo, attempt_hi, src, boost=n - 1)
            else:
                cmd = self.processor.build_ffmpeg_command(path, index, boost=n - 1, input_path=src)
                encoded = self._encode(cmd, duration, attempt_lo, attempt_hi)
            if not encoded:
                self._cleanup(path)
                break
            h = video_hash(path, duration)
            if h is None:
                self.log("⚠️ Не удалось посчитать отпечаток копии")
                self._cleanup(path)
                break
            name, dist = min(((nm, distance(h, rh)) for nm, rh in refs), key=lambda p: p[1])
            self.log(f"🔎 Расстояние до ближайшего ({name}): {dist} бит"
                     + (f", нужно от {min_bits}" if control else ""))
            if best is None or dist > best[0]:
                if best:
                    self._cleanup(best[1])
                best = (dist, path, h)
            else:
                self._cleanup(path)
            if dist >= min_bits:
                break

        if not best:
            return False
        dist, path, h = best
        if control and dist < min_bits:
            self.log(f"⚠️ Порог {min_bits} бит не достигнут, оставлена лучшая копия ({dist} бит)")
        self._finish(path)
        os.replace(path, output)
        self._accepted.append(h)
        return True

    def _target_bitrate(self, duration):
        """Рассчитывает видеобитрейт так, чтобы контейнер остался ниже цели."""
        target_bytes = float(self.s.target_size_mb.get()) * 1024 * 1024
        audio_kbps = int(str(self.s.audio_bitrate.get()).lower().rstrip("k"))
        # Резервируем место под контейнер, метаданные и небольшие колебания
        # muxrate. Остаток отдаём видео — это главный носитель качества.
        payload = max(0.0, target_bytes * 0.96 - 64 * 1024)
        audio_bytes = audio_kbps * 1000 / 8 * duration
        video_bits = (payload - audio_bytes) * 8 / max(duration, 0.1)
        if video_bits < 25_000:
            raise ValueError(
                "Целевой размер слишком мал для длительности ролика и выбранного битрейта звука"
            )
        return f"{max(25, int(video_bits / 1000))}k"

    def _encode_target_size(self, output, index, duration, lo, hi, src, boost=0):
        """Двухпроходное кодирование в целевой размер либо обычный CRF-режим."""
        if not bool(self.s.target_size_enabled.get()):
            cmd = self.processor.build_ffmpeg_command(output, index, input_path=src)
            return self._encode(cmd, duration, lo, hi)

        bitrate = self._target_bitrate(duration)
        log_path = os.path.join(tempfile.gettempdir(), f"rikimaru-pass-{os.getpid()}-{uuid.uuid4().hex}")
        self.log(f"📦 Целевой размер: {self.s.target_size_mb.get()} МБ, видеобитрейт: {bitrate}")
        try:
            first = self.processor.build_ffmpeg_command(
                output, index, boost=boost, input_path=src, pass_number=1,
                passlogfile=log_path, target_bitrate=bitrate)
            if not self._encode(first, duration, lo, lo + (hi - lo) * 0.48):
                return False
            second = self.processor.build_ffmpeg_command(
                output, index, boost=boost, input_path=src, pass_number=2,
                passlogfile=log_path, target_bitrate=bitrate)
            return self._encode(second, duration, lo + (hi - lo) * 0.48, hi)
        finally:
            for path in (log_path, log_path + "-0.log", log_path + "-0.log.mbtree"):
                self._cleanup(path)

    @staticmethod
    def _cleanup(path):
        try:
            os.remove(path)
        except OSError:
            pass

    def run_single(self, output):
        """Одно видео из поля «Исходное видео». Возвращает True при успехе."""
        inp = self.s.input_file.get()
        duration = probe_duration(inp)
        self._accepted = []
        self.log("🔄 Обработка...")
        ok = self._encode_video(output, 0, duration, 0.0, 1.0)
        if ok:
            self._progress(1.0, "")
            self.log("✅ Готово!")
        return ok

    # ------------------------------------------------------------ пакет

    def run_batch(self, folder, base_name, count):
        """count копий исходника. Возвращает число успешных."""
        inp = self.s.input_file.get()
        duration = probe_duration(inp)
        os.makedirs(folder, exist_ok=True)
        self._accepted = []
        done = 0
        for i in range(1, count + 1):
            if self.cancelled:
                break
            self.log(f"\n⚙️ Видео #{i}/{count}")
            out = os.path.join(folder, f"{base_name}_{i}.mp4")
            if self._encode_video(out, i, duration, (i - 1) / count, i / count):
                done += 1
            elif self.cancelled:
                break
        if not self.cancelled:
            self._progress(1.0, "")
            self.log(f"\n✅ Готово! {done} из {count}")
        return done

    # ------------------------------------------------------------ ZIP

    @staticmethod
    def _members(zf):
        names = [n for n in zf.namelist()
                 if not n.endswith("/") and not n.startswith("__MACOSX")
                 and not os.path.basename(n).startswith("._")]
        videos = [n for n in names if n.lower().endswith(VIDEO_EXTENSIONS)]
        photos = [n for n in names if n.lower().endswith(PHOTO_EXTENSIONS)]
        return videos, photos

    def run_zip(self, zip_path, out_folder):
        """Все видео и фото из архива. Возвращает (успешно, всего)."""
        os.makedirs(out_folder, exist_ok=True)
        target = parse_size(self.s.photo_target_size.get())
        remove_meta = bool(self.s.photo_remove_meta.get())
        temp_dir = tempfile.mkdtemp(prefix="vup_")
        ok = total = 0
        try:
            self.log("📦 Чтение архива...")
            with zipfile.ZipFile(zip_path) as zf:
                videos, photos = self._members(zf)
                total = len(videos) + len(photos)
                if not total:
                    self.log("❌ В архиве нет видео и фото")
                    return 0, 0
                self.log(f"🎬 Видео: {len(videos)}, 📸 фото: {len(photos)}")
                n = 0
                for kind, names in (("video", videos), ("photo", photos)):
                    for name in names:
                        if self.cancelled:
                            return ok, total
                        base = os.path.basename(name)
                        self.log(f"\n🔄 [{n + 1}/{total}] {base}")
                        src = os.path.join(temp_dir, f"{n}_{base}")
                        with zf.open(name) as a, open(src, "wb") as b:
                            shutil.copyfileobj(a, b)
                        try:
                            if kind == "video":
                                good = self._zip_video(src, out_folder, base, n, total)
                            else:
                                good = self._zip_photo(src, out_folder, base, target, remove_meta)
                        except (OSError, ValueError) as e:
                            self.log(f"❌ {base}: {e}")
                            good = False
                        ok += bool(good)
                        n += 1
                        self._progress(n / total, "")
                        self._cleanup(src)
            self.log(f"\n✅ Готово: {ok} из {total}")
            return ok, total
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def _zip_video(self, src, out_folder, base, n, total):
        """Видео из архива обрабатывается со всеми настройками окна, как одиночное."""
        out = os.path.join(out_folder, f"{os.path.splitext(base)[0]}_unique.mp4")
        self._accepted = []  # у каждого видео архива свой исходник, сравниваем только с ним
        if not self._encode_video(out, 0, probe_duration(src), n / total, (n + 1) / total, src):
            return False
        self.log(f"✅ {base}")
        return True

    def _zip_photo(self, src, out_folder, base, target, remove_meta):
        stem, ext = os.path.splitext(base)
        ext = ext.lower() if ext.lower() in (".jpg", ".jpeg", ".png", ".webp") else ".jpg"
        process_photo(src, os.path.join(out_folder, f"{stem}_unique{ext}"), target, remove_meta)
        self.log(f"✅ {base}")
        return True
