"""Desktop regression checks. Opt in with RUN_GUI_TESTS=1 on a GUI session."""
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import zipfile

from tests.helpers import HAS_FFMPEG, make_clip

GUI = os.environ.get('RUN_GUI_TESTS') == '1'
if GUI:
    from ui.main_window import VideoUniqueApp, PAGES
    from ui.components import Field, Section, Check
    from core.defaults import DEFAULTS


class WaitingPipeline:
    result = True
    delay = .25

    def __init__(self, settings, log, progress):
        self.s, self.log, self.progress = settings, log, progress
        self.cancelled = False
        self.stop = threading.Event()

    def cancel(self):
        self.cancelled = True
        self.stop.set()

    def run_single(self, out):
        self.log('Проверка фоновой работы')
        for i in range(5000):
            self.progress(i/5000, '2x')
        self.stop.wait(self.delay)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result

    def run_batch(self, folder, base, count):
        self.run_single(folder)
        return count


@unittest.skipUnless(GUI, 'RUN_GUI_TESTS=1 and a desktop session are required')
class DesktopWorkflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.source = cls.root / 'input.mp4'
        cls.source.write_bytes(b'fixture')
        cls.errors = []
        with patch('ui.main_window.load_settings'):
            cls.app = VideoUniqueApp()
        cls.app.report_callback_exception = lambda *e: cls.errors.append(e)
        cls.app.update()

    @classmethod
    def tearDownClass(cls):
        cls.app._closing = True
        cls.app.destroy()
        cls.temp.cleanup()

    def setUp(self):
        a = self.app
        self.wait_until(lambda: not a._busy)
        for name, value in DEFAULTS.items():
            getattr(a, name).set(value)
        a._set_mode('single')
        a.input_file.set(str(self.source))
        a.output_file.set(str(self.root / 'fake-output.mp4'))
        a._set_notice()
        a.show_page('files')
        a.update()
        WaitingPipeline.result, WaitingPipeline.delay = True, .25

    def tearDown(self):
        self.assertEqual(self.errors, [], 'Tk callback exception')

    def wait_until(self, predicate, timeout=8):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.app.update()
            if predicate():
                return
            time.sleep(.01)
        self.fail('GUI operation timed out')

    def run_fake(self):
        with patch('ui.main_window.Pipeline', WaitingPipeline):
            self.app.start_process()

    def test_all_pages_resize_and_keyboard_navigation(self):
        a = self.app
        for key in PAGES:
            a.show_page(key)
            a.update()
        for width, height in [(860, 640), (1180, 800), (1920, 1080)]:
            a.geometry(f'{width}x{height}')
            a.update()
            self.assertLessEqual(a.start_btn.winfo_rootx() + a.start_btn.winfo_width(), a.winfo_rootx() + a.winfo_width())
            self.assertLessEqual(a.brand_label.winfo_rootx() + a.brand_label.winfo_width(), a.sidebar.winfo_rootx() + a.sidebar.winfo_width())
            self.assertLessEqual(a._nav['activity'].winfo_rooty() + a._nav['activity'].winfo_height(), a.language_field.winfo_rooty())
        a._nav['files']._canvas.focus_force()
        a._nav['files']._canvas.event_generate('<Return>')
        a.update()
        self.assertEqual(a._active_page, 'files')

    def test_empty_source_has_inline_recovery(self):
        a = self.app
        a.input_file.set('')
        with patch('ui.main_window.messagebox.showerror') as modal:
            a.start_process()
        self.assertFalse(a._busy)
        self.assertIn('Выберите', a.notice.cget('text'))
        modal.assert_not_called()

    def test_source_cannot_be_overwritten(self):
        a = self.app
        a.output_file.set(str(self.source))
        a.start_process()
        self.assertFalse(a._busy)
        self.assertIn('совпадают', a.notice.cget('text'))
        self.assertEqual(self.source.read_bytes(), b'fixture')

    def test_batch_does_not_require_single_output(self):
        a = self.app
        a._set_mode('batch')
        a.output_file.set('')
        a.batch_folder.set(str(self.root / 'fake-batch'))
        a.batch_count.set('2')
        self.run_fake()
        self.assertTrue(a._busy)
        self.wait_until(lambda: not a._busy)
        self.assertEqual(a.status_label.cget('text'), 'Готово: 2 из 2')

    def test_batch_cannot_replace_source(self):
        a = self.app
        original = self.root / 'protected_1.mp4'
        original.write_bytes(b'keep')
        a.input_file.set(str(original))
        a._set_mode('batch')
        a.batch_folder.set(str(self.root))
        a.base_filename.set('protected')
        a.batch_count.set('1')
        a.start_process()
        self.assertFalse(a._busy)
        self.assertIn('заменит исходник', a.notice.cget('text'))
        self.assertEqual(original.read_bytes(), b'keep')

    def test_permission_error_is_recoverable(self):
        a = self.app
        a._set_mode('zip')
        a.zip_file.set(str(self.source))
        a.zip_output_folder.set(str(self.root))
        with patch('ui.main_window.os.scandir', side_effect=PermissionError('Нет доступа')):
            a.start_process()
        self.assertFalse(a._busy)
        self.assertIn('права доступа', a.notice.cget('text'))

    def test_worker_snapshot_progress_and_responsiveness(self):
        a = self.app
        heartbeat = []
        a.after(20, lambda: heartbeat.append(True))
        self.run_fake()
        running = a.pipeline
        a.crf.set('30')
        self.assertEqual(running.s.crf.get(), '23')
        self.wait_until(lambda: not a._busy)
        self.assertTrue(heartbeat)
        self.assertEqual(a.progress.get(), 1)
        self.assertEqual(a.status_label.cget('text'), 'Видео готово')
        self.assertEqual(a.start_btn.cget('state'), 'normal')
        self.assertEqual(a.cancel_btn.cget('state'), 'disabled')

    def test_cancel_waits_for_worker_and_restores_controls(self):
        a = self.app
        WaitingPipeline.delay = 4
        self.run_fake()
        a.cancel_process()
        self.assertTrue(a._busy)
        self.assertEqual(a.status_label.cget('text'), 'Остановка…')
        self.wait_until(lambda: not a._busy)
        self.assertEqual(a.status_label.cget('text'), 'Обработка отменена')
        self.assertEqual(a.start_btn.cget('state'), 'normal')

    def test_exception_and_false_result_are_not_success(self):
        a = self.app
        for result in [False, RuntimeError('Недостаточно места')]:
            WaitingPipeline.result = result
            self.run_fake()
            self.wait_until(lambda: not a._busy)
            self.assertNotEqual(a.status_label.cget('text'), 'Видео готово')
            self.assertTrue(a.notice.cget('text'))
            self.assertIsNone(a._result_folder)

    def test_disabled_settings_follow_parent_and_timing(self):
        a = self.app
        a.show_page('effects')
        a.update()
        section = next(w for w in a._descendants(a._pages['effects']) if isinstance(w, Section) and w.var is a.use_color_time)
        children = [w for w in a._descendants(section.body) if isinstance(w, Field)]
        self.assertTrue(all(w.control.cget('state') == 'disabled' for w in children))
        a.use_color_time.set(True)
        self.assertTrue(all(w.control.cget('state') == 'normal' for w in children))
        a.use_gamma_time.set(True)
        self.run_fake()
        a.show_page('export')
        a.update()
        self.assertEqual(a.trim_control.check.cget('state'), 'disabled')
        self.assertTrue(all(w.control.cget('state') == 'disabled' for w in children))
        self.wait_until(lambda: not a._busy)
        self.assertTrue(all(w.control.cget('state') == 'normal' for w in children))
        self.assertEqual(a.trim_control.check.cget('state'), 'disabled')
        a.keep_timing.set(False)
        self.assertEqual(a.trim_control.check.cget('state'), 'normal')

    def test_log_flood_is_bounded_and_keeps_latest(self):
        a = self.app
        a.show_page('activity')
        for i in range(6000):
            a._emit('log', f'event-{i}')
        self.wait_until(lambda: 'event-5999' in a.log.get('1.0', 'end'))
        self.assertLessEqual(len(a._history), 2000)
        self.assertNotIn('event-0\n', a.log.get('1.0', 'end'))
        self.assertLessEqual(int(a.log.index('end-1c').split('.')[0]), 2000)

    @unittest.skipUnless(HAS_FFMPEG, 'ffmpeg required')
    def test_real_single_batch_and_zip(self):
        a = self.app
        clip = make_clip(self.root / 'real.mp4', seconds=.5, size='160x120')
        a.input_file.set(clip)
        a.preset.set('ultrafast')
        a.output_file.set(str(self.root / 'real-output.mp4'))
        a.start_process()
        self.assertTrue(a._busy)
        self.wait_until(lambda: not a._busy, 15)
        self.assertTrue((self.root / 'real-output.mp4').is_file())
        self.assertEqual(a.status_label.cget('text'), 'Видео готово')
        a._set_mode('batch')
        a.batch_folder.set(str(self.root / 'real-batch'))
        a.batch_count.set('2')
        a.start_process()
        self.wait_until(lambda: not a._busy, 15)
        self.assertEqual(len(list((self.root / 'real-batch').glob('*.mp4'))), 2)
        archive = self.root / 'real.zip'
        with zipfile.ZipFile(archive, 'w') as z:
            z.write(clip, 'clip.mp4')
        a._set_mode('zip')
        a.zip_file.set(str(archive))
        a.zip_output_folder.set(str(self.root / 'real-zip'))
        a.start_process()
        self.wait_until(lambda: not a._busy, 15)
        self.assertTrue((self.root / 'real-zip' / 'clip_unique.mp4').is_file())
        self.assertEqual(a.status_label.cget('text'), 'Готово: 1 из 1')
