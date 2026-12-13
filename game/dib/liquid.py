"""Liquid glass: the light, prism-edged material the toolbar and the result card are made of.

The look is the one Apple calls liquid glass: a milky sheet that lifts the background a little
instead of hiding it, a crisp white rim, a rainbow refraction hugging the rounded corners, a
soft white band of light along the top edge, and saturated gradient capsules for the actions
that matter. Everything is drawn with Pillow so the same functions serve the per-pixel-alpha
toolbar and the printed result poster.
"""
from __future__ import annotations

import math

from PIL import Image, ImageDraw, ImageFilter

WHITE = (255, 255, 255)
INK = (26, 30, 38)
INK_SOFT = (96, 106, 122)

# Warm to cool: the refraction ring reads as light bending round the edge.
SPECTRUM = ((255, 146, 128), (255, 198, 130), (186, 246, 196), (128, 208, 255),
            (168, 156, 255), (255, 150, 214), (255, 146, 128))

BLUE = ((56, 126, 255), (128, 182, 255))
VIOLET = ((150, 92, 255), (196, 150, 255))
CORAL = ((255, 96, 84), (255, 146, 110))
MINT = ((30, 190, 140), (118, 226, 190))


def _vertical(size, top, bottom):
    """A vertical two-colour ramp (RGBA in, RGBA out), scaled from one row."""
    ramp = Image.linear_gradient('L').resize((1, max(1, size[1])))
    upper = Image.new('RGBA', size, top)
    lower = Image.new('RGBA', size, bottom)
    return Image.composite(lower, upper, ramp.resize(size, Image.Resampling.BILINEAR))


def _spectrum(width, stops=SPECTRUM, phase=0.0):
    """A one-row RGB ramp that runs once through ``stops``, optionally shifted by ``phase``."""
    strip = Image.new('RGB', (width, 1))
    draw = ImageDraw.Draw(strip)
    count = len(stops) - 1
    for x in range(width):
        position = (x / max(1, width - 1) + phase) % 1.0 * count
        index = min(count - 1, int(position))
        blend = position - index
        left, right = stops[index], stops[index + 1]
        draw.point((x, 0), tuple(int(a + (b - a) * blend) for a, b in zip(left, right)))
    return strip


def _ring(size, box, radius, width, alpha, stops=SPECTRUM, blur=1.0, phase=0.0):
    """The prismatic haze that hugs the outline of a rounded rectangle."""
    mask = Image.new('L', size, 0)
    draw = ImageDraw.Draw(mask)
    x0, y0, x1, y1 = box
    draw.rounded_rectangle((x0, y0, x1, y1), radius=radius, outline=255, width=max(2, int(width)))
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    ramp = _spectrum(max(2, int(x1 - x0)), stops, phase).resize(
        (max(2, int(x1 - x0)), max(2, int(y1 - y0))), Image.Resampling.BILINEAR)
    layer = Image.new('RGBA', size, (0, 0, 0, 0))
    tinted = ramp.convert('RGBA')
    tinted.putalpha(mask.crop((int(x0), int(y0), int(x0) + tinted.width, int(y0) + tinted.height))
                    .point(lambda value: int(value * alpha / 255)))
    layer.alpha_composite(tinted, (int(x0), int(y0)))
    return layer


def _shadow(size, box, radius, strength, offset=6):
    mask = Image.new('L', size, 0)
    x0, y0, x1, y1 = box
    ImageDraw.Draw(mask).rounded_rectangle((x0, y0 + offset, x1, y1 + offset), radius=radius, fill=strength)
    mask = mask.filter(ImageFilter.GaussianBlur(max(2, radius * .35)))
    layer = Image.new('RGBA', size, (24, 32, 48, 0))
    layer.putalpha(mask)
    return layer


def sheet(canvas, box, radius=24, *, alpha=200, shadow=44, prism=132, rim=225, gloss=104,
          tint=(252, 253, 255), phase=0.0):
    """Paste one liquid-glass sheet: fill, refraction ring, white rim and top gloss."""
    x0, y0, x1, y1 = (int(round(value)) for value in box)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(canvas.width, x1), min(canvas.height, y1)
    if x1 - x0 < 6 or y1 - y0 < 6:
        return canvas
    if shadow:
        canvas.alpha_composite(_shadow(canvas.size, (x0, y0, x1, y1), radius, shadow))
    if prism:
        # A wide sheet can afford the full rainbow hug; a nub this small can't, so it gets a
        # single cool tint instead of a red smear squeezed round the corners.
        short = min(x1 - x0, y1 - y0)
        if short >= 60:
            band = max(2, min(6, int(short * .012)))
            canvas.alpha_composite(_ring(canvas.size, (x0, y0, x1, y1), radius, band,
                                         prism, blur=1.6 + band * .25, phase=phase))
        else:
            canvas.alpha_composite(_ring(canvas.size, (x0, y0, x1, y1), radius, 2,
                                         int(prism * .55), stops=((150, 172, 255), (208, 172, 255),
                                                                  (150, 172, 255)),
                                         blur=1.6, phase=phase))

    mask = Image.new('L', (x1 - x0, y1 - y0), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, x1 - x0 - 1, y1 - y0 - 1), radius=radius, fill=255)
    # milky fill: a vertical gradient from near-white to a faintly cool grey
    top = tuple(tint) + (alpha,)
    bottom = tuple(int(value * .92) for value in tint) + (max(0, alpha - 26),)
    body = _vertical((x1 - x0, y1 - y0), top, bottom)
    body.putalpha(Image.composite(body.getchannel('A'), Image.new('L', body.size, 0), mask))
    canvas.alpha_composite(body, (x0, y0))

    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((x0, y0, x1 - 1, y1 - 1), radius=radius, outline=WHITE + (rim,), width=2)
    # A hairline just outside the rim keeps the sheet readable on an almost-white backdrop.
    draw.rounded_rectangle((x0, y0, x1 - 1, y1 - 1), radius=radius, outline=(70, 84, 108, 46), width=1)
    if gloss and y1 - y0 > 18:
        # Light catching the top third: a soft vertical falloff, not a blurred blob.
        band = _vertical((x1 - x0, y1 - y0), WHITE + (gloss,), WHITE + (0,))
        mask = Image.new('L', (x1 - x0, y1 - y0), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, x1 - x0 - 1, y1 - y0 - 1), radius=radius, fill=255)
        band.putalpha(Image.composite(band.getchannel('A'), Image.new('L', band.size, 0), mask))
        fade = Image.new('L', band.size, 255)
        top = max(6, int((y1 - y0) * .46))
        ImageDraw.Draw(fade).rectangle((0, top, band.width, band.height), fill=0)
        band.putalpha(Image.composite(band.getchannel('A'), Image.new('L', band.size, 0),
                                      fade.filter(ImageFilter.GaussianBlur(max(2, top * .32)))))
        canvas.alpha_composite(band, (x0, y0))
    return canvas


def capsule(canvas, box, *, gradient=BLUE, rim=140, shadow=70, text=None, font=None, ink=WHITE,
            text_offset=0):
    """A saturated gradient capsule: the primary look of the coloured buttons."""
    x0, y0, x1, y1 = (int(round(value)) for value in box)
    radius = (y1 - y0) / 2
    if shadow:
        canvas.alpha_composite(_shadow(canvas.size, (x0, y0, x1, y1), radius, shadow, offset=3))
    layer = Image.new('RGBA', canvas.size, (0, 0, 0, 0))
    mask = Image.new('L', canvas.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((x0, y0, x1, y1), radius=radius, fill=255)
    ramp = _spectrum(max(2, x1 - x0), gradient).resize((x1 - x0, y1 - y0)).convert('RGBA')
    ramp.putalpha(255)
    layer.paste(ramp, (x0, y0), mask.crop((x0, y0, x1, y1)))
    canvas.alpha_composite(layer)

    gloss = Image.new('RGBA', canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(gloss).rounded_rectangle((x0 + 3, y0 + 2, x1 - 3, y0 + (y1 - y0) * .52), radius=radius,
                                            fill=WHITE + (86,))
    canvas.alpha_composite(gloss.filter(ImageFilter.GaussianBlur(max(2, radius * .45))))
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((x0, y0, x1 - 1, y1 - 1), radius=radius, outline=WHITE + (rim,), width=2)
    if text and font:
        draw.text(((x0 + x1) / 2, (y0 + y1) / 2 + text_offset), text, font=font, fill=ink, anchor='mm')
    return canvas


def label(draw, xy, text, font, fill=INK, anchor='la', shadow=0.0):
    """Dark label, optionally with a light halo so it survives a busy background."""
    if shadow:
        offset = max(1, int(shadow))
        draw.text((xy[0] + offset, xy[1] + offset), text, font=font, fill=WHITE + (170,), anchor=anchor)
    draw.text(xy, text, font=font, fill=fill if len(fill) == 4 else fill + (255,), anchor=anchor)


def halo(size, centre, radius, colour, strength=.5):
    """A soft coloured light, used to tint the background behind the glass."""
    mask = Image.new('L', (max(2, size[0] // 4), max(2, size[1] // 4)), 0)
    cx, cy, r = centre[0] // 4, centre[1] // 4, max(2, radius // 4)
    ImageDraw.Draw(mask).ellipse((cx - r, cy - r, cx + r, cy + r), fill=int(255 * strength))
    mask = mask.filter(ImageFilter.GaussianBlur(r * .6)).resize(size, Image.Resampling.BILINEAR)
    layer = Image.new('RGBA', size, tuple(colour) + (0,))
    layer.putalpha(mask)
    return layer


def backdrop(size, top=(236, 242, 252), bottom=(214, 226, 244)):
    """The pale studio background the light glass floats on."""
    return _vertical((max(1, size[0]), max(1, size[1])), tuple(top) + (255,), tuple(bottom) + (255,))


def swirl(size, colour=(255, 255, 255), turns=1.5, strength=40):
    """A faint sheen of light sweeping across the background."""
    layer = Image.new('RGBA', size, tuple(colour) + (0,))
    draw = ImageDraw.Draw(layer)
    width, height = size
    for index in range(26):
        offset = index / 25
        radius = int(width * (1.4 - .5 * offset))
        box = (width // 2 - radius, height // 2 - int(radius * .8), width // 2 + radius,
               height // 2 + int(radius * .8))
        draw.arc(box, start=int(200 + offset * 120), end=int(320 + offset * 120),
                 fill=tuple(colour) + (int(strength * math.sin(offset * math.pi)),), width=int(height * .05))
    return layer.filter(ImageFilter.GaussianBlur(max(2, size[0] // 60)))