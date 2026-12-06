"""Запуск ffmpeg/ffprobe: прогресс, отмена и понятные ошибки.

Один общий раннер для одиночного, пакетного и ZIP-режимов, чтобы логика
чтения вывода, отмены и обработки ошибок не дублировалась.
"""
import collections
import re
import shutil
import subprocess
import sys
import threading

TIME_RE = re.compile(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)")
SPEED_RE = re.compile(r"speed=\s*([\d.]+x)")

# на Windows не показываем чёрное консольное окно для каждого ffmpeg
_POPEN_FLAGS = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}


def missing_tools(names=("ffmpeg", "ffprobe")):
    """Список программ, которых нет в PATH."""
    return [n for n in names if shutil.which(n) is None]


def probe_duration(path):
    """Длительность файла в секундах (0.0, если прочитать не удалось)."""
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", path],
            capture_output=True, text=True, timeout=30, **_POPEN_FLAGS)
        return float(r.stdout.strip())
    except (ValueError, OSError, subprocess.SubprocessError):
        return 0.0


class FFmpegRunner:
    """Запускает ffmpeg и читает его вывод до конца.

    Важно читать stderr постоянно: если только ждать завершения процесса,
    буфер канала переполняется и ffmpeg зависает навсегда.
    """

    def __init__(self):
        self._proc = None
        self._lock = threading.Lock()
        self.cancelled = False

    def reset(self):
        self.cancelled = False

    def cancel(self):
        with self._lock:
            self.cancelled = True
            if self._proc is not None and self._proc.poll() is None:
                self._proc.terminate()

    def run(self, cmd, duration=0.0, on_progress=None):
        """Выполняет команду. Возвращает (код возврата, последние строки ошибок).

        on_progress(доля 0..1, скорость) вызывается из рабочего потока.
        """
        cmd = list(cmd)
        if "-hide_banner" not in cmd:
            cmd.insert(1, "-hide_banner")

        tail = collections.deque(maxlen=15)
        proc = subprocess.Popen(
            cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
            **_POPEN_FLAGS)
        with self._lock:
            self._proc = proc
            if self.cancelled:
                proc.terminate()
        try:
            for raw in proc.stderr:
                line = raw.strip()
                if not line:
                    continue
                m = TIME_RE.search(line)
                if m:
                    if on_progress and duration > 0:
                        h, mm, s = m.groups()
                        cur = int(h) * 3600 + int(mm) * 60 + float(s)
                        sp = SPEED_RE.search(line)
                        on_progress(min(cur / duration, 1.0), sp.group(1) if sp else "")
                else:
                    tail.append(line)
            proc.wait()
        finally:
            proc.stderr.close()
            with self._lock:
                self._proc = None
        return proc.returncode, list(tail)
