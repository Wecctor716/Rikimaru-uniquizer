"""Визуальный отпечаток видео и расстояние между отпечатками.

Из ролика равномерно берутся 16 кадров, каждый уменьшается до 32x32 в серых
тонах, кадры складываются в сетку 4x4, и по сетке считается перцептивный хеш
(DCT, 64 бита). Чем больше бит различается у двух роликов, тем сильнее они
отличаются на вид. Звук не учитывается.
"""
import math
import subprocess

from core.runner import _POPEN_FLAGS, probe_duration

FRAMES = 16
TILE = 32            # сторона одного кадра
GRID = 4             # сетка GRID x GRID
HASH_SIDE = 8        # берём блок 8x8 коэффициентов -> 64 бита

_COS = [[math.cos((2 * x + 1) * u * math.pi / (2 * TILE)) for x in range(TILE)]
        for u in range(HASH_SIDE)]


def _grab_frames(path, duration):
    """Сырые серые кадры 32x32, до FRAMES штук. Пустой список при ошибке."""
    rate = FRAMES / duration if duration > 0 else 1
    cmd = ["ffmpeg", "-v", "error", "-i", path, "-an", "-sn",
           "-vf", f"fps={rate:.6f},scale={TILE}:{TILE}:flags=area,format=gray",
           "-frames:v", str(FRAMES), "-f", "rawvideo", "-"]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=600,
                           stdin=subprocess.DEVNULL, **_POPEN_FLAGS)
    except (OSError, subprocess.SubprocessError):
        return []
    size = TILE * TILE
    data = r.stdout
    return [data[i:i + size] for i in range(0, len(data) - size + 1, size)]


def _hash_from_frames(frames):
    """64-битный хеш (int) по списку кадров."""
    while len(frames) < FRAMES:
        frames.append(frames[-1])
    side = TILE * GRID
    # сетка кадров, потом уменьшение обратно до TILE x TILE усреднением
    big = [[0] * side for _ in range(side)]
    for k, fr in enumerate(frames[:FRAMES]):
        gy, gx = divmod(k, GRID)
        for y in range(TILE):
            row = big[gy * TILE + y]
            base = y * TILE
            for x in range(TILE):
                row[gx * TILE + x] = fr[base + x]
    small = [[sum(big[y * GRID + j][x * GRID + i] for j in range(GRID) for i in range(GRID)) / (GRID * GRID)
              for x in range(TILE)] for y in range(TILE)]

    # DCT по строкам, затем по столбцам; нужен только угол 8x8
    tmp = [[sum(small[y][x] * _COS[u][x] for x in range(TILE)) for u in range(HASH_SIDE)]
           for y in range(TILE)]
    coef = [[sum(tmp[y][u] * _COS[v][y] for y in range(TILE)) for u in range(HASH_SIDE)]
            for v in range(HASH_SIDE)]
    flat = [c for row in coef for c in row]
    ordered = sorted(flat[1:])                      # медиана без постоянной составляющей
    median = ordered[len(ordered) // 2]
    bits = 0
    for c in flat:
        bits = (bits << 1) | (1 if c > median else 0)
    return bits


def video_hash(path, duration=None):
    """Отпечаток видео или None, если кадры прочитать не удалось."""
    if duration is None:
        duration = probe_duration(path)
    frames = _grab_frames(path, duration)
    return _hash_from_frames(frames) if frames else None


def distance(a, b):
    """Число различающихся бит между двумя отпечатками."""
    return bin(a ^ b).count("1")
