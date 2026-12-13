"""The shareable result card: a 4:5 poster of a cleared round, drawn with Pillow.

The card is what players screenshot and post, so it is built to stand on its own: the game's
name and icon, the player's tier and global rank as the hero, a percentile bar, the round's
numbers, and the author's credit. It carries no desktop contents (no icon names or artwork).

The material is liquid glass: pale panels with a prismatic rim floating on a soft light
backdrop, the same material the toolbar is made of.

:func:`render_card` is pure (``view`` in, image out); :func:`save_card` and :func:`copy_card`
hand the image to the player as a PNG in Pictures or as a clipboard bitmap.
"""
from __future__ import annotations

import io
import os
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from . import glass, liquid

WIDTH, HEIGHT = 1080, 1350
SCALE = 2  # drawn at twice the size and shrunk back: Pillow shapes have no anti-aliasing

TEXT = liquid.INK
MUTED = liquid.INK_SOFT
ACCENT = (14, 150, 178)
ACCENT_LIGHT = (62, 190, 214)
GOLD = (240, 172, 60)
WHITE = (255, 255, 255)

# (minimum percentile, title, colour): the first row whose minimum is reached wins.
TIERS = (
    (99, '传奇球王', (214, 158, 44)),
    (95, '桌面球王', (238, 132, 48)),
    (85, '大师', (146, 112, 240)),
    (65, '高手', (24, 158, 120)),
    (40, '熟手', (48, 124, 226)),
    (0, '新秀', (108, 120, 138)),
)

FONT_DIRECTORY = Path(os.environ.get('SystemRoot', 'C:/Windows')) / 'Fonts'
LOGO = Path(__file__).resolve().parent.parent / 'assets' / 'desktop-icon-billiards.png'


def tier_for(percentile):
    """The ``(title, colour)`` a player's global percentile earns."""
    for minimum, title, colour in TIERS:
        if percentile >= minimum:
            return title, colour
    return TIERS[-1][1], TIERS[-1][2]


def _font(names, size):
    for name in names:
        try:
            return ImageFont.truetype(str(FONT_DIRECTORY / name), size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def cjk(size, bold=False):
    return _font(('msyhbd.ttc',) if bold else ('msyh.ttc', 'msyhbd.ttc'), size)


def numerals(size):
    """Heavy numerals; Segoe UI Bold, falling back to the CJK face when it is missing."""
    return _font(('segoeuib.ttf', 'arialbd.ttf', 'msyhbd.ttc'), size)


def _text_width(draw, text, font):
    return draw.textlength(text, font=font)


def _fit_font(draw, text, make_font, size, max_width):
    """The largest font up to ``size`` in which ``text`` still fits ``max_width``."""
    while size > 20 and _text_width(draw, text, make_font(size)) > max_width:
        size -= 4
    return make_font(size)


def _rounded(draw, box, radius, fill=None, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def _hero_rank(draw, canvas_width, y, rank, s, colour):
    """``第 1,204 名``: the number huge, the particles small, all sharing one baseline."""
    number = f'{rank:,}'
    big = _fit_font(draw, number, numerals, 230 * s, 640 * s)
    small = cjk(64 * s, bold=True)
    gap = 14 * s
    widths = (_text_width(draw, '第', small), _text_width(draw, number, big), _text_width(draw, '名', small))
    left = (canvas_width - sum(widths) - 2 * gap) / 2
    baseline = y + 220 * s
    for text, font, width in zip(('第', number, '名'), (small, big, small), widths):
        draw.text((left, baseline), text, font=font, fill=colour, anchor='ls')
        left += width + gap
    return baseline


def stage(size, *, tint=(148, 196, 255), warm=(255, 196, 168), mint=(150, 240, 210)):
    """The pale studio background: light wash plus three soft coloured lights."""
    width, height = size
    canvas = liquid.backdrop(size)
    canvas.alpha_composite(liquid.halo(size, (int(width * .18), int(height * .12)),
                                       int(width * .55), tint, .55))
    canvas.alpha_composite(liquid.halo(size, (int(width * .92), int(height * .30)),
                                       int(width * .5), warm, .42))
    canvas.alpha_composite(liquid.halo(size, (int(width * .1), int(height * .95)),
                                       int(width * .55), mint, .34))
    canvas.alpha_composite(liquid.swirl(size, strength=30))
    return canvas


def render_card(view, *, when=None, credit='', site=''):
    """Draw the result card for a ``view`` (the dict the result window is fed). Returns an RGB image.

    ``view`` keys: ``time``, ``average``, ``balls``, ``shots`` (display strings) and ``rank``, a
    dict with ``phase`` and, when ``phase == 'ok'``, the numbers ``rank``, ``percentile``,
    ``best_rank`` and ``new_best``.
    """
    s = SCALE
    width, height = WIDTH * s, HEIGHT * s
    rank = view.get('rank') or {'phase': 'unavailable'}
    ranked = rank.get('phase') == 'ok'
    tier, tier_colour = tier_for(rank['percentile']) if ranked else (None, ACCENT)

    canvas = stage((width, height))
    margin = 54 * s
    right = width - margin
    centre = width / 2

    # -- header glass ---------------------------------------------------------------
    liquid.sheet(canvas, (margin, 52 * s, right, 200 * s), 34 * s, alpha=214, shadow=34,
                 prism=140, rim=230, gloss=120)
    draw = ImageDraw.Draw(canvas)
    try:
        with Image.open(LOGO) as source:
            logo = source.convert('RGBA').resize((80 * s, 80 * s), Image.Resampling.LANCZOS)
        canvas.alpha_composite(logo, (margin + 28 * s, 86 * s))
    except OSError:
        pass
    liquid.label(draw, (margin + 128 * s, 88 * s), '桌面图标台球', cjk(46 * s, bold=True), fill=TEXT)
    liquid.label(draw, (margin + 130 * s, 146 * s), '把桌面图标打成一局台球', cjk(24 * s), fill=MUTED)
    when = when or time.localtime()
    liquid.label(draw, (right - 30 * s, 96 * s), time.strftime('%Y.%m.%d', when), numerals(28 * s),
                 fill=MUTED, anchor='ra')

    # -- hero glass ------------------------------------------------------------------
    hero = (margin, 218 * s, right, 902 * s)
    liquid.sheet(canvas, hero, 46 * s, alpha=196, shadow=60, prism=170, rim=235, gloss=132)
    draw = ImageDraw.Draw(canvas)
    if ranked:
        badge_font = cjk(40 * s, bold=True)
        badge_width = _text_width(draw, tier, badge_font) + 108 * s
        box = (centre - badge_width / 2, 258 * s, centre + badge_width / 2, 344 * s)
        liquid.capsule(canvas, box, gradient=(tuple(int(c + (255 - c) * .25) for c in tier_colour),
                                              tier_colour), shadow=48,
                       text=tier, font=badge_font)
        draw = ImageDraw.Draw(canvas)
        liquid.label(draw, (centre, 388 * s), '本局全球排名', cjk(30 * s), fill=MUTED, anchor='mm')
        _hero_rank(draw, width, 404 * s, rank['rank'], s, tier_colour)
        percentage = f'{rank["percentile"]:.2f}'.rstrip('0').rstrip('.')
        parts = (('超过  ', cjk(32 * s)), (f'{percentage}%', numerals(112 * s)),
                 ('  的全球玩家', cjk(32 * s)))
        lengths = [_text_width(draw, text, font) for text, font in parts]
        x = (width - sum(lengths)) / 2
        for (text, font), length in zip(parts, lengths):
            colour = tier_colour if '%' in text else TEXT
            liquid.label(draw, (x, 806 * s), text, font, fill=colour, anchor='ls')
            x += length
        bar_left, bar_right = 172 * s, width - 172 * s
        bar_top, bar_bottom = 846 * s, 864 * s
        track = Image.new('RGBA', canvas.size)
        _rounded(ImageDraw.Draw(track), (bar_left, bar_top, bar_right, bar_bottom), 9 * s,
                 fill=WHITE + (120,), outline=WHITE + (200,), width=s)
        canvas.alpha_composite(track)
        filled = (bar_right - bar_left) * max(0, min(100, rank['percentile'])) / 100
        if filled > 0:
            _rounded(ImageDraw.Draw(canvas), (bar_left, bar_top, bar_left + filled, bar_bottom),
                     min(9 * s, filled / 2), fill=tier_colour + (245,))
    else:
        liquid.label(draw, (centre, 330 * s), '平均每颗用时', cjk(34 * s), fill=MUTED, anchor='mm')
        value = view['average']
        big = _fit_font(draw, value, numerals, 250 * s, 680 * s)
        liquid.label(draw, (centre - 34 * s, 570 * s), value, big, fill=ACCENT, anchor='ms')
        liquid.label(draw, (centre + _text_width(draw, value, big) / 2 - 12 * s, 570 * s), '秒',
                     cjk(64 * s, bold=True), fill=ACCENT, anchor='ls')
        message = {'pending': '正在提交成绩，稍后显示全球排名', 'off': '开启「全球排名」，看看你超过了多少玩家'}.get(
            rank.get('phase'), rank.get('message') or '')
        if message:
            font = cjk(30 * s)
            pill_width = min(width - 2 * margin - 40 * s, _text_width(draw, message, font) + 96 * s)
            liquid.sheet(canvas, (centre - pill_width / 2, 672 * s, centre + pill_width / 2, 752 * s),
                         40 * s, alpha=224, shadow=26, prism=120, rim=225, gloss=110)
            draw = ImageDraw.Draw(canvas)
            liquid.label(draw, (centre, 712 * s), message, font, fill=MUTED, anchor='mm')

    # -- the numbers, one small glass tile each ------------------------------------------
    tiles = (('总用时', view['time'], ''), ('平均每颗', view['average'], '秒'),
             ('图标', view['balls'], '颗'), ('击球', view['shots'], '杆'))
    gap = 14 * s
    tile_width = (right - margin - gap * 3) / 4
    for index, (label, value, unit) in enumerate(tiles):
        x0 = margin + index * (tile_width + gap)
        liquid.sheet(canvas, (x0, 928 * s, x0 + tile_width, 1088 * s), 28 * s, alpha=212, shadow=30,
                     prism=130, rim=228, gloss=118)
        draw = ImageDraw.Draw(canvas)
        liquid.label(draw, (x0 + 26 * s, 956 * s), label, cjk(25 * s), fill=MUTED)
        font = _fit_font(draw, value, numerals, 46 * s, tile_width - 96 * s)
        baseline = 1050 * s
        liquid.label(draw, (x0 + 26 * s, baseline), value, font, fill=TEXT, anchor='ls')
        if unit:
            liquid.label(draw, (x0 + 34 * s + _text_width(draw, value, font), baseline), unit,
                         cjk(24 * s), fill=MUTED, anchor='ls')

    # -- footer -----------------------------------------------------------------------
    draw = ImageDraw.Draw(canvas)
    if ranked:
        text = f'个人最佳  {rank["best_rank"]:,} 名'
        liquid.label(draw, (margin + 8 * s, 1142 * s), text,
                     _fit_font(draw, text, cjk, 32 * s, 690 * s), fill=tier_colour, anchor='lm')
        if rank.get('new_best'):
            font = cjk(28 * s, bold=True)
            pill = _text_width(draw, '新纪录', font) + 64 * s
            x1 = right
            liquid.capsule(canvas, (x1 - pill, 1112 * s, x1, 1172 * s), gradient=(GOLD, (255, 206, 120)),
                           shadow=36, text='新纪录', font=font)
            draw = ImageDraw.Draw(canvas)
    draw.line((margin + 2 * s, 1216 * s, right - 2 * s, 1216 * s), fill=(120, 132, 152, 90), width=2 * s)
    if credit:
        liquid.label(draw, (margin + 8 * s, 1258 * s), credit, numerals(29 * s), fill=ACCENT, anchor='lm')
    if site:
        liquid.label(draw, (right - 8 * s, 1258 * s), site, cjk(24 * s), fill=MUTED, anchor='rm')

    return canvas.convert('RGB').resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)


# -- handing the card to the player ----------------------------------------------------------
def pictures_directory():
    """``%USERPROFILE%\\Pictures\\DesktopIconBilliards``, falling back to the home folder."""
    home = Path(os.environ.get('USERPROFILE') or Path.home())
    base = home / 'Pictures'
    return (base if base.is_dir() else home) / 'DesktopIconBilliards'


def save_card(image, directory=None, when=None):
    """Write the card as a PNG and return its path."""
    directory = Path(directory) if directory else pictures_directory()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f'桌面图标台球-成绩-{time.strftime("%Y%m%d-%H%M%S", when or time.localtime())}.png'
    image.save(path, 'PNG', optimize=True)
    return path


def dib_bytes(image):
    """The card as clipboard ``CF_DIB`` data: a BMP without its 14-byte file header."""
    buffer = io.BytesIO()
    image.convert('RGB').save(buffer, 'BMP')
    return buffer.getvalue()[14:]


def copy_card(image):
    """Put the card on the clipboard as a bitmap so it can be pasted straight into a chat."""
    import win32clipboard
    import win32con

    data = dib_bytes(image)
    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32con.CF_DIB, data)
    finally:
        win32clipboard.CloseClipboard()
