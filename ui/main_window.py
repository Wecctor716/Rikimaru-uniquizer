"""Task-oriented desktop UI. All media work runs outside Tk's event loop."""
import collections
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk

import customtkinter as ctk
from PIL import Image
from tkinter import filedialog, messagebox

from core.config import load_settings, save_settings, snapshot
from core.defaults import DEFAULTS
from core.pipeline import Pipeline
from core.probe import probe_video
from core.runner import missing_tools, probe_duration
from core.validation import validate
from ui.components import Button, Check, Columns, Field, Hint, PathField, ScrollPage, Section, ToggleField, font, label, set_enabled_tree
from utils.constants import COLORS as C, CITIES_GPS
from utils.i18n import translate

ctk.set_appearance_mode('light')
POLL_MS = 80
SOURCE_VIDEO, SOURCE_ZIP = 'Видео', 'ZIP архив'
PAGES = {
    'files': ('Файлы', 'Выберите источник и место сохранения.'),
    'effects': ('Изображение и звук', 'Изменения применяются ко всем видео в задании.'),
    'metadata': ('Метаданные', 'Устройство, место и время съёмки.'),
    'export': ('Экспорт', 'Качество, размер и параметры кодирования.'),
    'checks': ('Проверка различий', 'Сравнение кадров исходника и обработанных копий.'),
    'activity': ('Журнал', 'События текущего сеанса и подробности обработки.'),
}
LOGO_PATH = Path(__file__).resolve().parents[1] / 'Rikimaru-logo-black-blue.png'


class VideoUniqueApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title('Rikimaru')
        self.geometry('1180x800')
        self.minsize(860, 640)
        self.configure(fg_color=C['bg_base'])
        for name, default in DEFAULTS.items():
            setattr(self, name, ctk.BooleanVar(self, value=default) if isinstance(default, bool) else ctk.StringVar(self, value=default))
        load_settings(self)
        self.language.trace_add('write', self._language_changed)
        self.pipeline = None
        self._busy = self._closing = False
        self._missing = []
        self._events = queue.SimpleQueue()
        self._mail_lock = threading.Lock()
        self._pending_logs = collections.deque(maxlen=2000)
        self._latest_progress = None
        self._history = collections.deque(maxlen=2000)
        self._pages, self._nav = {}, {}
        self._active_page = None
        self._keyboard_navigation = False
        self._last_percent = -1
        self._started_at = None
        self._result_folder = None
        self._probe_id = 0
        self._probe_job = None
        self._probe_gate = threading.Semaphore(1)
        self._summary_job = None
        self._worker = None
        self._last_output_auto = ''
        self._log_count = 0
        self._rendered_logs = -1
        self.log = None
        self.build_ui()
        self._wire_state()
        self.protocol('WM_DELETE_WINDOW', self.on_close)
        for event in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            self.bind_all(event, self._wheel, add='+')
        try:
            self.bind_all('<TouchpadScroll>', self._touchpad, add='+')
        except tk.TclError:
            pass
        mod = 'Command' if sys.platform == 'darwin' else 'Control'
        self.bind(f'<{mod}-o>', lambda e: self.choose_source())
        self.bind(f'<{mod}-Return>', lambda e: self.start_process())
        self.bind(f'<{mod}-l>', lambda e: self.show_page('activity'))
        self.bind('<Escape>', lambda e: self.cancel_process() if self._busy else None)
        self.bind('<FocusIn>', self._reveal_focus, add='+')
        self.bind_all('<KeyPress-Tab>', self._keyboard_input, add='+')
        self.bind_all('<ButtonPress-1>', self._pointer_input, add='+')
        self._pump_job = self.after(POLL_MS, self._pump)
        self.after(100, self._check_tools)

    def _t(self, text):
        return translate(text, self.language.get())

    def _language_changed(self, *_):
        if self._busy:
            return
        self._rebuild_ui()

    def _rebuild_ui(self):
        for child in self.winfo_children():
            child.destroy()
        self._pages, self._nav = {}, {}
        self._active_page = None
        self.log = None
        self._rendered_logs = -1
        self.build_ui()
        self._check_tools()

    def build_ui(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.sidebar = ctk.CTkFrame(self, width=224, corner_radius=0, fg_color=C['sidebar'])
        self.sidebar.grid(row=0, column=0, rowspan=2, sticky='nsew')
        self.sidebar.grid_propagate(False)
        self.sidebar.grid_columnconfigure(0, weight=1)
        self.sidebar.grid_rowconfigure(3, weight=1)
        brand = ctk.CTkFrame(self.sidebar, fg_color='transparent')
        brand.grid(row=0, column=0, sticky='ew', padx=14, pady=(14, 16))
        with Image.open(LOGO_PATH) as source:
            logo = source.convert('RGBA')
        self.brand_image = ctk.CTkImage(light_image=logo, size=(196, 65))
        self.brand_label = ctk.CTkLabel(brand, image=self.brand_image, text='', width=196, height=65)
        self.brand_label.pack(anchor='w')
        label(brand, 'ВИДЕОМАСТЕРСКАЯ', 10, C['text_secondary']).pack(anchor='w', pady=(4, 0), padx=(12, 0))
        label(self.sidebar, 'РАБОЧАЯ ОБЛАСТЬ', 10, C['text_muted'], weight='bold').grid(row=1, column=0, sticky='w', padx=24, pady=(0, 11))
        nav = ctk.CTkFrame(self.sidebar, fg_color='transparent')
        nav.grid(row=2, column=0, sticky='ew', padx=14)
        for i, (key, (title, _)) in enumerate(PAGES.items()):
            b = Button(nav, title, lambda k=key: self.show_page(k), width=196, height=44,
                       anchor='w', border_width=0, fg_color='transparent', corner_radius=9,
                       font=font(13, 'bold'))
            b.pack(fill='x', pady=(0, 4 if key != 'checks' else 20))
            self._nav[key] = b
        foot = ctk.CTkFrame(self.sidebar, fg_color='transparent')
        foot.grid(row=4, column=0, sticky='ew', padx=24, pady=24)
        self.language_field = Field(foot, 'Язык', self.language, values=['Русский', 'English'], width=140)
        self.language_field.pack(fill='x', pady=(0, 14))
        self.engine_label = label(foot, 'Проверка ffmpeg…', 11, C['text_muted'])
        self.engine_label.pack(anchor='w')
        Hint(foot, self._t('⌘O  Открыть файл\n⌘↵  Начать обработку' if sys.platform == 'darwin' else 'Ctrl+O  Открыть файл\nCtrl+Enter  Обработать')).pack(fill='x', pady=(14, 0))

        work = ctk.CTkFrame(self, fg_color='transparent', corner_radius=0)
        work.grid(row=0, column=1, sticky='nsew')
        work.grid_columnconfigure(0, weight=1)
        work.grid_rowconfigure(2, weight=1)
        header = ctk.CTkFrame(work, fg_color='transparent')
        header.grid(row=0, column=0, sticky='ew', padx=34, pady=(28, 20))
        header.grid_columnconfigure(0, weight=1)
        heading = ctk.CTkFrame(header, fg_color='transparent')
        heading.grid(row=0, column=0, sticky='ew')
        self.page_title = label(heading, '', 32, weight='bold')
        self.page_title.pack(anchor='w')
        self.page_subtitle = Hint(heading, '')
        self.page_subtitle.pack(fill='x', pady=(5, 0))
        self.engine_pill = ctk.CTkLabel(header, text='  ' + self._t('Проверка системы').upper() + '  ', height=28,
                                        corner_radius=14, fg_color=C['active_fill'],
                                        text_color=C['warning'], font=font(10, 'bold'))
        self.engine_pill.grid(row=1, column=0, sticky='w', pady=(12, 0))
        self.notice = Hint(work, '')
        self.notice.grid(row=1, column=0, sticky='ew', padx=34, pady=(0, 12))
        self.notice.grid_remove()
        self.page_host = ctk.CTkFrame(work, fg_color='transparent', corner_radius=0)
        self.page_host.grid(row=2, column=0, sticky='nsew')
        self.page_host.grid_rowconfigure(0, weight=1)
        self.page_host.grid_columnconfigure(0, weight=1)

        dock = ctk.CTkFrame(self, fg_color=C['sidebar'], corner_radius=0)
        dock.grid(row=1, column=1, sticky='ew')
        ctk.CTkFrame(dock, height=1, corner_radius=0, fg_color=C['border']).pack(fill='x')
        row = ctk.CTkFrame(dock, fg_color='transparent')
        row.pack(fill='x', padx=28, pady=(16, 12))
        row.grid_columnconfigure(0, weight=1)
        info = ctk.CTkFrame(row, fg_color='transparent')
        info.grid(row=0, column=0, sticky='ew', padx=(0, 16))
        self.status_label = label(info, 'Выберите исходный файл', 13, weight='bold')
        self.status_label.pack(fill='x')
        self.progress_detail = label(info, 'Готово к работе', 11, C['text_secondary'])
        self.progress_detail.pack(fill='x', pady=(2, 0))
        self.cancel_btn = Button(row, 'Отменить', self.cancel_process, width=100, state='disabled')
        self.cancel_btn.grid(row=0, column=1, padx=(0, 10))
        self.result_btn = Button(row, 'Результат', self.open_result, width=100)
        self.result_btn.grid(row=0, column=1, padx=(0, 10))
        self.result_btn.grid_remove()
        self.start_btn = Button(row, 'Обработать видео', self.start_process, variant='primary', width=180, height=42)
        self.start_btn.grid(row=0, column=2)
        self.progress = ctk.CTkProgressBar(dock, height=3, corner_radius=0, fg_color=C['border'], progress_color=C['accent'])
        self.progress.pack(fill='x')
        self.progress.set(0)
        self.show_page('files')

    def show_page(self, key):
        if key == self._active_page:
            return
        if self._active_page:
            self._pages[self._active_page].grid_remove()
        if key not in self._pages:
            page = ScrollPage(self.page_host)
            self._pages[key] = page
            getattr(self, '_build_' + key)(page.content)
            page.bind_wheel(self._wheel)
            if self._busy and key != 'activity':
                set_enabled_tree(page.content, False)
        self._pages[key].grid(row=0, column=0, sticky='nsew')
        self._active_page = key
        self.page_title.configure(text=self._t(PAGES[key][0]))
        self.page_subtitle.configure(text=self._t(PAGES[key][1]))
        for name, button in self._nav.items():
            button.configure(fg_color=C['active_fill'] if name == key else 'transparent',
                             text_color=C['accent'] if name == key else C['text_secondary'])
        if key == 'activity':
            self._render_log()

    def _touchpad(self, event):
        self._keyboard_navigation = False
        ancestor = event.widget
        while ancestor is not None:
            if isinstance(ancestor, (tk.Text, ctk.CTkTextbox)):
                return  # Tk's Text class handles its own precise scrolling.
            ancestor = getattr(ancestor, 'master', None)
        page = self._pages.get(self._active_page)
        if page is not None and page.winfo_ismapped():
            _, dy = self.tk.call('tk::PreciseScrollDeltas', event.delta)
            canvas = page._parent_canvas
            region = canvas.bbox(page._window)
            if region and region[3] > canvas.winfo_height():
                canvas.yview_moveto(canvas.yview()[0] - float(dy) / region[3])
            return 'break'

    def _wheel(self, event):
        self._keyboard_navigation = False
        ancestor = event.widget
        while ancestor is not None:
            if isinstance(ancestor, (tk.Text, ctk.CTkTextbox)):
                return
            ancestor = getattr(ancestor, 'master', None)
        # Do not rely on CTk's internal widget parent chain: wheel events can
        # originate from a native canvas that does not expose ScrollPage as an
        # ancestor. The page that owns the binding is always the right target.
        page = self._pages.get(self._active_page)
        if page is not None and page.winfo_ismapped():
            page.scroll(event)
            return 'break'

    def _reveal_focus(self, event):
        if not self._keyboard_navigation:
            return
        widget = event.widget
        ancestor = widget
        while ancestor is not None and not isinstance(ancestor, ScrollPage):
            ancestor = getattr(ancestor, 'master', None)
        if ancestor is None or not ancestor.winfo_ismapped():
            return
        canvas = ancestor._parent_canvas
        # Container focus must never scroll an entire section into view.
        if widget.winfo_height() >= canvas.winfo_height():
            return
        top = widget.winfo_rooty() - canvas.winfo_rooty()
        bottom = top + widget.winfo_height()
        offset = top - 12 if top < 0 else (bottom - canvas.winfo_height() + 12 if bottom > canvas.winfo_height() else 0)
        if offset:
            canvas.yview_scroll(int(offset), 'units')

    def _keyboard_input(self, event):
        self._keyboard_navigation = True

    def _pointer_input(self, event):
        self._keyboard_navigation = False
        focused = self.focus_get()
        if isinstance(focused, tk.Canvas):
            focused.configure(highlightthickness=0)

    def _fields(self, parent, specs, count=2):
        cols = Columns(parent, count)
        for name, title, *values in specs:
            cols.add(Field(cols, title, getattr(self, name), values=values[0] if values else None))
        return cols

    def _checks(self, parent, specs, count=2):
        cols = Columns(parent, count)
        for name, title in specs:
            cols.add(Check(cols, title, getattr(self, name)))
        return cols

    def _build_files(self, parent):
        intro = ctk.CTkFrame(parent, fg_color='transparent')
        intro.pack(fill='x', pady=(0, 14))
        label(intro, 'Начните с источника', 15, weight='bold').pack(anchor='w')
        Hint(intro, 'Выберите сценарий обработки — остальные параметры можно настроить позже.').pack(fill='x', pady=(3, 0))
        modes = ctk.CTkFrame(parent, fg_color=C['sidebar'], corner_radius=12)
        modes.pack(fill='x', pady=(0, 22))
        self.mode_buttons = {}
        for key, title in [('single', 'Одно видео'), ('batch', 'Несколько копий'), ('zip', 'ZIP-архив')]:
            b = Button(modes, title, lambda k=key: self._set_mode(k), width=120, height=44,
                       corner_radius=9, border_width=0, font=font(13, 'bold'))
            b.pack(side='left', fill='x', expand=True, padx=4, pady=4)
            self.mode_buttons[key] = b
        self.source_card = Section(parent, 'Исходный файл')
        source_row = ctk.CTkFrame(self.source_card.body, fg_color='transparent')
        source_row.pack(fill='x', pady=(6, 6))
        source_row.grid_columnconfigure(0, weight=1)
        source_text = ctk.CTkFrame(source_row, fg_color='transparent')
        source_text.grid(row=0, column=0, sticky='ew', padx=(0, 16))
        self.source_name = Hint(source_text, 'Выберите видео для обработки', size=18, weight='bold', color=C['text_primary'])
        self.source_name.pack(fill='x')
        self.source_info = Hint(source_text, 'MP4, MOV, MKV, AVI или WebM')
        self.source_info.pack(fill='x', pady=(7, 0))
        self.source_button = Button(source_row, 'Выбрать файл…', self.choose_source, variant='primary', width=150, height=44)
        self.source_button.grid(row=0, column=1)
        self.source_path = Hint(self.source_card.body, '')
        self.source_path.pack(fill='x', pady=(8, 0))

        out = Section(parent, 'Сохранение')
        self.single_output = ctk.CTkFrame(out.body, fg_color='transparent')
        PathField(self.single_output, 'Готовое видео', self.output_file, self.choose_output).pack(fill='x')
        self.batch_output = ctk.CTkFrame(out.body, fg_color='transparent')
        PathField(self.batch_output, 'Папка для копий', self.batch_folder, self.choose_batch_folder).pack(fill='x', pady=(0, 14))
        self._fields(self.batch_output, [('batch_count', 'Количество копий'), ('base_filename', 'Имя файлов')])
        Hint(self.batch_output, 'К имени добавляется номер: video_1.mp4, video_2.mp4…').pack(fill='x')
        self.zip_output = ctk.CTkFrame(out.body, fg_color='transparent')
        PathField(self.zip_output, 'Папка результата', self.zip_output_folder, self.choose_zip_output).pack(fill='x', pady=(0, 14))
        self._fields(self.zip_output, [('photo_target_size', 'Размер фото, Ш × В')], 1)
        Check(self.zip_output, 'Удалять метаданные фотографий', self.photo_remove_meta).pack(anchor='w', pady=(8, 0))
        Hint(self.zip_output, 'Видео и фотографии сохраняются отдельными файлами.').pack(fill='x', pady=(6, 0))
        summary = ctk.CTkFrame(parent, fg_color='transparent')
        summary.pack(fill='x', pady=(4, 0))
        summary.grid_columnconfigure(0, weight=1)
        self.export_summary = Hint(summary, '')
        self.export_summary.grid(row=0, column=0, sticky='ew', padx=(0, 12))
        Button(summary, 'Настроить экспорт', lambda: self.show_page('export'), width=160).grid(row=0, column=1)
        self._show_source()

    def _build_effects(self, parent):
        s = Section(parent, 'Изменение цвета во времени', 'Плавные колебания выбранных параметров.', self.use_color_time)
        self._checks(s.body, [('use_gamma_time', 'Гамма'), ('use_brightness_time', 'Яркость'), ('use_contrast_time', 'Контраст'), ('use_saturation_time', 'Насыщенность'), ('use_hue_time', 'Оттенок')])
        self._fields(s.body, [('color_interval', 'Интервал, с · 0,02–60'), ('color_deviation_z', 'Отклонение · 0–0,50')])
        s = Section(parent, 'Коррекция изображения')
        cols = Columns(s.body, 2, 260)
        for name, title, value in [('use_brightness', 'Яркость', 'brightness_val'), ('use_contrast', 'Контраст', 'contrast_val'), ('use_saturation', 'Насыщенность', 'saturation_val'), ('use_gamma', 'Гамма', 'gamma_val'), ('use_hue', 'Оттенок, °', 'hue_val'), ('use_noise', 'Шум видео', 'noise_strength')]:
            cols.add(ToggleField(cols, title, getattr(self, name), getattr(self, value)))
        s = Section(parent, 'Шумовая текстура', 'Слабый движущийся шум поверх изображения.', self.use_noise_texture)
        self._fields(s.body, [('noise_opacity', 'Непрозрачность, % · 0–10')], 1)
        s = Section(parent, 'Обработка звука', 'Небольшие изменения звучания без изменения темпа.', self.use_audio_processing)
        self._fields(s.body, [('audio_strength', 'Сила обработки · 0–0,10')], 1)
        Check(s.body, 'Изменять тембр и эквализацию', self.use_timbre).pack(anchor='w', pady=(6, 0))
        s = Section(parent, 'Высота звука')
        ToggleField(s.body, 'Изменять питч', self.use_audio_pitch, self.pitch_val).pack(fill='x')
        Hint(s.body, '1,0 — исходное звучание. Допустимо от 0,5 до 2,0.').pack(fill='x', pady=(8, 0))
        s = Section(parent, 'Фотографии поверх видео', 'Изображения из выбранной папки сменяются во время ролика.', self.use_photo_overlay)
        PathField(s.body, 'Папка с фотографиями', self.overlay_folder, self.choose_overlay_folder).pack(fill='x', pady=(0, 14))
        self._fields(s.body, [('overlay_zoom', 'Масштаб, %'), ('overlay_interval', 'Интервал, с'), ('overlay_opacity', 'Прозрачность, %')], 3)
        Hint(s.body, 'Прозрачность 100% полностью скрывает фотографии.').pack(fill='x')

    def _build_metadata(self, parent):
        s = Section(parent, 'Метаданные iPhone', 'Контейнер QuickTime и согласованные данные устройства, камеры и iOS.')
        Check(s.body, 'Использовать структуру метаданных iPhone', self.real_metadata).pack(anchor='w')
        Hint(s.body, 'Для прежнего режима, при выключенной опции, требуется exiftool.').pack(fill='x', pady=(8, 0))
        s = Section(parent, 'Заменять метаданные', 'Случайные значения формируются для каждой копии.', self.replace_metadata)
        self._checks(s.body, [('random_device', 'Устройство'), ('random_ios', 'Версия iOS'), ('random_time', 'Дата и время'), ('random_gps', 'GPS'), ('random_altitude', 'Высота'), ('random_aperture', 'Диафрагма'), ('random_focal', 'Фокусное расстояние')])
        s = Section(parent, 'Место съёмки', 'Часовой пояс соответствует выбранному городу.')
        self.city_field = Field(s.body, 'Город', self.selected_city, values=list(CITIES_GPS))
        self.city_field.pack(fill='x', pady=(0, 10))
        Check(s.body, 'Случайный город для каждой копии', self.random_city).pack(anchor='w')
        self.random_city.trace_add('write', lambda *_: self.city_field.set_locked(bool(self.random_city.get())))
        self.city_field.set_locked(bool(self.random_city.get()))
        Hint(s.body, 'В пакете каждой копии автоматически назначается отдельный город.').pack(fill='x', pady=(8, 0))

    def _build_export(self, parent):
        s = Section(parent, 'Качество и сжатие', 'Меньше CRF — выше качество и больше размер файла.')
        self._fields(s.body, [('codec', 'Видеокодек', ['libx264', 'libx265']), ('crf', 'Качество CRF · 0–51')])
        self._fields(s.body, [('preset', 'Пресет кодирования', ['ultrafast', 'superfast', 'veryfast', 'faster', 'fast', 'medium', 'slow', 'slower', 'veryslow']), ('audio_bitrate', 'Битрейт звука', ['96k', '128k', '192k', '256k', '320k'])])
        Hint(s.body, 'H.264 (libx264) — для совместимости. Медленные пресеты эффективнее сжимают, но увеличивают время обработки.').pack(fill='x')
        s = Section(parent, 'Сжатие до заданного размера', 'Программа сама подберёт видеобитрейт и выполнит двухпроходное кодирование для максимального качества в заданном объёме.', self.target_size_enabled)
        ToggleField(s.body, 'Целевой размер, МБ', self.target_size_enabled, self.target_size_mb).pack(fill='x')
        Hint(s.body, 'Размер является верхним пределом итогового видео. Для лучшего качества сохраняйте исходное разрешение и длительность.').pack(fill='x', pady=(8, 0))
        s = Section(parent, 'Размер и длительность')
        self._checks(s.body, [('keep_timing', 'Сохранять длительность исходника')], 1)
        cols = Columns(s.body, 2, 260)
        cols.add(ToggleField(cols, 'Изменить ширину, px', self.use_scale, self.scale_w))
        self.height_field = cols.add(Field(cols, 'Высота, px', self.scale_h))
        self.use_scale.trace_add('write', lambda *_: self.height_field.set_locked(not self.use_scale.get()))
        self.height_field.set_locked(not self.use_scale.get())
        ToggleField(s.body, 'Частота кадров, FPS', self.use_fps, self.fps_val).pack(fill='x', pady=6)
        self.trim_control = ToggleField(s.body, 'Обрезать начало, с', self.use_trim, self.trim_val)
        self.trim_control.pack(fill='x', pady=6)
        self.keep_timing.trace_add('write', lambda *_: self.trim_control.set_enabled(not self.keep_timing.get() and not self._busy))
        self.trim_control.set_enabled(not self.keep_timing.get())
        Hint(s.body, 'Обрезка доступна, если сохранение длительности выключено.').pack(fill='x', pady=(4, 0))
        s = Section(parent, 'Ограничение битрейта', variable=self.limit_bitrate)
        self._fields(s.body, [('max_bitrate', 'Максимум, Мбит/с · 1–500')], 1)
        s = Section(parent, 'Структура сжатия · GOP', 'Дополнительные настройки для опытных пользователей.', self.use_gop)
        self._fields(s.body, [('gop_size', 'GOP, кадры'), ('b_frames', 'B-кадры'), ('ref_frames', 'Опорные кадры')], 3)
        Check(s.body, 'Случайные I-кадры', self.random_i_frames).pack(anchor='w', pady=(6, 0))

    def _build_checks(self, parent):
        s = Section(parent, 'Измерять различия', 'VideoHash сравнивает кадры и записывает результат в журнал. Звук не учитывается.', self.use_videohash)
        Hint(s.body, '0 бит — совпадение визуальных отпечатков. Измерение само по себе не запускает повторное кодирование.').pack(fill='x')
        s = Section(parent, 'Повторять обработку до порога', 'Если копия слишком похожа на исходник, параметры усиливаются и кодирование повторяется.', self.use_diff_control)
        self._fields(s.body, [('min_diff_bits', 'Минимальное различие, бит · 1–64'), ('copy_attempts', 'Попыток на копию · 1–10')])
        Hint(s.body, 'Если порог не достигнут, сохраняется лучшая копия. Повторные попытки увеличивают время обработки.').pack(fill='x', pady=(4, 0))

    def _build_activity(self, parent):
        actions = ctk.CTkFrame(parent, fg_color='transparent')
        actions.pack(fill='x', pady=(0, 16))
        self.open_result_btn = Button(actions, 'Открыть папку результата', self.open_result, width=210,
                                      state='normal' if self._result_folder else 'disabled')
        self.open_result_btn.pack(side='left')
        Button(actions, 'Копировать журнал', self.copy_log, width=170).pack(side='right')
        self.log = ctk.CTkTextbox(parent, height=450, corner_radius=8, fg_color=C['sidebar'],
                                 border_width=1, border_color=C['border'], text_color=C['text_secondary'],
                                 font=font(12, mono=True), wrap='word', state='disabled')
        self.log.pack(fill='both', expand=True)
        Hint(parent, 'Журнал хранит последние 2 000 строк текущего сеанса.').pack(fill='x', pady=(10, 0))

    def _mode(self):
        return 'zip' if self.source_mode.get() == SOURCE_ZIP else ('batch' if self.batch_mode.get() else 'single')

    def _set_mode(self, mode):
        if self._busy:
            return
        self.source_mode.set(SOURCE_ZIP if mode == 'zip' else SOURCE_VIDEO)
        self.batch_mode.set(mode == 'batch')
        self._show_source()

    def _wire_state(self):
        for name in ('source_mode', 'batch_mode'):
            getattr(self, name).trace_add('write', lambda *_: self._show_source())
        for name in ('input_file', 'zip_file'):
            getattr(self, name).trace_add('write', lambda *_: self._source_changed())
        for name in ('codec', 'crf', 'preset', 'audio_bitrate', 'batch_count', 'output_file', 'batch_folder', 'zip_output_folder'):
            getattr(self, name).trace_add('write', lambda *_: self._schedule_summary())
        self._source_changed()
        self._update_summary()

    def _show_source(self):
        mode = self._mode()
        for key, b in self.mode_buttons.items():
            b.configure(fg_color=C['surface'] if key == mode else C['sidebar'],
                        border_color=C['accent'] if key == mode else C['btn_border'],
                        text_color=C['accent'] if key == mode else C['text_secondary'])
        for p in (self.single_output, self.batch_output, self.zip_output):
            p.pack_forget()
        {'single': self.single_output, 'batch': self.batch_output, 'zip': self.zip_output}[mode].pack(fill='x')
        self._source_changed()
        self._update_summary()

    def _source_changed(self):
        self._probe_id += 1
        token = self._probe_id
        if self._probe_job:
            self.after_cancel(self._probe_job)
            self._probe_job = None
        path = self.zip_file.get() if self._mode() == 'zip' else self.input_file.get()
        self.source_name.configure(text=self._ellipsize(Path(path).name, 62) if path else self._t('Выберите ZIP-архив' if self._mode() == 'zip' else 'Выберите видео для обработки'))
        self.source_path.configure(text=path or self._t('Файл не выбран'))
        self.source_info.configure(text=self._t(('Видео и фотографии в одном архиве' if self._mode() == 'zip' else 'MP4, MOV, MKV, AVI или WebM') if not path else 'Чтение параметров…'))
        if path:
            zip_mode = self._mode() == 'zip'
            self._probe_job = self.after(180, lambda: self._start_probe(path, token, zip_mode))
        if not self._busy:
            self.status_label.configure(text=self._t('Можно начинать' if path else 'Выберите исходный файл'), text_color=C['text_primary'])

    @staticmethod
    def _ellipsize(text, length):
        return text if len(text) <= length else text[:length-17] + '…' + text[-16:]

    def _start_probe(self, path, token, zip_mode):
        self._probe_job = None
        def work():
            with self._probe_gate:
                if token != self._probe_id or self._closing:
                    return
                try:
                    size = os.path.getsize(path) / (1024 * 1024)
                    info = f'{size:.1f}{self._t(" МБ")}'
                    if not zip_mode:
                        dims = probe_video(path)
                        duration = probe_duration(path)
                        if dims:
                            w, h, fps = dims
                            info = f'{w} × {h}  ·  {fps:g} {self._t("кадр/с  ·  ")}{int(duration)//60}:{int(duration)%60:02d}  ·  {info}'
                        else:
                            info += '  ·  ' + self._t('Не удалось прочитать видеодорожку')
                    self._events.put(('probe', (token, info)))
                except OSError:
                    self._events.put(('probe', (token, self._t('Файл недоступен. Выберите другой источник.'))))
        threading.Thread(target=work, daemon=True).start()

    def _schedule_summary(self):
        if self._summary_job is None:
            self._summary_job = self.after(100, self._update_summary)

    def _update_summary(self):
        self._summary_job = None
        codec = 'H.265' if self.codec.get() == 'libx265' else 'H.264'
        self.export_summary.configure(text=f'{codec}  ·  CRF {self.crf.get()}  ·  {self.preset.get()}  ·  {self._t("Аудио")} {self.audio_bitrate.get()}')
        if not self._busy:
            mode = self._mode()
            self.start_btn.configure(text=self._t({'single': 'Обработать видео', 'batch': 'Создать копии', 'zip': 'Обработать архив'}[mode]))

    def _set_notice(self, text='', kind='error'):
        self.notice.configure(text=self._t(text), text_color=C.get(kind, C['text_secondary']))
        self.notice.grid() if text else self.notice.grid_remove()

    def _check_tools(self):
        self._missing = missing_tools()
        self.engine_label.configure(text=self._t('ffmpeg не найден' if self._missing else 'ffmpeg готов'),
                                    text_color=C['error'] if self._missing else C['text_secondary'])
        self.engine_pill.configure(
            text='  ' + self._t('УСТАНОВИТЕ FFMPEG' if self._missing else 'СИСТЕМА ГОТОВА').upper() + '  ',
            fg_color=C['surface'] if self._missing else C['sidebar'],
            text_color=C['error'] if self._missing else C['success'])
        if self._missing:
            self._set_notice(self._t('Не найдено: ') + ', '.join(self._missing) + self._t('. Установите ffmpeg и перезапустите приложение.'))
            self.start_btn.configure(state='disabled')

    def choose_source(self):
        self.choose_zip() if self._mode() == 'zip' else self.choose_input()

    def choose_input(self):
        if self._busy:
            return
        path = filedialog.askopenfilename(parent=self, title=self._t('Выберите видео'), filetypes=[(self._t('Видео'), '*.mp4 *.mov *.mkv *.avi *.webm'), (self._t('Все файлы'), '*.*')])
        if path:
            self.input_file.set(path)
            if not self.output_file.get() or self.output_file.get() == self._last_output_auto:
                self._last_output_auto = os.path.splitext(path)[0] + '_unique.mp4'
                self.output_file.set(self._last_output_auto)
            if not self.batch_folder.get():
                self.batch_folder.set(str(Path(path).parent / 'Rikimaru'))
            self._set_notice()

    def choose_output(self):
        path = filedialog.asksaveasfilename(parent=self, title=self._t('Сохранить видео'), defaultextension='.mp4', filetypes=[('MP4', '*.mp4'), ('MOV', '*.mov')])
        if path:
            self.output_file.set(path)

    def _choose_dir(self, var, title):
        path = filedialog.askdirectory(parent=self, title=title)
        if path:
            var.set(path)

    def choose_batch_folder(self):
        self._choose_dir(self.batch_folder, self._t('Папка для копий'))

    def choose_overlay_folder(self):
        self._choose_dir(self.overlay_folder, self._t('Папка с фотографиями'))

    def choose_zip_output(self):
        self._choose_dir(self.zip_output_folder, self._t('Папка результата'))

    def choose_zip(self):
        if self._busy:
            return
        path = filedialog.askopenfilename(parent=self, title=self._t('Выберите ZIP-архив'), filetypes=[('ZIP', '*.zip')])
        if path:
            self.zip_file.set(path)
            if not self.zip_output_folder.get():
                self.zip_output_folder.set(str(Path(path).with_suffix('')) + '_unique')
            self._set_notice()

    def _emit(self, kind, payload=None):
        # Progress is a single latest value, not an ever-growing event queue.
        if kind in ('log', 'progress'):
            with self._mail_lock:
                if kind == 'progress':
                    self._latest_progress = payload
                else:
                    self._pending_logs.append(str(payload))
        else:
            self._events.put((kind, payload))

    def log_msg(self, text):
        self._append_logs([text])

    def _append_logs(self, messages):
        stamp = time.strftime('%H:%M:%S')
        for message in messages:
            for line in str(message).splitlines():
                clean = re.sub(r'^[^\wА-Яа-яЁё(\[]+', '', line).strip()
                if clean:
                    clean = self._t(clean)
                    self._history.append(f'{stamp}  {clean}')
                    self._log_count += 1
        if self._active_page == 'activity':
            self._render_log()

    def _render_log(self):
        if self.log is None:
            return
        if self._rendered_logs == self._log_count:
            return
        at_end = self.log.yview()[1] >= .98
        pos = self.log.yview()[0]
        self.log.configure(state='normal')
        delta = self._log_count - self._rendered_logs
        if self._rendered_logs <= 0 or delta >= len(self._history):
            self.log.delete('1.0', 'end')
            self.log.insert('end', '\n'.join(self._history) if self._history else self._t('Здесь появятся события после запуска обработки.'))
        elif delta:
            self.log.insert('end', '\n' + '\n'.join(list(self._history)[-delta:]))
            excess = int(self.log.index('end-1c').split('.')[0]) - 2000
            if excess > 0:
                self.log.delete('1.0', f'{excess+1}.0')
        self.log.configure(state='disabled')
        self.log.see('end') if at_end else self.log.yview_moveto(pos)
        self._rendered_logs = self._log_count

    def _pump(self):
        if self._closing:
            return
        with self._mail_lock:
            logs = list(self._pending_logs)
            self._pending_logs.clear()
            progress, self._latest_progress = self._latest_progress, None
        if logs:
            self._append_logs(logs)
        if progress is not None and self._busy:
            frac, speed = progress
            frac = min(1.0, max(0.0, frac))
            self.progress.set(frac)
            self._last_percent = int(frac * 100)
            self._speed = speed
        for _ in range(32):
            try:
                kind, payload = self._events.get_nowait()
            except queue.Empty:
                break
            if kind == 'probe':
                token, info = payload
                if token == self._probe_id:
                    self.source_info.configure(text=info)
            elif kind == 'done':
                self._finish(*payload)
        if self._busy:
            elapsed = int(time.monotonic() - self._started_at)
            pct = max(0, self._last_percent)
            self.progress_detail.configure(text=f'{pct}%  ·  {elapsed//60}:{elapsed%60:02d}' + (f'  ·  {self._speed}' if self._speed else ''))
        self._pump_job = self.after(POLL_MS, self._pump)

    def start_process(self):
        try:
            self._prepare_process()
        except OSError as exc:
            self._set_notice('Не удалось открыть файл или папку: ' + str(exc) + '\nПроверьте путь и права доступа.')

    def _prepare_process(self):
        if self._busy or self._missing:
            return
        mode = self._mode()
        snap = snapshot(self)
        errors = validate(snap, mode)
        path = (snap.zip_file.get() if mode == 'zip' else snap.input_file.get()).strip()
        if not path or not os.path.isfile(path):
            self.show_page('files')
            self._set_notice('Выберите существующий ZIP-архив.' if mode == 'zip' else 'Выберите существующий видеофайл.')
            return
        if mode == 'single':
            out = snap.output_file.get().strip()
            if not out:
                self._set_notice('Укажите путь для готового видео в разделе «Файлы».')
                self.show_page('files')
                return
            if os.path.realpath(out) == os.path.realpath(path) or (os.path.exists(out) and os.path.samefile(path, out)):
                self._set_notice('Исходник и результат совпадают. Выберите другое имя файла.')
                self.show_page('files')
                return
            if not os.path.isdir(os.path.dirname(os.path.abspath(out))):
                self._set_notice('Папка результата не существует. Выберите другую папку.')
                self.show_page('files')
                return
            if os.path.exists(out) and not messagebox.askyesno(self._t('Заменить файл?'), self._t('Файл «') + f'{Path(out).name}' + self._t('» уже существует. Заменить его?'), parent=self):
                return
            job, folder = lambda p: p.run_single(out), os.path.dirname(os.path.abspath(out))
        elif mode == 'batch':
            folder = snap.batch_folder.get().strip()
            base = snap.base_filename.get().strip() or 'video'
            if '/' in base or '\\' in base or base in ('.', '..'):
                errors.append('Имя копий не должно содержать путь. Укажите, например, video.')
            if not errors:
                count = int(snap.batch_count.get())
                targets = [os.path.join(folder, f'{base}_{i}.mp4') for i in range(1, count+1)]
                if any(os.path.exists(target) and os.path.samefile(path, target) for target in targets):
                    self._set_notice('Одна из копий заменит исходник. Выберите другую папку или имя файлов.')
                    self.show_page('files')
                    return
                existing = any(os.path.exists(target) for target in targets)
                if existing and not messagebox.askyesno(self._t('Заменить копии?'), self._t('В папке уже есть копии с такими именами. Заменить совпадающие файлы?'), parent=self):
                    return
                job = lambda p: p.run_batch(folder, base, count)
        else:
            folder = snap.zip_output_folder.get().strip()
            if not folder:
                errors.append('Укажите папку результата для архива в разделе «Файлы».')
            if folder and os.path.isdir(folder) and self._folder_has_files(folder):
                if not messagebox.askyesno(self._t('Папка не пуста'), self._t('Совпадающие имена результатов могут быть заменены. Продолжить в этой папке?'), parent=self):
                    return
            job = lambda p: p.run_zip(path, folder)
        if errors:
            self._set_notice('Проверьте настройки:\n' + '\n'.join(errors[:6]))
            return
        self._set_notice()
        self._run_mode, self._run_snapshot = mode, snap
        self._run_folder = folder
        self._busy = True
        self._started_at = time.monotonic()
        self._last_percent, self._speed = 0, ''
        self._result_folder = None
        self.progress.set(0)
        self.status_label.configure(text=self._t('Обработка…'), text_color=C['text_primary'])
        self._set_busy_controls(True)
        self.log_msg(self._t('Начато задание: ') + self._t({'single': 'одно видео', 'batch': 'несколько копий', 'zip': 'ZIP-архив'}[mode]))
        pipeline = Pipeline(snap, log=lambda t: self._emit('log', t), progress=lambda f, s='': self._emit('progress', (f, s)))
        self.pipeline = pipeline
        def worker():
            result, error = None, None
            try:
                result = job(pipeline)
            except Exception as exc:
                error = str(exc)
                self._emit('log', 'Ошибка: ' + error)
            self._emit('done', (result, pipeline.cancelled, error))
        self._worker = threading.Thread(target=worker, daemon=True)
        self._worker.start()

    @staticmethod
    def _folder_has_files(folder):
        with os.scandir(folder) as entries:
            return next(entries, None) is not None

    def _set_busy_controls(self, busy):
        self.start_btn.configure(state='disabled' if busy or self._missing else 'normal')
        self.cancel_btn.configure(state='normal' if busy else 'disabled')
        if hasattr(self, 'language_field'):
            self.language_field.set_enabled(not busy)
        if not busy and self._result_folder:
            self.cancel_btn.grid_remove()
            self.result_btn.grid()
        else:
            self.result_btn.grid_remove()
            self.cancel_btn.grid()
        for key, page in self._pages.items():
            if key != 'activity':
                set_enabled_tree(page.content, not busy)
                if not busy:
                    for widget in self._descendants(page):
                        if isinstance(widget, Section):
                            widget._sync()
        if not busy and hasattr(self, 'trim_control'):
            self.trim_control.set_enabled(not self.keep_timing.get())
        if hasattr(self, 'open_result_btn'):
            self.open_result_btn.configure(state='normal' if self._result_folder else 'disabled')

    @staticmethod
    def _descendants(widget):
        for child in widget.winfo_children():
            yield child
            yield from VideoUniqueApp._descendants(child)

    def _finish(self, result, cancelled, error=None):
        self._busy = False
        self.pipeline = None
        elapsed = int(time.monotonic() - self._started_at)
        if cancelled:
            title, kind = 'Обработка отменена', 'warning'
            self._set_notice('Задание остановлено. В папке могут остаться уже созданные или неполные файлы.', 'warning')
        elif error:
            title, kind = 'Не удалось обработать', 'error'
            self._set_notice('Ошибка: ' + error + '\nПодробности — в разделе «Журнал».')
        else:
            if self._run_mode == 'single':
                done, total = int(bool(result)), 1
            elif self._run_mode == 'batch':
                done, total = result or 0, int(self._run_snapshot.batch_count.get())
            else:
                done, total = result or (0, 0)
            success = total > 0 and done == total
            title = ('Видео готово' if self._run_mode == 'single' else f'Готово: {done} из {total}') if success else (f'Готово: {done} из {total}' if done else 'Не удалось обработать')
            kind = 'success' if success else ('warning' if done else 'error')
            if success:
                self.progress.set(1)
                self._set_notice('Обработка завершена. Нажмите «Результат», чтобы открыть папку.', 'success')
            else:
                self._set_notice(f'Обработано {done} из {total}. Откройте «Журнал», чтобы узнать причину.', kind)
            if done:
                self._result_folder = self._run_folder
        title = self._t(title)
        self.status_label.configure(text=title, text_color=C[kind])
        self.progress_detail.configure(text=f'{self._t("Время: ")}{elapsed//60}:{elapsed%60:02d}')
        self._set_busy_controls(False)
        self._update_summary()
        self.log_msg(title)

    def cancel_process(self):
        if self.pipeline is not None:
            self.pipeline.cancel()
            self.cancel_btn.configure(state='disabled')
            self.status_label.configure(text=self._t('Остановка…'), text_color=C['warning'])

    def copy_log(self):
        self.clipboard_clear()
        self.clipboard_append('\n'.join(self._history))
        self._set_notice(self._t('Журнал скопирован.'), 'success')

    def open_result(self):
        if not self._result_folder:
            return
        try:
            if sys.platform == 'darwin':
                subprocess.Popen(['open', self._result_folder])
            elif sys.platform == 'win32':
                os.startfile(self._result_folder)
            else:
                subprocess.Popen(['xdg-open', self._result_folder])
        except OSError as exc:
            self._set_notice('Не удалось открыть папку: ' + str(exc))

    def on_close(self):
        if self._busy and not messagebox.askyesno(self._t('Остановить обработку?'), self._t('Задание ещё выполняется. Остановить его и закрыть Rikimaru?'), parent=self):
            return
        if self.pipeline is not None:
            self.pipeline.cancel()
        self._closing = True
        save_settings(self)
        self.destroy()
