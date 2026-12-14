"""Drawing helpers for the table, the balls, the pockets and the cue.

Every function returns Pillow ``RGBA`` images that are blitted as per-pixel
alpha layered windows by the shell.
"""
import math

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageStat

_SHADE_MAPS = {}


def _shade_maps(side):
    """Multiply/add/alpha maps that turn any flat picture into a glassy sphere (cached)."""
    cached = _SHADE_MAPS.get(side)
    if cached:
        return cached
    work = 96
    light = (-.42, -.52, .742)
    norm = math.sqrt(sum(component * component for component in light))
    lx, ly, lz = (component / norm for component in light)
    multiply = Image.new('L', (work, work), 0)
    additive = Image.new('L', (work, work), 0)
    alpha = Image.new('L', (work, work), 0)
    multiply_pixels, additive_pixels, alpha_pixels = multiply.load(), additive.load(), alpha.load()
    center = (work - 1) / 2
    radius = work / 2
    for py in range(work):
        y = (py - center) / radius
        for px in range(work):
            x = (px - center) / radius
            r = math.hypot(x, y)
            if r > 1:
                continue  # outside the disc (the circle mask already zeroes it)
            z = math.sqrt(max(0., 1 - x * x - y * y))
            diffuse = max(0., x * lx + y * ly + z * lz)
            # Gentle body shading: enough to read as a sphere, no dark rim (glass).
            value = .40 + .76 * diffuse
            edge = max(0., (r - .78) / .22)
            value *= 1 - .28 * edge * edge
            specular = math.exp(-(((x + .36) ** 2 + (y + .43) ** 2)) / .022)
            # Light travelling through the rim: a bright, thin band that is strongest
            # at the lower right, plus a soft bounce at the upper left.
            band = math.exp(-((r - .90) ** 2) / .0011)
            channel = .55 + .45 * max(0., x * .55 + y * .70 + .25)
            glass = .46 * band * channel + .16 * band * max(0., -x - y)
            multiply_pixels[px, py] = max(0, min(255, round(255 * value)))
            additive_pixels[px, py] = max(0, min(255, round(255 * (.95 * specular + glass))))
            # The outer 10% fades to translucent, so the ball reads as glass instead of
            # a hard-edged sticker; the silhouette itself stays perfectly round.
            fade = 0. if r <= .90 else min(1., (r - .90) / .10) ** 1.25
            alpha_pixels[px, py] = max(0, min(255, round(255 * (1 - .40 * fade))))
    multiply = multiply.resize((side, side), Image.Resampling.BICUBIC)
    additive = additive.resize((side, side), Image.Resampling.BICUBIC)
    alpha = alpha.resize((side, side), Image.Resampling.BICUBIC)
    maps = (Image.merge('RGB', (multiply, multiply, multiply)),
            Image.merge('RGB', (additive, additive, additive)),
            alpha)
    _SHADE_MAPS[side] = maps
    return maps


def sphere_shade(image, side=None):
    """Wrap a picture into a glassy billiard ball.

    Everything that ends up on the cloth goes through here: the roster balls, the
    desktop-icon balls and the DIY faces of the cue and the black 8. The silhouette
    is a clean circle with no drawn outline: the rim is a translucent glass band lit
    by refracted light, so a black 8 stays black glass rather than a black ring.
    """
    source = image.convert('RGBA')
    side = int(side or max(24, min(256, max(source.size))))
    side = max(24, min(512, side))
    square = Image.new('RGBA', (side, side), (0, 0, 0, 0))
    scale = 3
    mask = Image.new('L', (side * scale, side * scale), 0)
    ImageDraw.Draw(mask).ellipse((1, 1, side * scale - 2, side * scale - 2), fill=255)
    circle = mask.resize((side, side), Image.Resampling.LANCZOS)
    picture = source.resize((side, side), Image.Resampling.LANCZOS)
    # Icons ship with transparent margins: back them with their own average colour so
    # the sphere stays solid instead of showing black holes around the logo.
    if picture.getchannel('A').getextrema()[0] < 250:
        opaque = picture.getchannel('A').point(lambda value: 255 if value > 160 else 0)
        statistic = ImageStat.Stat(picture.convert('RGB'), opaque)
        back = tuple(max(18, min(238, round(channel))) for channel in statistic.mean)
        solid = Image.new('RGBA', (side, side), (*back, 255))
        solid.alpha_composite(picture)
        picture = solid
    square.alpha_composite(picture, ((side - picture.width) // 2, (side - picture.height) // 2))
    multiply, additive, glass_alpha = _shade_maps(side)
    body = ImageChops.multiply(square.convert('RGB'), multiply)
    body = ImageChops.add(body, additive)
    ball = body.convert('RGBA')
    ball.putalpha(ImageChops.multiply(circle, glass_alpha))
    return ball


def _credit_font(size):
    try:
        return ImageFont.truetype('C:/Windows/Fonts/msyh.ttc', size)
    except OSError:
        return ImageFont.load_default(size)


def round_actions_layout(table):
    """Button drawing and hit testing share the same desktop-client rectangles."""
    size = max(12, min(22, round(table.height / 40)))
    width, height, gap = size * 8, size * 3, size
    left, top, right, bottom = table.bounds
    x = round((left + right - width * 2 - gap) / 2)
    y = round((top + bottom - height) / 2)
    return size, (
        ('again', '再来一局', (x, y, x + width, y + height)),
        ('quit', '退出游戏', (x + width + gap, y, x + width * 2 + gap, y + height)),
    )


def round_actions_art(table, hovered=None, pressed=None, note=''):
    """The two end-of-round buttons, with the round's valid ranking printed under them.

    ``note`` is the effective global ranking of the round (or why it was not ranked):
    it is drawn between the buttons and the bottom rail, so the desktop end screen
    answers "how did I do" even before the share card opens.
    """
    size, rows = round_actions_layout(table)
    font = _credit_font(size)
    left, top, right, bottom = table.bounds
    note_font = None
    note_box = None
    if note:
        measure = ImageDraw.Draw(Image.new('RGBA', (1, 1)))
        span = rows[-1][2][2] - rows[0][2][0]
        for candidate in range(size, 9, -1):
            font_try = _credit_font(candidate)
            box = measure.textbbox((0, 0), note, font=font_try, anchor='mm', stroke_width=1)
            if box[2] - box[0] <= span:
                note_font = font_try
                break
        if note_font is not None:
            box = measure.textbbox((0, 0), note, font=note_font, anchor='mm', stroke_width=1)
            width, height = box[2] - box[0], box[3] - box[1]
            cx = round((rows[0][2][0] + rows[-1][2][2]) / 2)
            ny = rows[0][2][3] + size + max(4, size // 2)
            if ny + height / 2 < bottom - size:
                note_box = (cx - width / 2 - 6, ny - height / 2 - 4,
                            cx + width / 2 + 6, ny + height / 2 + 4)
    x0 = min([row[2][0] for row in rows] + ([round(note_box[0])] if note_box else []))
    y0 = min([row[2][1] for row in rows] + ([round(note_box[1])] if note_box else []))
    x1 = max([row[2][2] for row in rows] + ([round(note_box[2])] if note_box else []))
    y1 = max([row[2][3] for row in rows] + ([round(note_box[3])] if note_box else []))
    ox, oy = x0, y0
    frame = Image.new('RGBA', (x1 - x0, y1 - y0))
    draw = ImageDraw.Draw(frame)
    for action, text, (box_left, box_top, box_right, box_bottom) in rows:
        if action == 'again':
            fill = (105, 221, 179) if hovered != action else (134, 239, 199)
            color = (12, 39, 31)
        else:
            fill = (25, 49, 43) if hovered != action else (40, 71, 62)
            color = (231, 248, 240)
        if pressed == action:
            fill = tuple(round(channel * .85) for channel in fill)
        draw.rounded_rectangle((box_left - ox, box_top - oy, box_right - ox - 1, box_bottom - oy - 1),
                               radius=size // 2, fill=(*fill, 248), outline=(107, 165, 143, 230))
        draw.text(((box_left + box_right) / 2 - ox, (box_top + box_bottom) / 2 - oy), text,
                  font=font, anchor='mm', fill=color)
    if note_box is not None:
        draw.text(((note_box[0] + note_box[2]) / 2 - ox, (note_box[1] + note_box[3]) / 2 - oy), note,
                  font=note_font, anchor='mm', fill=(246, 251, 248, 235),
                  stroke_width=2, stroke_fill=(6, 26, 22, 150))
    return frame, ox, oy


def credit_layout(table, credit):
    """Share the text positions and hit rectangles in desktop coordinates."""
    left, top, right, bottom = table.bounds
    font = _credit_font(round(max(11, table.height / 66)))
    margin = table.work_area[3] - bottom if table.desktop else 0
    lines = credit.splitlines()
    cx = left + table.width * .75
    cy = bottom + max(14, margin * .46)
    draw = ImageDraw.Draw(Image.new('RGBA', (1, 1)))
    boxes = [draw.textbbox((0, 0), line, font=font, anchor='mm', stroke_width=1) for line in lines]
    heights = [box[3] - box[1] + 6 for box in boxes]
    total = sum(heights) + 2 * (len(lines) - 1)
    cursor = bottom + (margin - total) / 2
    rows = []
    for index, line in enumerate(lines):
        y = cy if len(lines) == 1 else cursor + 3 - boxes[index][1]
        rect = draw.textbbox((cx, y), line, font=font, anchor='mm', stroke_width=1)
        rows.append((line, cx, y, (rect[0] - 3, rect[1] - 3, rect[2] + 3, rect[3] + 3)))
        cursor += heights[index] + 2
    return font, rows


def table_art(table, wallpaper=None, credit=None, pockets=True):
    """Draw the table frame and pockets; returns ``(frame, origin_x, origin_y)``.

    ``credit`` is a short source line drawn faintly in the margin below the table, between two
    pockets, so recordings of the game keep their origin.
    """
    left, top, right, bottom = table.bounds
    width = right - left
    height = bottom - top
    pad = math.ceil(table.pocket_radius) + 5
    origin_x, origin_y = left - pad, top - pad
    minimal = table.desktop and table.manual
    if table.desktop:
        origin_x, origin_y, outer_right, outer_bottom = table.work_area
        frame = Image.new('RGBA', (outer_right - origin_x, outer_bottom - origin_y),
                          (8, 26, 25, 40 if minimal else 57))
    else:
        frame = Image.new('RGBA', (width + 2 * pad + 1, height + 2 * pad + 1))
    draw = ImageDraw.Draw(frame)
    rail = max(9, min(22, pad // 2))
    x0 = left - origin_x
    y0 = top - origin_y
    if not minimal:
        draw.rounded_rectangle((x0 - rail, y0 - rail, x0 + width + rail, y0 + height + rail), radius=rail * 2,
                               fill=(75, 51, 38, 178 if table.desktop else 238),
                               outline=(202, 149, 91, 200 if table.desktop else 244), width=3)
    felt = (0, 0, 0, 0) if table.desktop else (14, 82, 63, 156)
    if wallpaper is not None:
        blur = wallpaper.filter(ImageFilter.GaussianBlur(radius=max(10, height / 55)))
        frame.paste(blur.crop((x0, y0, x0 + width + 1, y0 + height + 1)), (x0, y0))
        felt = None
    draw.rectangle((x0, y0, x0 + width, y0 + height), fill=felt,
                   outline=(105, 221, 179, 184) if minimal else (61, 155, 120, 168 if table.desktop else 238),
                   width=3 if minimal else 5)
    # Leave the pocket openings clear so the rail never crosses a basket's mouth.
    for px, py in table.pockets:
        x, y, r = px - origin_x, py - origin_y, table.pocket_radius
        draw.ellipse((x - r, y - r, x + r, y + r), fill=(0, 0, 0, 0))
    if pockets:
        r = round(table.pocket_radius)
        for px, py in table.pockets:
            x, y = px - origin_x, py - origin_y
            draw.ellipse((x - r, y - r, x + r, y + r),
                         fill=(11, 22, 21, 100 if minimal else 248),
                         outline=(105, 221, 179, 105) if minimal else (153, 116, 77, 255),
                         width=2 if minimal else 3)
            inset = r * .23
            draw.ellipse((x - r + inset, y - r + inset, x + r - inset, y + r - inset),
                         fill=(4, 10, 11, 120 if minimal else 255))
    if credit:
        font, rows = credit_layout(table, credit)
        for line, cx, cy, _ in rows:
            draw.text((cx - origin_x, cy - origin_y), line, font=font, anchor='mm',
                      fill=(255, 255, 255, 140), stroke_width=1, stroke_fill=(0, 0, 0, 90))
    return frame, origin_x, origin_y


def pocket_art(table, source):
    """Place the native Shell recycle-bin artwork at the six pocket centres."""
    pad = max(math.ceil(table.pocket_radius), math.ceil(max(source.size) / 2)) + 5
    left, top, right, bottom = table.bounds
    ox, oy = left - pad, top - pad
    frame = Image.new('RGBA', (right - left + 2 * pad + 1, bottom - top + 2 * pad + 1))
    bounds = source.getchannel('A').getbbox()
    if not bounds:
        raise RuntimeError('Windows 返回了空的回收站图标')
    # Keep the Shell image's native desktop size and transparent margins.
    icon = source
    for px, py in table.pockets:
        frame.alpha_composite(icon, (round(px - ox - icon.width / 2),
                                     round(py - oy - icon.height / 2)))
    return frame, ox, oy



def charge_art(percent, font, falling=False):
    """Compact power meter with a full track, percentage and cycle direction."""
    percent = max(0, min(100, percent))
    pad = max(4, font.size // 2)
    width, height = font.size * 10, font.size * 3
    frame = Image.new('RGBA', (width, height))
    draw = ImageDraw.Draw(frame)
    draw.rounded_rectangle((0, 0, width - 1, height - 1), radius=pad,
                           fill=(13, 25, 23, 244), outline=(74, 105, 94, 220))
    label_y = pad + font.size // 2
    draw.text((pad, label_y), '力度', font=font, anchor='lm', fill=(222, 238, 231))
    draw.text((width - pad, label_y), f'{percent}%', font=font, anchor='rm', fill=(133, 242, 198))
    # A drawn chevron avoids depending on arrow glyphs in the selected font.
    cx, cy = width // 2, label_y
    direction = 1 if falling else -1
    span = max(2, font.size // 5)
    draw.line(((cx - span, cy - direction * span), (cx, cy + direction * span),
               (cx + span, cy - direction * span)), fill=(133, 242, 198), width=2)
    left, right = pad, width - pad - 1
    bottom = height - pad - 1
    top = bottom - pad + 1
    draw.rounded_rectangle((left, top, right, bottom), radius=pad // 2,
                           fill=(49, 76, 70), outline=(71, 99, 89))
    fill_width = round((right - left + 1) * percent / 100)
    if fill_width:
        draw.rounded_rectangle((left, top, left + fill_width - 1, bottom),
                               radius=min(pad, fill_width) // 2, fill=(111, 239, 185))
    return frame


# Bright strokes with a dark casing on dark felt, deep strokes with a white casing on bright
# wallpapers. The casing keeps the dashes readable whatever the background does.
GUIDE_DARK = {'incoming': (240, 252, 247, 245), 'white': (150, 205, 255, 250), 'target': (108, 245, 183, 250),
              'casing': (4, 14, 13, 190)}
GUIDE_LIGHT = {'incoming': (26, 42, 48, 245), 'white': (10, 70, 168, 250), 'target': (0, 118, 68, 250),
               'casing': (255, 255, 255, 215)}
BRIGHT_BACKGROUND = 150
GUIDE_SCALE = 2
DASH, GAP = 12, 8


def guide_palette(luma, start, end):
    """Pick the light or dark palette from the wallpaper brightness along one guide line."""
    if luma is None:
        return GUIDE_DARK
    samples = [luma(start[0] + (end[0] - start[0]) * t / 4, start[1] + (end[1] - start[1]) * t / 4)
               for t in range(5)]
    samples = [value for value in samples if value is not None]
    if samples and sum(samples) / len(samples) > BRIGHT_BACKGROUND:
        return GUIDE_LIGHT
    return GUIDE_DARK


def guide_art(lines, circles=(), luma=None):
    """Draw the aiming preview; returns ``(frame, origin_x, origin_y)``.

    ``lines`` are ``(role, start, end)`` dashed paths. ``circles`` are ``(role, centre, radius)``
    collision circles, drawn faintly: ``ghost`` is the cue ball at the moment of contact and
    ``target`` the ball it will hit. ``luma(x, y)`` returns the wallpaper brightness (0-255)
    under a point, or ``None``, and selects a palette that contrasts with it.
    """
    xs = [point[0] for _, start, end in lines for point in (start, end)]
    ys = [point[1] for _, start, end in lines for point in (start, end)]
    for _, (cx, cy), radius in circles:
        xs += [cx - radius, cx + radius]
        ys += [cy - radius, cy + radius]
    pad = 9
    left, top = min(xs) - pad, min(ys) - pad
    width = math.ceil((max(xs) - left + pad) / 64) * 64
    height = math.ceil((max(ys) - top + pad) / 64) * 64
    s = GUIDE_SCALE  # draw enlarged and shrink back: Pillow lines have no anti-aliasing
    frame = Image.new('RGBA', (width * s, height * s))
    draw = ImageDraw.Draw(frame)
    for role, (cx, cy), radius in circles:
        palette = guide_palette(luma, (cx, cy), (cx, cy))
        box = ((cx - left - radius) * s, (cy - top - radius) * s, (cx - left + radius) * s, (cy - top + radius) * s)
        core = palette['white' if role == 'ghost' else 'target']
        if role == 'target':
            draw.ellipse(box, fill=core[:3] + (26,))
        draw.ellipse(box, outline=palette['casing'][:3] + (110,), width=round(4.5 * s))
        draw.ellipse(box, outline=core[:3] + (150 if role == 'ghost' else 125,), width=round(1.8 * s))
    strokes = []
    for role, start, end in lines:
        length = math.dist(start, end)
        if length < 1:
            continue
        palette = guide_palette(luma, start, end)
        x, y = (start[0] - left) * s, (start[1] - top) * s
        dx, dy = (end[0] - start[0]) / length, (end[1] - start[1]) / length
        usable = max(0., length - 5)
        dashes = []
        offset = 0.
        while offset < max(1., usable):
            stop = min(usable, offset + DASH)
            dashes.append(((x + dx * offset * s, y + dy * offset * s), (x + dx * stop * s, y + dy * stop * s)))
            offset += DASH + GAP
        strokes.append((palette, palette[role], dashes, ((end[0] - left) * s, (end[1] - top) * s)))
    # Casings first, then the strokes, so crossing lines never cover each other's outline.
    for palette, _, dashes, _ in strokes:
        for a, b in dashes:
            draw.line((a, b), fill=palette['casing'], width=round(5.5 * s))
    for palette, color, dashes, tip in strokes:
        for a, b in dashes:
            draw.line((a, b), fill=color, width=round(2.6 * s))
        r = 5 * s
        draw.ellipse((tip[0] - r - s, tip[1] - r - s, tip[0] + r + s, tip[1] + r + s),
                     outline=palette['casing'], width=round(2 * s))
        draw.ellipse((tip[0] - r, tip[1] - r, tip[0] + r, tip[1] + r), outline=color, width=round(2.2 * s))
    return frame.reduce(s), left, top


def white_art(radius, shaded=False, texture=None):
    """Draw the cue ball as a glass sphere, optionally with a DIY photo face."""
    side = max(3, math.ceil(radius * 2) + 4)
    if texture is not None:
        return sphere_shade(texture, side)
    face = Image.new('RGBA', (side, side), (246, 249, 250, 255))
    return sphere_shade(face, side)


def eight_art(radius, texture=None):
    """Draw the black 8 as black glass: no drawn ring, only the glass rim light."""
    side = max(3, math.ceil(radius * 2) + 4)
    if texture is not None:
        return sphere_shade(texture, side)
    face = Image.new('RGBA', (side, side), (23, 23, 26, 255))
    draw = ImageDraw.Draw(face)
    badge = max(6, round(side * .40))
    bx, by = (side - badge) // 2, (side - badge) // 2
    draw.ellipse((bx, by, bx + badge, by + badge), fill=(246, 248, 250, 255))
    font = None
    try:
        font = ImageFont.truetype('arialbd.ttf', max(6, round(badge * .74)))
    except Exception:
        font = None
    draw.text((bx + badge / 2, by + badge / 2 + badge * .03), '8', fill=(18, 18, 20, 255),
              anchor='mm', font=font)
    return sphere_shade(face, side)


def pocket_particles(frame, index, fade):
    """Draw the ripple and the few sparks that accompany an icon sinking into a pocket."""
    frame = frame.copy()
    draw = ImageDraw.Draw(frame)
    center = frame.width / 2
    glow = math.sin(math.pi * fade) ** .65  # 0 at both ends, strongest mid-way
    radius = 10 + fade * 32
    draw.ellipse((center - radius, center - radius, center + radius, center + radius),
                 outline=(173, 255, 221, round(150 * glow)), width=2)
    for i in range(6):
        angle = i * math.tau / 6 + index * .61
        distance = fade * (12 + i % 3 * 7)
        x = center + math.cos(angle) * distance
        y = center + math.sin(angle) * distance
        size = max(.7, (1 - fade) * (2 + i % 2))
        draw.ellipse((x - size, y - size, x + size, y + size), fill=(173, 255, 221, round(210 * glow)))
    return frame


def cue_art(cue, thickness=1):
    """Draw a cue from ``(tip, tail)``; returns ``(frame, offset_x, offset_y)``."""
    tip, tail = cue
    side = math.ceil(math.dist(tip, tail)) + 18
    x = round((tip[0] + tail[0] - side) / 2)
    y = round((tip[1] + tail[1] - side) / 2)
    start = (tail[0] - x, tail[1] - y)
    end = (tip[0] - x, tip[1] - y)
    grip = (start[0] + (end[0] - start[0]) * .37, start[1] + (end[1] - start[1]) * .37)
    frame = Image.new('RGBA', (side, side))
    draw = ImageDraw.Draw(frame)
    draw.line((start, end), fill=(60, 37, 22, 220), width=round(7 * thickness))
    draw.line((start, end), fill=(239, 193, 126, 255), width=round(4 * thickness))
    draw.line((start, grip), fill=(127, 79, 48, 255), width=round(5 * thickness))
    r = 2 * thickness
    draw.ellipse((end[0] - r, end[1] - r, end[0] + r, end[1] + r), fill=(126, 207, 228, 255))
    return frame, x, y
