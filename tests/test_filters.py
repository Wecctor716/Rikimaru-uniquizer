import random
import unittest

from core import filters
from tests.helpers import settings


class ColorFilters(unittest.TestCase):
    def test_off_by_default(self):
        self.assertEqual(filters.color_filters(settings()), [])

    def test_static_values_keep_old_format(self):
        s = settings(use_brightness=True, use_contrast=True, use_hue=True)
        self.assertEqual(filters.color_filters(s),
                         ["eq=brightness=0.01:contrast=1.01", "hue=h=1"])

    def test_timed_channels_use_frame_expressions(self):
        s = settings(use_color_time=True, use_gamma_time=True, use_hue_time=True)
        eq, hue = filters.color_filters(s)
        self.assertTrue(eq.startswith("eq=eval=frame:gamma=1+0.03*sin(2*PI*t/0.11+"))
        self.assertTrue(hue.startswith("hue=h=0+3*sin("))
        self.assertNotIn(",", eq + hue)  # запятая разорвала бы цепочку фильтров

    def test_timed_wave_starts_from_static_value(self):
        s = settings(use_color_time=True, use_brightness_time=True,
                     use_brightness=True, brightness_val="0.02")
        self.assertIn("brightness=0.02+0.03*sin", filters.color_filters(s)[0])

    def test_bad_number(self):
        with self.assertRaises(ValueError):
            filters.color_filters(settings(use_color_time=True, color_deviation_z="много"))


class VideoFilters(unittest.TestCase):
    def test_scale_is_made_even(self):
        s = settings(use_scale=True, scale_w="1281", scale_h="721")
        self.assertEqual(filters.video_filters(s), ["scale=1280:720"])

    def test_noise_texture_is_one_graph_fragment(self):
        random.seed(1)
        vf = filters.video_filters(settings(use_noise_texture=True, noise_opacity="5"))
        self.assertEqual(len(vf), 1)
        self.assertIn("blend=all_mode=overlay:all_opacity=0.050", vf[0])

    def test_noise_texture_opacity_limit(self):
        with self.assertRaises(ValueError):
            filters.video_filters(settings(use_noise_texture=True, noise_opacity="30"))

    def test_boost_zero_adds_nothing(self):
        self.assertEqual(filters.boost_filters(0, (640, 360)), [])
        self.assertEqual(filters.boost_filters(3, None), [])

    def test_boost_keeps_frame_size(self):
        scale, rotate, crop, _ = filters.boost_filters(2, (640, 360))
        self.assertTrue(scale.startswith("scale="))
        self.assertTrue(rotate.startswith("rotate="))
        self.assertTrue(crop.startswith("crop=640:360:"))

    def test_boost_has_no_vignette(self):
        for level in range(1, 10):
            self.assertFalse(any("vignette" in f for f in filters.boost_filters(level, (1080, 1920))))


class OverlayGraph(unittest.TestCase):
    def test_slideshow_enable_and_alpha(self):
        s = settings(overlay_interval="0.5", overlay_opacity="90", overlay_zoom="100")
        graph, label = filters.overlay_graph(s, ["scale=640:360"], ["a.jpg", "b.jpg"], (640, 360))
        self.assertEqual(label, "v1")
        self.assertIn("colorchannelmixer=aa=0.100", graph)
        self.assertIn("enable='eq(mod(floor(t/0.5),2),1)'", graph)
        self.assertTrue(graph.startswith("[0:v]scale=640:360[base];"))

    def test_single_photo_is_always_on(self):
        graph, _ = filters.overlay_graph(settings(), [], ["a.jpg"], (640, 360))
        self.assertNotIn("enable=", graph)
        self.assertTrue(graph.startswith("[0:v]null[base];"))


class AudioFilters(unittest.TestCase):
    def test_off(self):
        self.assertEqual(filters.audio_filters(settings(), 0, 48000, "apad=whole_len=9,atrim=end_sample=9"), [])

    def test_pitch_only_matches_old_chain(self):
        s = settings(use_audio_pitch=True)
        self.assertEqual(filters.audio_filters(s, 0, 48000, "TAIL"),
                         ["asetrate=48000*1.001", "aresample=48000", "TAIL"])

    def test_processing_keeps_tempo_and_ends_with_length_lock(self):
        random.seed(4)
        af = filters.audio_filters(settings(use_audio_processing=True, use_timbre=True, audio_strength="0.08"),
                                   0, 44100, "TAIL")
        self.assertTrue(af[0].startswith("asetrate=44100*"))
        self.assertTrue(af[2].startswith("atempo="))
        self.assertEqual(sum(f.startswith("equalizer=") for f in af), 3)
        self.assertEqual(af[-1], "TAIL")

    def test_strength_limit(self):
        with self.assertRaises(ValueError):
            filters.audio_filters(settings(use_audio_processing=True, audio_strength="0.5"), 0, 44100, None)


if __name__ == "__main__":
    unittest.main()
