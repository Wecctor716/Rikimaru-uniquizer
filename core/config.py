"""Настройки: снимок значений окна для рабочего потока и сохранение между запусками.

Переменные Tk нельзя читать из другого потока, поэтому перед запуском работы
значения копируются в обычные объекты с тем же методом get().
"""
import json
import os
from pathlib import Path

# пути к файлам не запоминаем: на следующий запуск они чаще всего другие
_NOT_SAVED = {"input_file", "output_file", "zip_file"}
_SCALARS = (bool, int, float, str)


class Value:
    """Неизменяемая замена переменной Tk: только get()."""
    __slots__ = ("_v",)

    def __init__(self, value):
        self._v = value

    def get(self):
        return self._v


class Snapshot:
    """Копия всех переменных окна. Доступ как у окна: snap.crf.get()."""

    def __init__(self, values=None):
        for name, value in (values or {}).items():
            setattr(self, name, Value(value))

    def values(self):
        return {k: v.get() for k, v in vars(self).items() if isinstance(v, Value)}


def is_variable(obj):
    """Это переменная Tk (BooleanVar, StringVar…)? Без импорта tkinter."""
    return type(obj).__name__.endswith("Var") and all(hasattr(obj, a) for a in ("get", "set"))


def snapshot(app):
    """Копирует значения всех переменных окна в Snapshot."""
    return Snapshot({name: obj.get() for name, obj in vars(app).items() if is_variable(obj)})


def config_path():
    base = os.environ.get("APPDATA") if os.name == "nt" else os.environ.get("XDG_CONFIG_HOME")
    root = Path(base) if base else Path.home() / ".config"
    return root / "video-unique-pro" / "settings.json"


def save_settings(app, path=None):
    """Записывает значения переменных окна в JSON. Ошибки записи не критичны."""
    data = {name: obj.get() for name, obj in vars(app).items()
            if is_variable(obj) and name not in _NOT_SAVED}
    path = Path(path) if path else config_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)
        return True
    except OSError:
        return False


def load_settings(app, path=None):
    """Подставляет сохранённые значения в переменные окна. Возвращает их число."""
    path = Path(path) if path else config_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    if not isinstance(data, dict):
        return 0
    n = 0
    for name, value in data.items():
        var = getattr(app, name, None)
        if name in _NOT_SAVED or var is None or not is_variable(var) or not isinstance(value, _SCALARS):
            continue
        try:
            var.set(value)
            n += 1
        except Exception:  # значение не подошло типу переменной
            continue
    return n
