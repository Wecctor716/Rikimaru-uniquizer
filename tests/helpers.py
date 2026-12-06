import shutil
import subprocess
import unittest

from core.config import Snapshot
from core.defaults import DEFAULTS

HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
needs_ffmpeg = unittest.skipUnless(HAS_FFMPEG, "нужны ffmpeg и ffprobe")


def settings(**over):
    """Настройки по умолчанию с заменами (как снимок окна)."""
    values = dict(DEFAULTS)
    unknown = set(over) - set(values)
    assert not unknown, f"нет таких настроек: {unknown}"
    values.update(over)
    return Snapshot(values)


def make_clip(path, seconds=3, size="320x180", audio=True):
    """Синтетический ролик для проверок."""
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s={size}:r=30:d={seconds}"]
    if audio:
        cmd += ["-f", "lavfi", "-i", f"sine=f=440:r=48000:d={seconds + 0.4}"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
    if audio:
        cmd += ["-c:a", "aac", "-shortest"]
    subprocess.run(cmd + [str(path)], check=True)
    return str(path)


def duration(path, stream=None):
    sel = ["-select_streams", stream] if stream else []
    r = subprocess.run(["ffprobe", "-v", "error", *sel, "-show_entries",
                        "stream=duration" if stream else "format=duration",
                        "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    return float(r.stdout.split()[0])
