"""What sounds are made of: tones, noise, grains, things that are hit, and throats. Mix and change them with what every `Sound` can do.

A value that may change over the sound is one number, or keys from start to end: `[(0, 200), (0.3, 900), (1, 150)]`, with 0 for the start
and 1 for the end. Frequencies are in Hz, or notes such as "a4" and "c#5".
"""
import math

import numpy as np

from ..errors import McfaError
from .files import RATE, Sound, _at, _hz, _keys, _swept, level
from .synth import _SELF, _band, _later, _slow, _time

KINDS = {   # overtones as (times the pitch, loudness, how much sooner it dies), and whether it goes on for as long as you blow
    "pure": (((1, 1, 1),), True),
    "flute": (((1, 1, 1), (2, 0.28, 1), (3, 0.1, 1)), True),
    "horn": (tuple((k, 1 / k ** 1.15, 1) for k in range(1, 15)), True),
    "reed": (tuple((k, 1 / k ** 0.9 * (1 if k % 2 else 0.25), 1) for k in range(1, 18)), True),
    "buzz": (tuple((k, 1 / k ** 0.6, 1) for k in range(1, 30)), True),
    "string": (tuple((k * (1 + 0.0004 * k * k) ** 0.5, 1 / k, 1 + 0.55 * (k - 1)) for k in range(1, 16)), False),
    "bell": (((0.5, 0.45, 0.6), (1, 1, 1), (1.19, 0.6, 1.3), (1.56, 0.35, 1.6), (2, 0.55, 1.9), (2.66, 0.35, 2.6), (3.76, 0.25, 3.6), (5.2, 0.15, 5)), False),
    "chime": (((1, 1, 1), (2.756, 0.45, 2.2), (5.404, 0.22, 4), (8.933, 0.08, 7)), False),
}
MATERIALS = {   # lowest tone in Hz, its other tones, seconds that it rings, share of noise, band of that noise
    "bone": (620, (1, 1.83, 2.94, 4.3), 0.03, 0.35, (700, 5000)),
    "crystal": (1500, (1, 1.41, 2.32, 3.07, 4.24, 5.4), 0.55, 0.05, (3000, 9000)),
    "drum": (88, (1, 1.59, 2.14, 2.3, 2.65, 2.92), 0.2, 0.2, (100, 900)),
    "earth": (70, (1, 1.7), 0.05, 1.0, (60, 650)),
    "glass": (2100, (1, 2.32, 4.25, 6.1), 0.16, 0.25, (2500, 11000)),
    "metal": (430, (1, 1.51, 2.24, 2.92, 3.76, 4.58, 5.8, 7.1), 0.7, 0.18, (1500, 9000)),
    "stone": (780, (1, 1.62, 2.53, 3.9), 0.022, 0.8, (400, 5200)),
    "wood": (240, (1, 2.57, 4.2, 6.3), 0.06, 0.4, (250, 2600)),
}
MOUTHS = {   # the three tones that a mouth lets through, in Hz, and how loud each is
    "a": ((800, 1), (1250, 0.6), (2700, 0.25)), "e": ((480, 1), (1950, 0.5), (2650, 0.3)), "i": ((300, 1), (2300, 0.4), (3100, 0.3)),
    "o": ((470, 1), (850, 0.6), (2600, 0.12)), "u": ((330, 1), (720, 0.35), (2500, 0.06)), "m": ((240, 0.6), (950, 0.08), (2200, 0.03)),
}


def _done(x, fade: float = 0.02) -> Sound:
    """Without clicks at the ends, and as loud as the others, so that `volume` means the same for all of them in a mix."""
    x = x - x.mean()
    x[:44] *= np.linspace(0, 1, 44)
    n = min(len(x), int(fade * RATE))
    x[len(x) - n:] *= np.linspace(1, 0, n)
    return Sound(level(x))


def _soft(x) -> np.ndarray:
    """Round off the corners between keys."""
    at = np.linspace(0, len(x) - 1, 361)
    window = np.hanning(43)[1:-1]
    return np.interp(np.arange(len(x)), at, np.convolve(np.pad(np.interp(at, np.arange(len(x)), x), 20, mode="edge"), window / window.sum(), "valid"))


def _length(where: str, v: float) -> np.ndarray:
    if not 0.02 <= v <= 30:
        raise McfaError(where, f"length={v} is not possible", "use 0.02 to 30 seconds")
    return _time(v)


def _pick(where: str, what: str, name: str, table) -> tuple:
    if name not in table:
        raise McfaError(where, f"{what}={name!r} is not known", f"use {', '.join(sorted(table))}")
    return table[name]


@_later
def tone(pitch="a4", length: float = 0.8, kind: str = "bell", vibrato: float = 0.0, loud=None, seed: int = 1) -> Sound:
    """A note. kind: "bell", "chime" and "string" ring out; "pure", "flute", "horn", "reed" and "buzz" go on for the whole length.

    pitch: "a4", Hz, or keys for a tone that glides, `[(0, "c4"), (1, "c5")]`. vibrato: 0 to 1. loud: keys for its loudness. A few make
    a chord: `sound.tone("c5") + sound.tone("e5").after(0.08)`; for a row of notes see sound.tune.
    """
    where = "sound.tone"
    overtones, goes_on = _pick(where, "kind", kind, KINDS)
    t, rng = _length(where, length), np.random.default_rng(seed)
    f = _keys(where, pitch, len(t), hz=True) * (1 + 0.025 * vibrato * np.sin(2 * np.pi * 5.5 * t) * np.minimum(1, t / 0.25))
    phase = 2 * np.pi * np.cumsum(f) / RATE
    x = np.zeros(len(t))
    for k, volume, sooner in overtones:
        heard = f * k < 16000
        x += np.sin(phase * k + rng.uniform(0, 6)) * volume * heard * (1 if goes_on else np.exp(-t * 4.5 * sooner / length))
    if kind in ("flute", "horn", "reed"):              # breath, and overtones that need a moment
        x += _band(rng.normal(size=len(t)), f.min(), f.max() * 5) * (0.12 if kind == "flute" else 0.03) * np.abs(x).max()
        x = _swept(x, lambda u, fr: 1 / (1 + (fr / (f.max() * (2 + 9 * min(1, u * length / 0.09)))) ** 4)) if kind == "horn" else x
    default = np.minimum(1, t / min(0.06, length / 4)) * np.minimum(1, (length - t) / min(0.15, length / 3)) if goes_on else np.minimum(1, t / 0.002)
    return _done(x * (default if loud is None else _keys(where, loud, len(t))), 0.02)


@_later
def noise(length: float = 0.8, low=200, high=2000, loud=((0, 0), (0.2, 1), (1, 0)), gusts: float = 0.0, sharp: float = 2.0, seed: int = 1) -> Sound:
    """Air, water and friction: noise between two frequencies, that may both move.

    low, high: Hz, or keys; both going up sound as if something comes nearer. loud: loudness, or keys. gusts: 0 to 1, how
    unevenly it blows. sharp: how steep the edges of the band are; 6 with a narrow band whistles. Wind:
    `sound.noise(6, 150, [(0, 500), (0.5, 1100), (1, 500)], gusts=0.8)`. A hiss: `sound.noise(0.7, 3500, 9000)`.
    """
    where = "sound.noise"
    t, rng = _length(where, length), np.random.default_rng(seed)
    lows, highs = _keys(where, low, len(t), hz=True), _keys(where, high, len(t), hz=True)
    if (highs <= lows).any():
        raise McfaError(where, "high is not above low everywhere", "give low=200, high=2000, or keys that do not cross")

    def gain(u, f):
        f = np.maximum(f, 1)
        return 1 / np.sqrt((1 + (_at(lows, u) / f) ** (2 * sharp)) * (1 + (f / _at(highs, u)) ** (2 * sharp)))
    x = _swept(rng.normal(size=len(t)), gain)
    x /= x.std() + 1e-9
    return _done(x * np.maximum(0.05, 1 + 0.5 * gusts * _soft(_slow(rng, t, 1.6)) + 0.15 * gusts * _slow(rng, t, 9)) * _keys(where, loud, len(t)), 0.02)


@_later
def grains(length: float = 1.0, rate=40, low=600, high=5000, size: float = 0.012, kind: str = "dry", loud=1.0, seed: int = 1) -> Sound:
    """Many small sounds after each other: crackling, gravel, rain, leaves, teeth of a gear, bubbles.

    rate: how many per second, or keys. low, high: Hz between which each one lies. size: seconds that one lasts. kind: "dry" (a tick
    of noise), "drop" (a tone that jumps up, as water and bubbles do) or "ring" (a tone that dies out, as coins and chains).
    Bubbles: `sound.grains(2, 12, 300, 900, 0.06, "drop")`. A rattle: `sound.grains(0.8, 45, 2500, 6000, 0.008)`.
    """
    where = "sound.grains"
    if kind not in ("dry", "drop", "ring"):
        raise McfaError(where, f"kind={kind!r} is not known", 'use "dry", "drop" or "ring"')
    if not 0.001 <= size <= 1:
        raise McfaError(where, f"size={size} is not possible", "use 0.001 to 1 second")
    t, rng = _length(where, length), np.random.default_rng(seed)
    lows, highs, often = _keys(where, low, len(t), hz=True), _keys(where, high, len(t), hz=True), np.maximum(0, _keys(where, rate, len(t)))
    x, n = np.zeros(len(t)), int(size * 5 * RATE)
    due = np.cumsum(often) / RATE + rng.uniform(0, 1)      # one falls whenever this passes a whole number, a little early or late
    starts = np.searchsorted(due, np.arange(1, int(due[-1]) + 1)) if len(t) else []
    for i in starts:
        i = int(np.clip(i + rng.normal() * 0.35 * RATE / max(often[min(i, len(t) - 1)], 1), 0, len(t) - 1))
        f = math.exp(rng.uniform(math.log(lows[i]), math.log(max(highs[i], lows[i] * 1.001))))
        m = min(n, len(t) - i)
        s = np.arange(m) / RATE
        if kind == "dry":
            wide = rng.normal(size=m)
            piece = wide * np.sin(2 * np.pi * f * s + rng.uniform(0, 6)) + 0.4 * np.sin(2 * np.pi * f * s)
        else:
            piece = np.sin(2 * np.pi * f * (s + (s * s / size * 0.08 if kind == "drop" else 0)))
        x[i:i + m] += piece * np.exp(-s / size) * np.minimum(1, s / 0.001) * math.exp(rng.normal() * 0.6)
    return _done(x * _keys(where, loud, len(t)), 0.02)


@_later
def hit(material: str = "wood", size: float = 1.0, hard: float = 0.5, ring: float = 1.0, seed: int = 1) -> Sound:
    """Something that is struck: "wood", "stone", "metal", "glass", "crystal", "bone", "drum" or "earth".

    size: 1 is a plank, a sword or a stone that you hold; 4 is a gate or a church bell, 0.2 a coin. hard: 0 is a hand in a glove, 1 a hammer.
    ring: how long it goes on, times what that material does; 0.2 for a thing that somebody holds. Sword on shield:
    `sound.hit("metal", 0.6, 1) + sound.hit("wood", 1.5).volume(0.6)`.
    """
    where = "sound.hit"
    if not 0.02 <= size <= 50 or not 0 <= hard <= 1 or not 0.02 <= ring <= 20:
        raise McfaError(where, f"size={size}, hard={hard}, ring={ring} is not possible", "use a size of 0.02 to 50, hard from 0 to 1, and ring above 0")
    base, tones, rings, rough, band = _pick(where, "material", material, MATERIALS)
    rings *= ring * size ** 0.6
    rng = np.random.default_rng(seed)
    t = _time(min(12.0, 0.12 + 0.05 * size ** 0.5 + rings * 6))
    contact = 0.0025 * (1.15 - hard) * size ** 0.4         # a soft thing touches longer, and that keeps high tones quiet
    x = np.zeros(len(t))
    for i, k in enumerate(tones):
        f = base / size * k * (1 + rng.normal() * 0.012)
        if f < 16000:
            x += np.sin(2 * np.pi * f * t + rng.uniform(0, 6)) * np.exp(-t / rings * (1 + 0.45 * i)) / (1 + 0.35 * i) / (1 + (f * contact * 1.2) ** 1.5)
    x /= np.abs(x).max() + 1e-9
    top = band[1] / size ** 0.5 * (0.25 + 0.75 * hard)
    blow = _band(rng.normal(size=len(t)) * np.exp(-t / (0.006 + 0.012 * size ** 0.5 * (1 + rough))), min(band[0] / size ** 0.5, top / 2), top)
    return _done((x + blow / (np.abs(blow).max() + 1e-9) * rough) * np.minimum(1, t / (contact / 2 + 1e-4)), 0.03)


@_later
def voice(length: float = 0.8, pitch=((0, 180), (0.25, 260), (1, 160)), mouth: str = "a", rough: float = 0.2, breath: float = 0.2, size: float = 1.0,
          trill: float = 0.0, loud=((0, 0), (0.1, 1), (0.7, 0.8), (1, 0)), seed: int = 1) -> Sound:
    """A throat that calls: from a mouse to a giant, from a howl to a growl.

    pitch: Hz, a note, or keys; the melody of the call is what people recognize. mouth: the vowels that it goes through: "a", "ou",
    "mia"; m is closed. size: of the head; 1 is a dog or a person, 0.25 a bird or a mouse, 3 a bear or larger. rough: 0 is a clear call, 1 a
    growl. breath: 0 to 1, how much air you hear. trill: times per second that it shakes: 7 bleats, 25 purrs. loud: keys.
    A howl: `sound.voice(2.6, [(0, 230), (0.2, 480), (0.75, 450), (1, 260)], "uou", rough=0.05)`. A growl: `sound.voice(1.4, 75, "mo", 0.9, size=1.4)`.
    A chirp: `sound.voice(0.12, [(0, 2600), (0.5, 4200), (1, 3100)], "i", 0, size=0.2)`. A hiss is all breath: `rough=0, breath=1`.
    """
    where = "sound.voice"
    if not mouth or any(c not in MOUTHS for c in mouth):
        raise McfaError(where, f"mouth={mouth!r} is not possible", f"use one or more of the letters {', '.join(sorted(MOUTHS))}")
    if not 0.05 <= size <= 12:
        raise McfaError(where, f"size={size} is not possible", "use 0.05 to 12; 1 is the head of a dog or a person")
    t, rng = _length(where, length), np.random.default_rng(seed)
    n = len(t)
    f = _soft(_keys(where, pitch, n, hz=True)) * (1 + (0.006 + 0.03 * rough) * _slow(rng, t, 13))
    shapes = [MOUTHS[c] for c in mouth]
    path = np.linspace(0, len(shapes) - 1, n)
    formants = []                                      # per tone of the mouth: Hz and loudness over time
    for k in range(3):
        hz, volume = ([s[k][part] for s in shapes] for part in (0, 1))
        tone_of_it = np.interp(path, range(len(shapes)), hz) / size ** 0.75
        # A high call opens the mouth until it lets that tone through, as singers and birds do
        formants.append((np.maximum(tone_of_it, f) if k == 0 else tone_of_it, np.interp(path, range(len(shapes)), volume)))

    def through(freq, at=slice(None)):
        """How loud the mouth lets a frequency through."""
        out = 0.03
        for hz, volume in formants:
            wide = 0.16 * hz[at] + 45 / size ** 0.5
            out = out + volume[at] / (1 + ((freq - hz[at]) / wide) ** 2)
        return out
    phase = 2 * np.pi * np.cumsum(f) / RATE
    x = np.zeros(n)
    for k in range(1, 46):
        if f.min() * k > 14000:
            break
        x += np.sin(phase * k + 0.5 * rough * np.sin(phase * 0.5)) / k ** (0.8 + min(1.6, f.mean() / 1500)) * through(f * k) * (f * k < 15000)
    if rough:                                          # folds that miss a beat, and shake
        x *= 1 + rough * (0.6 * np.sin(phase * 0.5) + 0.4 * np.sin(2 * np.pi * (24 + 5 * _slow(rng, t, 6)) * t))
        x = np.tanh(x / (x.std() + 1e-9) * (0.4 + rough)) * x.std()
    air = _swept(rng.normal(size=n), lambda u, fr: through(fr, min(n - 1, int(u * n))) * (fr > 90))
    air *= 1 + 0.6 * np.sin(phase) * (f < 400)
    x = x / (np.abs(x).max() + 1e-9) * (1 - 0.85 * breath) + air / (np.abs(air).max() + 1e-9) * (breath + 0.15 * rough)
    if trill:
        x *= 1 - 0.75 * (0.5 + 0.5 * np.sin(2 * np.pi * trill * t + 0.6 * _slow(rng, t, 5))) ** 1.5
    return _done(x * _keys(where, loud, n), 0.02)


def whoosh(length: float = 0.4, size: float = 1.0, seed: int = 1) -> Sound:
    """Something that passes through the air. size: 0.5 is an arrow, 1 a sword, 3 a tree trunk."""
    return noise(length, [(0, 250 / size), (0.5, 700 / size), (1, 200 / size)], [(0, 900 / size), (0.5, 3200 / size ** 0.8), (1, 700 / size)],
                 loud=((0, 0), (0.45, 1), (0.6, 0.7), (1, 0)), sharp=1.6, seed=seed)


GROUNDS = {   # what a foot meets: the blow, and what moves under it as arguments of grains, with its loudness
    "stone": ("stone", 0.7, (0.09, 90, 1200, 5000, 0.004), 0.25), "wood": ("wood", 0.6, (0.06, 40, 500, 2000, 0.005), 0.12),
    "metal": ("metal", 0.6, (0.05, 40, 2000, 6000, 0.004), 0.1), "earth": ("earth", 0.35, (0.12, 110, 300, 2200, 0.006), 0.35),
    "grass": ("earth", 0.2, (0.16, 190, 1200, 6500, 0.005), 0.7), "gravel": ("earth", 0.3, (0.2, 150, 900, 5500, 0.007), 1.0),
    "snow": ("earth", 0.15, (0.22, 420, 700, 4200, 0.004), 1.0), "mud": ("earth", 0.1, (0.2, 45, 180, 700, 0.03), 0.8),
}


def step(ground: str = "earth", size: float = 1.0, claws: float = 0.0, seed: int = 1) -> Sound:
    """A foot that comes down on "stone", "wood", "metal", "earth", "grass", "gravel", "snow" or "mud".

    size: 1 is a person, 0.3 a cat, 4 a giant. claws: 0 to 1, how much its nails tick. Give several with other seeds, and
    `gait.walk(..., step="step")` lets every foot sound when it lands. ground: one of those words.
    """
    material, hard, loose, volume = _pick("sound.step", "ground", ground, GROUNDS)
    length, rate, low, high, grain = loose
    big = size ** 0.5
    out = hit(material, size * 1.3, hard, 0.06 if material == "metal" else 0.35, seed)
    out += grains(length * big, rate, low / big, high / big, grain * big, "drop" if ground == "mud" else "dry", loud=((0, 0.3), (0.2, 1), (1, 0)), seed=seed).after(0.012 * big).volume(volume)
    return out + grains(0.05, 70, 2200, 5200, 0.004, seed=seed).volume(0.5 * claws) if claws else out


def _notes(where: str, notes) -> tuple[list, int]:
    """([when, how long, the notes at that moment], how long all of it is), in steps."""
    out, at = [], 0
    for word in notes.split() if isinstance(notes, str) else notes:
        what, _, steps = str(word).partition(":")
        if not (steps or "1").isdigit() or not 1 <= int(steps or 1) <= 256:
            raise McfaError(where, f"{word!r} is not possible", 'after a note comes for how many steps it is: "c5:4"')
        if what != "-":
            out.append((at, int(steps or 1), what.split("+")))
        at += int(steps or 1)
    if not out:
        raise McfaError(where, "there are no notes in it", 'write them with spaces: "c5 e5 g5"')
    return out, at


def tune(notes: str, every: float = 0.14, kind: str = "bell", length: "float | None" = None) -> Sound:
    """A row of notes: a reward, a warning, a spell. notes: such as "c5 e5 g5 c6", or a list; "-" is a rest, "c4+e4+g4" a chord and "c5:4" a note of four steps. every: seconds from one to the
    next. length: seconds that each lasts (default: until the next one, and longer for a kind that rings out). Music of more voices, that goes on, is sound.song."""
    goes_on = _pick("sound.tune", "kind", kind, KINDS)[1]
    out = None
    for at, steps, together in _notes("sound.tune", notes)[0]:
        for note in together:
            one = tone(note, length or (every * steps if goes_on else max(0.5, every * (steps + 2))), kind).after(at * every)
            out = one if out is None else out + one
    return out


def song(every: float, *voices, loop: bool = True, echo: float = 0.2, seed: int = 1) -> Sound:
    """Music of more voices, for `mod.music`: `sound.song(0.25, ("string", "c3:4 g3:4", 0.6), ("bell", "c5 e5 g5 - e5 - c5 -"), (sound.hit("drum"), "x - - x", 0.5))`.

    every: seconds of one step. voices: each is (what plays, its notes) or (what plays, its notes, how loud). What plays is a kind of sound.tone, or any sound: that one plays as it is with "x", and higher or lower with a note,
    where it is "c4" itself. notes: as in sound.tune, "c5 e5:2 - c4+e4+g4". A voice that is shorter than the longest begins again, until all are done. loop: it goes on without a seam when it begins again; False lets
    the last notes ring out, for a piece that ends. echo: 0 to 1, the hall that it is played in. seed: which small differences there are between notes, as with who plays by hand."""
    where = "sound.song"
    if not 0.03 <= every <= 5 or not 0 <= echo <= 1:
        raise McfaError(where, f"every={every}, echo={echo} is not possible", "use 0.03 to 5 seconds for a step, and an echo of 0 to 1")
    read = []
    for v in voices:
        if not isinstance(v, (tuple, list)) or len(v) not in (2, 3) or not isinstance(v[0], (str, Sound)) or len(v) == 3 and not 0 < v[2] <= 4:
            raise McfaError(where, f"{v!r} is not a voice", 'use (what plays, notes, how loud): ("bell", "c5 e5 g5", 0.8)')
        if isinstance(v[0], str):
            _pick(where, "what plays", v[0], KINDS)
        notes, long = _notes(where, v[1])
        for n in (n for _, _, together in notes for n in together if n != "x"):
            _hz(where, n)
        if isinstance(v[0], str) and any("x" in together for _, _, together in notes):
            raise McfaError(where, f'"x" is not a note for {v[0]!r}', 'write "c4", or give a sound: (sound.hit("drum"), "x - x -")')
        read.append((v[0], notes, long, float(v[2]) if len(v) == 3 else 1.0))
    if not read:
        raise McfaError(where, "nothing plays", 'give a voice: sound.song(0.25, ("bell", "c5 e5 g5 e5"))')
    steps = max(long for _, _, long, _ in read)
    if steps * every > 600:
        raise McfaError(where, f"it takes {steps * every:.0f} seconds", "make it at most 600: give mod.music more than one piece")

    def make():
        rng, total, known = np.random.default_rng(seed), int(round(steps * every * RATE)), {}
        out = np.zeros(total + 14 * RATE)

        def one(plays, note, lasts):
            if not isinstance(plays, str):
                x = plays.samples if note == "x" else plays.pitch(_hz(where, note) / _hz(where, "c4")).samples
                return x[:12 * RATE]
            goes_on = KINDS[plays][1]
            x = tone(note, min(12.0, max(0.12, every * lasts * 0.97) if goes_on else max(1.2, every * (lasts + 3))), plays).samples
            return x * (1 if goes_on else 1.2)
        for plays, notes, long, loud in read:
            for again in range(0, steps, long):
                for at, lasts, together in notes:
                    if again + at >= steps:
                        break
                    hand = loud * (1 + 0.12 * rng.uniform(-1, 1)) * (1 if at % 4 == 0 else 0.86) / len(together) ** 0.6
                    begin = int((again + at) * every * RATE)
                    for note in together:
                        key = (id(plays), note, lasts)
                        if key not in known:
                            known[key] = one(plays, note, lasts)
                        x = known[key]
                        out[begin:begin + len(x)] += x * hand
        if echo:
            out = Sound(out, key="a song").echo(echo * 0.6, 1.4).samples
        if loop:                                       # what still sounds at the end goes on over the beginning
            rest = out[total:]
            out = out[:total].copy()
            for k in range(0, len(rest), total):
                part = rest[k:k + total]
                out[:len(part)] += part
        else:
            loudest = np.abs(out).max()
            out = out[:np.flatnonzero(np.abs(out) > loudest * 0.002)[-1] + 1]
        return level(out)
    return Sound(make=make, key=f"{_SELF} song {every} {[(p if isinstance(p, str) else _key(p), notes, loud) for p, notes, _, loud in read]} {loop} {echo} {seed}")


def _key(sound: Sound) -> str:
    return sound._changed("", lambda x: x).key
