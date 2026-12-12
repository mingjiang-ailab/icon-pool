"""Sound effects for the desktop table.

Collisions, rails and pockets are synthesised from damped sine partials and
short noise bursts; the cue strike plays the recorded sample shipped in
``assets/shot-cue.wav`` (with a synthesised fallback). Every effect is written to
the runtime directory as a 16-bit mono WAV the first time it is needed and played
back through the Windows MCI waveaudio driver. A small alias pool keeps several
voices alive at once, so the clicks of a break shot mix instead of cutting each
other off.

Set ``DIB_SOUND=0`` in the environment to start muted; Ctrl+Alt+M toggles it.
"""
from __future__ import annotations

import array
import ctypes
import math
import os
import random
import struct
import sys
import time
import wave
from ctypes import wintypes
from pathlib import Path

from . import diag
from .paths import runtime_directory

SAMPLE_RATE = 44100
# Bump when a renderer or gain table changes so stale cache files are dropped.
SOUND_REVISION = 3
VOICE_POOL = 10
# Repeated clicks closer together than this read as one machine-gun burst.
BALL_GAP = .024
RAIL_GAP = .030
CUE_GAP = .050


def _env(seconds):
    return [0.0] * max(1, int(seconds * SAMPLE_RATE))


def _tone(buf, start, freq, amp, decay, seconds, glide=0.):
    """Add an exponentially decaying sine; ``glide`` bends the pitch by that ratio."""
    begin = int(start * SAMPLE_RATE)
    count = int(seconds * SAMPLE_RATE)
    phase = 0.0
    for index in range(count):
        target = begin + index
        if target >= len(buf):
            break
        if target < 0:
            continue
        t = index / SAMPLE_RATE
        bend = 1. + glide * min(1., t / max(seconds, 1e-6))
        phase += 2. * math.pi * freq * bend / SAMPLE_RATE
        buf[target] += amp * math.sin(phase) * math.exp(-t / decay)


def _noise(buf, start, amp, decay, seconds, seed, cutoff=None):
    """Add a decaying noise burst, optionally softened by a one-pole low pass."""
    begin = int(start * SAMPLE_RATE)
    count = int(seconds * SAMPLE_RATE)
    rnd = random.Random(seed)
    low = 0.
    for index in range(count):
        target = begin + index
        if target >= len(buf):
            break
        if target < 0:
            continue
        t = index / SAMPLE_RATE
        value = rnd.uniform(-1., 1.)
        if cutoff:
            low += (value - low) * min(1., 2. * math.pi * cutoff / SAMPLE_RATE)
            value = low
        buf[target] += amp * value * math.exp(-t / decay)


def _finish(buf, seconds, peak=.9, attack=.0012):
    """Trim to length, fade in the first millisecond and normalise to ``peak``."""
    size = max(1, int(seconds * SAMPLE_RATE))
    samples = buf[:size] + [0.] * max(0, size - len(buf))
    ramp = max(1, int(attack * SAMPLE_RATE))
    for index in range(min(ramp, len(samples))):
        samples[index] *= index / ramp
    loudest = max((abs(value) for value in samples), default=0.)
    if loudest < 1e-6:
        return [0] * size
    scale = peak / loudest
    return [int(max(-32767, min(32767, round(value * scale * 32767)))) for value in samples]


def _first_contact(pitch):
    """The cue ball meeting the rack: brighter, harder and shorter than a normal click."""
    buf = _env(.10)
    _tone(buf, 0., 3320. * pitch, .95, .0042, .034)
    _tone(buf, 0., 4640. * pitch, .70, .0036, .028)
    _tone(buf, 0., 6480. * pitch, .48, .0026, .020)
    _tone(buf, 0., 8240. * pitch, .26, .0018, .014)
    _tone(buf, 0., 990. * pitch, .28, .0075, .038)
    _noise(buf, 0., .46, .0011, .009, seed=57 + round(pitch * 100), cutoff=6000.)
    return _finish(buf, .10)


def _ball_click(pitch):
    buf = _env(.09)
    _tone(buf, 0., 2080. * pitch, 1., .0075, .06)
    _tone(buf, 0., 3270. * pitch, .60, .0055, .05)
    _tone(buf, 0., 5150. * pitch, .34, .0038, .035)
    _tone(buf, 0., 660. * pitch, .42, .011, .07)
    _tone(buf, 0., 128. * pitch, .16, .020, .08)
    _noise(buf, 0., .30, .0016, .012, seed=round(pitch * 1000))
    return _finish(buf, .09)


def _rail_hit(pitch):
    buf = _env(.16)
    _tone(buf, 0., 186. * pitch, .95, .040, .15)
    _tone(buf, 0., 338. * pitch, .52, .030, .12)
    _tone(buf, 0., 612. * pitch, .22, .018, .07)
    _noise(buf, 0., .18, .006, .05, seed=7 + round(pitch * 100), cutoff=1300.)
    return _finish(buf, .16)


_RECORDED = {}


def _asset_path(name):
    """Locate a shipped WAV both from source and inside a frozen bundle."""
    roots = []
    bundle = getattr(sys, '_MEIPASS', '')
    if bundle:
        roots.append(Path(bundle) / 'assets')
    roots.append(Path(__file__).resolve().parents[1] / 'assets')
    for root in roots:
        candidate = root / name
        if candidate.is_file():
            return candidate
    return None


def _resample(samples, rate):
    """Linear resampling to SAMPLE_RATE; the shipped assets already match it."""
    if not samples:
        return []
    count = max(1, int(len(samples) * SAMPLE_RATE / rate))
    step = rate / SAMPLE_RATE
    last = len(samples) - 1
    result = []
    for index in range(count):
        position = index * step
        left = int(position)
        fraction = position - left
        value = samples[min(left, last)]
        if left < last:
            value += (samples[left + 1] - value) * fraction
        result.append(int(value))
    return result


def _recorded(name):
    """Load a recorded 16-bit mono WAV asset once, or None when unavailable."""
    if name in _RECORDED:
        return _RECORDED[name]
    path = _asset_path(name)
    samples = None
    if path is not None:
        try:
            with wave.open(str(path), 'rb') as handle:
                if handle.getnchannels() == 1 and handle.getsampwidth() == 2:
                    rate = handle.getframerate()
                    pcm = array.array('h')
                    pcm.frombytes(handle.readframes(handle.getnframes()))
                    if sys.byteorder == 'big':
                        pcm.byteswap()
                    samples = list(pcm) if rate == SAMPLE_RATE else _resample(list(pcm), rate)
                else:
                    diag.log(f'recorded sound {name} skipped: needs mono 16-bit WAV')
        except (OSError, wave.Error, EOFError) as exc:
            diag.log(f'recorded sound {name} unreadable: {exc}')
            samples = None
    _RECORDED[name] = samples
    return samples


def _cue_strike(pitch):
    """The cue tip meeting the cue ball.

    Played from the recorded sample in ``assets/shot-cue.wav`` when it is
    available (the release bundles it); the synthesised version below is only a
    fallback for a checkout that has no asset bundle.
    """
    recorded = _recorded('shot-cue.wav')
    if recorded is not None:
        return recorded
    buf = _env(.09)
    _tone(buf, 0., 1420. * pitch, .85, .008, .06)
    _tone(buf, 0., 2960. * pitch, .42, .005, .04)
    _tone(buf, 0., 470. * pitch, .48, .014, .07)
    _noise(buf, 0., .22, .0022, .016, seed=31 + round(pitch * 100), cutoff=2600.)
    return _finish(buf, .09, peak=.8)


def _pocket_drop(pitch):
    """Rim tock, the ball falling, then two rattles against the basket."""
    buf = _env(.5)
    _tone(buf, 0., 720. * pitch, .50, .012, .06)          # rim of the pocket
    _noise(buf, 0., .24, .002, .02, seed=3)
    _tone(buf, .012, 168. * pitch, .55, .075, .22, glide=-.42)  # the fall
    _noise(buf, .012, .10, .060, .18, seed=11, cutoff=700.)
    _tone(buf, .118, 2380. * pitch, .52, .007, .04)       # basket floor
    _tone(buf, .118, 880. * pitch, .40, .018, .09)
    _tone(buf, .118, 296. * pitch, .30, .040, .13)
    _noise(buf, .118, .18, .004, .03, seed=17)
    _tone(buf, .196, 1500. * pitch, .30, .010, .05)       # rattle
    _tone(buf, .196, 480. * pitch, .18, .020, .07)
    _tone(buf, .268, 1260. * pitch, .17, .008, .04)
    return _finish(buf, .46, peak=.92)


# kind -> (level count, pitch variants, renderer, duration used by the voice pool)
_KINDS = {
    'ball': (5, (0.94, 1.0, 1.07), _ball_click, .09),
    'first': (4, (0.99, 1.05), _first_contact, .10),
    'rail': (3, (0.97, 1.05), _rail_hit, .16),
    'cue': (3, (1.0,), _cue_strike, .17),
    'pocket': (1, (0.96, 1.03), _pocket_drop, .46),
}
# Perceptual amplitude of each level: a soft tap is barely audible, a break is loud.
_LEVEL_GAIN = {5: (0.20, 0.38, 0.55, 0.74, 0.95),
               4: (0.34, 0.55, 0.76, 0.98),
               3: (0.32, 0.58, 0.90),
               1: (0.95,)}


def _wav_bytes(samples):
    pcm = array.array('h', samples)
    if sys.byteorder == 'big':
        pcm.byteswap()
    data = pcm.tobytes()
    header = (b'RIFF' + struct.pack('<I', 36 + len(data)) + b'WAVEfmt '
              + struct.pack('<IHHIIHH', 16, 1, 1, SAMPLE_RATE, SAMPLE_RATE * 2, 2, 16)
              + b'data' + struct.pack('<I', len(data)))
    return header + data


class Sounds:
    """Owns the rendered samples, the MCI voice pool and the throttling rules."""

    def __init__(self):
        setting = os.environ.get('DIB_SOUND', '').strip().lower()
        self.enabled = setting not in ('0', 'off', 'false', 'no', 'mute')
        self._samples = {}
        self._voices = []
        self._device_failed = False
        self._last = {'ball': 0., 'first': 0., 'rail': 0., 'cue': 0., 'pocket': 0.}
        self._winmm = None
        if sys.platform == 'win32':
            try:
                self._winmm = ctypes.windll.winmm
            except OSError:
                self._winmm = None
        if self._winmm is not None:
            try:
                self._winmm.mciSendStringW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR,
                                                       wintypes.UINT, wintypes.HANDLE]
                self._winmm.mciSendStringW.restype = wintypes.DWORD
            except AttributeError:
                self._winmm = None

    # -- public -----------------------------------------------------------
    def play(self, events):
        """Consume ``[(kind, strength), ...]`` from the physics step."""
        if not self.enabled or not events:
            return
        strongest = {}
        pockets = []
        for kind, strength in events:
            if kind == 'pocket':
                pockets.append(strength)
                continue
            best = strongest.get(kind)
            if best is None or strength > best:
                strongest[kind] = strength
        now = time.perf_counter()
        for kind in ('cue', 'first', 'ball', 'rail'):
            if kind in strongest and now - self._last[kind] >= self._gap(kind):
                self._last[kind] = now
                self._emit(kind, strongest[kind])
        for _ in pockets[:2]:
            self._last['pocket'] = now
            self._emit('pocket', 1.)

    def toggle(self):
        self.enabled = not self.enabled
        diag.log(f'sound {"on" if self.enabled else "off"}')
        return self.enabled

    def close(self):
        for voice in self._voices:
            if voice['key'] is not None:
                self._call(f'close {voice["alias"]}')
        self._voices = []

    # -- internals --------------------------------------------------------
    @staticmethod
    def _gap(kind):
        return {'ball': BALL_GAP, 'first': .06, 'rail': RAIL_GAP, 'cue': CUE_GAP, 'pocket': .02}.get(kind, BALL_GAP)

    def _emit(self, kind, strength):
        levels, variants, renderer, seconds = _KINDS[kind]
        strength = max(0., min(1., strength))
        level = round(strength * (levels - 1))
        key = f'{kind}{level}-{random.randrange(len(variants))}'
        path = self._path(key, kind, level, variants, renderer)
        if path is None:
            return
        self._play(key, path, seconds)

    def _path(self, key, kind, level, variants, renderer):
        if key in self._samples:
            return self._samples[key]
        pitch = variants[int(key.rsplit('-', 1)[1])]
        gain = _LEVEL_GAIN[_KINDS[kind][0]][level]
        try:
            samples = renderer(pitch)
            # The renderer normalises to 0.9 peak; the level gain scales it and the
            # clamp keeps a hot level (or an unusual sound card) from overflowing.
            samples = [max(-32767, min(32767, int(value * gain))) for value in samples]
            data = _wav_bytes(samples)
        except (ValueError, OverflowError) as exc:
            diag.log(f'sound render failed: {kind} {level}: {exc}')
            return None
        try:
            folder = runtime_directory() / 'sounds'
            folder.mkdir(exist_ok=True)
            marker = folder / 'revision.txt'
            current = marker.read_text(encoding='utf-8').strip() if marker.exists() else ''
            if current != str(SOUND_REVISION):
                for stale in folder.glob('*.wav'):
                    stale.unlink(missing_ok=True)
                marker.write_text(str(SOUND_REVISION), encoding='utf-8')
            file = folder / f'{kind}{level}-{pitch:.3f}.wav'
            if not file.exists() or file.stat().st_size != len(data):
                file.write_bytes(data)
            self._samples[key] = str(file)
        except OSError as exc:
            diag.log(f'sound cache unwritable: {exc}')
            return None
        return self._samples[key]

    def _play(self, key, path, seconds):
        if self._winmm is None or self._device_failed:
            self._winsound(path)
            return
        now = time.perf_counter()
        voice = next((v for v in self._voices if v['key'] == key and v['until'] <= now), None)
        if voice is None:
            voice = next((v for v in self._voices if v['until'] <= now), None)
        if voice is None:
            if len(self._voices) < VOICE_POOL:
                voice = {'alias': f'dibsound{len(self._voices)}', 'key': None, 'until': 0.}
                self._voices.append(voice)
            else:
                voice = min(self._voices, key=lambda item: item['until'])
        if voice['key'] != key:
            if voice['key'] is not None and not self._call(f'close {voice["alias"]}'):
                self._device_failed = True
                self._winsound(path)
                return
            if not self._call(f'open "{path}" type waveaudio alias {voice["alias"]}'):
                voice['key'] = None
                self._device_failed = True
                diag.log('mci waveaudio unavailable; falling back to winsound')
                self._winsound(path)
                return
            voice['key'] = key
        self._call(f'play {voice["alias"]} from 0')
        voice['until'] = now + seconds + .04

    def _winsound(self, path):
        # Single channel, used only when MCI cannot open a waveaudio device.
        try:
            import winsound
            with open(path, 'rb') as handle:
                winsound.PlaySound(handle.read(),
                                   winsound.SND_MEMORY | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except (ImportError, OSError, RuntimeError):
            pass

    def _call(self, command):
        try:
            return self._winmm.mciSendStringW(command, None, 0, None) == 0
        except OSError:
            return False