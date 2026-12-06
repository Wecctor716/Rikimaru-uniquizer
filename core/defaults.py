"""Значения настроек по умолчанию.

Тип переменной окна выбирается по значению: bool — флажок, остальное — строка.
Из этого же словаря тесты собирают настройки без окна.
"""

DEFAULTS = {
    "language": "Русский",
    "source_mode": "Видео",  # подпись переключателя в шаге 1: «Видео» или «ZIP архив»
    "input_file": "",
    "output_file": "",

    "use_videohash": False,
    "min_diff_bits": "8",
    "copy_attempts": "5",
    "use_diff_control": False,
    "keep_timing": True,
    "real_metadata": True,

    "use_color_time": False,
    "color_interval": "0.11",
    "color_deviation_z": "0.03",
    "use_gamma_time": False,
    "use_brightness_time": False,
    "use_contrast_time": False,
    "use_saturation_time": False,
    "use_hue_time": False,

    "use_audio_processing": False,
    "audio_strength": "0.04",
    "use_timbre": False,

    "use_noise_texture": False,
    "noise_opacity": "1",

    "codec": "libx264",
    "crf": "23",
    "preset": "medium",
    "audio_bitrate": "128k",

    "target_size_enabled": False,
    "target_size_mb": "10",

    "use_gop": False,
    "gop_size": "19",
    "b_frames": "2",
    "ref_frames": "3",
    "random_i_frames": False,

    "limit_bitrate": False,
    "max_bitrate": "20",

    "use_noise": False,
    "noise_strength": "3",
    "use_brightness": False,
    "brightness_val": "0.01",
    "use_contrast": False,
    "contrast_val": "1.01",
    "use_hue": False,
    "hue_val": "1",
    "use_saturation": False,
    "saturation_val": "1.0",
    "use_gamma": False,
    "gamma_val": "1.0",
    "use_scale": False,
    "scale_w": "1920",
    "scale_h": "1080",
    "use_audio_pitch": False,
    "pitch_val": "1.001",
    "use_fps": False,
    "fps_val": "30.001",
    "use_trim": False,
    "trim_val": "0.001",

    "use_photo_overlay": False,
    "overlay_folder": "",
    "overlay_zoom": "110",
    "overlay_interval": "0.05",
    "overlay_opacity": "95",

    "replace_metadata": True,
    "random_time": True,
    "random_device": True,
    "random_gps": True,
    "selected_city": "New York, USA",
    "random_city": False,
    "random_aperture": True,
    "random_focal": True,
    "random_altitude": True,
    "random_ios": True,

    "batch_mode": False,
    "batch_count": "10",
    "batch_folder": "",
    "base_filename": "video",

    "zip_file": "",
    "zip_output_folder": "",

    "photo_remove_meta": True,
    "photo_target_size": "1080x1350",
}
