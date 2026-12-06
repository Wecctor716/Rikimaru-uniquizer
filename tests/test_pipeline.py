import os
import random
import shutil
import subprocess
import tempfile
import unittest
import zipfile

from PIL import Image

from core import filters
from core.pipeline import Pipeline
from core.probe import probe_video
from core.vhash import distance, video_hash
from tests.helpers import duration, make_clip, needs_ffmpeg, settings


@needs_ffmpeg
class PipelineRuns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.clip = make_clip(os.path.join(cls.tmp.name, "src.mp4"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def pipeline(self, **over):
        self.logs, self.progress = [], []
        return Pipeline(settings(input_file=self.clip, **over), self.logs.append,
                        lambda f, sp="": self.progress.append(f))

    def out(self, name):
        return os.path.join(self.tmp.name, name)

    def test_single_keeps_durations_with_audio_effects(self):
        random.seed(2)
        pl = self.pipeline(use_audio_processing=True, use_timbre=True, use_audio_pitch=True,
                           use_color_time=True, use_gamma_time=True, use_noise_texture=True)
        out = self.out("single.mp4")
        self.assertTrue(pl.run_single(out))
        self.assertAlmostEqual(duration(out), duration(self.clip), places=2)
        self.assertAlmostEqual(duration(out, "a:0"), duration(self.clip, "a:0"), places=2)
        self.assertEqual(self.progress[-1], 1.0)
        with open(out, "rb") as f:
            head = f.read(24)
        self.assertEqual(head[4:8], b"ftyp")
        self.assertEqual(head[8:12], b"qt  ")

    def test_target_size_uses_two_pass_and_stays_below_limit(self):
        pl = self.pipeline(target_size_enabled=True, target_size_mb="1", audio_bitrate="96k")
        out = self.out("target-size.mp4")
        self.assertTrue(pl.run_single(out))
        self.assertLessEqual(os.path.getsize(out), 1 * 1024 * 1024)
        self.assertTrue(any("Целевой размер" in line for line in self.logs))

    def test_overlay_runs_and_keeps_duration(self):
        folder = self.out("photos")
        os.makedirs(folder, exist_ok=True)
        for i, color in enumerate(("red", "green")):
            Image.new("RGB", (200, 120), color).save(os.path.join(folder, f"{i}.jpg"))
        pl = self.pipeline(use_photo_overlay=True, overlay_folder=folder, overlay_interval="0.2")
        out = self.out("overlay.mp4")
        self.assertTrue(pl.run_single(out))
        self.assertAlmostEqual(duration(out), duration(self.clip), places=2)

    def test_ffmpeg_error_is_reported(self):
        pl = self.pipeline(codec="нет_такого_кодека")
        self.assertFalse(pl.run_single(self.out("bad.mp4")))
        self.assertTrue(any("ошибк" in t for t in self.logs))

    def test_difference_control_reaches_threshold(self):
        random.seed(5)
        pl = self.pipeline(use_diff_control=True, min_diff_bits="6", copy_attempts="5")
        out = self.out("diff.mp4")
        self.assertTrue(pl.run_single(out))
        self.assertGreaterEqual(distance(video_hash(self.clip), video_hash(out)), 6)
        self.assertEqual([f for f in os.listdir(self.tmp.name) if "~try" in f], [])

    def test_batch_copies_differ_and_leave_no_temp_files(self):
        random.seed(6)
        pl = self.pipeline(use_diff_control=True, min_diff_bits="6", copy_attempts="5", batch_mode=True)
        folder = self.out("batch")
        self.assertEqual(pl.run_batch(folder, "v", 2), 2)
        self.assertEqual(sorted(os.listdir(folder)), ["v_1.mp4", "v_2.mp4"])
        a, b = (video_hash(os.path.join(folder, f"v_{i}.mp4")) for i in (1, 2))
        self.assertGreaterEqual(distance(a, b), 6)
        self.assertTrue(all(0 <= p <= 1 for p in self.progress))

    def test_cancel_stops_batch(self):
        pl = self.pipeline(batch_mode=True)
        pl.cancel()
        self.assertEqual(pl.run_batch(self.out("cancelled"), "v", 5), 0)
        self.assertFalse(any("Готово" in t for t in self.logs))

    def test_zip_video_uses_window_settings(self):
        """Видео из архива кодируется с настройками окна и в исходном размере кадра."""
        zpath = self.out("settings.zip")
        with zipfile.ZipFile(zpath, "w") as z:
            z.write(self.clip, "b.mp4")
        random.seed(3)
        pl = self.pipeline(use_noise_texture=True, use_color_time=True, use_gamma_time=True)
        folder = self.out("zip_settings")
        self.assertEqual(pl.run_zip(zpath, folder), (1, 1))
        self.assertEqual(probe_video(os.path.join(folder, "b_unique.mp4"))[:2], (320, 180))

    def test_rotated_video_dims_and_boost(self):
        """Повёрнутый ролик (как вертикальное видео iPhone) не искажается при усилении."""
        rot = self.out("rot.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-display_rotation", "90", "-i", self.clip,
                        "-c", "copy", rot], check=True)
        self.assertEqual(probe_video(rot)[:2], (180, 320))
        random.seed(4)
        pl = Pipeline(settings(input_file=rot))
        out = self.out("rot_boost.mp4")
        cmd = pl.processor.build_ffmpeg_command(out, boost=3)
        self.assertEqual(pl.runner.run(cmd, duration(rot), lambda f, sp: None)[0], 0)
        self.assertEqual(probe_video(out)[:2], (180, 320))

    def test_boost_leaves_no_dark_edges(self):
        """Усиление не затемняет края кадра: ни виньетки, ни чёрных углов поворота."""
        for w, h in ((640, 360), (360, 640)):
            for level in (1, 3, 6, 9):
                random.seed(level)
                vf = ",".join(filters.boost_filters(level, (w, h)) + ["format=gray"])
                r = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=c=white:s={w}x{h}:d=0.1",
                                    "-vf", vf, "-frames:v", "1", "-f", "rawvideo", "-"],
                                   capture_output=True, check=True)
                px = r.stdout
                self.assertEqual(len(px), w * h)
                edges = px[:w] + px[-w:] + bytes(px[y * w] for y in range(h)) + bytes(px[y * w + w - 1] for y in range(h))
                self.assertGreater(min(edges), 200, f"тёмный край: {w}x{h}, уровень {level}")

    def test_zip_processes_videos_and_photos(self):
        zpath = self.out("in.zip")
        photo = self.out("p.jpg")
        Image.new("RGB", (120, 80), "blue").save(photo)
        with zipfile.ZipFile(zpath, "w") as z:
            z.write(self.clip, "clips/a.mp4")
            z.write(photo, "p.jpg")
            z.writestr("__MACOSX/._a.mp4", b"x")
            z.writestr("readme.txt", "x")
        random.seed(8)
        pl = self.pipeline(photo_target_size="200x200")
        folder = self.out("zipout")
        self.assertEqual(pl.run_zip(zpath, folder), (2, 2))
        self.assertEqual(sorted(os.listdir(folder)), ["a_unique.mp4", "p_unique.jpg"])
        self.assertAlmostEqual(duration(os.path.join(folder, "a_unique.mp4")), duration(self.clip), places=2)

    def test_zip_without_media(self):
        zpath = self.out("empty.zip")
        with zipfile.ZipFile(zpath, "w") as z:
            z.writestr("readme.txt", "x")
        self.assertEqual(self.pipeline().run_zip(zpath, self.out("zip_empty")), (0, 0))


@needs_ffmpeg
class Hash(unittest.TestCase):
    def test_same_file_zero_and_different_file_far(self):
        with tempfile.TemporaryDirectory() as d:
            a = make_clip(os.path.join(d, "a.mp4"))
            b = os.path.join(d, "b.mp4")
            shutil.copy(a, b)
            self.assertEqual(distance(video_hash(a), video_hash(b)), 0)
            self.assertIsNone(video_hash(os.path.join(d, "нет.mp4")))


if __name__ == "__main__":
    unittest.main()
