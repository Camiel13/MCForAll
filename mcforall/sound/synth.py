"""Creature and fire sounds built from noise and vibrating throats. The same parameters always give the same sound."""
import functools
import hashlib
import inspect
from pathlib import Path

import numpy as np

from ..errors import McfaError
from .files import RATE, Sound, level

_SELF = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def _later(make):
    """Work a sound out only when someone needs it, and recognize it by its parameters."""
    takes = inspect.signature(make)

    @functools.wraps(make)
    def sound(*args, **kw) -> Sound:
        try:
            given = takes.bind(*args, **kw).arguments
        except TypeError as e:                         # it would only come out when the sound is worked out, far from the line that is wrong
            raise TypeError(f"{make.__qualname__}() {e}") from None
        for name, value in given.items():
            if takes.parameters[name].annotation in (float, int, "float", "int") and not isinstance(value, (int, float)):
                raise McfaError(f"sound.{make.__name__}", f"{name}={value!r} is not a number", f"it takes: {', '.join(takes.parameters)}. See `mcfa describe sound.{make.__name__}`")
        return Sound(make=lambda: make(*args, **kw).samples, key=f"{_SELF} {make.__name__} {args} {sorted(kw.items())}")
    return sound


def _time(length):
    return np.arange(int(length * RATE)) / RATE


def _curve(t, *keys):
    """Straight lines through (second, value) keys."""
    return np.interp(t, [k[0] for k in keys], [k[1] for k in keys])


def _band(x, low: float, high: float, slope: float = 2.0):
    """Keep what lies between two frequencies."""
    f = np.fft.rfftfreq(len(x), 1 / RATE)
    f[0] = 1e-3
    gain = 1 / np.sqrt(1 + (low / f) ** (2 * slope)) / np.sqrt(1 + (f / high) ** (2 * slope))
    return np.fft.irfft(np.fft.rfft(x) * gain, len(x))


def _slow(rng, t, per_second: float):
    """Smooth random movement around 0."""
    n = max(4, int(len(t) / RATE * per_second) + 3)
    return np.interp(t * per_second, np.arange(n), rng.normal(size=n))


def _room(x, rng, length: float = 0.5, amount: float = 0.25):
    """Echoes of a large open place."""
    t = _time(length)
    tail = _band(rng.normal(size=len(t)), 120, 2600) * np.exp(-t / (length / 5)) * (t > 0.012)
    tail /= np.sqrt((tail ** 2).sum()) + 1e-9
    n = len(x) + len(tail)
    return np.r_[x, np.zeros(len(tail))] + amount * np.fft.irfft(np.fft.rfft(x, n) * np.fft.rfft(tail, n), n)


def _done(x, loud: float, fade: float = 0.03) -> Sound:
    """The same loudness for every sound, without clicks at the ends."""
    x = x - x.mean()
    x[:64] *= np.linspace(0, 1, 64)
    n = min(len(x), int(fade * RATE))
    x[-n:] *= np.linspace(1, 0, n)
    return Sound(np.tanh(x / (np.abs(x).max() + 1e-9) * 1.4) / np.tanh(1.4) * loud)


@_later
def roar(length: float = 2.2, pitch: float = 1.0, rough: float = 1.0, seed: int = 1) -> Sound:
    """A large throat: short and high for a yelp, long and low for a roar. pitch: 1 is a dragon, 2 a wolf. rough: 0 is a clear call."""
    rng, t = np.random.default_rng(seed), _time(length)
    u = t / length
    base = 62 * pitch * _curve(u, (0, 0.8), (0.12, 1.35), (0.35, 1.15), (0.7, 0.95), (1, 0.6)) * (1 + 0.035 * _slow(rng, t, 14))
    phase = 2 * np.pi * np.cumsum(base) / RATE
    # Two folds that are slightly out of tune, and every second beat weaker: that makes it growl
    voice = sum(np.sin(phase * k + 0.6 * np.sin(phase * 0.5)) / k ** 0.75 for k in range(1, 26))
    voice += 0.7 * sum(np.sin(phase * 1.493 * k + 1.3) / k ** 0.9 for k in range(1, 16))
    voice *= 1 + 0.55 * rough * np.sin(phase * 0.5) + 0.35 * rough * np.sin(2 * np.pi * 27 * t + 2 * _slow(rng, t, 8))
    breath = rng.normal(size=len(t)) * (1.2 + 0.9 * rough * np.sin(phase))
    source = voice / 3 + breath * 0.55
    # The mouth opens and closes: that moves the tones that it lets through
    mouth = _curve(u, (0, 0.15), (0.18, 1), (0.55, 0.85), (1, 0.2))
    closed = _band(source, 60 * pitch, 330 * pitch) * 1.3
    opened = _band(source, 90 * pitch, 520 * pitch) + 0.9 * _band(source, 620 * pitch, 1250 * pitch) + 0.45 * _band(source, 2100, 3900, 1.5)
    body = closed * (1 - mouth) + opened * mouth
    body = np.tanh(body * 1.6) + 0.5 * _band(np.sin(phase * 0.5) * mouth, 20, 140)
    loud = _curve(u, (0, 0), (0.06, 0.75), (0.2, 1), (0.6, 0.85), (1, 0)) * (1 + 0.12 * _slow(rng, t, 9))
    return _done(_room(body * loud, rng, 0.7, 0.5), 0.8, 0.25)


@_later
def wing_beat(length: float = 0.55, size: float = 1.0, seed: int = 1) -> Sound:
    """Air under a large wing: a push with a low thump. size: 1 is a dragon, 0.3 a bird."""
    rng, t = np.random.default_rng(seed), _time(length)
    u = t / length
    push = np.exp(-((u - 0.34) / 0.17) ** 2)
    air = _band(rng.normal(size=len(t)), 70 / size, 480 / size, 1.4) * push
    edge = _band(rng.normal(size=len(t)), 700 / size, 2100 / size) * np.exp(-((u - 0.3) / 0.1) ** 2) * 0.22
    flap = np.sin(2 * np.pi * np.cumsum(_curve(u, (0, 85), (0.5, 42), (1, 34)) / size) / RATE) * np.exp(-((u - 0.32) / 0.13) ** 2)
    skin = 1 + 0.5 * np.sin(2 * np.pi * 31 * t) * (u > 0.35) * np.exp(-((u - 0.5) / 0.15) ** 2)
    return _done(air / np.abs(air).max() * skin + edge + flap * 0.75, 0.8, 0.12)


@_later
def fire(length: float = 2.0, size: float = 1.0, seed: int = 1) -> Sound:
    """A stream of fire: a deep rush with crackling. size: below 1 is a torch."""
    rng, t = np.random.default_rng(seed), _time(length)
    rush = _band(rng.normal(size=len(t)), 45 / size, 420 / size, 1.2)
    rush = rush / rush.std() * (1 + 0.35 * _slow(rng, t, 11) + 0.2 * np.sin(2 * np.pi * 17 * t + _slow(rng, t, 5)))
    hiss = _band(rng.normal(size=len(t)), 900, 5200, 1.2)
    hiss = hiss / hiss.std() * (0.22 + 0.1 * _slow(rng, t, 18))
    pops = np.zeros(len(t))
    for at in rng.uniform(0.05, length * 0.95, int(length * 34)):
        i, n = int(at * RATE), rng.integers(40, 500)
        piece = rng.normal(size=min(n, len(t) - i)) * rng.uniform(0.4, 2.2)
        pops[i:i + len(piece)] += piece * np.exp(-np.arange(len(piece)) / (n / 5))
    burst = 1 + 0.9 * np.exp(-((t - 0.09) / 0.07) ** 2)
    loud = _curve(t, (0, 0), (0.07, 1), (length * 0.85, 0.9), (length, 0))
    return _done((rush * burst + hiss + _band(pops, 500, 7000) * 0.8) * loud, 0.85, 0.2)


@_later
def explosion(size: float = 3.0, seed: int = 1) -> Sound:
    """A blast: a crack, a blow that you feel, and rubble rolling away. size: radius in blocks; larger is lower and longer."""
    length = 1.1 + 0.45 * size
    rng, t = np.random.default_rng(seed), _time(length)
    deep = 1 / (0.6 + 0.14 * size)
    crack = _band(rng.normal(size=len(t)), 500, 7500) * np.exp(-t / 0.018) * 2.2
    blow = np.sin(2 * np.pi * np.cumsum(30 * deep + 135 * deep * np.exp(-t / 0.06)) / RATE) * np.exp(-t / (0.16 + 0.05 * size)) * 2.4
    boom = _band(rng.normal(size=len(t)), 25, 340 * deep, 1.3)
    boom = boom / boom.std() * np.exp(-t / (0.2 + 0.09 * size)) * np.minimum(1, t / 0.006)
    rubble = _band(rng.normal(size=len(t)) * np.maximum(0, _slow(rng, t, 45)) ** 2, 180, 1900) * _curve(t, (0, 0), (0.12, 0.5), (0.3, 1), (length, 0)) ** 2
    rubble = np.tanh(rubble / (rubble.std() + 1e-9) * 0.5) * 0.3 * np.exp(-t / (length / 2.5))
    blast = np.tanh((crack + blow + boom) * 1.5) * (0.55 + 0.45 * np.exp(-t / 0.25))
    return _done(_room(blast + rubble, rng, 0.9, 0.4), 0.8, 0.3)


@_later
def snap(length: float = 0.28, size: float = 1.0, seed: int = 1) -> Sound:
    """Jaws that close: a clack of teeth with a breath before it."""
    rng, t = np.random.default_rng(seed), _time(length)
    at = length * 0.3
    breath = _band(rng.normal(size=len(t)), 250 / size, 1500 / size) * np.exp(-((t - at * 0.7) / (at * 0.45)) ** 2) * 0.5
    clack = np.zeros(len(t))
    for delay, tone, loud in ((0, 310, 1), (0.007, 520, 0.7), (0.016, 205, 0.8)):
        u = np.maximum(0, t - at - delay)
        clack += np.sin(2 * np.pi * tone / size * u) * np.exp(-u / 0.016) * (u > 0) * loud
        clack += _band(rng.normal(size=len(t)) * np.exp(-u / 0.004) * (u > 0), 900, 6000) * loud
    return _done(breath + clack, 0.85)


@_later
def thud(length: float = 0.4, size: float = 1.0, seed: int = 1) -> Sound:
    """A heavy foot or body on the ground. size: 1 is a dragon's landing, 0.3 a step."""
    rng, t = np.random.default_rng(seed), _time(length)
    blow = np.sin(2 * np.pi * np.cumsum((34 + 60 * np.exp(-t / 0.03)) / size ** 0.5) / RATE) * np.exp(-t / (0.09 * size ** 0.5))
    earth = _band(rng.normal(size=len(t)), 60, 500) * np.exp(-t / 0.05) * 1.5
    grit = _band(rng.normal(size=len(t)), 900, 3500) * np.exp(-t / 0.09) * 0.16
    return _done(blow + earth + grit, 0.85, 0.08)


@_later
def thunder(near: float = 1.0, length: float = 5.0, seed: int = 1) -> Sound:
    """Lightning that is heard. near: 1 strikes beside you: air that tears, a crack, and then the rolling; 0 is a storm behind the hills."""
    rng, t = np.random.default_rng(seed), _time(length)
    rolling = np.zeros(len(t))
    begin = 0.12 * near + 0.05
    for i in range(int(3 + length * 1.6)):              # it comes from all along the bolt, so in pieces that lie over each other
        at = begin + (0 if i == 0 else rng.uniform(0, length * 0.62))
        u = np.maximum(0, t - at)
        wide = rng.uniform(0.18, 0.6)
        rolling += _band(rng.normal(size=len(t)), 24, rng.uniform(90, 200) + 260 * near * np.exp(-at), 1.4) * (u > 0) * np.minimum(1, u / (0.004 + 0.09 * (1 - near) + 0.03 * i / length)) * np.exp(-u / wide) \
            * np.exp(-at / length * 1.7) * rng.uniform(0.6, 1.2)
    rolling = rolling / (rolling.std() + 1e-9) * np.clip(1 + 0.6 * _slow(rng, t, 5), 0.15, 2.2)
    tear = _band(rng.normal(size=len(t)), 1800, 9500, 1.5) * np.maximum(0, _slow(rng, t, 90)) * _curve(t, (0, 0), (0.02, 0.5), (0.11, 1), (0.16, 0), (length, 0))
    crack = np.zeros(len(t))
    for at, loud in [(0.12, 1.0), *((0.12 + rng.uniform(0.03, 0.4), rng.uniform(0.25, 0.6)) for _ in range(4))]:
        u = np.maximum(0, t - at)
        crack += (_band(rng.normal(size=len(t)), 300, 8000, 1.2) * np.exp(-u / 0.022) + 0.8 * _band(rng.normal(size=len(t)), 80, 700, 1.3) * np.exp(-u / 0.09)) * (u > 0) * loud
    both = np.tanh((rolling * 0.42 + near * (tear * 0.8 / (tear.std() * 6 + 1e-9) + crack / (crack.std() * 4 + 1e-9))) * 1.1)
    return Sound(level(_room(both, rng, 1.4, 0.35) * np.interp(np.arange(len(t) + int(1.4 * RATE)) / RATE, (0, length * 0.7, length + 1.4), (1, 0.8, 0))))


@_later
def zap(length: float = 0.35, size: float = 1.0, seed: int = 1) -> Sound:
    """Electricity that jumps over. size: 0.4 is a finger on a door handle, 1 a coil, 3 a power line. A long one, `zap(3).looped()`, is a machine that sparks."""
    rng, t = np.random.default_rng(seed), _time(length)
    hum = 2 * np.pi * np.cumsum(118 / size ** 0.5 * (1 + 0.05 * _slow(rng, t, 40))) / RATE
    buzz = np.sign(np.sin(hum)) * np.abs(np.sin(hum)) ** 0.3 + 0.6 * np.sign(np.sin(hum * 2.01 + 1))
    jumps = np.clip(_slow(rng, t, 55) * 1.6 + 0.5, 0, 1.6) * (np.interp(t * 28, np.arange(int(length * 28) + 3), rng.uniform(0, 1, int(length * 28) + 3)) > 0.25)
    crackle = _band(rng.normal(size=len(t)) * np.maximum(0, _slow(rng, t, 420)) ** 2, 1500 / size ** 0.5, 12000)
    loud = np.exp(-t / (length / 2.2)) * np.minimum(1, t / 0.002) if length < 1 else np.minimum(1, t / 0.05) * np.minimum(1, (length - t) / 0.1)
    tick = _band(rng.normal(size=len(t)), 900, 10000) * np.exp(-t / 0.006)
    return _done(_band(buzz * jumps, 180 / size ** 0.5, 7000) * 0.7 * loud + crackle / (crackle.std() + 1e-9) * 0.35 * loud * jumps + tick * 1.6, 0.8, 0.03)


@_later
def hum(length: float = 4.0, pitch: float = 110.0, rough: float = 0.2, shine: float = 0.3, seed: int = 1) -> Sound:
    """Something that goes on: a gate, a crystal, a machine, a spell that is held. pitch: Hz; 45 is a generator, 110 a gate, 330 a crystal. rough: 0 to 1, a purr in it.
    shine: 0 to 1, thin tones far above it. For as long as an effect plays: fx.hum(sound.hum())."""
    rng, t = np.random.default_rng(seed), _time(length)
    x = np.zeros(len(t))
    for k, loud in ((1, 1), (1.5, 0.35), (2, 0.5), (3, 0.22), (4, 0.12)):
        for apart in (-0.004, 0.0035):                 # two that are not quite in tune beat slowly
            x += np.sin(2 * np.pi * pitch * k * (1 + apart) * t + rng.uniform(0, 6) + 0.4 * _slow(rng, t, 1.5)) * loud * (1 + 0.35 * _slow(rng, t, 0.9))
    if rough:
        x = np.tanh(x * (1 + 3 * rough)) * (1 + rough * np.sin(2 * np.pi * min(31, pitch / 3) * t))
    for _ in range(round(shine * 10)):
        f = pitch * rng.choice((8, 10, 12, 15, 16, 20))
        if f < 9000:
            x += np.sin(2 * np.pi * f * t + rng.uniform(0, 6)) * np.maximum(0, _slow(rng, t, 1.1)) * 0.22 * shine
    air = _band(rng.normal(size=len(t)), pitch * 2, pitch * 9)
    return Sound(level(x / (np.abs(x).max() + 1e-9) + air / (air.std() + 1e-9) * 0.03))


@_later
def sparkle(length: float = 1.4, pitch: float = 1050.0, rise: float = 1.0, many: float = 16, seed: int = 1) -> Sound:
    """Small bells that run up or down: magic, a treasure, healing, going up a level. pitch: Hz where they begin. rise: octaves that they go up, below 0 is down. many: per second."""
    rng, t = np.random.default_rng(seed), _time(length + 0.7)
    x, steps = np.zeros(len(t)), np.array([0, 2, 4, 7, 9]) / 12        # five notes that never clash
    for i in range(max(2, round(length * many))):
        u = (i + rng.uniform(-0.3, 0.3)) / max(1, round(length * many))
        start = int(max(0, u) * length * RATE)
        octave = u * rise + rng.uniform(-0.2, 0.35)
        f = pitch * 2 ** (np.floor(octave) + steps[np.abs(steps - octave % 1).argmin()])
        s = t[:len(t) - start]
        for k, loud, fast in ((1, 1, 5), (2.756, 0.4, 10), (5.404, 0.18, 18)):
            if f * k < 15000:
                x[start:] += np.sin(2 * np.pi * f * k * s) * np.exp(-s * fast) * np.minimum(1, s / 0.0015) * loud * rng.uniform(0.4, 1)
    air = _band(rng.normal(size=len(t)), 4000, 11000) * _curve(t, (0, 0), (length * 0.6, 1), (length + 0.7, 0)) * 0.03
    return _done(_room(x / (np.abs(x).max() + 1e-9) + air, rng, 0.8, 0.45), 0.75, 0.3)


@_later
def rumble(length: float = 3.0, size: float = 1.0, stones: float = 0.5, seed: int = 1) -> Sound:
    """The ground moves: an earthquake, a heavy door, an avalanche, something large that comes nearer. size: larger is lower. stones: 0 to 1, how much rolls and grinds along."""
    rng, t = np.random.default_rng(seed), _time(length)
    deep = _band(rng.normal(size=len(t)), 26, 150 / size ** 0.5, 1.5)
    deep = deep / deep.std() * np.clip(1 + 0.55 * _slow(rng, t, 7), 0.1, 2)
    grind = _band(rng.normal(size=len(t)) * np.maximum(0, _slow(rng, t, 38)) ** 2, 160 / size ** 0.5, 1700 / size ** 0.3)
    loud = np.minimum(1, t / min(0.5, length / 4)) * np.minimum(1, (length - t) / min(0.9, length / 3))
    return Sound(level(np.tanh((deep + grind / (grind.std() + 1e-9) * stones * 0.6) * 0.55) * loud))


@_later
def splash(size: float = 1.0, seed: int = 1) -> Sound:
    """Something that falls into water. size: 0.3 is a pebble, 1 a person, 4 a whale."""
    length = 0.7 + 0.45 * size ** 0.6
    rng, t = np.random.default_rng(seed), _time(length)
    big = size ** 0.5
    slap = _band(rng.normal(size=len(t)), 120 / big, 3800 / big, 1.2) * np.exp(-t / (0.035 * big)) * 2.2
    spray = _band(rng.normal(size=len(t)), 900 / big ** 0.6, 7500, 1.2) * _curve(t, (0, 0), (0.05, 0.9), (0.2 * big, 0.45), (length, 0)) * (1 + 0.4 * _slow(rng, t, 24))
    x = slap + spray * 0.55
    for _ in range(int(14 + 16 * size)):               # bubbles: each a tone that jumps up
        at, f = rng.exponential(0.22 * big) + 0.03, rng.uniform(260, 1100) / big ** 0.8
        u = np.maximum(0, t - at)
        wide = rng.uniform(0.012, 0.05) * big ** 0.5
        x += np.sin(2 * np.pi * f * (u + u * u / wide * 0.12)) * np.exp(-u / wide) * (u > 0) * rng.uniform(0.15, 0.7)
    return _done(x, 0.85, 0.15)
