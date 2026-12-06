"""Чтение параметров файла через ffprobe."""
import json
import subprocess

from core.runner import _POPEN_FLAGS


def _probe(args, path):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", *args, "-of", "json", path],
                           capture_output=True, text=True, timeout=30, **_POPEN_FLAGS)
        return json.loads(r.stdout or "{}")
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def probe_audio(path):
    """Параметры первой аудиодорожки: (частота, число семплов) или None."""
    try:
        streams = _probe(["-select_streams", "a:0", "-show_entries",
                          "stream=sample_rate,duration_ts,time_base,duration"], path).get("streams") or []
        if not streams:
            return None
        st = streams[0]
        sr = int(st["sample_rate"])
        num, den = st["time_base"].split("/")
        if int(num) == 1 and int(den) == sr and st.get("duration_ts") is not None:
            n = int(st["duration_ts"])
        else:
            n = int(round(float(st["duration"]) * sr))
        return (sr, n) if n > 0 else None
    except (KeyError, ValueError, TypeError):
        return None


def probe_video(path):
    """(ширина, высота, кадров в секунду) первой видеодорожки или None.

    Размеры — как у кадра в фильтрах: ffmpeg сам поворачивает видео по метке
    поворота (вертикальные ролики iPhone хранятся как 1920x1080 с поворотом 90),
    поэтому при повороте на 90 или 270 градусов ширина и высота меняются местами.
    """
    try:
        streams = _probe(["-select_streams", "v:0", "-show_entries",
                          "stream=width,height,avg_frame_rate:stream_tags=rotate:"
                          "stream_side_data=rotation"], path).get("streams") or []
        if not streams:
            return None
        st = streams[0]
        num, _, den = str(st.get("avg_frame_rate", "0/1")).partition("/")
        fps = float(num) / float(den or 1) if float(den or 1) else 0.0
        w, h = int(st["width"]), int(st["height"])
        rot = (st.get("tags") or {}).get("rotate")
        for sd in st.get("side_data_list") or []:
            if "rotation" in sd:
                rot = sd["rotation"]
        if rot is not None and int(round(float(rot))) % 180:
            w, h = h, w
        return w, h, fps
    except (KeyError, ValueError, TypeError):
        return None

