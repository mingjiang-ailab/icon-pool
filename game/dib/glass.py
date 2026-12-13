"""Frosted-glass drawing helpers shared by the toolbar and the result card.

Everything the player sees as "glass" is drawn here: a real photo backdrop from
``assets/arena.jpg`` (a championship hall), panels that blur and tint whatever sits
behind them, a hairline white border and a soft inner highlight along the top edge.
No widget of the app paints a flat rectangle on top of that photo, which is what makes
the panels read as glass instead of as opaque cards.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageOps

ASSET = Path(__file__).resolve().parent.parent / 'assets' / 'backdrop.jpg'

WHITE = (255, 255, 255)


_BACKDROPS = {}


def backdrop(size, *, darken=0.52, blur=1.2, centering=(0.5, 0.46)):
    """The arena photo, cover-cropped to ``size``, blurred a touch and darkened.

    Cached per size: the poster is redrawn every round at the same geometry, and fitting
    the photo is the single most expensive step in drawing it.
    """
    size = (max(1, int(size[0])), max(1, int(size[1])))
    key = (size, darken, blur, centering)
    cached = _BACKDROPS.get(key)
    if cached is not None:
        return cached.copy()
    try:
        with Image.open(ASSET) as source:
            photo = source.convert('RGB')
    except OSError:
        photo = Image.new('RGB', size, (12, 30, 26))
    photo = ImageOps.fit(photo, size, Image.Resampling.LANCZOS, centering=centering)
    if blur:
        photo = photo.filter(ImageFilter.GaussianBlur(blur))
    shade = Image.new('RGB', size, (14, 10, 6))
    out = Image.blend(photo, shade, darken).convert('RGBA')
    _BACKDROPS[key] = out
    return out.copy()


def vignette(canvas, strength=0.55):
    """Darken the corners so centred glass panels pop."""
    width, height = canvas.size
    mask = Image.new('L', (max(2, width // 8), max(2, height // 8)), 0)
    draw = ImageDraw.Draw(mask)
    draw.ellipse((-width * .10 // 8, -height * .10 // 8, width * 1.10 // 8, height * 1.10 // 8),
                 fill=int(255 * (1 - strength)))
    mask = mask.filter(ImageFilter.GaussianBlur(max(2, width // 40))).resize((width, height),
                                                                            Image.Resampling.BILINEAR)
    shade = Image.new('RGBA', (width, height), (2, 10, 9, 255))
    shade.putalpha(ImageOps.invert(mask))
    canvas.alpha_composite(shade)
    return canvas


def _mask(size, radius):
    mask = Image.new('L', (size[0] * 2, size[1] * 2), 0)
    ImageDraw.Draw(mask).rounded_rectangle((-1, -1, size[0] * 2, size[1] * 2), radius=radius * 2, fill=255)
    return mask.resize(size, Image.Resampling.BOX)


def _shadow(canvas, box, radius, pad):
    """Soft drop shadow, drawn at a quarter size and scaled up.

    Blurring a small mask costs a sixteenth of blurring a panel-sized one, and at this
    softness nobody can tell the difference.
    """
    x0, y0, x1, y1 = box
    q = 4
    mw = max(8, (x1 - x0 + 2 * pad) // q)
    mh = max(8, (y1 - y0 + 2 * pad) // q)
    layer = Image.new('L', (mw, mh), 0)
    inset = max(1, pad // q)
    ImageDraw.Draw(layer).rounded_rectangle((inset, inset + inset // 2, mw - inset, mh - inset),
                                            radius=max(2, radius // q), fill=110)
    layer = layer.filter(ImageFilter.GaussianBlur(max(1, pad / (2 * q))))
    layer = layer.resize((mw * q, mh * q), Image.Resampling.BILINEAR)
    shade = Image.new('RGBA', layer.size, (0, 0, 0, 255))
    shade.putalpha(layer)
    canvas.alpha_composite(shade, (max(0, x0 - pad), max(0, y0 - pad)))


def glass(canvas, box, radius=28, *, tint=(255, 255, 255, 44), blur=18, border=86,
          shadow=44, highlight=54, fill=None, source=None):
    """Paste a frosted panel into ``canvas`` at ``box``.

    ``tint`` and the border alphas are what tune how "milky" the glass looks: the panel
    first blurs the backdrop underneath it, then blends a translucent white over that, so
    the photo's colour still shows through.
    """
    x0, y0, x1, y1 = (int(round(value)) for value in box)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(canvas.width, x1), min(canvas.height, y1)
    size = (x1 - x0, y1 - y0)
    if size[0] < 4 or size[1] < 4:
        return canvas
    mask = _mask(size, radius)
    if shadow:
        _shadow(canvas, (x0, y0, x1, y1), radius, shadow)
    if source is not None:
        inside = source.crop((x0, y0, x1, y1)).convert('RGBA')
    else:
        inside = canvas.crop((x0, y0, x1, y1)).filter(ImageFilter.GaussianBlur(blur)).convert('RGBA')
    # lift the frosted area a little so it reads as milkier than the photo behind it
    inside = Image.blend(inside, Image.new('RGBA', size, (255, 255, 255, 255)), .16)
    if fill is not None:
        inside = Image.blend(inside, Image.new('RGBA', size, fill), 0.55)
    inside = Image.alpha_composite(inside, Image.new('RGBA', size, tint))
    canvas.paste(inside, (x0, y0), mask)
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((x0, y0, x1 - 1, y1 - 1), radius=radius, outline=WHITE + (border,), width=2)
    # a brighter line just inside the top edge reads as light catching the bevel; it is
    # drawn as three pieces so it follows the rounded corners instead of spanning them
    r = radius
    y = y0 + 3
    if r >= 6 and x1 - x0 > 2 * r + 4:
        draw.line((x0 + r, y, x1 - r, y), fill=WHITE + (highlight,), width=2)
        draw.arc((x0 + 2, y0 + 2, x0 + 2 * r, y0 + 2 * r), 182, 268, fill=WHITE + (highlight,), width=2)
        draw.arc((x1 - 2 * r, y0 + 2, x1 - 2, y0 + 2 * r), 272, 358, fill=WHITE + (highlight,), width=2)
    elif x1 - x0 > 8:
        draw.line((x0 + 2, y, x1 - 2, y), fill=WHITE + (highlight,), width=2)
    return canvas


def pill(canvas, box, radius=None, *, tint=(255, 255, 255, 26), border=88, blur=12, accent=None, source=None):
    """A small glass pill, optionally washed with an accent colour (active buttons)."""
    radius = radius if radius is not None else (box[3] - box[1]) / 2
    glass(canvas, box, int(radius), tint=tint, border=border, blur=blur, shadow=0, highlight=70, source=source)
    if accent:
        layer = Image.new('RGBA', canvas.size, (0, 0, 0, 0))
        x0, y0, x1, y1 = (int(round(value)) for value in box)
        ImageDraw.Draw(layer).rounded_rectangle((x0, y0, x1, y1), radius=int(radius),
                                                fill=accent + (58,))
        canvas.alpha_composite(layer)
    return canvas


def sheet(canvas, box, radius=24, *, tint=(24, 19, 12, 120), border=112, highlight=84, shadow=0):
    """A translucent rounded panel drawn on a per-pixel-alpha canvas.

    Unlike :func:`glass` there is no photo to blur: the panel keeps a low alpha so the
    desktop itself shows through the real window behind it, and only the border, the top
    highlight and the soft drop shadow describe the sheet.
    """
    x0, y0, x1, y1 = (int(round(value)) for value in box)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(canvas.width, x1), min(canvas.height, y1)
    size = (x1 - x0, y1 - y0)
    if size[0] < 4 or size[1] < 4:
        return canvas
    mask = _mask(size, radius)
    if shadow:
        _shadow(canvas, (x0, y0, x1, y1), radius, shadow)
    canvas.paste(Image.new('RGBA', size, tint), (x0, y0), mask)
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((x0, y0, x1 - 1, y1 - 1), radius=radius, outline=WHITE + (border,), width=2)
    r = radius
    y = y0 + 3
    if r >= 6 and x1 - x0 > 2 * r + 4:
        draw.line((x0 + r, y, x1 - r, y), fill=WHITE + (highlight,), width=2)
        draw.arc((x0 + 2, y0 + 2, x0 + 2 * r, y0 + 2 * r), 182, 268, fill=WHITE + (highlight,), width=2)
        draw.arc((x1 - 2 * r, y0 + 2, x1 - 2, y0 + 2 * r), 272, 358, fill=WHITE + (highlight,), width=2)
    elif x1 - x0 > 8:
        draw.line((x0 + 2, y, x1 - 2, y), fill=WHITE + (highlight,), width=2)
    return canvas


def text_shadow(draw, xy, text, font, fill, anchor='la', offset=2, alpha=120):
    draw.text((xy[0] + offset, xy[1] + offset), text, font=font, fill=(0, 0, 0, alpha), anchor=anchor)
    draw.text(xy, text, font=font, fill=fill, anchor=anchor)