import os
import tempfile
import unittest

from PIL import Image

from core.photo import parse_size, process_photo
from core.validation import validate
from tests.helpers import settings


class ParseSize(unittest.TestCase):
    def test_forms(self):
        self.assertEqual(parse_size("1080x1350"), (1080, 1350))
        self.assertEqual(parse_size(" 800 х 600 "), (800, 600))  # кириллическая «х»
        self.assertIsNone(parse_size(""))

    def test_bad(self):
        for bad in ("abc", "1080", "0x10", "10x"):
            with self.assertRaises(ValueError):
                parse_size(bad)


class Photo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.src = os.path.join(self.tmp.name, "a.jpg")
        img = Image.new("RGB", (300, 200), (200, 30, 30))
        exif = Image.Exif()
        exif[0x010F] = "TestMaker"
        img.save(self.src, exif=exif)

    def tearDown(self):
        self.tmp.cleanup()

    def test_resize_pads_and_strips_exif(self):
        dst = os.path.join(self.tmp.name, "b.jpg")
        process_photo(self.src, dst, (400, 400), remove_meta=True)
        with Image.open(dst) as im:
            self.assertLessEqual(abs(im.width - 400), 6)
            self.assertLessEqual(abs(im.height - 400), 6)
            self.assertNotIn("exif", im.info)

    def test_exif_kept_when_asked(self):
        dst = os.path.join(self.tmp.name, "c.jpg")
        process_photo(self.src, dst, None, remove_meta=False)
        with Image.open(dst) as im:
            self.assertEqual(im.getexif().get(0x010F), "TestMaker")

    def test_png_and_webp(self):
        for ext in (".png", ".webp"):
            dst = os.path.join(self.tmp.name, "d" + ext)
            process_photo(self.src, dst, (100, 100))
            self.assertTrue(os.path.getsize(dst) > 0)

    def test_exif_orientation_is_applied(self):
        img = Image.new("RGB", (300, 200), "blue")
        exif = Image.Exif()
        exif[0x0112] = 6  # повернуть на 90°
        src = os.path.join(self.tmp.name, "r.jpg")
        img.save(src, exif=exif)
        dst = os.path.join(self.tmp.name, "r2.jpg")
        process_photo(src, dst, None)
        with Image.open(dst) as im:
            self.assertGreater(im.height, im.width)


class Validation(unittest.TestCase):
    def test_defaults_are_valid_in_every_mode(self):
        self.assertEqual(validate(settings(), "single"), [])
        self.assertEqual(validate(settings(batch_folder="/tmp"), "batch"), [])
        self.assertEqual(validate(settings(), "zip"), [])

    def test_reports_each_problem(self):
        s = settings(crf="99", audio_bitrate="много", use_scale=True, scale_w="abc",
                     use_color_time=True)
        errors = validate(s, "single")
        self.assertEqual(len(errors), 4)
        self.assertTrue(any("CRF" in e for e in errors))
        self.assertTrue(any("хотя бы один" in e for e in errors))

    def test_overlay_needs_folder(self):
        self.assertTrue(validate(settings(use_photo_overlay=True), "single"))

    def test_batch_needs_folder_and_count(self):
        errors = validate(settings(batch_count="0"), "batch")
        self.assertEqual(len(errors), 2)

    def test_zip_checks_photo_size(self):
        self.assertTrue(validate(settings(photo_target_size="большой"), "zip"))

    def test_comma_decimal_accepted(self):
        self.assertEqual(validate(settings(use_gamma=True, gamma_val="1,2"), "single"), [])


if __name__ == "__main__":
    unittest.main()
