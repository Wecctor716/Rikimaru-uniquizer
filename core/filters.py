"""Сборка видео- и аудиофильтров ffmpeg по настройкам.

Все функции чистые: на входе настройки (объект с полями .get()), на выходе
строки фильтров. Случайность берётся из модуля random, поэтому результат
можно воспроизвести через random.seed().
"""
import math
import os
import random

from utils.helpers import make_even

PHOTO_OVERLAY_EXT = (".jpg", ".jpeg", ".png", ".webp")
MAX_OVERLAY_PHOTOS = 3


def num(value, name, lo=None, hi=None):
    """Число из поля ввода (запятая допустима). ValueError с понятным текстом."""
    try:
        v = float(str(value).strip().replace(",", "."))
    except ValueError:
        raise ValueError(f"«{name}»: нужно число, а не «{value}»") from None
    if (lo is not None and v < lo) or (hi is not None and v > hi):
        raise ValueError(f"«{name}»: допустимо от {lo} до {hi}")
    return v


# ------------------------------------------------------------------ цвет

# канал: (флаг фиксированного значения, значение, флаг «по времени», нейтральное значение)
_EQ_CHANNELS = (
    ("brightness", "use_brightness", "brightness_val", "use_brightness_time", 0.0),
    ("contrast", "use_contrast", "contrast_val", "use_contrast_time", 1.0),
    ("saturation", "use_saturation", "saturation_val", "use_saturation_time", 1.0),
    ("gamma", "use_gamma", "gamma_val", "use_gamma_time", 1.0),
)
# отклонение для оттенка задаётся в градусах: 0,03 → около 3 градусов
HUE_DEGREES_PER_UNIT = 100.0


def _wave(base, dev, period):
    """Плавное колебание вокруг base: выражение ffmpeg по времени t."""
    phase = random.uniform(0, 6.2832)
    return f"{base:g}+{dev:g}*sin(2*PI*t/{period:g}+{phase:.3f})"


def color_filters(s):
    """eq и hue: фиксированные значения и/или плавное изменение по времени."""
    g = lambda name: getattr(s, name).get()
    timed = bool(g("use_color_time"))
    if timed:
        dev = num(g("color_deviation_z"), "Отклонение цвета", 0, 0.5)
        period = num(g("color_interval"), "Интервал цвета, с", 0.02, 60)

    parts, dynamic = [], False
    for key, use_static, val, use_time, neutral in _EQ_CHANNELS:
        static_on = bool(g(use_static))
        if timed and g(use_time):
            base = num(g(val), key) if static_on else neutral
            parts.append(f"{key}={_wave(base, dev, period)}")
            dynamic = True
        elif static_on:
            parts.append(f"{key}={g(val)}")

    out = []
    if parts:
        out.append("eq=" + ("eval=frame:" if dynamic else "") + ":".join(parts))

    static_hue = bool(g("use_hue"))
    if timed and g("use_hue_time"):
        base = num(g("hue_val"), "Оттенок") if static_hue else 0.0
        out.append(f"hue=h={_wave(base, dev * HUE_DEGREES_PER_UNIT, period)}")
    elif static_hue:
        out.append(f"hue=h={g('hue_val')}")
    return out


# ------------------------------------------------------------------ текстура

def noise_texture(s):
    """Движущаяся шумовая текстура поверх кадра (фрагмент графа, не одиночный фильтр).

    Серый кадр с шумом, который меняется от кадра к кадру, накладывается режимом
    overlay с малой непрозрачностью. Зерно у каждой копии своё. Берётся тот же
    поток кадров, поэтому длительность и время кадров не меняются.
    """
    opacity = num(s.noise_opacity.get(), "Непрозрачность шума, %", 0, 10) / 100.0
    seed = random.randint(1, 2 ** 31 - 1)
    return ("split[nt_a][nt_b];"
            "[nt_b]drawbox=x=0:y=0:w=iw:h=ih:color=gray:t=fill,"
            f"noise=alls=100:allf=t+u:all_seed={seed}[nt_n];"
            f"[nt_a][nt_n]blend=all_mode=overlay:all_opacity={opacity:.3f}")


def boost_filters(level, dims):
    """Усиление правок для контроля различий.

    Приближение со сдвигом кадра, небольшой поворот и сдвиг цвета. Поворот
    перекрывается приближением, а вырезается только та часть, где кадр
    заполнен целиком, поэтому чёрных углов и затемнения по краям нет.
    level 1…N: чем выше, тем заметнее отличие. dims = (ширина, высота) кадра
    в фильтрах, то есть после автоповорота (см. probe_video).
    """
    if level <= 0 or not dims:
        return []
    w, h = dims[0], dims[1]
    margin = 4  # пикселей запаса от края повёрнутого кадра (сглаженный край)
    zoom = 1 + 0.04 * min(level, 5) + 4.0 * margin / min(w, h)
    theta = math.radians(min(2.0, 0.5 * level)) * random.choice((-1, 1))
    # во сколько раз увеличить кадр, чтобы после поворота не было пустых углов
    cover = math.cos(abs(theta)) + max(w, h) / min(w, h) * math.sin(abs(theta))
    sw = int(math.ceil(w * zoom * cover / 2)) * 2
    sh = int(math.ceil(h * zoom * cover / 2)) * 2
    # после поворота целиком заполнен центральный прямоугольник sw/cover x sh/cover
    fw, fh = sw / cover, sh / cover
    x0, y0 = int(math.ceil((sw - fw) / 2)) + margin, int(math.ceil((sh - fh) / 2)) + margin
    x1, y1 = int((sw + fw) / 2) - margin - w, int((sh + fh) / 2) - margin - h
    # кадр сдвигается к одному из краёв: так отпечаток меняется сильнее, чем при сдвиге у центра
    x = random.choice((x0, max(x0, x1)))
    y = random.choice((y0, max(y0, y1)))
    gamma = 1 + 0.015 * level * random.choice((-1, 1))
    return [f"scale={sw}:{sh}", f"rotate={theta:.5f}", f"crop={w}:{h}:{x}:{y}",
            f"eq=gamma={gamma:.3f}:saturation={1 + 0.02 * level:.3f}"]


# ------------------------------------------------------------------ видео

def video_filters(s, index=0, dims=None, boost=0):
    """Список фильтров для -vf в прежнем порядке: масштаб, цвет, шум, текстура."""
    vf = []
    if s.use_scale.get():
        sw, sh = int(s.scale_w.get()), int(s.scale_h.get())
        vf.append(f"scale={make_even(sw)}:{make_even(sh)}")
    vf += color_filters(s)
    if s.use_noise.get():
        noise = s.noise_strength.get()
        if s.batch_mode.get() and index > 0:
            noise = str(max(1, int(noise) + random.randint(-1, 1)))
        vf.append(f"noise=alls={noise}:allf=t+u")
    if s.use_noise_texture.get():
        vf.append(noise_texture(s))
    # Пакет должен состоять из действительно разных файлов даже при полностью
    # выключенных пользовательских эффектах. Сила 1 находится у нижней границы
    # noise: глазом зерно практически не видно, но уникальный seed меняет пиксели
    # и, следовательно, видеопоток каждой копии.
    if s.batch_mode.get() and index > 0:
        seed = random.randint(1, 2 ** 31 - 1)
        vf.append(f"noise=alls=1:allf=t+u:all_seed={seed}")
    vf += boost_filters(boost, dims)
    return vf


def pick_overlay_photos(folder):
    """До MAX_OVERLAY_PHOTOS случайных фото из папки (пустой список, если их нет)."""
    try:
        files = [os.path.join(folder, f) for f in sorted(os.listdir(folder))
                 if f.lower().endswith(PHOTO_OVERLAY_EXT)]
    except OSError:
        return []
    return random.sample(files, min(MAX_OVERLAY_PHOTOS, len(files)))


def overlay_graph(s, vf, photos, dims):
    """filter_complex с фото поверх видео.

    Фото по очереди сменяют друг друга каждые «интервал» секунд. Прозрачность
    задаётся в процентах: 0 — фото полностью видно, 100 — не видно.
    Вход 0 — видео, входы 1…N — фото. Результат помечен как [vout].
    """
    w, h = dims[0], dims[1]
    zoom = num(s.overlay_zoom.get(), "Зум фото, %", 10, 400) / 100
    interval = num(s.overlay_interval.get(), "Интервал фото, с", 0.02, 60)
    alpha = 1 - num(s.overlay_opacity.get(), "Прозрачность фото, %", 0, 100) / 100
    pw, ph = int(w * zoom) // 2 * 2, int(h * zoom) // 2 * 2

    parts = [f"[0:v]{','.join(vf) if vf else 'null'}[base]"]
    last, n = "base", len(photos)
    for i in range(n):
        parts.append(f"[{i + 1}:v]format=rgba,scale={pw}:{ph}:force_original_aspect_ratio=increase,"
                     f"crop={pw}:{ph},colorchannelmixer=aa={alpha:.3f}[ph{i}]")
        enable = f":enable='eq(mod(floor(t/{interval:g}),{n}),{i})'" if n > 1 else ""
        parts.append(f"[{last}][ph{i}]overlay=x=(W-w)/2:y=(H-h)/2:shortest=1{enable}[v{i}]")
        last = f"v{i}"
    return ";".join(parts), last


# ------------------------------------------------------------------ аудио

def pitch_shift(sr, factor):
    """Сдвиг высоты звука без изменения темпа: асетрейт и обратный темп."""
    return [f"asetrate={sr}*{factor:.5f}", f"aresample={sr}", f"atempo={1 / factor:.5f}"]


def timbre_bands(strength):
    """Три мягких полосы эквалайзера в случайных местах спектра."""
    gmax = min(5.0, max(0.5, strength * 50))
    return [f"equalizer=f={random.uniform(lo, hi):.0f}:t=q:w=1:g={random.uniform(-gmax, gmax):.2f}"
            for lo, hi in ((110, 250), (900, 2400), (3500, 8000))]


def audio_filters(s, index, sr, lock_tail):
    """Список аудиофильтров для -af.

    sr — частота дискретизации исходника; lock_tail — apad/atrim, возвращающие
    исходную длину (или None). Хвост ставится последним.
    """
    af = []
    if s.use_audio_pitch.get():
        pitch = s.pitch_val.get()
        if s.batch_mode.get() and index > 0:
            pitch = f"{float(pitch) + random.uniform(-0.001, 0.001):.4f}"
        af += [f"asetrate={sr}*{pitch}", f"aresample={sr}"]
    if s.use_audio_processing.get():
        strength = num(s.audio_strength.get(), "Сила обработки аудио", 0, 0.10)
        factor = 1 + random.uniform(-strength, strength)
        if abs(factor - 1) > 1e-4:
            af += pitch_shift(sr, factor)
        if s.use_timbre.get():
            af += timbre_bands(strength)
    if af and lock_tail:
        af.append(lock_tail)
    return af
