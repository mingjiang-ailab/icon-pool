"""The shareable result card: a 4:5 poster of a cleared round, drawn with Pillow.

The card is what players screenshot and post, so it is built to stand on its own: the game's
name and icon, the player's tier and global rank as the hero, a percentile bar, the round's
numbers, and the author's credit. It carries no desktop contents (no icon names or artwork).

:func:`render_card` is pure (``view`` in, image out); :func:`save_card` and :func:`copy_card`
hand the image to the player as a PNG in Pictures or as a clipboard bitmap.
"""
from __future__ import annotations

import io
import os
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from . import glass

WIDTH, HEIGHT = 1080, 1350
SCALE = 2  # drawn at twice the size and shrunk back: Pillow shapes have no anti-aliasing

BG_TOP = (8, 22, 20)
BG_BOTTOM = (15, 47, 41)
CARD = (21, 38, 35)
TEXT = (236, 248, 243)
MUTED = (138, 166, 158)
ACCENT = (105, 221, 179)
ACCENT_LIGHT = (182, 251, 224)
GOLD = (242, 202, 135)
WHITE = (255, 255, 255)

# (minimum percentile, title, colour): the first row whose minimum is reached wins.
TIERS = (
    (99, '传奇球王', (242, 202, 135)),
    (95, '桌面球王', (255, 170, 102)),
    (85, '大师', (190, 154, 255)),
    (65, '高手', (105, 221, 179)),
    (40, '熟手', (140, 200, 255)),
    (0, '新秀', (166, 186, 180)),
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


def _gradient(size, top, bottom):
    ramp = Image.linear_gradient('L').resize(size, Image.Resampling.BILINEAR)
    return ImageOps.colorize(ramp, top, bottom).convert('RGBA')


def _glow(size, centre, radius, colour, strength):
    """A soft round light: a blurred disc blended over the background."""
    mask = Image.new('L', (size[0] // 4, size[1] // 4), 0)
    cx, cy, r = centre[0] // 4, centre[1] // 4, radius // 4
    ImageDraw.Draw(mask).ellipse((cx - r, cy - r, cx + r, cy + r), fill=int(255 * strength))
    mask = mask.filter(ImageFilter.GaussianBlur(r * .55)).resize(size, Image.Resampling.BILINEAR)
    layer = Image.new('RGBA', size, colour + (0,))
    layer.putalpha(mask)
    return layer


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


def render_card(view, *, when=None, credit='', site=''):
    """Draw the result card for a ``view`` (the dict the result window is fed). Returns an RGB image.

    The poster is a championship-hall photo with frosted glass panels floating on it: the
    numbers live on glass, so the photo's lights and colours still read through every panel.
    ``view`` keys: ``time``, ``average``, ``balls``, ``shots`` (display strings) and ``rank``, a
    dict with ``phase`` and, when ``phase == 'ok'``, the numbers ``rank``, ``percentile``,
    ``best_rank`` and ``new_best``.
    """
    s = SCALE
    width, height = WIDTH * s, HEIGHT * s
    rank = view.get('rank') or {'phase': 'unavailable'}
    ranked = rank.get('phase') == 'ok'
    tier, tier_colour = tier_for(rank['percentile']) if ranked else (None, ACCENT)

    canvas = glass.vignette(glass.backdrop((width, height), darken=.36, centering=(.5, .34)), .34)
    canvas.alpha_composite(_glow((width, height), (width // 2, 420 * s), 520 * s, tier_colour, .26))
    # One blur for the whole backdrop: every panel samples this instead of blurring its
    # own crop, which keeps drawing the poster well under a second.
    small = canvas.resize((max(2, canvas.width // 3), max(2, canvas.height // 3)),
                          Image.Resampling.BILINEAR)
    frosted = small.filter(ImageFilter.GaussianBlur(3.4 * s)).resize(canvas.size,
                                                                   Image.Resampling.BILINEAR)

    margin = 56 * s
    right = width - margin

    # -- header glass ---------------------------------------------------------------
    glass.glass(canvas, (margin, 56 * s, right, 196 * s), 32 * s, source=frosted, shadow=40 * s)
    draw = ImageDraw.Draw(canvas)
    try:
        with Image.open(LOGO) as source:
            logo = source.convert('RGBA').resize((78 * s, 78 * s), Image.Resampling.LANCZOS)
        canvas.alpha_composite(logo, (margin + 28 * s, 87 * s))
    except OSError:
        pass
    glass.text_shadow(draw, (margin + 126 * s, 88 * s), '桌面图标台球', cjk(44 * s, bold=True), TEXT)
    glass.text_shadow(draw, (margin + 128 * s, 144 * s), '把桌面图标打成一局台球', cjk(23 * s), MUTED)
    when = when or time.localtime()
    glass.text_shadow(draw, (right - 30 * s, 94 * s), time.strftime('%Y.%m.%d', when),
                      numerals(26 * s), MUTED, anchor='ra')

    # -- hero glass ------------------------------------------------------------------
    hero = (margin, 216 * s, right, 900 * s)
    glass.glass(canvas, hero, 44 * s, source=frosted, shadow=52 * s)
    draw = ImageDraw.Draw(canvas)
    centre = width / 2
    if ranked:
        badge_font = cjk(40 * s, bold=True)
        badge_width = _text_width(draw, tier, badge_font) + 104 * s
        box = (centre - badge_width / 2, 258 * s, centre + badge_width / 2, 340 * s)
        glass.pill(canvas, box, 41 * s, tint=tier_colour + (26,), border=120, accent=tier_colour,
                   source=frosted)
        draw = ImageDraw.Draw(canvas)
        glass.text_shadow(draw, (centre, 299 * s), tier, badge_font, tier_colour, anchor='mm')
        glass.text_shadow(draw, (centre, 386 * s), '本局全球排名', cjk(30 * s), MUTED, anchor='mm')
        _hero_rank(draw, width, 404 * s, rank['rank'], s, tier_colour)
        percentage = f'{rank["percentile"]:.2f}'.rstrip('0').rstrip('.')
        parts = (('超过  ', cjk(32 * s)), (f'{percentage}%', numerals(112 * s)),
                 ('  的全球玩家', cjk(32 * s)))
        lengths = [_text_width(draw, text, font) for text, font in parts]
        x = (width - sum(lengths)) / 2
        for (text, font), length in zip(parts, lengths):
            colour = ACCENT_LIGHT if '%' in text else TEXT
            glass.text_shadow(draw, (x, 806 * s), text, font, colour, anchor='ls')
            x += length
        bar_left, bar_right = 172 * s, width - 172 * s
        bar_top, bar_bottom = 846 * s, 862 * s
        track = Image.new('RGBA', canvas.size)
        _rounded(ImageDraw.Draw(track), (bar_left, bar_top, bar_right, bar_bottom), 8 * s,
                 fill=WHITE + (34,), outline=WHITE + (86,), width=s)
        canvas.alpha_composite(track)
        filled = (bar_right - bar_left) * max(0, min(100, rank['percentile'])) / 100
        if filled > 0:
            _rounded(ImageDraw.Draw(canvas), (bar_left, bar_top, bar_left + filled, bar_bottom),
                     min(8 * s, filled / 2), fill=ACCENT_LIGHT + (235,))
    else:
        glass.text_shadow(draw, (centre, 306 * s), '平均每颗用时', cjk(34 * s), MUTED, anchor='mm')
        value = view['average']
        big = _fit_font(draw, value, numerals, 250 * s, 680 * s)
        glass.text_shadow(draw, (centre - 34 * s, 546 * s), value, big, ACCENT, anchor='ms')
        glass.text_shadow(draw, (centre + _text_width(draw, value, big) / 2 - 12 * s, 546 * s), '秒',
                          cjk(64 * s, bold=True), ACCENT, anchor='ls')
        message = {'pending': '正在提交成绩，稍后显示全球排名', 'off': '开启「全球排名」，看看你超过了多少玩家'}.get(
            rank.get('phase'), rank.get('message') or '')
        if message:
            font = cjk(30 * s)
            pill_width = min(width - 2 * margin - 40 * s, _text_width(draw, message, font) + 88 * s)
            glass.pill(canvas, (centre - pill_width / 2, 660 * s, centre + pill_width / 2, 738 * s), 39 * s,
                       source=frosted)
            draw = ImageDraw.Draw(canvas)
            glass.text_shadow(draw, (centre, 699 * s), message, font, MUTED, anchor='mm')

    # -- the numbers, one small glass tile each ------------------------------------------
    tiles = (('总用时', view['time'], ''), ('平均每颗', view['average'], '秒'),
             ('图标', view['balls'], '颗'), ('击球', view['shots'], '杆'))
    gap = 14 * s
    tile_width = (right - margin - gap * 3) / 4
    for index, (label, value, unit) in enumerate(tiles):
        x0 = margin + index * (tile_width + gap)
        glass.glass(canvas, (x0, 926 * s, x0 + tile_width, 1086 * s), 26 * s, source=frosted, shadow=30 * s,
                    border=58)
        draw = ImageDraw.Draw(canvas)
        glass.text_shadow(draw, (x0 + 24 * s, 954 * s), label, cjk(25 * s), MUTED)
        font = _fit_font(draw, value, numerals, 46 * s, tile_width - 96 * s)
        baseline = 1048 * s
        glass.text_shadow(draw, (x0 + 24 * s, baseline), value, font, TEXT, anchor='ls')
        if unit:
            glass.text_shadow(draw, (x0 + 32 * s + _text_width(draw, value, font), baseline), unit,
                              cjk(24 * s), MUTED, anchor='ls')

    # -- footer -----------------------------------------------------------------------
    draw = ImageDraw.Draw(canvas)
    if ranked:
        text = f'个人最佳  {rank["best_rank"]:,} 名'
        glass.text_shadow(draw, (margin + 6 * s, 1140 * s), text,
                          _fit_font(draw, text, cjk, 32 * s, 690 * s), ACCENT_LIGHT, anchor='lm')
        if rank.get('new_best'):
            font = cjk(28 * s, bold=True)
            pill = _text_width(draw, '新纪录', font) + 60 * s
            x1 = right
            _rounded(ImageDraw.Draw(canvas), (x1 - pill, 1112 * s, x1, 1168 * s), 28 * s, fill=GOLD + (250,))
            draw = ImageDraw.Draw(canvas)
            draw.text((x1 - pill / 2, 1140 * s), '新纪录', font=font, fill=(40, 28, 8), anchor='mm')
    draw.line((margin + 2 * s, 1214 * s, right - 2 * s, 1214 * s), fill=WHITE + (46,), width=2 * s)
    if credit:
        glass.text_shadow(draw, (margin + 6 * s, 1256 * s), credit, numerals(28 * s), ACCENT_LIGHT, anchor='lm')
    if site:
        glass.text_shadow(draw, (right - 6 * s, 1256 * s), site, cjk(24 * s), MUTED, anchor='rm')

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
