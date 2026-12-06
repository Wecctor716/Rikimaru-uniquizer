import tempfile
import unittest
from pathlib import Path

from core import config
from core.defaults import DEFAULTS


class FakeVar:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class StringVar(FakeVar):
    pass


class App:
    def __init__(self):
        for k, v in DEFAULTS.items():
            setattr(self, k, StringVar(v))
        self.log = object()  # не переменная


class Config(unittest.TestCase):
    def test_snapshot_copies_only_variables(self):
        app = App()
        snap = config.snapshot(app)
        app.crf.set("30")
        self.assertEqual(snap.crf.get(), "23")
        self.assertFalse(hasattr(snap, "log"))

    def test_roundtrip_skips_file_paths(self):
        app = App()
        app.crf.set("19")
        app.input_file.set("/tmp/a.mp4")
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "s.json"
            self.assertTrue(config.save_settings(app, path))
            other = App()
            n = config.load_settings(other, path)
        self.assertGreater(n, 50)
        self.assertEqual(other.crf.get(), "19")
        self.assertEqual(other.input_file.get(), "")

    def test_broken_or_missing_file_is_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            bad = Path(d) / "bad.json"
            bad.write_text("{не json", encoding="utf-8")
            self.assertEqual(config.load_settings(App(), bad), 0)
            self.assertEqual(config.load_settings(App(), Path(d) / "нет.json"), 0)

    def test_unknown_keys_and_complex_values_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "s.json"
            path.write_text('{"crf": "21", "чужой": "1", "preset": {"a": 1}}', encoding="utf-8")
            app = App()
            self.assertEqual(config.load_settings(app, path), 1)
            self.assertEqual(app.preset.get(), "medium")


if __name__ == "__main__":
    unittest.main()
