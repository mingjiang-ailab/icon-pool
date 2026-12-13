"""Windows made of plain Tk widgets: the main panel, the shareable result window and the update dialog.

Only widgets live here. The game logic stays in :mod:`dib.ui`, which fills the string
variables and supplies the callbacks, so every window can also be previewed on its own.

The main panel is a single borderless toolbar with all actions visible.
"""
from __future__ import annotations

import os
import time
import tkinter as tk
import traceback
from tkinter import ttk

import win32api
import win32con
import win32gui

from PIL import Image, ImageDraw, ImageFilter, ImageTk

from . import card, diag, fx, glass, layer, liquid
from .release_notes import note_blocks

BG = '#0e1a18'
CARD = '#152623'
TEXT = '#e8f5f0'
MUTED = '#8aa69e'
ACCENT = '#69ddb3'
WARN = '#f2b880'
GOLD = '#f2ca87'
WINDOW_BG = '#e8eefb'
FONT = 'Microsoft YaHei UI'
NUMBERS = 'Segoe UI Semibold'

# kind -> (background, hover, foreground)
KINDS = {
    'primary': (ACCENT, '#86eac8', BG),
    'soft': ('#1f3733', '#294843', TEXT),
    'on': ('#1f5444', '#28695a', '#b6fbe0'),
    'off': ('#25322f', '#2f3f3b', MUTED),
    'ghost': (BG, '#18302c', MUTED),
    'gold': (BG, '#18302c', GOLD),
    # light "liquid" pills: white glass on the pale result window, blue for the main action
    'glass': ('#eef3fd', '#ffffff', '#1a1e26'),
    'glass_primary': ('#2f7cff', '#5a9bff', '#ffffff'),
    'glass_ghost': ('#e4eaf6', '#f1f6ff', '#3b4557'),
}


def format_duration(milliseconds):
    """``MM:SS.cc`` (``H:MM:SS.cc`` from one hour) for a round time in whole milliseconds."""
    centiseconds = max(0, int(milliseconds)) // 10
    seconds, centiseconds = divmod(centiseconds, 100)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    clock = f'{hours}:{minutes:02d}:{seconds:02d}' if hours else f'{minutes:02d}:{seconds:02d}'
    return f'{clock}.{centiseconds:02d}'


class Pill(tk.Label):
    """A flat button with hover feedback; ``set`` changes its text, look and availability."""

    def __init__(self, parent, text, command, kind='soft', *, bold=False, padx=12, pady=6):
        super().__init__(parent, text=text, font=(FONT, 9, 'bold' if bold else 'normal'), cursor='hand2',
                         padx=padx, pady=pady, bd=0)
        self.command = command
        self.kind = kind
        self.enabled = True
        self.hover = False
        self.bind('<Enter>', lambda event: self._hover(True))
        self.bind('<Leave>', lambda event: self._hover(False))
        self.bind('<ButtonRelease-1>', self._release)
        self._paint()

    def set(self, text=None, kind=None, enabled=None):
        if text is not None:
            self.configure(text=text)
        if kind is not None:
            self.kind = kind
        if enabled is not None:
            self.enabled = enabled
        self._paint()

    def _hover(self, value):
        was = self.hover
        self.hover = value
        self._paint()
        if value and not was:
            self._decode()

    def _decode(self):
        """Scramble the label for a moment, then let the characters resolve.

        It costs nothing, runs only on hover, and gives the buttons a small signature that
        a plain rectangle never has.
        """
        job = getattr(self, '_decode_job', None)
        if job:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
            self._decode_job = None
        target = self.cget('text')
        if not target:
            return
        steps = 6
        seed = int(time.time() * 1000) % 9973

        def step(index=0):
            self._decode_job = None
            if not self.winfo_exists():
                return
            self.configure(text=fx.decode(target, index / steps, seed))
            if index + 1 < steps:
                self._decode_job = self.after(30, lambda: step(index + 1))
            else:
                self.configure(text=target)

        step()

    def _release(self, event):
        inside = 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height()
        if self.enabled and inside and self.command:
            self.command()

    def _paint(self):
        background, hover, foreground = KINDS[self.kind]
        if not self.enabled:
            self.configure(bg=KINDS['off'][0], fg='#5d726c', cursor='arrow')
            return
        self.configure(bg=hover if self.hover else background, fg=foreground, cursor='hand2')


def configure_styles(root):
    """ttk styles for the dialogs (the main window uses plain Tk widgets)."""
    style = ttk.Style(root)
    style.theme_use('clam')
    style.configure('Panel.TFrame', background=BG)
    style.configure('Table.TLabel', background=BG, foreground=TEXT, font=(FONT, 9))
    style.configure('Table.TButton', padding=(11, 6), font=(FONT, 9), background=CARD, foreground=TEXT,
                    borderwidth=0, focusthickness=1, focuscolor=ACCENT)
    style.map('Table.TButton', background=[('active', '#1d3531'), ('pressed', '#24423c')])
    style.configure('Dark.Vertical.TScrollbar', background='#2b4a44', troughcolor=CARD, bordercolor=CARD,
                    lightcolor='#2b4a44', darkcolor='#2b4a44', arrowcolor=MUTED, relief='flat', gripcount=0)
    style.map('Dark.Vertical.TScrollbar', background=[('active', '#3a645b'), ('pressed', '#3a645b')])


GLASS_KINDS = {
    # kind -> (tint alpha, accent wash, label colour)
    'primary': (26, (105, 221, 179), (8, 30, 24)),
    'soft': (34, None, (243, 251, 247)),
    'on': (30, (105, 221, 179), (198, 255, 232)),
    'off': (24, None, (206, 218, 212)),
    'ghost': (20, None, (224, 234, 228)),
    'gold': (20, None, (250, 214, 156)),
}


class MainPanel:
    """A draggable toolbar drawn as frosted glass over a championship-hall photo.

    The whole strip is one Pillow render: the photo behind it, one glass panel, then glass
    pills with their labels baked in. Tk only supplies the canvas, the hit-testing and the
    drag, so no widget ever paints an opaque rectangle over the glass.
    """

    DEFAULT_LOOK = {
        'guide': {'text': '辅助线 开', 'kind': 'on'},
        'rank': {'text': '排名', 'kind': 'off'},
        # 'hide': {'text': '隐藏', 'kind': 'soft'},
        'felt': {'text': '台面 开', 'kind': 'ghost'},
        'update': {'text': '检查更新', 'kind': 'ghost'},
    }

    GROUPS = (
        (('guide', '辅助线', 'toggle_guide', 'on'),
         ('felt', '台面', 'toggle_felt', 'ghost'),
         ('team', '选队', 'choose_team', 'ghost'),
         ('key_balls', '关键球DIY', 'key_balls', 'ghost')),
        (('rank', '排名', 'toggle_rank', 'off'),
         ('leaderboard', '排行榜', 'leaderboard', 'soft')),
        (('update', '检查更新', 'check_update', 'ghost'),
         ('donate', '打赏', 'donate', 'gold')),
    )

    SUPERSAMPLE = 2

    def __init__(self, root, version, callbacks, credit=''):
        configure_styles(root)
        root.configure(bg=BG)
        root.overrideredirect(True)
        self.root = root
        self.callbacks = callbacks
        self.credit = credit
        self.look = {key: dict(value) for key, value in self.DEFAULT_LOOK.items()}
        self.hover = None
        self.rects = {}
        self.drag_offset = None
        self.pressed = None
        self.photo = None
        self._pending = None
        self._layout = None
        try:
            self.scale = max(1., root.winfo_fpixels('1i') / 96)
        except tk.TclError:
            self.scale = 1.
        self.time_title = tk.StringVar(root, value='本局用时')
        self.time_value = tk.StringVar(root, value='00:00')
        self.count_title = tk.StringVar(root, value='图标入袋')
        self.count_value = tk.StringVar(root, value='—')
        self.remaining_title = tk.StringVar(root, value='剩余')
        self.remaining_value = tk.StringVar(root, value='—')
        self.canvas = tk.Canvas(root, highlightthickness=0, bd=0, bg=BG, cursor='fleur')
        self.canvas.pack()
        self.canvas.bind('<Motion>', self._motion)
        self.canvas.bind('<Leave>', lambda event: self._set_hover(None))
        self.canvas.bind('<ButtonPress-1>', self._press)
        self.canvas.bind('<B1-Motion>', self._drag_move)
        self.canvas.bind('<ButtonRelease-1>', self._release)
        for variable in (self.time_value, self.count_value, self.remaining_value):
            variable.trace_add('write', lambda *args: self._schedule())
        self.frame = None
        self._surface = None
        self.collapsed = False
        self.armed = False
        self._anchor = None
        self._hover_since = None
        self._leave_since = None
        self._watch_job = None
        self._moved = False
        self._paint()
        self.root.after(140, self._init_layered)
        self.root.after(320, self._watch)

    # -- geometry ----------------------------------------------------------------------
    @property
    def unit(self):
        """One CSS-like pixel in render space (supersampled for anti-aliasing)."""
        return self.scale * self.SUPERSAMPLE

    def px(self, value):
        return int(round(value * self.unit))

    def pt(self, size):
        """A font size given in pt, as pixels in render space."""
        return max(8, int(round(size * 1.3333 * self.unit)))

    def fonts(self):
        if getattr(self, '_fonts', None) is None:
            self._fonts = {
                'label': card.cjk(self.pt(10)),
                'label_bold': card.cjk(self.pt(10), bold=True),
                'tiny': card.cjk(self.pt(9)),
                'number': card.numerals(self.pt(12)),
                'grip': card.cjk(self.pt(11)),
            }
        return self._fonts

    def _pill_text(self, key):
        return self.look.get(key, {}).get('text') or next(
            text for k, text, _, _ in (item for group in self.GROUPS for item in group) if k == key)

    # -- painting ----------------------------------------------------------------------
    def _schedule(self):
        if self._pending is not None:
            return
        try:
            self._pending = self.root.after(40, self._flush)
        except tk.TclError:
            self._pending = None

    def _flush(self):
        self._pending = None
        try:
            self._paint()
        except tk.TclError:
            pass

    def _paint(self):
        if self.collapsed:
            return
        fonts = self.fonts()
        draw_probe = ImageDraw.Draw(Image.new('RGBA', (8, 8)))
        pad, grip_gap = self.px(12), self.px(14)
        pill_h, pill_pad, pill_gap, group_gap = self.px(27), self.px(12), self.px(7), self.px(18)
        row_gap, row_h = self.px(10), self.px(30)
        grip_w = self.px(16)

        rows = []
        row_width = 0.
        for group in self.GROUPS:
            x = row_width
            items = []
            for key, _, command, kind in group:
                text = self._pill_text(key)
                enabled = self.look.get(key, {}).get('enabled', True)
                pill_kind = self.look.get(key, {}).get('kind', kind)
                font = fonts['label_bold'] if pill_kind == 'primary' else fonts['label']
                width = draw_probe.textlength(text, font=font) + 2 * pill_pad
                items.append({'key': key, 'text': text, 'command': command, 'kind': pill_kind,
                              'enabled': enabled, 'font': font, 'w': width})
                x += width + pill_gap
            rows.append((x - pill_gap, items))
            row_width = x - pill_gap + group_gap
        row_width -= group_gap

        credit_font = fonts['tiny']
        credit_w = draw_probe.textlength(self.credit, font=credit_font) + self.px(14) if self.credit else 0
        stats = ((self.time_title.get(), self.time_value.get()), (self.count_title.get(), self.count_value.get()),
                 (self.remaining_title.get(), self.remaining_value.get()))
        stat_widths = []
        for title, value in stats:
            width = (draw_probe.textlength(title, font=fonts['tiny']) + self.px(6)
                     + draw_probe.textlength(value, font=fonts['number']))
            stat_widths.append(width)
        stats_width = sum(stat_widths) + self.px(16) * (len(stats) - 1)
        button_font = fonts['label']
        restart_w = draw_probe.textlength('重新开始', font=fonts['label_bold']) + 2 * pill_pad + self.px(4)
        quit_w = draw_probe.textlength('退出', font=button_font) + 2 * pill_pad
        actions_width = restart_w + quit_w + self.px(8)

        content = row_width + self.px(16) + credit_w
        body_width = max(content, stats_width + actions_width + self.px(24))
        width = int(pad + grip_w + grip_gap + body_width + pad)
        height = int(pad + pill_h + row_gap + self.px(1) + row_gap + row_h + pad)

        k = self.SUPERSAMPLE
        # Liquid glass: a milky sheet with a prismatic rim, laid on the desktop through the
        # window's per-pixel alpha so whatever is behind it still shows through.
        base = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        liquid.sheet(base, (0, 0, width, height), self.px(18), alpha=206, shadow=36,
                     prism=215, rim=238, gloss=124)
        draw = ImageDraw.Draw(base)

        # grip dots on the left, the only drag handle that also reads as part of the glass
        for index in range(3):
            cy = height / 2 - self.px(9) + index * self.px(9)
            draw.ellipse((pad + self.px(2), cy - self.px(1.5), pad + self.px(5), cy + self.px(1.5)),
                         fill=(90, 100, 118, 150))

        left = pad + grip_w + grip_gap
        top = pad
        self.rects = {}
        x = left
        for item in (item for _, items in rows for item in items):
            box = (x, top, x + item['w'], top + pill_h)
            self._draw_pill(base, box, item)
            self.rects[item['key']] = (box, item['command'], item['enabled'])
            x += item['w'] + pill_gap
        if self.credit:
            draw = ImageDraw.Draw(base)
            draw.text((left + body_width - self.px(2), pad + pill_h / 2), self.credit, font=credit_font,
                      fill=(88, 98, 116, 232), anchor='rm')

        line_y = pad + pill_h + row_gap
        draw.line((left, line_y, left + body_width, line_y), fill=(120, 132, 152, 70), width=max(1, int(self.unit)))

        stats_top = line_y + row_gap
        x = left
        for index, ((title, value), width_) in enumerate(zip(stats, stat_widths)):
            draw.text((x, stats_top + row_h / 2), title, font=fonts['tiny'], fill=(96, 106, 124, 250), anchor='lm')
            x += int(draw_probe.textlength(title, font=fonts['tiny'])) + self.px(6)
            draw.text((x, stats_top + row_h / 2), value, font=fonts['number'], fill=(24, 30, 40, 255), anchor='lm')
            x += stat_widths[index] - (int(draw_probe.textlength(title, font=fonts['tiny'])) + self.px(6))
            x += self.px(16)
        actions_left = left + body_width - actions_width
        quit_box = (actions_left + restart_w + self.px(8), stats_top, left + body_width, stats_top + self.px(28))
        restart_box = (actions_left, stats_top, actions_left + restart_w, stats_top + self.px(28))
        self._draw_pill(base, restart_box, {'key': 'restart', 'text': '重新开始', 'kind': 'primary',
                                            'enabled': True, 'font': fonts['label_bold']})
        self._draw_pill(base, quit_box, {'key': 'quit', 'text': '退出', 'kind': 'soft',
                                         'enabled': True, 'font': button_font})
        self.rects['restart'] = (restart_box, self.callbacks.get('restart'), True)
        self.rects['quit'] = (quit_box, self.callbacks.get('quit'), True)

        final = base.resize((max(1, width // k), max(1, height // k)), Image.Resampling.LANCZOS)
        self._layout = (final.width, final.height)
        self._show(final)

    def _draw_pill(self, base, box, item):
        hover = item['key'] == self.hover and item['enabled']
        x0, y0, x1, y1 = box
        centre = ((x0 + x1) / 2, (y0 + y1) / 2)
        kind = item['kind']
        # Each pill refracts a different slice of the spectrum, the way the reference board does.
        phase = (x0 / max(1, base.width)) * 1.1 % 1.0
        if not item['enabled']:
            liquid.sheet(base, box, int(self.px(15)), alpha=96, shadow=0, prism=40, rim=120, gloss=60,
                         phase=phase)
            liquid.label(ImageDraw.Draw(base), centre, item['text'], item['font'],
                         fill=(150, 158, 172), anchor='mm')
            return
        if kind == 'primary':
            liquid.capsule(base, box, gradient=liquid.BLUE, shadow=90 if hover else 60,
                           text=item['text'], font=item['font'])
            return
        if kind == 'gold':
            liquid.capsule(base, box, gradient=liquid.VIOLET, shadow=80 if hover else 54,
                           text=item['text'], font=item['font'])
            return
        if kind == 'on':
            # An active toggle keeps the glass but warms to mint, the way a lit switch does.
            liquid.sheet(base, box, int(self.px(15)), alpha=226 if hover else 214, shadow=0,
                         tint=(206, 250, 234), prism=120, rim=225, gloss=110, phase=phase)
            liquid.label(ImageDraw.Draw(base), centre, item['text'], item['font'],
                         fill=(12, 92, 68), anchor='mm')
            return
        liquid.sheet(base, box, int(self.px(15)), alpha=214 if hover else 168, shadow=0,
                     prism=200 if hover else 150, rim=232, gloss=120 if hover else 96, phase=phase)
        liquid.label(ImageDraw.Draw(base), centre, item['text'], item['font'],
                     fill=liquid.INK if hover else (48, 56, 72), anchor='mm')

    # -- window surface ----------------------------------------------------------------
    def _init_layered(self):
        """Switch the window to per-pixel alpha so the glass can be see-through."""
        if self._surface is not None or not self.root.winfo_exists():
            return
        try:
            self._surface = layer.LayeredSurface.attach(self.root)
        except Exception:
            self._surface = None
            diag.log('layered toolbar unavailable: ' + traceback.format_exc())
            return
        if self.frame is not None:
            self._show(self.frame)
        else:
            self._paint()

    def _show(self, image, xy=None):
        """Blit one frame: layered pixels when available, otherwise the opaque photo."""
        if image is None:
            return
        self.frame = image
        self.canvas.configure(width=image.width, height=image.height)
        if self._surface is not None:
            x, y = xy if xy is not None else (self.root.winfo_rootx(), self.root.winfo_rooty())
            try:
                self._surface.present(image, x, y)
                return
            except Exception:
                diag.log('layered present failed: ' + traceback.format_exc())
                self._surface = None
        flat = glass.vignette(glass.backdrop(image.size, darken=.40, blur=1.6, centering=(.24, .24)), .22)
        flat.alpha_composite(image)
        self.photo = ImageTk.PhotoImage(flat.convert('RGB'), master=self.root)
        self.canvas.delete('all')
        self.canvas.create_image(0, 0, image=self.photo, anchor='nw')

    # -- fold away while playing -------------------------------------------------------
    TAB = (128, 20)          # width and height of the folded tab, in CSS pixels

    def _tab(self):
        """The folded state: a small liquid-glass nub with the grip dots and a label."""
        k, grip = self.SUPERSAMPLE, self.fonts()['tiny']
        width, height = self.px(self.TAB[0]), self.px(self.TAB[1] + 2)
        base = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        liquid.sheet(base, (0, 0, width, height), self.px(12), alpha=222, shadow=24, prism=130,
                     rim=235, gloss=110)
        draw = ImageDraw.Draw(base)
        for index in range(3):
            cx = self.px(15) + index * self.px(7)
            draw.ellipse((cx - self.px(1.7), height / 2 - self.px(1.7), cx + self.px(1.7), height / 2 + self.px(1.7)),
                         fill=(84, 94, 112, 220))
        liquid.label(draw, (self.px(42), height / 2), '工具栏', grip, fill=liquid.INK, anchor='lm')
        return base.resize((max(1, width // k), max(1, height // k)), Image.Resampling.LANCZOS)

    def set_armed(self, armed):
        """Arm the auto-fold for an active round, or bring the bar back when it ends.

        Called once per state snapshot, so it must be cheap and must not reset the
        hover timers unless the state really changed — otherwise the bar never folds.
        """
        armed = bool(armed)
        if armed == self.armed:
            return
        diag.log(f'toolbar fold armed={armed}')
        self.armed = armed
        self._hover_since = self._leave_since = None
        if not self.armed and self.collapsed:
            self.expand()

    def collapse(self):
        """Fold the bar into a slim tab, keeping its top-left corner where it was."""
        if self.collapsed or not self.root.winfo_exists():
            return
        x, y = self.root.winfo_rootx(), self.root.winfo_rooty()
        self._anchor = (x, y, self._layout[0], self._layout[1])
        self.collapsed = True
        self.hover = None
        self.canvas.configure(cursor='hand2')
        image = self._tab()
        self.root.geometry(f'{image.width}x{image.height}+{x}+{y}')
        self._show(image, (x, y))

    def expand(self):
        """Unfold the bar, growing it down from the anchor in a few quick frames."""
        if not self.collapsed:
            return
        x, y = self._anchor[0], self._anchor[1]
        self.collapsed = False
        self.canvas.configure(cursor='fleur')
        self._paint()
        full = self.frame
        if full is None:
            return
        steps = 5
        for index in range(steps):
            height = max(1, int(full.height * (index + 1) / steps))
            self.root.geometry(f'{full.width}x{height}+{x}+{y}')
            self._show(full.crop((0, 0, full.width, height)), (x, y))
            self.root.update_idletasks()
            time.sleep(.018)
        self.root.geometry(f'{full.width}x{full.height}+{x}+{y}')
        self._show(full, (x, y))

    def _watch(self):
        self._watch_job = None
        try:
            self._tick()
        except Exception:
            diag.log('toolbar watch failed: ' + traceback.format_exc())
        try:
            self._watch_job = self.root.after(90, self._watch)
        except tk.TclError:
            pass

    def _busy(self):
        """Never fold while a dialog is open or the pointer is holding something."""
        if self.root.grab_current() is not None:
            return True
        for child in self.root.winfo_children():
            if isinstance(child, tk.Toplevel) and child.winfo_viewable():
                return True
        button = win32con.VK_RBUTTON if win32api.GetSystemMetrics(23) else win32con.VK_LBUTTON
        return bool(win32api.GetAsyncKeyState(button) & 0x8000)

    def _tick(self):
        if not self.armed or not self.root.winfo_viewable() or self._busy():
            self._hover_since = self._leave_since = None
            return
        px, py = self.root.winfo_pointerxy()
        left, top = self.root.winfo_rootx(), self.root.winfo_rooty()
        right, bottom = left + self.root.winfo_width(), top + self.root.winfo_height()
        reach = self.px(56)
        near = left - reach <= px <= right + reach and top - reach <= py <= bottom + reach * 1.6
        now = time.monotonic()
        if near:
            self._leave_since = None
            if self.collapsed:
                if self._hover_since is None:
                    self._hover_since = now
                elif now - self._hover_since >= .12:
                    self.expand()
            return
        self._hover_since = None
        if self.collapsed:
            return
        if self._leave_since is None:
            self._leave_since = now
        elif now - self._leave_since >= 1.1:
            self.collapse()

    # -- pointer -----------------------------------------------------------------------
    def _hit(self, x, y):
        for key, (box, command, enabled) in self.rects.items():
            if box[0] <= x <= box[2] and box[1] <= y <= box[3]:
                return key
        return None

    def _point(self, event):
        k = self.SUPERSAMPLE
        return event.x * k, event.y * k

    def _set_hover(self, key):
        if key == self.hover:
            return
        self.hover = key
        self.canvas.configure(cursor='hand2' if key else 'fleur')
        self._paint()

    def _motion(self, event):
        key = self._hit(*self._point(event))
        enabled = key is not None and self.rects[key][2]
        self._set_hover(key if enabled else None)

    def _press(self, event):
        self._moved = False
        if self.collapsed:
            self.pressed = '__tab__'
            self.drag_offset = (event.x_root - self.root.winfo_x(), event.y_root - self.root.winfo_y())
            return
        x, y = self._point(event)
        self.pressed = self._hit(x, y)
        if self.pressed is None:
            self.drag_offset = (event.x_root - self.root.winfo_x(), event.y_root - self.root.winfo_y())

    def _drag_move(self, event):
        if self.drag_offset is not None:
            self._moved = True
            ox, oy = self.drag_offset
            self.root.geometry(f'+{event.x_root - ox}+{event.y_root - oy}')

    def _command(self, command):
        """Toolbar entries store the callback *name*; restart and quit store the function."""
        if not isinstance(command, str):
            return command
        return self.callbacks.get(command) or self.callbacks.get(command + 's')

    def _release(self, event):
        if self.pressed == '__tab__':
            if not self._moved:
                self.expand()
            else:
                self._anchor = (self.root.winfo_rootx(), self.root.winfo_rooty(),
                                self._anchor[2], self._anchor[3])
            self.pressed = None
            self.drag_offset = None
            return
        key = self._hit(*self._point(event))
        if self.pressed is not None and key == self.pressed:
            box, command, enabled = self.rects[self.pressed]
            command = self._command(command)
            if enabled and callable(command):
                command()
        self.pressed = None
        self.drag_offset = None

    # -- state -------------------------------------------------------------------------
    def set_look(self, key, text=None, kind=None, enabled=None):
        look = self.look.setdefault(key, {})
        for name, value in (('text', text), ('kind', kind), ('enabled', enabled)):
            if value is not None:
                look[name] = value
        self._paint()

    def is_enabled(self, key):
        return self.look.get(key, {}).get('enabled', True)


class ResultDialog:
    """The round-end window: the result card, tilted live under the cursor.

    The card is a still image, but the window is not: moving the mouse tilts it in
    perspective, drags a spotlight and a comet tail across the glass, prisms the edges
    apart, and pulls the share buttons a few pixels toward the pointer. Everything is
    composed into one Pillow frame per tick and handed to a single canvas item, so the
    window never flickers from partial widget repaints.
    """

    PREVIEW = (600, 750)
    FRAME_MS = 40
    TILT_PAD = 16

    def __init__(self, root, callbacks, credit='', site=''):
        self.callbacks = callbacks
        self.credit = credit
        self.site = site
        self.image = None
        self.card = None
        self.last = None
        self.folder = None
        self.root = root
        self.photo = None
        self.stage_size = self.PREVIEW
        self.stage_bg = None
        self.pointer = None
        self.motion = (0.0, 0.0)
        self.phase = 0.
        self.trail = []
        self.ripples = []
        self.last_input = 0.
        self._tick = None
        self._decoding = None
        self._warped = None
        self._warp_key = None
        self._card_shadow = None
        self._aurora_cache = {}
        self._ring_cache = {}
        self.buttons = []
        self.top = tk.Toplevel(root)
        try:
            self._build(root, callbacks)
        except Exception:
            self.close()
            raise

    def _build(self, root, callbacks):
        top = self.top
        top.title('清台完成')
        for event in ('<Map>', '<Unmap>', '<Destroy>'):
            top.bind(event, lambda e, name=event: diag.log(f'result window event: {name}')
                     if e.widget is top else None, add='+')
        top.configure(bg=WINDOW_BG)
        top.transient(root)
        top.resizable(False, False)
        top.iconbitmap(str(card.LOGO.with_suffix('.ico')))
        shell = tk.Frame(top, bg=WINDOW_BG)
        shell.pack(fill='both', expand=True)
        self.shell = shell
        self.backdrop_photo = None
        self.backdrop = tk.Label(shell, bd=0, bg=WINDOW_BG)
        self.backdrop.place(x=0, y=0, relwidth=1, relheight=1)
        self.backdrop.lower()

        self.stage = tk.Canvas(shell, width=self.PREVIEW[0], height=self.PREVIEW[1], bd=0,
                               highlightthickness=0, bg=WINDOW_BG, cursor='hand2')
        self.stage.pack()
        self.stage_item = self.stage.create_image(0, 0, anchor='nw')
        self.stage.bind('<Motion>', self._on_motion)
        self.stage.bind('<Leave>', self._on_leave)
        self.stage.bind('<ButtonRelease-1>', self._on_click)
        self.stage.bind('<Button-1>', self._on_click)
        shell.bind('<Motion>', self._on_motion)

        if callbacks.get('leaderboard'):
            Pill(shell, '查看排行榜  ›', callbacks['leaderboard'], 'glass_ghost', pady=8).pack(fill='x')

        self.share = tk.Frame(shell, bg=WINDOW_BG, height=52)
        self.share.pack(fill='x', padx=12, pady=12)
        self.share.pack_propagate(False)
        for text, command, kind in (('保存图片', self.save, 'glass'), ('复制图片', self.copy, 'glass'),
                                    ('再来一局', callbacks['again'], 'glass_primary')):
            self.buttons.append(Pill(self.share, text, command, kind, bold=kind.endswith('primary'),
                                     padx=8, pady=11))
        self._magnetic = {}

        status = self.status = tk.Frame(shell, bg=WINDOW_BG, height=30)
        status.pack_propagate(False)
        self.feedback_text = tk.StringVar(top)
        self.feedback = tk.Label(status, textvariable=self.feedback_text, font=(FONT, 8), fg='#5a657a', bg=WINDOW_BG,
                                 anchor='w', justify='left')
        self.feedback.pack(side='left', fill='x', expand=True)
        self.feedback.bind('<ButtonRelease-1>', lambda event: self.open_folder())

        self.offer = Pill(status, '开启全球排名', callbacks['enable_rank'], 'glass', padx=6, pady=2)
        top.bind('<Escape>', lambda event: self.close())
        top.protocol('WM_DELETE_WINDOW', self.close)
        top.update_idletasks()
        self._fit_screen(root)
        top.lift()

    # -- layout -------------------------------------------------------------------------
    def _fit_screen(self, root):
        # Use the toolbar's monitor and its work area (excluding the taskbar),
        # with measured native borders and DPI-scaled controls rather than a fixed height.
        monitor = win32api.MonitorFromPoint((root.winfo_rootx(), root.winfo_rooty()),
                                           win32con.MONITOR_DEFAULTTONEAREST)
        left, upper, right, bottom = win32api.GetMonitorInfo(monitor)['Work']
        top = self.top
        hwnd = win32gui.GetAncestor(top.winfo_id(), win32con.GA_ROOT)
        x0, y0, x1, y1 = win32gui.GetWindowRect(hwnd)
        border_w = x1 - x0 - top.winfo_width()
        border_h = y1 - y0 - top.winfo_height()
        extra_w = top.winfo_reqwidth() - self.PREVIEW[0] + border_w
        extra_h = top.winfo_reqheight() - self.PREVIEW[1] + border_h
        scale = min(1, (right - left - extra_w - 32) / self.PREVIEW[0],
                    (bottom - upper - extra_h - 32) / self.PREVIEW[1])
        self.stage_size = (max(1, int(self.PREVIEW[0] * scale)), max(1, int(self.PREVIEW[1] * scale)))
        self.stage.configure(width=self.stage_size[0], height=self.stage_size[1])
        self.stage_bg = card.stage(self.stage_size)
        self._layout_share()
        self._rescale_card()
        top.update_idletasks()
        width, height = top.winfo_reqwidth() + border_w, top.winfo_reqheight() + border_h
        self._paint_backdrop(width, height)
        x = left + max(0, (right - left - width) // 2)
        y = upper + max(0, (bottom - upper - height) // 2)
        top.geometry(f'+{x}+{y}')

    def _rescale_card(self):
        self._warped, self._warp_key = None, None
        self._aurora_cache, self._ring_cache = {}, {}
        if self.image is None:
            self.card = None
            self._card_shadow = None
            self._compose()
            return
        pad = self.TILT_PAD
        width, height = self.stage_size
        inner = (max(20, width - 2 * pad), max(20, height - 2 * pad))
        self.card = self.image.resize(inner, Image.Resampling.LANCZOS)
        # the drop shadow never changes, so it is baked once instead of blurred per frame
        layer = Image.new('RGBA', self.stage_size, (0, 0, 0, 0))
        alpha = self.card.convert('RGBA').getchannel('A').point(lambda value: int(value * .55))
        layer.paste((0, 0, 0, 255), ((width - self.card.width) // 2 + 6,
                                     (height - self.card.height) // 2 + 12), alpha)
        self._card_shadow = layer.filter(ImageFilter.GaussianBlur(10))
        self._compose()

    def _layout_share(self):
        """Place the share buttons so they can be nudged toward the pointer."""
        self.share.update_idletasks()
        total = self.share.winfo_width() or self.share.winfo_reqwidth()
        if total <= 1:
            total = self.PREVIEW[0] - 24
        height = max(34, self.share.winfo_height())
        gap = 6
        width = (total - 2 * gap) / 3
        self._magnetic = {}
        for index, button in enumerate(self.buttons):
            x = round(index * (width + gap))
            button.place(x=x, y=0, width=int(width), height=int(height))
            self._magnetic[index] = (x, 0)

    def _paint_backdrop(self, width, height):
        """The window behind the card: the same pale liquid stage the poster is drawn on."""
        size = (max(1, int(width)), max(1, int(height)))
        image = card.stage(size)
        self.backdrop_photo = ImageTk.PhotoImage(image.convert('RGB'), master=self.top)
        self.backdrop.configure(image=self.backdrop_photo)

    # -- live effects --------------------------------------------------------------------
    def _on_motion(self, event):
        # The card is deliberately fixed: tracking the pointer made the poster shudder on
        # every pixel of movement, so the spotlight moves and the card does not.
        self.pointer = (event.x, event.y)
        self.motion = (0.0, 0.0)
        self.trail.append([event.x, event.y, 1.0])
        del self.trail[:-18]
        self.last_input = time.time()
        self._magnet(event.x_root, event.y_root)
        self._start()

    def _on_leave(self, event):
        self.pointer = None
        self.motion = (0.0, 0.0)
        self._set_magnet({})

    def _on_click(self, event):
        self.ripples.append([event.x, event.y, 0.0])
        self.last_input = time.time()
        self._start()

    def _magnet(self, root_x, root_y):
        offsets = {}
        for index, button in enumerate(self.buttons):
            centre = (button.winfo_rootx() + button.winfo_width() / 2,
                      button.winfo_rooty() + button.winfo_height() / 2)
            dx, dy = root_x - centre[0], root_y - centre[1]
            distance = (dx * dx + dy * dy) ** .5
            if distance < 110:
                pull = (1 - distance / 110) * 7
                offsets[index] = (round(dx / distance * pull) if distance else 0,
                                  round(dy / distance * pull) if distance else 0)
        self._set_magnet(offsets)

    def _set_magnet(self, offsets):
        for index, button in enumerate(self.buttons):
            base = self._magnetic.get(index)
            if base is None:
                continue
            dx, dy = offsets.get(index, (0, 0))
            button.place_configure(x=base[0] + dx, y=base[1] + dy)

    def _start(self):
        if self._tick is None and self.alive():
            self._tick = self.top.after(self.FRAME_MS, self._step)

    def _step(self):
        self._tick = None
        if not self.alive():
            return
        self.phase += .045
        for point in self.trail:
            point[2] -= .07
        self.trail = [point for point in self.trail if point[2] > 0]
        for ripple in self.ripples:
            ripple[2] += .08
        self.ripples = [ripple for ripple in self.ripples if ripple[2] < 1]
        self._compose()
        busy = time.time() - self.last_input < 1.2 or self.trail or self.ripples
        if busy:
            self._start()

    def _cached(self, store, key, build, limit=12):
        frame = store.get(key)
        if frame is None:
            if len(store) > limit:
                store.clear()
            frame = store[key] = build()
        return frame

    def _card_layer(self):
        """The tilted card, rebuilt only when the pointer settles somewhere new."""
        dx, dy = self.motion
        key = (round(dx, 2), round(dy, 2))
        if key != self._warp_key:
            warped = fx.tilt(self.card, dx, dy)
            warped = fx.disperse(warped, (abs(dx) + abs(dy)) * 2.4, ring=24, band=22)
            self._warped, self._warp_key = warped, key
        return self._warped

    def _compose(self):
        width, height = self.stage_size
        frame = self.stage_bg.copy() if self.stage_bg is not None else Image.new('RGBA', (width, height))
        if self.card is not None:
            dx, dy = self.motion
            warped = self._card_layer()
            box = ((width - warped.width) // 2 + int(-dx * 6),
                   (height - warped.height) // 2 + int(-dy * 6))
            if self._card_shadow is not None:
                frame.alpha_composite(self._card_shadow)
            frame.alpha_composite(warped, box)
            ring = self._cached(self._ring_cache, int(self.phase * 8) % 4096,
                                lambda: fx.gradient_ring((warped.width, warped.height), self.phase,
                                                         radius=24, width=2, alpha=110))
            frame.alpha_composite(ring, box)
        centre = self.pointer or (width / 2, height / 2)
        # On a pale stage a bright pool would wash the paper out, so the light stays low.
        frame = fx.screen(frame, fx.spotlight((width, height), centre, max(width, height) * .55,
                                              strength=.14 if self.pointer else .07))
        if self.trail:
            frame.alpha_composite(fx.trail((width, height), self.trail, colour=(70, 140, 255)))
        for ripple in self.ripples:
            frame.alpha_composite(fx.ripple((width, height), (ripple[0], ripple[1]), ripple[2],
                                            colour=(70, 140, 255)))
        self.photo = ImageTk.PhotoImage(frame.convert('RGB'), master=self.top)
        self.stage.itemconfigure(self.stage_item, image=self.photo)

    def alive(self):
        return self.top is not None and self.top.winfo_exists()

    def close(self):
        if self._tick is not None:
            try:
                self.top.after_cancel(self._tick)
            except Exception:
                pass
            self._tick = None
        if self.alive():
            diag.log('result close requested')
            self.top.destroy()
        self.top = None

    def update(self, view):
        if not self.alive() or view == self.last:
            return
        image = card.render_card(view, credit=self.credit, site=self.site)
        previous, previous_image = self.last, self.image
        self.last, self.image = view, image
        try:
            if view['rank']['phase'] == 'off':
                self.offer.pack(side='right')
            else:
                self.offer.pack_forget()
            self._layout_status()
        except Exception:
            self.last, self.image = previous, previous_image
            raise
        self._rescale_card()
        diag.log(f'result rendered: rank_phase={view["rank"]["phase"]} '
                 f'window_state={self.top.state()} visible={self.top.winfo_viewable()}')

    def _layout_status(self):
        if self.feedback_text.get() or (self.last and self.last['rank']['phase'] == 'off'):
            self.status.pack(fill='x', padx=12, pady=(0, 8))
        else:
            self.status.pack_forget()
        self.top.update_idletasks()
        self._fit_screen(self.root)

    def save(self):
        if self.image is None:
            return
        try:
            path = card.save_card(self.image)
        except OSError as error:
            self._say(f'保存失败：{error}', MUTED)
            return
        self.folder = path.parent
        self._say('已保存，点此打开所在文件夹', ACCENT)

    def copy(self):
        if self.image is None:
            return
        try:
            card.copy_card(self.image)
        except Exception:  # the clipboard can be locked by another program
            self._say('复制失败，请改用「保存图片」', WARN)
            return
        self._say('已复制，可直接粘贴到微信、QQ 或帖子里', ACCENT)

    def open_folder(self):
        if self.folder is not None:
            try:
                os.startfile(self.folder)
            except OSError:
                pass

    def _say(self, text, colour):
        self.feedback_text.set(text)
        self._layout_status()
        self.feedback.configure(fg=colour, cursor='hand2' if self.folder is not None and '点此' in text else 'arrow')


def show_update_dialog(root, current, info, entries, on_download):
    """Native, display-only rich release notes with fixed header/footer."""
    dialog = tk.Toplevel(root)
    dialog.withdraw()
    dialog.title('软件更新')
    dialog.configure(bg=BG)
    if root.state() != 'withdrawn':
        dialog.transient(root)
    dialog.resizable(True, True)
    scale = max(1., root.winfo_fpixels('1i') / 96)
    pad = round(18 * scale)
    try:
        dialog.iconbitmap(str(card.LOGO.with_suffix('.ico')))
    except tk.TclError:
        pass
    shell = tk.Frame(dialog, bg=BG, padx=pad, pady=pad)
    shell.pack(fill='both', expand=True)
    header = tk.Frame(shell, bg=BG)
    header.pack(fill='x', pady=(0, round(12 * scale)))
    tk.Label(header, text='更新内容', font=(FONT, 13, 'bold'), fg=TEXT, bg=BG).pack(side='left')
    tk.Label(header, text=f'当前 v{current}', font=(FONT, 9), fg=MUTED, bg=BG).pack(side='right')

    footer = tk.Frame(shell, bg=BG)
    footer.pack(side='bottom', fill='x', pady=(round(12 * scale), 0))
    Pill(footer, '下载更新', lambda: on_download(dialog), 'primary', bold=True,
         padx=20, pady=10).pack(side='right')
    Pill(footer, '稍后', dialog.destroy, 'soft', padx=18, pady=10).pack(side='right', padx=(0, 10))
    body = tk.Frame(shell, bg=CARD, highlightthickness=1, highlightbackground='#29443c')
    body.pack(fill='both', expand=True)
    notes = tk.Text(body, width=38, height=10, wrap='word', bg=CARD, fg=TEXT, relief='flat', bd=0,
                    highlightthickness=0, padx=round(18 * scale), pady=round(14 * scale),
                    font=(FONT, 10), spacing1=2, spacing3=round(9 * scale), cursor='arrow',
                    insertwidth=0, selectbackground='#2b4a44')
    scrollbar = ttk.Scrollbar(body, orient='vertical', command=notes.yview, style='Dark.Vertical.TScrollbar')
    notes.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side='right', fill='y')
    notes.pack(side='left', fill='both', expand=True)
    notes.tag_configure('body', foreground='#c4d9d2')
    notes.tag_configure('heading', font=(FONT, 12, 'bold'), foreground=TEXT,
                        spacing1=round(12 * scale), spacing3=round(8 * scale))
    notes.tag_configure('version', font=(NUMBERS, 13, 'bold'), foreground=ACCENT,
                        spacing1=round(18 * scale), spacing3=round(12 * scale))
    notes.tag_configure('first_version', spacing1=0)
    notes.tag_configure('date', font=(FONT, 9), foreground=MUTED)
    notes.tag_configure('list', lmargin1=0, lmargin2=round(19 * scale), foreground='#c4d9d2')
    notes.tag_configure('quote', foreground=MUTED, lmargin1=round(12 * scale), lmargin2=round(12 * scale))
    notes.tag_configure('bold', font=(FONT, 10, 'bold'), foreground=TEXT)
    notes.tag_configure('code', font=('Consolas', 10), foreground=ACCENT, background='#203a32')
    notes.tag_configure('space', font=(FONT, 3), spacing1=0, spacing3=0)

    def render():
        notes.configure(state='normal')
        notes.delete('1.0', 'end')
        for index, entry in enumerate(entries):
            tags = ('version', 'first_version') if index == 0 else ('version',)
            notes.insert('end', f'v{entry["version"]}'+ ('  ·  最新版本' if index == 0 else ''), tags)
            if entry.get('date'):
                notes.insert('end', f'    {entry["date"]}', (*tags, 'date'))
            notes.insert('end', '\n', tags)
            for kind, spans in note_blocks(entry['notes'] or '暂无更新说明'):
                if kind == 'space':
                    notes.insert('end', '\n', 'space')
                    continue
                for text, style in spans:
                    tags = (kind, style) if style and not (kind == 'heading' and style == 'bold') else (kind,)
                    notes.insert('end', text, tags)
                notes.insert('end', '\n', kind)
        notes.configure(state='disabled')
        notes.yview_moveto(0)

    render()
    dialog.bind('<Escape>', lambda event: dialog.destroy())
    dialog.update_idletasks()
    monitor = win32api.MonitorFromPoint((root.winfo_rootx(), root.winfo_rooty()),
                                       win32con.MONITOR_DEFAULTTONEAREST)
    left, top, right, bottom = win32api.GetMonitorInfo(monitor)['Work']
    # Leave space for native borders and taskbar, including high-DPI small displays.
    width = max(1, min(round(620 * scale), right - left - round(32 * scale)))
    height = max(1, min(round(520 * scale), bottom - top - round(64 * scale)))
    dialog.minsize(min(width, round(400 * scale)), min(height, round(280 * scale)))
    dialog.maxsize(width, height)
    x = left + (right - left - width) // 2
    y = top + (bottom - top - height) // 2
    dialog.geometry(f'{width}x{height}+{x}+{y}')
    dialog.deiconify()
    dialog.lift()
    return dialog



