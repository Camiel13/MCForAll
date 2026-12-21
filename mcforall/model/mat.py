"""Materials: functions that paint a cube face.

Write your own as `def material(patch) -> colors_rgb`, returning an array of shape `(height, width, 3)` or
`(height, width, 4)` with values `0..255`. To add light on top, return `(colors_rgb, glow_rgb)` where `glow_rgb` is
also an RGB array of shape `(height, width, 3)` with values `0..255` (not a 2D mask).
"""
import numpy as np

from ..errors import McfaError
from .paint import hash01


def rgb(color) -> np.ndarray:
    """Turn "#rrggbb", "#rgb" or (r, g, b) into an array."""
    if isinstance(color, str):
        h = color.lstrip("#")
        h = "".join(c * 2 for c in h) if len(h) == 3 else h
        try:
            return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32)
        except ValueError:
            raise McfaError(f"color {color!r}", "not a valid color", 'use "#rrggbb" or (r, g, b)') from None
    return np.array(color, np.float32)


def color(base, grain: float = 0.10, shade: float = 0.22, edge: float = 0.12):
    """A plain surface with life in it: fine grain, darker towards the bottom of each face, soft edges.

    grain, shade and edge are strengths from 0 to 1.
    """
    base = rgb(base)

    def paint(p):
        side = p.face not in ("up", "down")
        light = 1.0 + (p.noise(1) - 0.5) * grain * 2
        if side:
            light = light * (1.0 + shade * (0.5 - p.v))
        light = np.where(p.edge() & (min(p.shape) > 2), light * (1.0 - edge), light)
        return base * light[..., None]
    return paint


def _ramp(value, *colors) -> np.ndarray:
    """Blend through colors: value 0 is the first, 1 the last."""
    stops = np.array([rgb(c) for c in colors])
    at = np.clip(value, 0, 1) * (len(stops) - 1)
    low = np.minimum(at.astype(int), len(stops) - 2)
    f = (at - low)[..., None]
    return stops[low] * (1 - f) + stops[low + 1] * f


def _split(made):
    return made if isinstance(made, tuple) else (made, None)


def scales(base, size: float = 4.0, shine: float = 0.5, shade: float = 0.2, crack=None, amount: float = 0.35, glow: bool = False,
           spot: float = 18.0, seed: int = 0):
    """Overlapping scales: dark where they tuck under the next row, a light lip, every scale a little different.

    size: pixels across one scale. shine: strength of the lips. crack: (dark, hot) colors of cracks between the scales,
    in spots of about `spot` pixels that cover `amount` (0..1) of the surface. glow: let the cracks give light.
    """
    base = rgb(base)
    crack = [rgb(c) for c in crack] if crack is not None else None

    def paint(p):
        a, b = p.flat()
        high = size * 0.85
        row = np.floor(b / high)
        col = np.floor(a / size + (row % 2) * 0.5)
        x = a / size + (row % 2) * 0.5 - col - 0.5
        y = b / high - row
        # Under the curved lip of a scale the next row shows, half a scale further
        below = y > 1.0 - 1.7 * x * x
        row2, shift = row + 1, ((row + 1) % 2) * 0.5
        col2 = np.floor(a / size + shift)
        x = np.where(below, a / size + shift - col2 - 0.5, x)
        row, col = np.where(below, row2, row), np.where(below, col2, col)
        y = b / high - row
        lip = 1.0 - 1.7 * x * x - y                    # distance to the lip of this scale, in rows
        texel = 1.0 / (p.density * high)               # one texel in rows
        own = hash01(col.astype(int) + 900, row.astype(int) + 900, np.full(p.shape, seed))
        light = 0.72 + 0.42 * np.clip(y + 0.15, 0, 1) + (own - 0.5) * 0.34
        light += shine * np.clip(1 - np.abs(lip - 1.3 * texel) / (1.1 * texel), 0, 1) * (1 - 1.6 * np.abs(x))
        seam = (lip < 0.75 * texel) | (np.abs(x) > 0.5 - 0.4 * texel)
        light = np.where(seam, 0.42, light)
        light *= 1.0 + (p.noise(seed + 1) - 0.5) * 0.14
        if p.face not in ("up", "down"):
            light *= 1.0 + shade * (0.5 - p.v)
        out = base * light[..., None]
        if crack is None:
            return out
        heat = p.cloud(spot, seed + 5) * 0.75 + p.cloud(spot / 3, seed + 6) * 0.25
        heat = np.clip((heat - (0.80 - 0.55 * amount)) / 0.16, 0, 1)
        near = np.clip(1 - (lip / (2.2 * texel)), 0, 1) * 0.35
        hot = np.where(seam, heat, near * heat)
        color = _ramp(hot, crack[0], crack[0] * 0.5 + crack[1] * 0.5, crack[1])
        out = out * (1 - hot[..., None]) + color * hot[..., None]
        return (out, color * (hot ** 1.4)[..., None] * 0.8) if glow else out
    return paint


def plates(base, size: float = 5.0, seam: float = 0.5, seed: int = 0):
    """Broad plates that overlap from front to back, for a belly or a throat. size: pixels per plate."""
    base = rgb(base)

    def paint(p):
        run = (p.z if p.face in ("up", "down", "east", "west") else p.y) / size
        f = run - np.floor(run)
        own = hash01(np.floor(run).astype(int) + 500, np.full(p.shape, seed))
        texel = 1.0 / (p.density * size)
        light = 0.82 + 0.3 * (1 - f) + (own - 0.5) * 0.16
        light = np.where(f > 1 - texel * 1.01, seam, light)
        light = np.where(f < texel * 1.01, light * 1.14, light)
        light *= 1 + (p.noise(seed + 2) - 0.5) * 0.12
        return base * light[..., None]
    return paint


def membrane(base, vein=None, edge=None, axis: str = "x", veins: float = 7.0, seed: int = 0):
    """Thin skin: cloudy, with veins that run along `axis` and thinner, lighter skin between them. `edge` colors the far side."""
    base = rgb(base)
    vein = rgb(vein) if vein is not None else base * 0.6
    edge = rgb(edge) if edge is not None else base

    def paint(p):
        a = {"x": p.x, "y": p.y, "z": p.z}[axis]
        across = {"x": p.z, "y": p.x, "z": p.x}[axis]
        t = p.along(axis)[..., None]
        out = (base * (1 - t) + edge * t) * (0.82 + 0.36 * p.cloud(9, seed) + 0.10 * (p.noise(seed) - 0.5))[..., None]
        wave = across + 1.6 * np.sin(a / 6.0 + seed) + 1.2 * p.cloud(12, seed + 3)
        d = np.abs(wave / veins - np.round(wave / veins)) * veins
        line = np.clip(1.25 - d * p.density / 1.2, 0, 1) * np.clip(1.15 - 0.7 * t[..., 0], 0, 1)
        return out * (1 - 0.75 * line[..., None]) + vein * 0.75 * line[..., None]
    return paint


def horn(base="#4a4038", tip="#c9b594", axis: str = "y", rings: float = 3.0, up: bool = True, seed: int = 0):
    """Horn that gets lighter towards its point, with growth rings. axis: the long side of the box. up: the point is at the high end."""
    base, tip = rgb(base), rgb(tip)

    def paint(p):
        t = p.along(axis) if up else 1 - p.along(axis)
        c = {"x": p.x, "y": p.y, "z": p.z}[axis]
        f = c / rings - np.floor(c / rings)
        light = np.where(f < 1.0 / (p.density * rings) * 1.01, 0.72, 0.96 + 0.16 * f) * (1 + (p.noise(seed) - 0.5) * 0.16)
        light *= np.where(p.edge() & (min(p.shape) > 3), 0.88, 1.0)
        return _ramp(t ** 1.3, base, tip) * light[..., None]
    return paint


def claw(base="#1d1a18", tip="#8d8375", axis: str = "z", up: bool = False, seed: int = 0):
    """A smooth, hard claw with a light ridge and a pale point. axis and up: see horn."""
    base, tip = rgb(base), rgb(tip)

    def paint(p):
        t = p.along(axis) if up else 1 - p.along(axis)
        ridge = 1 - np.abs(p.u - 0.5) * 2 if p.width <= p.height else 1 - np.abs(p.v - 0.5) * 2
        light = 0.82 + 0.34 * ridge + (p.noise(seed) - 0.5) * 0.08
        return _ramp(t ** 1.5, base, tip) * light[..., None]
    return paint


def ember(dark="#3a0d05", warm="#ff6a14", hot="#ffe27a", size: float = 7.0, strength: float = 0.8, heat: float = 0.5, seed: int = 0):
    """Glowing heat under a dark skin: cloudy spots from dark through warm to hot that give light. heat: 0..1, how much glows."""
    dark, warm, hot = rgb(dark), rgb(warm), rgb(hot)

    def paint(p):
        h = p.cloud(size, seed) * 0.65 + p.cloud(size / 2.5, seed + 1) * 0.35
        h = np.clip((h - (0.75 - 0.65 * heat)) / 0.45, 0, 1)
        h = h * (0.86 + 0.28 * p.noise(seed + 2))
        color = _ramp(h, dark, warm, hot)
        return color, color * (np.clip(h, 0, 1) ** 1.2)[..., None] * strength
    return paint


def eye(iris="#ff9a1f", hot="#fff0a0", pupil="#140602", lid="#0c0a0b", glow: float = 0.9, slit: bool = True):
    """One eye that fills a face: lid, glowing iris and a slit or round pupil. Put it on one face of a small box."""
    iris, hot, pupil, lid = rgb(iris), rgb(hot), rgb(pupil), rgb(lid)

    def paint(p):
        x, y = p.u * 2 - 1, p.v * 2 - 1
        r = np.sqrt(x * x + (y * 1.15) ** 2)
        color = _ramp(1 - r, iris * 0.75, iris, hot)
        hole = np.abs(x) < max(0.16, 0.9 / p.width) * (1.22 - 0.62 * np.abs(y)) if slit else r < 0.34
        black = hole if p.width >= 4 else np.zeros(p.shape, bool)
        closed = (r > 1.12) if min(p.shape) >= 4 else np.zeros(p.shape, bool)
        color = np.where(black[..., None], pupil, color)
        color = np.where(closed[..., None], lid, color)
        return color, np.where((black | closed)[..., None], 0, color) * glow
    return paint


def blend(first, second, where):
    """Two materials in one. where: a function patch -> array that is 0 for the first and 1 for the second."""
    def paint(p):
        (a, light_a), (b, light_b) = _split(first(p)), _split(second(p))
        w = np.clip(where(p), 0, 1)[..., None]
        out = np.asarray(a, np.float32)[..., :3] * (1 - w) + np.asarray(b, np.float32)[..., :3] * w
        if light_a is None and light_b is None:
            return out
        zero = np.zeros((*p.shape, 3), np.float32)
        return out, (zero if light_a is None else light_a) * (1 - w) + (zero if light_b is None else light_b) * w
    return paint


def glow(material, strength: float = 1.0, where=None):
    """Let a material give light in its own color. where: function patch -> array 0..1 that says how much."""
    def paint(p):
        color, light = _split(material(p))
        color = np.asarray(color, np.float32)
        w = strength * (np.clip(where(p), 0, 1) if where else np.ones(p.shape))
        return color, color[..., :3] * w[..., None] + (0 if light is None else light)
    return paint


def cut(material, shape):
    """Cut a shape out of a face, for membranes, fins and leaves. shape: function patch -> array, True where it stays."""
    def paint(p):
        color, light = _split(material(p))
        color = np.asarray(color, np.float32)[..., :3]
        out = np.dstack([np.broadcast_to(color, (*p.shape, 3)), np.where(shape(p), 255.0, 0.0)])
        return out if light is None else (out, light)
    return paint
