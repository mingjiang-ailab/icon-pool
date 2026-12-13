"""Interactive presentation for the result card: tilt, spotlight, dispersion, aurora.

The card itself is a still image; this module makes the *window* around it feel physical.
Every helper takes and returns a Pillow image so the result window can compose a frame in
one pass and hand it to one canvas item: no widget ever animates on its own.
"""
from __future__ import annotations

import math
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter

WHITE = (255, 255, 255)


# -- geometry ------------------------------------------------------------------------------
def _solve(matrix, vector):
    """Gaussian elimination for a small dense system (8x8 here)."""
    size = len(vector)
    rows = [list(row) + [vector[index]] for index, row in enumerate(matrix)]
    for column in range(size):
        pivot = max(range(column, size), key=lambda row: abs(rows[row][column]))
        if abs(rows[pivot][column]) < 1e-12:
            raise ValueError('singular perspective system')
        rows[column], rows[pivot] = rows[pivot], rows[column]
        lead = rows[column][column]
        rows[column] = [value / lead for value in rows[column]]
        for row in range(size):
            if row != column and rows[row][column]:
                factor = rows[row][column]
                rows[row] = [value - factor * other for value, other in zip(rows[row], rows[column])]
    return [rows[index][size] for index in range(size)]


def perspective_coeffs(source, target):
    """Pillow's eight coefficients mapping four ``source`` points onto four ``target`` points."""
    matrix, vector = [], []
    for (sx, sy), (tx, ty) in zip(source, target):
        matrix.append([sx, sy, 1, 0, 0, 0, -sx * tx, -sy * tx])
        vector.append(tx)
        matrix.append([0, 0, 0, sx, sy, 1, -sx * ty, -sy * ty])
        vector.append(ty)
    return _solve(matrix, vector)


def tilt(image, dx, dy, zoom=1.0):
    """Warp ``image`` as if the card pivoted under the cursor.

    ``dx``/``dy`` are normalised (-1..1) cursor offsets from the centre; the near corner
    grows while the far one shrinks, which is what makes a flat picture read as a plane.
    """
    width, height = image.size
    amp = min(width, height) * .035
    left, right = dx * amp, -dx * amp * .75
    top, bottom = dy * amp, -dy * amp * .75
    target = ((left, top), (width - right, top * .8), (width + right, height - bottom * .8),
              (left, height - bottom))
    target = tuple((min(max(0, x), width), min(max(0, y), height)) for x, y in target)
    source = ((0, 0), (width, 0), (width, height), (0, height))
    corners = perspective_coeffs(source, target)
    warped = image.convert('RGBA').transform((width, height), Image.Transform.PERSPECTIVE, corners,
                                             Image.Resampling.BICUBIC)
    if abs(zoom - 1) > .001:
        warped = warped.resize((max(1, int(width * zoom)), max(1, int(height * zoom))),
                               Image.Resampling.BICUBIC)
    return warped


def disperse(image, amount, ring=26, band=26):
    """Split the colour channels apart, but only along the rim.

    A prism edge is a fringe, not a broken screen: the shifted channels are masked to a
    band hugging the rounded border so the middle of the card stays perfectly readable.
    """
    if amount < .8:
        return image
    shift = max(1, int(round(amount)))
    red, green, blue, alpha = image.convert('RGBA').split()
    shifted = Image.merge('RGBA', (ImageChops.offset(red, shift, 0), green,
                                   ImageChops.offset(blue, -shift, 0), alpha))
    mask = Image.new('L', image.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((1, 1, image.size[0] - 2, image.size[1] - 2),
                                           radius=ring, outline=255, width=band)
    mask = mask.filter(ImageFilter.GaussianBlur(band / 2))
    return Image.composite(shifted, image.convert('RGBA'), mask)


# -- light ---------------------------------------------------------------------------------
def spotlight(size, centre, radius, colour=(255, 244, 220), strength=.55):
    """A soft pool of light, drawn small and scaled up so it stays cheap."""
    small = (max(8, size[0] // 5), max(8, size[1] // 5))
    layer = Image.new('RGB', small, (0, 0, 0))
    draw = ImageDraw.Draw(layer)
    cx, cy = centre[0] / 5, centre[1] / 5
    r = max(4, radius / 5)
    steps = 26
    for index in range(steps, 0, -1):
        t = index / steps
        width = r * t
        value = int(255 * strength * (1 - t) ** 2)
        draw.ellipse((cx - width, cy - width, cx + width, cy + width),
                     fill=tuple(int(channel * value / 255) for channel in colour))
    return layer.filter(ImageFilter.GaussianBlur(max(1, r / 6))).resize(size, Image.Resampling.BILINEAR)


def screen(image, light):
    """Additive-ish blend that keeps highlights from clipping to flat white."""
    return ImageChops.screen(image.convert('RGB'), light).convert('RGBA')


AURORA_COLOURS = ((96, 255, 205), (120, 160, 255), (255, 150, 200), (120, 255, 190))


def aurora(size, phase):
    """Slow drifting colour clouds: the window's atmosphere behind the glass."""
    small = (max(16, size[0] // 8), max(16, size[1] // 8))
    layer = Image.new('RGB', small, (3, 14, 12))
    draw = ImageDraw.Draw(layer)
    w, h = small
    for index, colour in enumerate(AURORA_COLOURS):
        angle = phase + index * math.tau / len(AURORA_COLOURS)
        cx = w * (.5 + .42 * math.cos(angle))
        cy = h * (.5 + .38 * math.sin(angle * 1.3 + index))
        radius = min(w, h) * (.55 + .12 * math.sin(phase * 2 + index))
        for step in range(16, 0, -1):
            t = step / 16
            value = int(52 * (1 - t) ** 2)
            span = radius * t
            draw.ellipse((cx - span, cy - span * 1.25, cx + span, cy + span * 1.25),
                         fill=tuple(int(channel * value / 120) for channel in colour))
    blur = max(2, min(w, h) // 8)
    return layer.filter(ImageFilter.GaussianBlur(blur)).resize(size, Image.Resampling.BILINEAR)


def gradient_ring(size, phase, radius=26, width=3, alpha=210):
    """A hue ramp bent around the card: the border that keeps moving."""
    small = Image.new('RGB', (64, 64))
    draw = ImageDraw.Draw(small)
    for y in range(64):
        for x in range(64):
            hue = (x + y) / 128 + phase
            draw.point((x, y), fill=_hue(hue))
    ramp = small.rotate(phase * 360, resample=Image.Resampling.BILINEAR).resize(size, Image.Resampling.BILINEAR)
    mask = Image.new('L', size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((1, 1, size[0] - 2, size[1] - 2), radius=radius,
                                           outline=int(alpha), width=width)
    layer = ramp.convert('RGBA')
    layer.putalpha(mask)
    return layer


def _hue(turn):
    """One HSV cycle with fixed saturation/value, as an RGB triple."""
    turn = turn % 1
    r, g, b = abs(turn * 6 - 3) - 1, 2 - abs(turn * 6 - 2), 2 - abs(turn * 6 - 4)
    return tuple(max(0, min(255, int((value * .55 + .45) * 255))) for value in (r, g, b))


def trail(size, points, colour=(150, 255, 226)):
    """A fading comet behind the cursor."""
    layer = Image.new('RGBA', size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    for index, (x, y, life) in enumerate(points):
        radius = 1.5 + 5 * life
        draw.ellipse((x - radius, y - radius, x + radius, y + radius),
                     fill=colour + (int(95 * life ** 1.8),))
    return layer.filter(ImageFilter.GaussianBlur(2.0))


def ripple(size, centre, progress, colour=(160, 255, 232)):
    """The ring that leaves a click behind."""
    layer = Image.new('RGBA', size, (0, 0, 0, 0))
    if progress >= 1:
        return layer
    radius = 12 + 120 * progress
    alpha = int(190 * (1 - progress) ** 1.5)
    ImageDraw.Draw(layer).ellipse((centre[0] - radius, centre[1] - radius, centre[0] + radius,
                                   centre[1] + radius), outline=colour + (alpha,), width=2)
    return layer


GLYPHS = '01<>[]{}/\\|=+*#0123456789ABCDEF'


def decode(text, progress, seed=0):
    """Reveal ``text`` from random glyphs; ``progress`` 0..1."""
    if progress >= 1:
        return text
    rng = random.Random(seed)
    keep = int(len(text) * progress)
    return text[:keep] + ''.join(rng.choice(GLYPHS) if character.strip() else character
                                 for character in text[keep:])