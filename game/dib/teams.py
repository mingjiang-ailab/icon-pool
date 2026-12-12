"""The two AI rosters, the team choice, and the DIY faces for the cue and the 8.

A break always puts 15 object balls on the table: 7 balls of the selected roster
(动漫明星 / 体育大佬), 7 random desktop icons and the black 8. The roster icons
ship next to the program in ``assets/teams``; a player can replace the cue ball's
and the 8's face with any photo, which is masked into a circle and gets the
proper rim baked into the texture.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw

TEAM_KEYS = ('anime', 'sports')
TEAM_NAMES = {'anime': '动漫明星', 'sports': '体育大佬'}
RANDOM_TEAM = 'random'

# Names follow the folders the icons were authored in, so the ball labels read
# like the roster a player picked.
ROSTER = {
    'anime': ('奶龙', '线条小狗', '一二布布', '吉伊卡哇', '乌萨奇', 'Loopy', '黄油小熊'),
    'sports': ('乔丹', '科比', '詹姆斯', '库里', '杜兰特', '字母哥', '约基奇'),
}
FILES = {
    'anime': ('01.ico', '02.ico', '03.ico', '04.ico', '05.ico', '06.ico', '07.ico'),
    'sports': ('01.ico', '02.ico', '03.ico', '04.ico', '05.ico', '06.ico', '07.ico'),
}
TEAM_SIZE = 7
ICON_SIDE = 256
# Rack index of the black 8: the third row's middle ball in a 15-ball triangle.
EIGHT_SLOT = 4


def asset_directory():
    """Where the roster icons live, in the repo and inside the frozen bundle."""
    bundle = getattr(sys, '_MEIPASS', None)
    if bundle:
        path = Path(bundle) / 'assets' / 'teams'
        if path.is_dir():
            return path
    return Path(__file__).resolve().parent.parent / 'assets' / 'teams'


def data_directory():
    """Persistent per-user folder shared with the ranking settings."""
    root = Path.home() / 'AppData' / 'Roaming'
    import os
    root = Path(os.environ.get('APPDATA') or root)
    directory = root / 'DesktopIconBilliards'
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def read_team_choice(settings_path=None):
    """The roster picked in the break settings: 'random', 'anime' or 'sports'."""
    path = Path(settings_path) if settings_path else data_directory() / 'ui.json'
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        data = {}
    choice = data.get('team') if isinstance(data, dict) else None
    return choice if choice in TEAM_KEYS or choice == RANDOM_TEAM else RANDOM_TEAM


def pick_team(choice=None, rng=random):
    """Resolve 'random' into a concrete roster key."""
    choice = choice or read_team_choice()
    if choice in TEAM_KEYS:
        return choice
    return rng.choice(TEAM_KEYS)


def load_icon(path, side=ICON_SIDE):
    with Image.open(path) as source:
        if source.format == 'ICO':
            source.size = (side, side)
        image = source.convert('RGBA')
    return image.resize((side, side), Image.Resampling.LANCZOS)


def team_roster(key):
    """``[(name, image)]`` for one roster, in ball-number order."""
    directory = asset_directory() / key
    roster = []
    for name, filename in zip(ROSTER[key], FILES[key]):
        path = directory / filename
        if not path.exists():
            raise FileNotFoundError(f'缺少队伍图标：{path}')
        roster.append((name, load_icon(path)))
    return roster


def face_texture(crop, kind='cue', side=ICON_SIDE):
    """Bake a cropped photo into a ball face: circular mask plus the proper rim."""
    side = max(64, int(side))
    if kind == 'eight':
        base, rim = (20, 20, 22, 255), (238, 240, 242, 255)
    else:
        base, rim = (247, 250, 251, 255), (150, 170, 184, 255)
    ball = Image.new('RGBA', (side, side), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ball)
    draw.ellipse((0, 0, side - 1, side - 1), fill=base, outline=rim, width=max(2, side // 64))
    inset = round(side * .13)
    inner = side - inset * 2
    circle = Image.new('L', (inner, inner), 0)
    ImageDraw.Draw(circle).ellipse((0, 0, inner - 1, inner - 1), fill=255)
    face = crop.convert('RGBA').resize((inner, inner), Image.Resampling.LANCZOS)
    face.putalpha(circle)
    ball.alpha_composite(face, (inset, inset))
    if kind == 'eight':
        badge = max(18, round(side * .20))
        bx, by = (side - badge) // 2, round(side * .045)
        draw = ImageDraw.Draw(ball)
        draw.ellipse((bx, by, bx + badge, by + badge), fill=(248, 250, 251, 255))
        try:
            from PIL import ImageFont
            font = ImageFont.truetype('arialbd.ttf', round(badge * .72))
        except Exception:
            try:
                font = ImageFont.truetype(r'C:\Windows\Fonts\arialbd.ttf', round(badge * .72))
            except Exception:
                font = None
        draw.text((bx + badge / 2, by + badge / 2), '8', fill=(16, 16, 18, 255), anchor='mm', font=font)
    return ball.resize((256, 256), Image.Resampling.LANCZOS)


def photo_texture(path, kind='cue', side=ICON_SIDE):
    """Mask a photo into the ball and bake the rim, so the sphere shading keeps it.

    ``kind='cue'`` gives the white cue ball look, ``kind='eight'`` the black 8.
    """
    from .white_ball import crop_texture, read_source

    return face_texture(crop_texture(read_source(path)), kind, side)


def save_texture(path, texture):
    from .white_ball import save_texture as save

    save(path, texture)


def custom_texture_path(kind):
    name = 'white-ball.png' if kind == 'cue' else 'eight-ball.png'
    return data_directory() / name


def load_custom_texture(kind):
    path = custom_texture_path(kind)
    if not path.exists():
        return None
    try:
        with Image.open(path) as source:
            return source.convert('RGBA').resize((256, 256), Image.Resampling.LANCZOS)
    except OSError:
        return None