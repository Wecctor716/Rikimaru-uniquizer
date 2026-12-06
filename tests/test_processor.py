import os
import random
import tempfile
import unittest

from core.processor import VideoProcessor
from tests.helpers import make_clip, needs_ffmpeg, settings


@needs_ffmpeg
class Commands(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.clip = make_clip(os.path.join(cls.tmp.name, "src.mp4"))
        cls.out = os.path.join(cls.tmp.name, "out.mp4")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def build(self, **over):
        logs = []
        p = VideoProcessor(settings(input_file=self.clip, **over), logs.append)
        random.seed(1)
        return p, p.build_ffmpeg_command(self.out), logs

    def test_real_metadata_writes_quicktime_container(self):
        p, cmd, _ = self.build()
        self.assertEqual(cmd[-5:], ["-f", "mp4", "-brand", "qt  ", self.out])
        self.assertIn("+faststart+use_metadata_tags", cmd)
        self.assertIn("com.apple.quicktime.make=Apple", cmd)
        self.assertIn(self.out, p.meta_times)

    def test_legacy_mode_uses_plain_tags(self):
        _, cmd, _ = self.build(real_metadata=False)
        self.assertIn("+faststart+disable_chpl", cmd)
        self.assertIn("make=Apple", cmd)
        self.assertNotIn("-brand", cmd)

    def test_legacy_without_replacement_has_no_tags(self):
        _, cmd, _ = self.build(real_metadata=False, replace_metadata=False)
        self.assertNotIn("make=Apple", cmd)

    def test_trim_skipped_when_keeping_durations(self):
        _, cmd, logs = self.build(use_trim=True)
        self.assertNotIn("-ss", cmd)
        self.assertTrue(any("Обрезка пропущена" in t for t in logs))
        _, cmd, _ = self.build(use_trim=True, keep_timing=False)
        self.assertIn("-ss", cmd)

    def test_audio_is_locked_to_source_length(self):
        _, cmd, _ = self.build(use_audio_pitch=True)
        af = cmd[cmd.index("-af") + 1]
        self.assertIn("apad=whole_len=", af)
        self.assertIn("asetrate=48000*1.001", af)

    def test_audio_uses_source_sample_rate_without_lock(self):
        _, cmd, _ = self.build(use_audio_pitch=True, keep_timing=False)
        self.assertIn("asetrate=48000*1.001,aresample=48000", cmd)

    def test_overlay_switches_to_filter_complex(self):
        folder = os.path.join(self.tmp.name, "photos")
        os.makedirs(folder, exist_ok=True)
        from PIL import Image
        Image.new("RGB", (100, 100), "red").save(os.path.join(folder, "a.jpg"))
        _, cmd, _ = self.build(use_photo_overlay=True, overlay_folder=folder)
        self.assertIn("-filter_complex", cmd)
        self.assertIn("-loop", cmd)
        self.assertNotIn("-vf", cmd)

    def test_overlay_with_empty_folder_is_skipped_with_warning(self):
        empty = os.path.join(self.tmp.name, "empty")
        os.makedirs(empty, exist_ok=True)
        _, cmd, logs = self.build(use_photo_overlay=True, overlay_folder=empty)
        self.assertNotIn("-filter_complex", cmd)
        self.assertTrue(any("наложение пропущено" in t for t in logs))

    def test_missing_input(self):
        p = VideoProcessor(settings(input_file="/нет/такого.mp4"))
        with self.assertRaises(ValueError):
            p.build_ffmpeg_command(self.out)

    def test_random_city_does_not_repeat(self):
        """«Случайный город»: 12 файлов подряд получают 12 разных городов."""
        from utils.constants import CITIES_GPS
        p = VideoProcessor(settings(input_file=self.clip, random_city=True))
        cities = []
        for i in range(len(CITIES_GPS)):
            out = os.path.join(self.tmp.name, f"c{i}.mp4")
            p.build_ffmpeg_command(out)
            cities.append(p.meta_cities[out])
        self.assertEqual(sorted(cities), sorted(CITIES_GPS))

    def test_selected_city_without_random(self):
        p, _, _ = self.build(selected_city="Tokyo, Japan")
        self.assertEqual(p.meta_cities[self.out], "Tokyo, Japan")

    def test_batch_forces_unique_city_filter_and_metadata(self):
        p = VideoProcessor(settings(input_file=self.clip, batch_mode=True,
                                    random_city=False, replace_metadata=False,
                                    random_gps=False))
        commands, cities, identifiers = [], [], []
        for i in range(1, 4):
            out = os.path.join(self.tmp.name, f"batch-{i}.mp4")
            cmd = p.build_ffmpeg_command(out, index=i)
            commands.append(cmd)
            cities.append(p.meta_cities[out])
            self.assertIn("-vf", cmd)
            self.assertIn("noise=alls=1", cmd[cmd.index("-vf") + 1])
            identifiers.append(next(x for x in cmd if "content.identifier=" in x))
        self.assertEqual(len(set(cities)), 3)
        self.assertEqual(len(set(identifiers)), 3)

        # Повторная попытка кодирования той же копии не расходует новый город.
        retry = os.path.join(self.tmp.name, "batch-1-retry.mp4")
        p.build_ffmpeg_command(retry, index=1, boost=1)
        self.assertEqual(p.meta_cities[retry], cities[0])

    def test_other_input_uses_all_settings(self):
        """Видео из ZIP: другой исходник, но те же настройки, без прежнего пресета 720x1280."""
        p = VideoProcessor(settings(input_file="", crf="18", use_noise=True))
        cmd = p.build_ffmpeg_command(self.out, input_path=self.clip)
        self.assertEqual(cmd[cmd.index("-i") + 1], self.clip)
        self.assertEqual(cmd[cmd.index("-crf") + 1], "18")
        self.assertIn("noise=", cmd[cmd.index("-vf") + 1])
        self.assertNotIn("720:1280", " ".join(cmd))
        self.assertEqual(cmd[-5:], ["-f", "mp4", "-brand", "qt  ", self.out])


if __name__ == "__main__":
    unittest.main()
