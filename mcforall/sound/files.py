"""Sounds as samples, and as .ogg files for both platforms."""
import hashlib
import math
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np

from ..errors import McfaError
from ..kept import UNKNOWN, kept

RATE = 44100
NOTES = {"c": -9, "d": -7, "e": -5, "f": -4, "g": -2, "a": 0, "b": 2}
_SELF = hashlib.sha256(b"".join(p.read_bytes() for p in sorted(Path(__file__).parent.glob("*.py")))).hexdigest()[:16]        # in the key of every sound: what was made by older code is made again


def _limits(what: str, value, least, most) -> None:
    """One number, or keys for what may change on the way."""
    values = [value] if isinstance(value, (int, float)) or what not in ("volume", "pitch") else [v for v in _keys(f"sound.{what}", value, 200)]
    if not all(isinstance(v, (int, float)) and least <= v <= most for v in values):
        raise McfaError(f"sound.{what}", f"{value!r} is not possible", f"use {least:g} to {most:g}")


def level(x) -> np.ndarray:
    """As loud as every other sound: the peak at 0.85, and lower for a tone that goes on, which an ear takes as louder than a tick. Only what has short
    peaks is pressed together for it: what goes on keeps its shape, however often it comes by here."""
    x = _soft_ends(_only(np.asarray(x, float), 25, RATE)) if len(x) else x          # nobody hears lower, and it costs loudness
    top = np.abs(x).max() if len(x) else 0
    if top <= 1e-9 or not np.isfinite(top):
        return x
    x = x / top * 0.85
    if (loud := _power(x)) < 0.24:                     # its peaks keep it quiet
        x = np.tanh(x / 0.85 * 1.4) / np.tanh(1.4) * 0.85
        x = _soft_ends(x - x.mean())
        loud = _power(x)
    return x * min(1.0, 0.24 / (loud + 1e-9))


def _power(x) -> float:
    """RMS of its loudest 0.4 seconds."""
    size = min(len(x), int(0.4 * RATE))
    power = np.concatenate([[0.0], np.cumsum(x * x)])
    return float(np.sqrt((power[size:] - power[:-size]).max() / size))


def quick(n: int) -> int:
    """The first length from n on that is made of twos, threes and fives. The sums over all frequencies go up to twenty times as fast then."""
    best = 1 << max(0, n - 1).bit_length()
    five = 1
    while five < best:
        three = five
        while three < best:
            best = min(best, three << max(0, -(-n // three) - 1).bit_length())
            three *= 3
        five *= 5
    return best


def _only(x, low: float, high: float) -> np.ndarray:
    """What lies between two frequencies. The silence behind it keeps the end from coming back at the start."""
    n = quick(len(x) + 4096)
    f = np.fft.rfftfreq(n, 1 / RATE)
    gain = 1 / np.sqrt((1 + (low / np.maximum(f, 1)) ** 6) * (1 + (f / high) ** 6))
    return np.fft.irfft(np.fft.rfft(x, n) * gain, n)[:len(x)]


def _soft_ends(x) -> np.ndarray:
    n = min(len(x) // 2, int(0.004 * RATE))
    x = x.copy()
    x[:n] *= np.linspace(0, 1, n)
    x[len(x) - n:] *= np.linspace(1, 0, n)
    return x


def _hz(where: str, v) -> float:
    if isinstance(v, str):
        m = re.fullmatch(r"([a-g])([#b]?)(-?\d)", v.lower())
        if not m:
            raise McfaError(where, f"{v!r} is not a note", 'write a letter, # or b when needed, and an octave: "a4", "c#5", "eb3"')
        return 440.0 * 2 ** ((NOTES[m[1]] + {"#": 1, "b": -1, "": 0}[m[2]]) / 12 + int(m[3]) - 4)
    v = float(v)
    if not 1 <= v <= 20000:
        raise McfaError(where, f"{v:g} Hz is not possible", "use 20 to 20000, or a note such as \"a4\"")
    return v


def _keys(where: str, v, n: int, hz: bool = False) -> np.ndarray:
    """One number, or keys from 0 to 1, as a value per sample. Between frequencies it goes as an ear hears it."""
    read = (lambda x: math.log(_hz(where, x))) if hz else float
    if isinstance(v, (int, float)) or hz and isinstance(v, str):
        out = np.full(n, read(v))
    else:
        try:
            points = sorted((float(at), read(x)) for at, x in v)
            if not points:
                raise ValueError
        except (TypeError, ValueError):
            raise McfaError(where, f"{v!r} is not a number and not a list of keys", "write 300, or [(0, 200), (0.4, 900), (1, 150)] with 0 for the start and 1 for the end") from None
        out = np.interp(np.linspace(0, 1, n), [p[0] for p in points], [p[1] for p in points])
    return np.exp(out) if hz else out


def _swept(x, gain, size: int = 1024) -> np.ndarray:
    """Noise through a filter that moves. gain: function (share of the sound, frequencies) -> loudness per frequency."""
    step, window = size // 4, np.hanning(size + 1)[:-1]
    padded = np.concatenate([np.zeros(size), x, np.zeros(size)])
    out, f = np.zeros(len(padded)), np.fft.rfftfreq(size, 1 / RATE)
    for i in range(0, len(padded) - size, step):
        u = min(1.0, max(0.0, (i - size / 2) / max(1, len(x))))
        out[i:i + size] += np.fft.irfft(np.fft.rfft(padded[i:i + size] * window) * gain(u, f), size) * window
    return out[size:size + len(x)] / 1.5


def _at(keys: np.ndarray, u: float) -> float:
    return float(keys[min(len(keys) - 1, int(u * len(keys)))])


class Sound:
    """One sound: mono samples from -1 to 1, or the bytes of an .ogg file. One channel, so that the game can place it.
    make: a function that returns the samples, called when they are needed. key: text that changes when the sound does.

    Every sound can be changed, and mixed with others: `sound.hit("metal") + sound.noise(0.4).volume(0.3).after(0.05)`. What comes out is made as
    loud as every other sound; give `volume` to mod.sound for something quiet."""

    def __init__(self, samples: "np.ndarray | None" = None, ogg: "bytes | None" = None, make=None, key: "str | None" = None, mixed: bool = False):
        self.ogg, self.key, self.mixed = ogg, key, mixed
        self._samples, self._make = samples, make

    def __repr__(self) -> str:
        return "<sound>"

    @property
    def samples(self) -> np.ndarray:
        if self._samples is None:
            if self._make:
                self._samples = self._make()
            else:
                from .loudness import decode_ogg
                x, rate, channels = decode_ogg(self.ogg)
                x = x.reshape(-1, channels).mean(axis=1)
                self._samples = np.interp(np.arange(int(len(x) * RATE / rate)) * rate / RATE, np.arange(len(x)), x)
        return self._samples

    @property
    def length(self) -> float:
        """Seconds."""
        return len(self.samples) / RATE if self._samples is not None else kept("length", (self.key or UNKNOWN,), lambda: len(self.samples) / RATE)

    @property
    def finished(self) -> np.ndarray:
        """The samples as they are shipped: a mix is made as loud as every other sound."""
        return level(self.samples) if self.mixed else self.samples

    # ---- what every sound can do ----

    def _changed(self, what: str, make) -> "Sound":
        if self.key is None:
            self.key = hashlib.sha256(self.ogg if self.ogg is not None else np.asarray(self.samples).tobytes()).hexdigest()
        return Sound(make=lambda: make(self.samples), key=f"{_SELF}({self.key}).{what}", mixed=True)

    def __add__(self, other: "Sound") -> "Sound":
        """Both at once."""
        if not isinstance(other, Sound):
            return NotImplemented
        second = other._changed("", lambda x: x)

        def mix(x):
            y = second.samples
            out = np.zeros(max(len(x), len(y)))
            out[:len(x)] += x
            out[:len(y)] += y
            return out
        return self._changed(f"+{second.key}", mix)

    def after(self, seconds: float) -> "Sound":
        """The same, so many seconds later, to put it behind another sound: `a + b.after(0.2)`."""
        _limits("after", seconds, 0, 30)
        return self._changed(f"after {seconds}", lambda x: np.concatenate([np.zeros(int(seconds * RATE)), x]))

    def volume(self, times) -> "Sound":
        """Quieter or louder than what it is mixed with, or keys for how loud it is from start to end: `volume([(0, 0), (0.7, 1), (1, 0)])` swells. On its own a
        number changes nothing: mod.sound has a volume of its own."""
        _limits("volume", times, 0, 20)
        return self._changed(f"volume {times}", lambda x: x * (times if isinstance(times, (int, float)) else _keys("sound.volume", times, len(x))))

    def pitch(self, times) -> "Sound":
        """Higher and shorter, or below 1 lower and longer, as a tape that runs faster or slower. 2 is one octave up. With keys it changes on the way:
        `pitch([(0, 1.2), (0.5, 1), (1, 0.7)])` passes by, `pitch([(0, 0.4), (1, 1.5)])` is an engine that starts."""
        _limits("pitch", times, 0.1, 10)

        def make(x):
            if isinstance(times, (int, float)):
                return np.interp(np.arange(0, len(x) - 1, times), np.arange(len(x)), _only(x, 0, RATE / 2.2 / times))
            fast = _keys("sound.pitch", times, len(x))
            at = np.cumsum(1 / fast)                   # when each sample is heard
            return np.interp(np.arange(int(at[-1])), at, _only(x, 0, RATE / 2.2 / max(1.0, fast.max())))
        return self._changed(f"pitch {times}", make)

    def only(self, low=0, high=22050) -> "Sound":
        """Keep what lies between two frequencies in Hz. `only(high=500)` is behind a wall or under water, `only(low=1500)` is thin and small. Keys open or close it on the
        way: `only(high=[(0, 200), (0.4, 6000), (1, 300)])`. low, high: in Hz; None leaves that side as it is."""
        if isinstance(low, (int, float)) and isinstance(high, (int, float)):
            if not 0 <= low < high:
                raise McfaError("sound.only", f"low={low}, high={high} is not possible", "low has to be below high, both in Hz")
            return self._changed(f"only {low} {high}", lambda x: _only(x, low, high))
        ends = [_keys("sound.only", v, 400, hz=True) for v in (low or 1, 20000 if high is None else min(high, 20000) if isinstance(high, (int, float)) else high)]
        if (ends[1] <= ends[0]).any():
            raise McfaError("sound.only", "high is not above low everywhere", "give keys that do not cross, both in Hz")
        return self._changed(f"only {low} {high}", lambda x: _swept(x, lambda u, f: 1 / np.sqrt((1 + (_at(ends[0], u) / np.maximum(f, 1)) ** 6) * (1 + (f / _at(ends[1], u)) ** 6))))

    def far(self, blocks: float = 80) -> "Sound":
        """As it is heard from so many blocks away: the air has taken the high tones, and it comes back from everywhere. For what carries far, mod.sound makes this by itself with
        `far=`."""
        _limits("far", blocks, 0, 1000)
        return self.only(high=max(160.0, 14000 / (1 + (blocks / 14) ** 1.25))).echo(min(0.85, 0.25 + blocks / 220), min(3.0, 0.7 + blocks / 90)).fade(min(0.08, blocks / 2500))

    def crowd(self, many: int = 5, over: float = 0.3, vary: float = 0.25, seed: int = 1) -> "Sound":
        """So many of them at about the same time, no two the same: an army that shouts, birds, a volley of arrows, a choir. over: the seconds in which they begin. vary: 0 to 1, how
        much they differ in pitch and loudness."""
        _limits("crowd", many, 1, 60)
        _limits("crowd", over, 0, 10)
        _limits("crowd", vary, 0, 1)

        def make(x):
            rng = np.random.default_rng(seed)
            out = np.zeros(int(over * RATE) + int(len(x) * 2 ** (vary * 0.6)) + 2)
            for _ in range(int(many)):
                a, b, c = rng.uniform(-1, 1, 3)
                one = np.interp(np.arange(0, len(x) - 1, 2 ** (a * vary * 0.6)), np.arange(len(x)), x) * (1 + 0.8 * vary * b)
                at = int((c + 1) / 2 * over * RATE)
                one = one[:len(out) - at]
                out[at:at + len(one)] += one
            return out / many ** 0.5
        return self._changed(f"crowd {many} {over} {vary} {seed}", make)

    def fade(self, begin: float = 0.0, end: float = 0.0) -> "Sound":
        """Come up in the first `begin` seconds, and go away in the last `end`."""
        _limits("fade", begin, 0, 30)
        _limits("fade", end, 0, 30)

        def make(x):
            t = np.arange(len(x)) / RATE
            return x * np.clip(t / begin if begin else 1, 0, 1) * np.clip((len(x) / RATE - t) / end if end else 1, 0, 1)
        return self._changed(f"fade {begin} {end}", make)

    def cut(self, start: float = 0.0, end: "float | None" = None) -> "Sound":
        """Only a piece of it, from `start` to `end` in seconds."""
        if start < 0 or end is not None and end <= start:
            raise McfaError("sound.cut", f"start={start}, end={end} is not possible", "end has to be after start")
        return self._changed(f"cut {start} {end}", lambda x: _soft_ends(x[int(start * RATE):None if end is None else int(end * RATE)]))

    def echo(self, amount: float = 0.35, length: float = 0.8) -> "Sound":
        """The place where it sounds. length: seconds: 0.3 is a room, 0.8 a hall or a wood, 2.5 a cave. amount: 0 to 1."""
        _limits("echo", amount, 0, 1)
        _limits("echo", length, 0.05, 6)

        def make(x):
            rng, t = np.random.default_rng(7), np.arange(int(length * RATE)) / RATE
            tail = _only(rng.normal(size=len(t)), 120, 3200) * np.exp(-t / (length / 5)) * (t > 0.012)
            n = quick(len(x) + len(t))
            wet = np.fft.irfft(np.fft.rfft(x, n) * np.fft.rfft(tail / (np.sqrt((tail ** 2).sum()) + 1e-9), n), n)[:len(x) + len(t)]
            return np.concatenate([x, np.zeros(len(t))]) * (1 - amount * 0.4) + wet * amount * 1.3
        return self._changed(f"echo {amount} {length}", make)

    def repeat(self, times: int, every: float, vary: float = 0.15, seed: int = 1) -> "Sound":
        """Again and again, `every` so many seconds. vary: 0 to 1, how much each one differs in pitch, loudness and moment: 0 is a machine."""
        _limits("repeat", times, 1, 200)
        _limits("repeat", every, 0.005, 10)
        _limits("repeat", vary, 0, 1)

        def make(x):
            rng, out = np.random.default_rng(seed), np.zeros(int((times * every + vary * every) * RATE) + int(len(x) * (1 + vary)) + 2)
            for i in range(times):
                a, b, c = rng.uniform(-1, 1, 3) * vary
                one = np.interp(np.arange(0, len(x) - 1, 2 ** (a * 0.6)), np.arange(len(x)), x) * (1 + 0.6 * b)
                at = int(max(0, i + 0.5 * c) * every * RATE)
                one = one[:len(out) - at]
                out[at:at + len(one)] += one
            return out[:np.flatnonzero(np.abs(out) > 1e-5)[-1] + 1] if np.abs(out).max() > 1e-5 else out
        return self._changed(f"repeat {times} {every} {vary} {seed}", make)

    def rough(self, amount: float = 0.5) -> "Sound":
        """Overdriven, as something too loud for its throat or its speaker. amount: 0 to 1."""
        _limits("rough", amount, 0, 1)
        return self._changed(f"rough {amount}", lambda x: np.tanh(x / (np.abs(x).max() + 1e-9) * (1 + 9 * amount)) * np.abs(x).max())

    def shake(self, rate: float = 8, depth: float = 0.5) -> "Sound":
        """Louder and quieter so many times per second: a helicopter, a purr, a charm that hums. depth: 0 to 1."""
        _limits("shake", rate, 0.1, 200)
        _limits("shake", depth, 0, 1)
        return self._changed(f"shake {rate} {depth}", lambda x: x * (1 - depth * (0.5 - 0.5 * np.cos(2 * np.pi * rate * np.arange(len(x)) / RATE))))

    def reverse(self) -> "Sound":
        """From the end to the start: something that gathers strength."""
        return self._changed("reverse", lambda x: x[::-1].copy())

    def looped(self, blend: float = 0.3) -> "Sound":
        """Without a seam when it starts again, for a sound that goes on: its last `blend` seconds flow into its start, so it gets that much shorter."""
        _limits("looped", blend, 0.01, 5)

        def make(x):
            n = min(int(blend * RATE), len(x) // 3)
            w = np.sqrt(np.linspace(0, 1, n))
            out = x[:len(x) - n].copy()
            out[:n] = out[:n] * w + x[len(x) - n:] * w[::-1]
            return out
        return self._changed(f"looped {blend}", make)

    def encoded(self, cache: "Path | None" = None) -> bytes:
        """The .ogg file. cache: folder that remembers earlier results, because encoding is slow."""
        if self.ogg is not None:
            return self.ogg
        raw = None if self.key else self._raw()
        file = cache / f"{hashlib.sha256(self.key.encode() if self.key else raw).hexdigest()[:24]}.ogg" if cache else None
        if file and file.is_file():
            return file.read_bytes()
        raw = raw or self._raw()
        tool = shutil.which("ffmpeg")
        if not tool:
            raise McfaError("sound", "ffmpeg is needed to write .ogg files and is not installed",
                            "install it (Debian: sudo apt install ffmpeg), or use sound.from_file with an .ogg of your own")
        run = subprocess.run([tool, "-v", "error", "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", "-", "-c:a", "libvorbis", "-q:a", "3",
                              "-map_metadata", "-1", "-fflags", "+bitexact", "-flags:a", "+bitexact", "-f", "ogg", "-"], input=raw, capture_output=True)
        if run.returncode or not run.stdout:
            raise McfaError("sound", f"ffmpeg failed: {run.stderr.decode(errors='replace').strip()[:200]}", "check that this ffmpeg has libvorbis")
        if file:
            cache.mkdir(parents=True, exist_ok=True)
            file.write_bytes(run.stdout)
        return run.stdout

    def _raw(self) -> bytes:
        return np.clip(np.round(self.finished * 32767), -32768, 32767).astype("<i2").tobytes()


def from_file(path) -> Sound:
    """An .ogg file (Vorbis, one channel) from your project. Use only sounds that you may share."""
    from ..project import own_file
    path = own_file(path)
    data = path.read_bytes() if path.is_file() else b""
    if not data:
        raise McfaError(f"sound {path}", "the file does not exist or is empty", "give a path to an .ogg file")
    if data[:4] != b"OggS" or b"\x01vorbis" not in data[:128]:
        raise McfaError(f"sound {path}", "this is not an Ogg Vorbis file", "convert it, for example: ffmpeg -i in.wav -ac 1 -c:a libvorbis out.ogg")
    return Sound(ogg=data)
