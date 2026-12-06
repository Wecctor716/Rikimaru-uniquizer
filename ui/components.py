"""Small, solid-color desktop controls. No bitmap backgrounds or animation loops."""
import sys
import tkinter as tk
import customtkinter as ctk

from utils.constants import COLORS as C
from utils.i18n import translate


def _text(parent, value):
    root = parent.winfo_toplevel() if hasattr(parent, 'winfo_toplevel') else None
    language = getattr(root, 'language', None)
    return translate(value, language.get() if language is not None else 'Русский')


def font(size=13, weight='normal', mono=False):
    family = ('Menlo' if sys.platform == 'darwin' else 'Consolas') if mono else ('Helvetica Neue' if sys.platform == 'darwin' else 'Segoe UI')
    return ctk.CTkFont(family=family, size=size, weight=weight)


def label(parent, text, size=13, color=None, weight='normal', **kw):
    return ctk.CTkLabel(parent, text=_text(parent, text), font=font(size, weight),
                        text_color=color or C['text_primary'], anchor='w', **kw)


class Hint(ctk.CTkLabel):
    def __init__(self, parent, text, size=12, weight='normal', color=None, **kw):
        super().__init__(parent, text=_text(parent, text), font=font(size, weight), text_color=color or C['text_secondary'],
                         anchor='w', justify='left', wraplength=400, **kw)
        self._wrap = 400
        tk.Misc.bind(self, '<Configure>', self._resize, add='+')

    def _resize(self, event):
        width = max(80, int(event.width / self._get_widget_scaling()) - 2)
        if abs(width - self._wrap) > 5:
            self._wrap = width
            self.configure(wraplength=width)


def keyboard_control(widget, command):
    """CustomTkinter canvas controls also need keyboard focus and activation."""
    canvas = widget._canvas
    canvas.configure(takefocus=1)
    canvas.bind('<Return>', lambda e: (command(), 'break')[1])
    canvas.bind('<space>', lambda e: (command(), 'break')[1])
    canvas.bind('<FocusIn>', lambda e: canvas.configure(
        highlightthickness=1 if getattr(widget.winfo_toplevel(), '_keyboard_navigation', False) else 0,
        highlightbackground=C['accent'], highlightcolor=C['accent']))
    canvas.bind('<FocusOut>', lambda e: canvas.configure(highlightthickness=0))


class Button(ctk.CTkButton):
    def __init__(self, parent, text, command=None, variant='secondary', **kw):
        primary = variant == 'primary'
        opts = dict(height=42, corner_radius=10, border_width=0 if primary else 1,
                    fg_color=C['accent'] if primary else C['btn_fill'],
                    hover_color=C['accent_hover'] if primary else C['btn_hover'],
                    border_color=C['btn_border'], font=font(13, 'bold' if primary else 'normal'),
                    text_color=C['on_accent'] if primary else C['text_primary'],
                    text_color_disabled=C['text_muted'])
        opts.update(kw)
        super().__init__(parent, text=_text(parent, text), command=command, **opts)
        keyboard_control(self, self.invoke)

    def set_enabled(self, on):
        self.configure(state='normal' if on else 'disabled')


class Check(ctk.CTkCheckBox):
    def __init__(self, parent, text, variable, **kw):
        super().__init__(parent, text=_text(parent, text), variable=variable, height=32, width=80,
                         checkbox_width=19, checkbox_height=19, corner_radius=4,
                         border_width=2, border_color=C['check_border'], fg_color=C['accent'],
                         hover_color=C['accent_hover'], checkmark_color=C['on_accent'],
                         text_color=C['text_primary'], text_color_disabled=C['text_muted'],
                         font=font(13), **kw)
        keyboard_control(self, self.toggle)

    def set_enabled(self, on):
        self.configure(state='normal' if on else 'disabled')


def set_enabled_tree(parent, on):
    for child in parent.winfo_children():
        if hasattr(child, 'set_enabled'):
            child.set_enabled(on)
        else:
            set_enabled_tree(child, on)


class Switch(Button):
    """Explicit labelled toggle, readable without a small slider or color alone."""
    def __init__(self, parent, variable):
        self.var = variable
        self._enabled = True
        super().__init__(parent, text='', command=self.toggle, width=88, height=36,
                         corner_radius=8, border_width=1, font=font(12, 'bold'))
        self._trace = variable.trace_add('write', self._sync)
        self._sync()

    def toggle(self):
        if self._enabled:
            self.var.set(not self.var.get())

    def _sync(self, *_):
        on = bool(self.var.get())
        self.configure(text=_text(self, 'ВКЛ' if on else 'ВЫКЛ'),
                       fg_color=C['accent'] if on else C['sidebar'],
                       hover_color=C['accent_hover'] if on else C['btn_hover'],
                       border_color=C['accent'] if on else C['text_secondary'],
                       text_color=C['on_accent'] if on else C['text_primary'],
                       text_color_disabled=C['on_accent'] if on else C['text_muted'])

    def set_enabled(self, on):
        self._enabled = on
        super().set_enabled(on)

    def destroy(self):
        self.var.trace_remove('write', self._trace)
        super().destroy()


class Section(ctk.CTkFrame):
    def __init__(self, parent, title, description='', variable=None):
        super().__init__(parent, fg_color=C['surface'], corner_radius=16,
                         border_width=1, border_color=C['border'])
        self.pack(fill='x', pady=(0, 16))
        head = ctk.CTkFrame(self, fg_color='transparent')
        head.pack(fill='x', padx=22, pady=(18, 11))
        self._enabled = True
        self.toggle = None
        if variable is None:
            label(head, title, 15, weight='bold').pack(fill='x')
        else:
            label(head, title, 15, weight='bold').pack(side='left', fill='x', expand=True)
            self.toggle = Switch(head, variable)
            self.toggle.pack(side='right', padx=(12, 0))
        if description:
            Hint(self, description).pack(fill='x', padx=22, pady=(0, 12))
        self.body = ctk.CTkFrame(self, fg_color='transparent')
        self.body.pack(fill='x', padx=22, pady=(0, 21))
        self.var = variable
        self._trace = variable.trace_add('write', self._sync) if variable is not None else None
        self.after(1, self._sync)

    def _sync(self, *_):
        set_enabled_tree(self.body, self._enabled and (self.var is None or bool(self.var.get())))

    def set_enabled(self, on):
        self._enabled = on
        if self.toggle is not None:
            self.toggle.set_enabled(on)
        self._sync()

    def destroy(self):
        if self._trace:
            self.var.trace_remove('write', self._trace)
        super().destroy()


class MenuControl(Button):
    """Button + native popup, avoiding synchronous layout flushes in CTkOptionMenu."""
    def __init__(self, parent, variable, values, width=140):
        self.var = variable
        self.values = list(values)
        super().__init__(parent, str(variable.get()) + '   ▾', self._open_dropdown_menu,
                         width=width, anchor='w', fg_color=C['input_bg'])
        self.popup = tk.Menu(self, tearoff=False)
        for value in self.values:
            self.popup.add_command(label=_text(self, value), command=lambda v=value: self.var.set(v))
        self._trace = variable.trace_add('write', self._sync)
        self._sync()

    def _display(self, value):
        return _text(self, str(value)) + '   ▾'

    def _sync(self, *_):
        self.configure(text=self._display(self.var.get()))

    def _open_dropdown_menu(self):
        if self.cget('state') == 'disabled':
            return
        try:
            self.popup.tk_popup(self.winfo_rootx(), self.winfo_rooty()+self.winfo_height()+2)
        finally:
            self.popup.grab_release()

    def destroy(self):
        self.var.trace_remove('write', self._trace)
        super().destroy()


class Field(ctk.CTkFrame):
    def __init__(self, parent, title, variable, values=None, readonly=False, width=140):
        super().__init__(parent, fg_color='transparent')
        self._enabled, self._locked, self._readonly = True, False, readonly
        label(self, title, 12, C['text_secondary']).pack(anchor='w', pady=(0, 6))
        if values:
            self.control = MenuControl(self, variable, values, width=width)
            def cycle(direction):
                if self._enabled and not self._locked:
                    i = values.index(variable.get()) if variable.get() in values else 0
                    variable.set(values[(i + direction) % len(values)])
                return 'break'
            self.control._canvas.bind('<Left>', lambda e: cycle(-1))
            self.control._canvas.bind('<Right>', lambda e: cycle(1))
        else:
            self.control = ctk.CTkEntry(
                self, textvariable=variable, height=38, width=width, corner_radius=6,
                border_width=1, border_color=C['input_border'], fg_color=C['input_bg'],
                text_color=C['text_primary'], font=font(), state='readonly' if readonly else 'normal')
            self.control.bind('<FocusIn>', lambda e: self.control.configure(border_color=C['accent']))
            self.control.bind('<FocusOut>', lambda e: self.control.configure(border_color=C['input_border']))
        self.control.pack(fill='x')

    def set_enabled(self, on):
        self._enabled = on
        self._sync()

    def set_locked(self, on):
        self._locked = on
        self._sync()

    def _sync(self):
        on = self._enabled and not self._locked
        self.control.configure(state=('readonly' if self._readonly else 'normal') if on else 'disabled',
                               text_color=C['text_primary'] if on else C['text_muted'])


class PathField(ctk.CTkFrame):
    def __init__(self, parent, title, variable, command):
        super().__init__(parent, fg_color='transparent')
        self.grid_columnconfigure(0, weight=1)
        self.field = Field(self, title, variable, width=80)
        self.field.grid(row=0, column=0, sticky='ew')
        self.button = Button(self, 'Обзор…', command, width=94)
        self.button.grid(row=0, column=1, sticky='s', padx=(10, 0))

    def set_enabled(self, on):
        self.field.set_enabled(on)
        self.button.set_enabled(on)


class ToggleField(ctk.CTkFrame):
    def __init__(self, parent, title, variable, value, width=104):
        super().__init__(parent, fg_color='transparent')
        self.var, self._enabled = variable, True
        self.check = Check(self, title, variable)
        self.check.pack(side='left', fill='x', expand=True)
        self.entry = ctk.CTkEntry(self, textvariable=value, width=width, height=34,
                                 corner_radius=6, fg_color=C['input_bg'], border_width=1,
                                 border_color=C['input_border'], text_color=C['text_primary'], font=font())
        self.entry.pack(side='right', padx=(12, 0))
        self._trace = variable.trace_add('write', self._sync)
        self._sync()

    def _sync(self, *_):
        on = self._enabled and self.var.get()
        self.entry.configure(state='normal' if on else 'disabled',
                             text_color=C['text_primary'] if on else C['text_muted'])

    def set_enabled(self, on):
        self._enabled = on
        self.check.set_enabled(on)
        self._sync()

    def destroy(self):
        self.var.trace_remove('write', self._trace)
        super().destroy()


class Columns(ctk.CTkFrame):
    """Reflow only when crossing a column breakpoint, never on each pixel."""
    def __init__(self, parent, count=2, min_width=220):
        super().__init__(parent, fg_color='transparent')
        self.count, self.min_width = count, min_width
        self.items, self._cols = [], 0
        self.pack(fill='x', pady=(0, 8))
        tk.Misc.bind(self, '<Configure>', self._layout, add='+')

    def add(self, widget):
        self.items.append(widget)
        self._cols = 0
        self._layout()
        return widget

    def _layout(self, event=None):
        width = self.winfo_width() / self._get_widget_scaling()
        cols = max(1, min(self.count, int(width // self.min_width)))
        if cols == self._cols:
            return
        self._cols = cols
        for col in range(self.count):
            self.grid_columnconfigure(col, weight=1 if col < cols else 0, uniform='fields' if col < cols else '')
        for i, widget in enumerate(self.items):
            r, c = divmod(i, cols)
            widget.grid(row=r, column=c, sticky='ew', padx=(0 if c == 0 else 8, 0 if c == cols-1 else 8), pady=(0 if r == 0 else 12, 0))


class ScrollPage(ctk.CTkFrame):
    """Native canvas scrolling without re-entrant update_idletasks or repainting."""
    def __init__(self, parent):
        super().__init__(parent, fg_color=C['bg_base'], corner_radius=0)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._parent_canvas = tk.Canvas(self, bg=C['bg_base'], bd=0, highlightthickness=0, yscrollincrement=1)
        self._parent_canvas.grid(row=0, column=0, sticky='nsew')
        self.track = tk.Canvas(self, width=14, bg=C['bg_base'], bd=0, highlightthickness=0)
        self.track.grid(row=0, column=1, sticky='ns')
        self.thumb = self.track.create_rectangle(4, 0, 10, 0, fill=C['scroll_thumb'], outline='')
        self._parent_canvas.configure(yscrollcommand=self._scroll_changed)
        self.inner = ctk.CTkFrame(self._parent_canvas, fg_color=C['bg_base'], corner_radius=0)
        self._window = self._parent_canvas.create_window(0, 0, window=self.inner, anchor='nw')
        self.content = ctk.CTkFrame(self.inner, fg_color='transparent')
        self.content.pack(fill='x', padx=28, pady=(4, 24))
        self._parent_canvas.bind('<Configure>', self._resize)
        tk.Misc.bind(self.inner, '<Configure>', self._content_size, add='+')
        self.track.bind('<Configure>', lambda e: self._scroll_changed(*self._parent_canvas.yview()))
        self.track.bind('<Button-1>', self._drag_start)
        self.track.bind('<B1-Motion>', self._drag)
        self._drag_offset = 0
        self._wheel_remainder = 0.0

    def bind_wheel(self, handler):
        """Bind wheel events to every native child, including CTk's inner canvases."""
        events = ('<MouseWheel>', '<Button-4>', '<Button-5>')
        stack = [self]
        while stack:
            widget = stack.pop()
            for event in events:
                tk.Misc.bind(widget, event, handler, add='+')
            try:
                tk.Misc.bind(widget, '<TouchpadScroll>', self.winfo_toplevel()._touchpad, add='+')
            except tk.TclError:
                pass  # Tk 8.6 uses MouseWheel for touchpads.
            stack.extend(widget.winfo_children())

    def _resize(self, event):
        self._parent_canvas.itemconfigure(self._window, width=event.width)

    def _content_size(self, event):
        self._parent_canvas.configure(scrollregion=(0, 0, event.width, event.height))

    def _scroll_changed(self, first, last):
        first, last = float(first), float(last)
        h = self.track.winfo_height()
        self.track.coords(self.thumb, 4, first*h, 10, max(first*h+28, last*h))
        self.track.itemconfigure(self.thumb, state='hidden' if last-first >= .999 else 'normal')

    def _drag_start(self, event):
        first, last = self._parent_canvas.yview()
        h = max(1, self.track.winfo_height())
        self._drag_offset = event.y/h-first if first*h <= event.y <= last*h else (last-first)/2
        self._drag(event)

    def _drag(self, event):
        self._parent_canvas.yview_moveto(event.y/max(1, self.track.winfo_height())-self._drag_offset)

    def scroll(self, event):
        if self._parent_canvas.yview() == (0.0, 1.0):
            return
        if getattr(event, 'num', None) in (4, 5):
            units = -4 if event.num == 4 else 4
        else:
            delta = float(getattr(event, 'delta', 0))
            self._wheel_remainder += -delta if sys.platform == 'darwin' else -delta / 120 * 4
            units = int(self._wheel_remainder)
            self._wheel_remainder -= units
        self._parent_canvas.yview_scroll(units * 8, 'units')

    def top(self):
        self._parent_canvas.yview_moveto(0)
