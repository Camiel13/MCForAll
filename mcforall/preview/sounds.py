"""A picture of a sound, for who cannot hear it: how loud it is over time, and which tones it has."""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from ..sound.files import RATE, Sound
from ..sound.loudness import dbfs
from .render import sheet

WIDE, WAVE, TONES = 560, 70, 230
LOW, HIGH = 40.0, 16000.0
HEAT = np.array([(12, 10, 28), (72, 20, 98), (170, 50, 90), (240, 120, 50), (255, 240, 170)], float)


def tones(x, columns: int, rows: int) -> np.ndarray:
    """Loudness in dB under the loudest, per moment (columns) and per frequency (rows, from high to low, as an ear divides them)."""
    size = 4096
    padded = np.concatenate([np.zeros(size // 2), x, np.zeros(size)])
    edges = np.geomspace(LOW, HIGH, rows + 1) * size / RATE
    out = np.zeros((rows, columns))
    for c in range(columns):
        at = int(c / columns * len(x))
        # A short window for high tones and a long one for low tones: ticks stay sharp and hums stay thin
        for n, take in ((size, slice(0, rows // 2)), (size // 4, slice(rows // 2, rows))):
            middle = at + size // 2
            power = np.abs(np.fft.rfft(padded[middle - n // 2:middle + n // 2] * np.hanning(n), size)) / n
            for r in range(rows)[take]:
                a, b = edges[r], edges[r + 1]
                out[rows - 1 - r, c] = power[int(a):max(int(a) + 1, int(np.ceil(b)))].max()
    db = 20 * np.log10(out / (out.max() + 1e-12) + 1e-6)
    return np.clip(db, -60, 0)


def main_tone(x) -> float:
    """The frequency with the most energy, in Hz."""
    power = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2 if len(x) > 8 else np.zeros(1)
    return float(np.fft.rfftfreq(len(x), 1 / RATE)[int(power.argmax())]) if power.any() else 0.0


def draw(sound: Sound) -> Image.Image:
    x = np.asarray(sound.finished, float)
    image = Image.new("RGB", (WIDE + 44, WAVE + TONES + 18), (22, 24, 30))
    pen = ImageDraw.Draw(image)
    if not len(x):
        return image
    for c in range(WIDE):
        part = x[int(c / WIDE * len(x)):max(int(c / WIDE * len(x)) + 1, int((c + 1) / WIDE * len(x)))]
        pen.line([(44 + c, WAVE / 2 - part.max() * WAVE / 2), (44 + c, WAVE / 2 - part.min() * WAVE / 2)], fill=(120, 200, 230))
    db = np.repeat(np.repeat(tones(x, WIDE // 4, TONES // 2), 4, 1), 2, 0)
    heat = (db + 60) / 60 * (len(HEAT) - 1)
    low = np.minimum(heat.astype(int), len(HEAT) - 2)
    image.paste(Image.fromarray((HEAT[low] + (HEAT[low + 1] - HEAT[low]) * (heat - low)[..., None]).astype(np.uint8)), (44, WAVE))
    for hz in (100, 300, 1000, 3000, 10000):
        y = WAVE + TONES * (1 - np.log(hz / LOW) / np.log(HIGH / LOW))
        pen.line([(40, y), (44 + WIDE, y)], fill=(70, 74, 90))
        pen.text((4, y - 6), f"{hz}" if hz < 1000 else f"{hz // 1000}k", fill=(190, 194, 205))
    length = len(x) / RATE
    step = next(s for s in (0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10) if length / s <= 10)
    for i in range(int(length / step) + 1):
        c = 44 + int(i * step / length * WIDE)
        pen.line([(c, WAVE + TONES), (c, WAVE + TONES + 4)], fill=(190, 194, 205))
        pen.text((c + 2, WAVE + TONES + 4), f"{i * step:g}s", fill=(190, 194, 205))
    return image


def preview_music(piece, root: Path, cache: "Path | None" = None) -> list[Path]:
    """As of a sound: the picture of all tracks, and every one as a file."""
    if not piece.tracks:
        return []
    from ..project import SoundEntry
    return preview_sound(f"music_{piece.name}", SoundEntry(piece.tracks, 1, piece.volume, piece.title, 0, 0), root, cache)


def preview_sound(name: str, entry, root: Path, cache: "Path | None" = None) -> list[Path]:
    """The picture of all variants of a sound, and every variant as a file to listen to."""
    out = root / ".mcfa" / "preview"
    out.mkdir(parents=True, exist_ok=True)
    written = [out / f"sound_{name}.png"]
    labels = []
    for i, v in enumerate(entry.variants):
        x = np.asarray(v.finished, float)
        labels.append(f"{name} {i + 1}/{len(entry.variants)}: {len(x) / RATE:.2f}s, peak {dbfs(float(np.abs(x).max())) if len(x) else 0:.0f} dB, most at {main_tone(x):.0f} Hz")
        written.append(out / f"sound_{name}_{i}.ogg")
        written[-1].write_bytes(v.encoded(cache))
    sheet([draw(v) for v in entry.variants], labels, 2 if len(entry.variants) > 1 else 1).save(written[0])
    return written
