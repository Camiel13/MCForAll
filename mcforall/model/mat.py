"""Materials: functions that paint a cube face.

Write your own as `def material(patch) -> colors_rgb`, returning an array of shape `(height, width, 3)` or
`(height, width, 4)` with values `0..255`. To add light on top, return `(colors_rgb, glow_rgb)` where `glow_rgb` is
also an RGB array of shape `(height, width, 3)` with values `0..255` (not a 2D mask).
"""
import colorsys
import math
from pathlib import Path
from typing import NamedTuple

import numpy as np

from ..errors import McfaError
from .geometry import OF_BODY
from .paint import bright, hash01

WARM = np.array([1.1, 1.0, 0.86], np.float32)      # a darker tone of a color is also a little cooler, and a lighter one a little warmer


def rgb(color) -> np.ndarray:
    """Turn "#rrggbb", "#rgb" or (r, g, b) into an array."""
    if isinstance(color, str):
        h = color.lstrip("#")
        h = "".join(c * 2 for c in h) if len(h) == 3 else h
        try:
            return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32)
        except ValueError:
            raise McfaError(f"color {color!r}", "not a valid color", 'use "#rrggbb" or (r, g, b)') from None
    made = np.array(color, np.float32) if isinstance(color, (tuple, list, np.ndarray)) else np.zeros(0)
    if made.shape != (3,):
        raise McfaError(f"color {color!r}", "not a valid color", 'use "#rrggbb" or (r, g, b)')
    return made


class Palette(NamedTuple):
    """Colors that belong together, from mat.palette, as "#rrggbb": shadow, base, light and accent."""
    shadow: str
    base: str
    light: str
    accent: str


def palette(base, shift: float = 18.0, spread: float = 0.35) -> Palette:
    """Make a shadow, a light and an accent that go with a color. Shadows turn towards blue and lights towards yellow, as in
    daylight, so a model does not look like one color with black mixed in.

    shift: degrees that the hue turns. spread: how much darker and lighter, 0 to 1. The accent lies across the color wheel; use it
    for little: eyes, a gem, a ribbon. Example: P = mat.palette("#4a6b3c"); SKIN, BELLY = mat.scales(P.base), mat.plates(P.light)
    """
    if not 0 <= spread <= 1:
        raise McfaError("palette", f"spread {spread!r} is not possible", "use 0 (all the same) to 1 (black to white)")
    h, l, s = colorsys.rgb_to_hls(*(rgb(base) / 255.0).tolist())
    s = min(s, 1.0)

    def turned(goal, amount):
        way = (goal - h + 0.5) % 1.0 - 0.5
        return (h + max(-amount, min(amount, way))) % 1.0

    def made(hue, light, full) -> str:
        r, g, b = colorsys.hls_to_rgb(hue, min(0.96, max(0.03, light)), min(1.0, max(0.0, full)))
        return "#" + "".join(f"{round(v * 255):02x}" for v in (r, g, b))
    turn = shift / 360
    return Palette(made(turned(0.66, turn), l * (1 - spread), s * 0.85), made(h, l, s), made(turned(0.14, turn), l + (1 - l) * spread, s * 0.92),
                   made(h + 0.5 - turn, max(0.45, min(0.62, l + 0.1)), max(0.55, s)))


def _lit(base, light) -> np.ndarray:
    """A color in lighter and darker tones. light: array around 1."""
    return bright(base * np.maximum(light, 0)[..., None] ** WARM)


def color(base, grain: float = 0.10, shade: "float | None" = None, edge: "float | None" = None):
    """A plain surface with life in it: fine grain, and on request darker towards the bottom of each face, and darker edges.

    grain, shade and edge are strengths from 0 to 1. Leave shade and edge out: the model paints light and shadow itself.
    With Model(shade=0) they are 0.22 and 0.12.
    """
    base, asked = rgb(base), (shade, edge)

    def paint(p):
        shade, edge = (v if v is not None else 0.0 if p.shaded else old for v, old in zip(asked, (0.22, 0.12)))
        side = p.face not in ("up", "down")
        light = 1.0 + (p.grain(1) - 0.5) * grain * 2
        if side:
            light = light * (1.0 + shade * (0.5 - p.v))
        light = np.where(p.edge() & (min(p.shape) > 2), light * (1.0 - edge), light)
        return _lit(base, light)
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


def scales(base, size: float = 4.0, shine: float = 0.5, shade: "float | None" = None, crack=None, amount: float = 0.35, glow: bool = False,
           spot: float = 18.0, seed: int = 0, contrast: float = 0.8):
    """Overlapping scales: dark where they tuck under the next row, a light lip, every scale a little different.

    size: pixels across one scale. shine: strength of the lips. contrast: how much light and dark differ, 0 to 1.5. crack: (dark, hot) colors of
    cracks between the scales, in spots of about `spot` pixels that cover `amount` (0..1) of the surface. glow: let the cracks give light.
    """
    base = rgb(base)
    crack = [rgb(c) for c in crack] if crack is not None else None
    asked = shade

    def paint(p):
        shade = asked if asked is not None else 0.0 if p.shaded else 0.2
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
        out = _lit(base, 1 + (light - 1) * contrast)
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


def plates(base, size: float = 5.0, seam: float = 0.5, seed: int = 0, contrast: float = 1.0):
    """Broad plates that overlap from front to back, for a belly or a throat. size: pixels per plate. contrast: see scales. seam: the color between them."""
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
        return _lit(base, 1 + (light - 1) * contrast)
    return paint


def membrane(base, vein=None, edge=None, axis: str = "x", veins: float = 7.0, seed: int = 0):
    """Thin skin: cloudy, with veins that run along `axis` and thinner, lighter skin between them. `edge` colors the far side. vein: the color of the veins."""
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


def fur(base, length: float = 3.5, contrast: float = 1.0, tip=None, seed: int = 0):
    """Short hair in locks that hang down on the sides and lie to the back on top.

    length: pixels of a lock; 2 is a shaved coat, 6 is shaggy. tip: color of the ends (default a lighter tone). contrast: see scales.
    """
    base = rgb(base)
    tip = rgb(tip) if tip is not None else None

    def paint(p):
        a, b = p.flat()
        wide = max(1.0 / p.density, 0.5)
        col = np.floor(a / wide + 1000.001)
        clump = np.floor(a / 2.6 + 1000.0 + 0.8 * p.cloud(5, seed + 4))        # locks next to each other start at about the same height
        start = hash01(clump.astype(int), np.full(p.shape, seed)) + 0.45 * hash01(col.astype(int), np.full(p.shape, seed + 1))
        run = b / length + start * 2
        f = run - np.floor(run)
        own = hash01(col.astype(int), np.floor(run).astype(int) + 900, np.full(p.shape, seed + 2))
        light = 0.90 + 0.17 * f + (own - 0.5) * 0.16
        light = np.where(f > 1 - 1.01 / (p.density * length), light * 1.05, light)
        light = np.where(f < 1.01 / (p.density * length), light * 0.86, light)          # shadow under the lock above
        light += (p.cloud(8, seed + 3) - 0.5) * 0.16
        out = _lit(base, 1 + (light - 1) * contrast)
        if tip is not None:
            w = (np.clip((f - 0.45) / 0.55, 0, 1) * 0.8)[..., None]
            out = out * (1 - w) + _lit(tip, 1 + (light - 1) * contrast) * w
        return out
    return paint


def feathers(base, size: float = 4.0, tip=None, contrast: float = 1.0, seed: int = 0):
    """Rows of long, round feathers with a shaft, that lie over each other like tiles. size: pixels across one feather.
    tip: color of the ends, such as white or black (default a darker tone). contrast: see scales."""
    base = rgb(base)
    tip = rgb(tip) if tip is not None else None

    def paint(p):
        a, b = p.flat()
        high = size * 1.25
        row = np.floor(b / high)
        x = a / size + (row % 2) * 0.5
        col, x = np.floor(x), x - np.floor(x) - 0.5
        y = b / high - row
        below = y > 1.0 - 1.9 * x * x                                           # past the round end the next row shows
        x2 = a / size + ((row + 1) % 2) * 0.5
        row, col = np.where(below, row + 1, row), np.where(below, np.floor(x2), col)
        x = np.where(below, x2 - np.floor(x2) - 0.5, x)
        y = b / high - row
        end = 1.0 - 1.9 * x * x - y                                             # distance to the end of this feather, in rows
        texel = 1.0 / (p.density * high)
        own = hash01(col.astype(int) + 900, row.astype(int) + 900, np.full(p.shape, seed))
        light = 0.92 + 0.12 * np.clip(y, 0, 1) + (own - 0.5) * 0.2
        light = np.where(np.abs(x) < 0.55 / (p.density * size), light * 1.1, light)          # the shaft
        light = np.where(end < 0.8 * texel, light * 0.74, light)
        w = np.clip(1 - end / 0.34, 0, 1) if tip is not None else np.zeros(p.shape)
        light = light if tip is not None else light - 0.08 * np.clip(1 - end / 0.34, 0, 1)
        out = _lit(base, 1 + (light - 1) * contrast)
        return out if tip is None else out * (1 - w[..., None]) + _lit(tip, 1 + (light - 1) * contrast) * w[..., None]
    return paint


def feather(base, tip=None, bars=None, bar: float = 5.0, tips: float = 0.25, seed: int = 0):
    """One feather that fills a flat box, with a shaft, fine barbs and a round end: for wings (rig.feathered), a tail, a crest, a quill, a hat.

    The shaft runs along the longest side, and the round end is at the far end from the pivot of its bone, or at the high end. tip: color of the last part, `tips` of its length.
    bars: color of bands across it, `bar` pixels apart. Example, a tail feather: `bone.box((4, 0, 14), {"up": mat.feather("#7a4a2a", "#f0e6d0")}, center=(0, 9, 7))`.
    """
    base = rgb(base)
    tip, bars = (rgb(c) if c is not None else None for c in (tip, bars))

    def paint(p):
        way = p.longest
        t = p.along(way)
        if p.root is not None and p.root["xyz".index(way)] > sum(p.span(way)) / 2:
            t = 1 - t
        wide = next(a for a in "xzy" if a != way and p.long(a) > 0.01)
        s, long = 2 * p.along(wide) - 1, max(p.long(way), 1e-6)
        end = min(0.45, 0.6 * p.long(wide) / long)                                   # as round as it is wide
        stays = np.abs(s) <= np.sqrt(np.clip(1 - (np.clip(t - (1 - end), 0, 1) / end) ** 2, 0, 1)) + 0.02
        barbs = np.sin((t * long * 1.6 + np.abs(s) * p.long(wide) * 0.9) * 2.4 + seed)
        light = 1.02 + 0.05 * barbs - 0.16 * np.abs(s) ** 2 + (p.grain(seed) - 0.5) * 0.1 - 0.12 * np.clip(1 - t * 3, 0, 1)
        out = np.broadcast_to(base, (*p.shape, 3))
        if bars is not None:
            on = _soft((np.sin(t * long / bar * math.tau - np.abs(s) * 1.2 + seed) - 0.2) * 2.2)[..., None]
            out = out * (1 - on) + bars * on
        if tip is not None:
            on = _soft((t - (1 - tips) + 0.05 * barbs) * long * 0.6 + 0.5)[..., None]
            out = out * (1 - on) + tip * on
        shaft = np.abs(s) * p.long(wide) / 2 < 0.55 / p.density
        out = _lit(out, np.where(shaft, light * 1.22, light))
        return np.dstack([out, np.where(stays, 255.0, 0.0)])
    return paint


def _soft(u) -> np.ndarray:
    return np.clip(u, 0, 1)


def cloth(base, fold: float = 5.0, contrast: float = 1.0, seed: int = 0):
    """Woven cloth with soft folds that hang down: clothes, flags, cushions. fold: pixels from one fold to the next, 0 for none.
    contrast: see scales."""
    base = rgb(base)

    def paint(p):
        a, b = p.flat()
        i, j = (np.floor(v * min(p.density, 2) + 1000.001).astype(int) for v in (a, b))
        light = 1.0 + np.where((i + j) % 2 == 0, 0.025, -0.025) + (p.grain(seed) - 0.5) * 0.06
        if fold and p.face not in ("up", "down"):
            wave = a / fold + 0.9 * p.cloud(fold * 2.5, seed + 1) + 0.02 * b
            light += 0.13 * np.sin(wave * 2 * np.pi)
        else:
            light += (p.cloud(max(fold, 3.0), seed + 1) - 0.5) * 0.14
        return _lit(base, 1 + (light - 1) * contrast)
    return paint


def metal(base="#8a9099", shine: float = 0.5, contrast: float = 1.0, seed: int = 0):
    """Brushed metal: fine lines along the box, and a soft band of light over every face. shine: strength of that band, 0 to 1.
    contrast: see scales. With mat.worn it gets bare edges."""
    base = rgb(base)

    def paint(p):
        a, b = p.flat()
        long, across = (a, b) if p.width >= p.height else (b, a)
        line = np.floor(across * min(p.density, 2) + 1000.001).astype(int)
        part = np.floor(long / 5.0 + 1000 + hash01(line, np.full(p.shape, seed)) * 7).astype(int)
        light = 0.97 + (hash01(line, part, np.full(p.shape, seed + 1)) - 0.5) * 0.10 + (p.cloud(7, seed + 2) - 0.5) * 0.08
        band = p.v + 0.35 * (p.u - 0.5) if p.face not in ("up", "down") else 0.5 * (p.u + p.v)
        light += 0.42 * shine * np.exp(-((band - 0.27) / 0.13) ** 2) + 0.16 * shine * np.exp(-((band - 0.62) / 0.06) ** 2) - 0.10 * shine
        return _lit(base, 1 + (light - 1) * contrast)
    return paint


def wood(base="#8a5f38", plank: float = 0.0, axis: "str | None" = None, contrast: float = 1.0, seed: int = 0):
    """Wood with its grain along the longest side of the box, and rings on the ends.

    plank: pixels per plank, with a dark line in between; 0 for one piece. axis: "x", "y" or "z", when the grain should run another
    way. contrast: see scales.
    """
    base = rgb(base)

    def paint(p):
        way = axis or p.longest
        long = {"x": p.x, "y": p.y, "z": p.z}[way]
        face = {"north": "z", "south": "z", "east": "x", "west": "x", "up": "y", "down": "y"}[p.face]
        others = [k for k in "xyz" if k not in (way, face)]
        across = {"x": p.x, "y": p.y, "z": p.z}[others[0]]
        board = np.floor(across / plank + 500.0) if plank else np.zeros(p.shape)
        own = hash01(board.astype(int), np.full(p.shape, seed + 7))
        light = 1.0 + (own - 0.5) * (0.22 if plank else 0.0)
        if face == way:                                                         # the end of a beam
            other = {"x": p.x, "y": p.y, "z": p.z}[others[1]]
            ring = np.hypot(across - across.mean(), other - other.mean()) * 1.0 + 0.8 * p.cloud(4, seed)
            light += 0.10 * np.sin(ring * 2 * np.pi / 1.9) + 0.04
        else:
            bend = 1.3 * p.cloud(9, seed) + own * 9
            wave = across + bend + 0.03 * long
            line = np.abs(wave / 1.7 - np.round(wave / 1.7)) * 1.7
            light += np.where(line < 0.55 / min(p.density, 2) + 0.12, -0.13, 0.03)
            streak = np.floor(across * min(p.density, 2) + 1000.001).astype(int), np.floor(long / 6 + 500 + hash01(np.floor(across * 2 + 1000).astype(int)) * 5).astype(int)
            light += (hash01(*streak, np.full(p.shape, seed + 1)) - 0.5) * 0.12
        if plank and face != way:
            f = across / plank + 500.0 - board
            light = np.where(f < 1.01 / (p.density * plank), 0.62, light)
        return _lit(base, 1 + (light - 1) * contrast)
    return paint


def stone(base="#83858a", size: float = 5.0, crack: float = 0.35, contrast: float = 1.0, seed: int = 0):
    """Rock in a few flat tones, with cracks. size: pixels of a patch. crack: 0 (none) to 1. contrast: see scales."""
    base = rgb(base)

    def paint(p):
        h = p.cloud(size, seed) * 0.6 + p.cloud(size / 2.4, seed + 1) * 0.4 + (p.grain(seed + 2) - 0.5) * 0.10
        light = 0.84 + 0.075 * np.floor(np.clip(h, 0.15, 0.85) * 6)
        a, b = p.flat()
        # Two sets of crooked lines, each of them only here and there
        for k, line in enumerate((a + 0.5 * b, a - 0.8 * b)):
            line = line / (size * 2.2) + 1.1 * p.cloud(size * 0.8, seed + 3 + k)
            near = np.abs(line - np.round(line)) * size * 1.6
            there = p.cloud(size * 1.5, seed + 5 + k) < 0.30 + 0.35 * crack
            light = np.where((near < 0.30) & there & (crack > 0), 0.66, light)
        return _lit(base, 1 + (light - 1) * contrast)
    return paint


def _cells(p, size: float, seed: int):
    """Divide space in cells around loose points, so that a pattern runs on over edges and boxes: how far each texel is from its point, how far from the
    border with the next cell (both in pixels), the number of the cell from 0 to 1, and where in the cell it is (x, y, z in cells)."""
    at = np.stack([p.x, p.y, p.z]) / size + 500.0
    low = np.floor(at).astype(int)
    step = np.stack(np.meshgrid(*[np.arange(-1, 2)] * 3, indexing="ij")).reshape(3, 27, 1, 1)
    grid = low[:, None] + step
    points = np.stack([hash01(*grid, np.full(grid.shape[1:], seed + k)) for k in range(3)]) + grid
    away = ((points - at[:, None]) ** 2).sum(0)
    first = away.argmin(0)[None]
    near = np.take_along_axis(away, first, 0)
    point = np.take_along_axis(points, first[None], 1)
    # The border between two points is the plane in the middle; the nearest of those planes counts
    apart = np.sqrt(((points - point) ** 2).sum(0))
    np.put_along_axis(apart, first, 1.0, 0)
    gap = (away - near) / (2 * apart)
    np.put_along_axis(gap, first, 9.0, 0)
    mine = np.take_along_axis(grid, first[None], 1)[:, 0]
    return np.sqrt(near[0]) * size, gap.min(0) * size, hash01(*mine, np.full(p.shape, seed + 9)), at - point[:, 0]


def _each(given):
    """What fills the parts of a pattern: a material, a color, or a list of colors of which every part gets one. Gives (patch, number 0..1) -> (color, light)."""
    if isinstance(given, (list, tuple)) and given and not all(isinstance(v, (int, float)) for v in given):
        made = [_material(m) for m in given]

        def pick(p, own):
            which = np.minimum((own * len(made)).astype(int), len(made) - 1)
            out, light = np.zeros((*p.shape, 3), np.float32), None
            for k in np.unique(which):
                color, glowing = _split(made[k](p))
                here = (which == k)[..., None]
                out = np.where(here, np.asarray(color, np.float32)[..., :3], out)
                if glowing is not None:
                    light = np.where(here, glowing, np.zeros_like(out) if light is None else light)
            return out, light
        return pick
    one = _material(given)
    return lambda p, own: (lambda c, g: (np.asarray(c, np.float32)[..., :3], g))(*_split(one(p)))


def _seamed(p, fill, own, light, seam, gap):
    """Parts in their light, with `gap` (a material, or None for darker) where seam is 1."""
    out, shine = fill(p, own)
    out = bright(out * np.maximum(light, 0)[..., None] ** WARM)
    w = seam[..., None].astype(np.float32)
    if gap is None:
        return out * (1 - 0.5 * w) if shine is None else (out * (1 - 0.5 * w), shine * (1 - w))
    under, hot = _split(gap(p))
    out = out * (1 - w) + np.asarray(under, np.float32)[..., :3] * w
    if shine is None and hot is None:
        return out
    return out, (0 if shine is None else shine * (1 - w)) + (0 if hot is None else hot * w)


def cells(base, size: float = 5.0, gap: float = 0.8, seam=None, vary: float = 0.2, bulge: float = 0.3, seed: int = 0):
    """Uneven cells next to each other: cobbles, a giraffe, a turtle shell, cracked mud, a mosaic, lava with a crust.

    base: a color or material, or a list of them of which every cell gets one. size: pixels across a cell. gap: pixels between them. seam: color or
    material in between, such as mat.glow("#ff7a1a") (default darker). vary: how much cells differ. bulge: 0 is flat, 1 round like pebbles.
    """
    fill, between = _each(base), None if seam is None else _material(seam)
    if size <= 0 or gap < 0:
        raise McfaError("cells", f"size={size}, gap={gap} is not possible", "use a size above 0 and a gap of 0 or more")

    def paint(p):
        near, border, own, _ = _cells(p, size, seed)
        light = 1 + (hash01((own * 65535).astype(int), np.full(p.shape, seed)) - 0.5) * 2 * vary + bulge * (0.42 - 0.9 * near / size)
        light *= 1 + (p.grain(seed + 2) - 0.5) * 0.10
        return _seamed(p, fill, own, light, border < max(gap / 2, 0.35 / p.density) if gap else np.zeros(p.shape, bool), between)
    return paint


def bricks(base="#9a5b45", wide: float = 8.0, high: float = 4.0, gap: float = 1.0, seam=None, shift: float = 0.5, vary: float = 0.2, rivets: bool = False, seed: int = 0):
    """Even parts in rows: bricks, tiles, roof slates, panels of a machine, patchwork.

    base: a color or material, or a list of which every part gets one. wide, high: pixels of one part with its gap. seam: color or material in between (default
    darker). shift: how far every other row lies aside; 0 for tiles. rivets: a nail in every corner, for `mat.bricks(mat.metal(), 12, 12, shift=0, rivets=True)`.
    """
    fill, between = _each(base), None if seam is None else _material(seam)
    if wide <= 0 or high <= 0:
        raise McfaError("bricks", f"wide={wide}, high={high} is not possible", "use sizes above 0")

    def paint(p):
        a, b = p.flat()
        row = np.floor(b / high + 500.0)
        run = a / wide + (row % 2) * shift + 500.0
        col = np.floor(run)
        x, y = (run - col) * wide, (b / high + 500.0 - row) * high                 # pixels from its left and its top
        own = hash01(col.astype(int), row.astype(int), np.full(p.shape, seed))
        texel = 1 / p.density
        line = max(gap, texel * 0.99) if gap else 0
        seams = (x < line) | (y < line)
        light = 1 + (own - 0.5) * 2 * vary + (p.grain(seed + 1) - 0.5) * 0.10
        light = np.where((y < line + texel) | (x < line + texel), light * 1.10, light)
        light = np.where((y > high - texel * 1.01) | (x > wide - texel * 1.01), light * 0.86, light)
        if rivets:
            off = np.hypot(np.minimum(x - line, wide - x) - 1.6, np.minimum(y - line, high - y) - 1.6)
            light = np.where(off < max(0.62, 0.55 * texel), 1.32, np.where(off < max(1.15, 1.2 * texel), light * 0.8, light))
        return _seamed(p, fill, own, light, seams, between)
    return paint


def skin(base="#c08a6a", flush=None, wrinkle: float = 0.3, contrast: float = 1.0, seed: int = 0):
    """Bare skin: soft patches, a warmer color here and there, and fine folds across the longest side. For people, trolls, pigs, frogs, whales, and leather.

    flush: the warmer color (default redder). wrinkle: 0 is smooth, 1 very old. contrast: see scales. Freckles or warts: mat.spots(mat.skin(), "#8a4a3a", 1, 0.1).
    """
    base = rgb(base)
    flush = rgb(flush) if flush is not None else np.clip(base * np.array([1.12, 0.84, 0.80], np.float32), 0, 255)

    def paint(p):
        soft = p.cloud(9, seed) * 0.6 + p.cloud(3.5, seed + 1) * 0.4
        light = 1 + (soft - 0.5) * 0.26 + (p.grain(seed + 2) - 0.5) * 0.07
        run = {"x": p.x, "y": p.y, "z": p.z}[p.longest] + 1.8 * p.cloud(6, seed + 3)
        fold = np.abs(run / 2.6 - np.round(run / 2.6)) * 2.6
        there = np.clip((wrinkle * 1.25 - p.cloud(4.5, seed + 4)) * 4, 0, 1)
        light -= 0.24 * there * (fold < max(0.3, 0.55 / p.density)) - 0.07 * there * ((fold > 0.5) & (fold < 1.0))
        w = (np.clip((p.cloud(6, seed + 5) - 0.45) * 2.2, 0, 1) * 0.6)[..., None]
        return _lit(base * (1 - w) + flush * w, 1 + (light - 1) * contrast)
    return paint


def bark(base="#6b5138", ridge: float = 2.6, axis: "str | None" = None, contrast: float = 1.0, seed: int = 0):
    """Bark of a tree: rough ridges along the longest side, that split and join, with dark grooves between. ridge: pixels from one to the next.
    axis: see wood, and the ends show rings as wood does. contrast: see scales. With moss: mat.over(mat.bark(), "#5f7d3a", "north")."""
    rings, base = wood(bright(rgb(base) * 1.25), 0.0, axis, contrast, seed), rgb(base)

    def paint(p):
        way = axis or p.longest
        if {"north": "z", "south": "z", "east": "x", "west": "x", "up": "y", "down": "y"}[p.face] == way:
            return rings(p)
        long = {"x": p.x, "y": p.y, "z": p.z}[way]
        around = {"x": (p.y, p.z), "y": (p.x, p.z), "z": (p.x, p.y)}[way]
        run = (around[0] + around[1]) / ridge + 1.5 * p.cloud(ridge * 2.6, seed) + 0.25 * np.sin(long / 5.0 + 6 * p.cloud(7, seed + 1)) + 500.0
        col = np.floor(run)
        f = run - col
        part = long / (ridge * 3.2) + hash01(col.astype(int), np.full(p.shape, seed)) * 5 + 500.0
        crack = part - np.floor(part) < max(0.09, 0.8 / (p.density * ridge * 3.2))
        own = hash01(col.astype(int), np.floor(part).astype(int), np.full(p.shape, seed + 2))
        light = 0.92 + 0.34 * np.sin(np.pi * np.clip(f, 0, 1)) + (own - 0.5) * 0.24 + (p.grain(seed + 3) - 0.5) * 0.14 - 0.12
        light = np.where((f < max(0.16, 0.8 / (p.density * ridge))) | crack, 0.58, light)
        return _lit(base, 1 + (light - 1) * contrast)
    return paint


def leaves(base="#5b8c3a", size: float = 3.0, holes: float = 0.0, contrast: float = 1.0, seed: int = 0):
    """Foliage: leaves over each other, lighter at their ends, for a bush, a crown, a hedge, a creature of leaves, petals.

    base: a color, or a list of which every leaf gets one, such as ["#c8742a", "#a8401f", "#d8a13a"]. size: pixels of a leaf. holes: 0 to 1, how much is left open to look
    through; then the inside of the box shows too. contrast: see scales.
    """
    fill = _each(base)

    def paint(p):
        near, border, own, way = _cells(p, size, seed)
        spin = hash01((own * 65535).astype(int), np.full(p.shape, seed + 1))
        light = 0.98 + (spin - 0.5) * 0.42 - 0.35 * way[1] + 0.12 * (p.grain(seed + 2) - 0.5)
        light = np.where(border < max(0.28, 0.45 / p.density), light * 0.62, light)
        out, shine = fill(p, own)
        out = bright(out * np.maximum(1 + (light - 1) * contrast, 0)[..., None] ** WARM)
        if holes:
            gone = (p.cloud(size * 0.9, seed + 3) * 0.6 + spin * 0.4 < 0.2 + 0.5 * holes) & (border < size * 0.30)
            out = np.dstack([out, np.where(gone, 0.0, 255.0)])
        return out if shine is None else (out, shine)
    return paint


def crystal(base="#7fd0ff", size: float = 6.0, shine: float = 0.6, glow: float = 0.25, seed: int = 0):
    """Ice, glass or a gem: flat facets that each catch the light another way, with bright edges. size: pixels of a facet. shine: how much facets differ.
    glow: light of its own, 0 to 1. Box shapes in the game are solid: let it seem clear with a light color, some glow, and a small box in it that sticks out."""
    base = rgb(base)

    def paint(p):
        _, border, own, way = _cells(p, size, seed)
        turn = own * 6.283
        slope = way[0] * np.cos(turn) + way[1] * np.sin(turn) + way[2] * np.cos(turn * 2.3)
        light = 0.98 + shine * ((hash01((own * 65535).astype(int), np.full(p.shape, seed + 1)) - 0.5) * 0.75 + 0.45 * slope)
        edge = np.clip(1.25 - border / max(0.35, 0.5 / p.density), 0, 1)
        light = light + edge * 0.45 * shine
        light = np.where(p.edge() & (min(p.shape) > 3), light + 0.22 * shine, light)
        out = _lit(base, light)
        return (out, out * (glow * np.clip(light, 0.4, 1.6))[..., None]) if glow else out
    return paint


def picture(material, drawing, colors=None, pixel: "float | None" = None, at=(0.5, 0.5), glow: float = 0.0):
    """A drawing on a face: a face for a robot, a sign on a shield, buttons, a screen, a mask, a label. For one face: `box(..., {"*": STEEL, "north": mat.picture(STEEL, [...])})`.

    drawing: rows of characters, such as ["X...X", ".....", "X...X", ".XXX."], where "." shows the material below; or the path of a .png. colors: what every character is, a color or
    a material: {"X": "#20242a", "o": mat.glow("#ff5050")}; X is dark by itself. pixel: how large a character is in pixels of the model (default: as large as fits, with an edge around it).
    at: where the middle of it lies, from (0, 0) top left to (1, 1). glow: how much light the whole drawing gives. For crisp lines the box needs whole pixels per character.
    """
    under, where = _material(material), "picture"
    if isinstance(drawing, (str, Path)) and "\n" not in str(drawing):
        from PIL import Image
        from ..project import own_file
        if not own_file(drawing).is_file():
            raise McfaError(where, f"{drawing} does not exist", "give the path of a .png, or a list with rows of characters")
        art = np.asarray(Image.open(own_file(drawing)).convert("RGBA"), np.float32)
        layers = [(art[..., 3] > 127, None)]
    else:
        art = None
        rows = [r for r in (drawing.strip("\n").split("\n") if isinstance(drawing, str) else list(drawing))]
        width = max(map(len, rows), default=0)
        if not width:
            raise McfaError(where, "there is nothing in the drawing", 'give rows of characters: mat.picture(STEEL, ["X.X", "...", "XXX"])')
        known = {"X": "#1c1d22"} | (colors or {})
        grid = np.array([list(r.ljust(width, ".")) for r in rows])
        for c in sorted(set(grid.ravel()) - {".", " "} - set(known)):
            raise McfaError(where, f"the character {c!r} has no color", f'add it: colors={{"{c}": "#ff5050"}}')
        layers = [(grid == c, _material(known[c])) for c in sorted(set(grid.ravel()) - {".", " "})]
    high, wide = layers[0][0].shape if layers else (1, 1)

    def paint(p):
        made, light = _split(under(p))
        out = np.array(np.asarray(made, np.float32)[..., :3])
        light = np.zeros_like(out) if light is None else np.array(light, np.float32)
        lit = bool(glow) or bool(light.any())
        fits = min(p.width / wide, p.height / high)
        size = pixel * p.density if pixel is not None else max(1.0, np.floor(min((p.width - 2) / wide, (p.height - 2) / high))) if fits > 1.2 else fits
        left, top = np.round(p.width * at[0] - wide * size / 2), np.round(p.height * at[1] - high * size / 2)
        i, j = np.floor((p.i + 0.5 - left) / size).astype(int), np.floor((p.j + 0.5 - top) / size).astype(int)
        inside = (i >= 0) & (i < wide) & (j >= 0) & (j < high)
        i, j = np.clip(i, 0, wide - 1), np.clip(j, 0, high - 1)
        for mask, fill in layers:
            here = (inside & mask[j, i])[..., None]
            color, own = (art[j, i, :3], None) if fill is None else _split(fill(p))
            color = np.asarray(color, np.float32)[..., :3]
            out = np.where(here, color, out)
            light = np.where(here, color * glow + (0 if own is None else own), light)
            lit = lit or own is not None
        return (out, light) if lit else out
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
    """One eye that fills a face: lid, glowing iris and a slit or round pupil. Put it on one face of a small box, or use shape.eyes.

    glow: how much light it gives; 0 for a calm animal or a person. An eye of three texels wide still has a pupil in the middle; with two it
    is on the side of the nose. Example: mat.eye("#7a5a2a", hot="#b08a4a", glow=0, slit=False) hot: the color in the middle of the iris.
    """
    iris, hot, pupil, lid = rgb(iris), rgb(hot), rgb(pupil), rgb(lid)

    def paint(p):
        x, y = p.u * 2 - 1, p.v * 2 - 1
        r = np.sqrt(x * x + (y * 1.15) ** 2)
        color = _ramp(1 - r, iris * 0.75, iris, hot)
        hole = np.abs(x) < max(0.16, 0.9 / p.width) * (1.22 - 0.62 * np.abs(y) * (min(p.shape) > 4)) if slit else r < 0.34
        black = hole if p.width >= 3 else np.broadcast_to(x < 0, p.shape) if p.width == 2 else np.zeros(p.shape, bool)
        closed = (r > 1.12) if min(p.shape) >= 4 else np.zeros(p.shape, bool)
        color = np.where(black[..., None], pupil, color)
        color = np.where(closed[..., None], lid, color)
        return color, np.where((black | closed)[..., None], 0, color) * glow
    return paint


def _material(given):
    """A material as it is, and a color as a plain one."""
    return given if callable(given) else color(given, grain=0.08)


def _axis(name: str, axis) -> None:
    if axis not in ("x", "y", "z"):
        raise McfaError(name, f"unknown axis {axis!r}", 'use "x", "y" or "z"')


def blend(first, second, where):
    """Two materials, or colors, in one. where: a function patch -> array that is 0 for the first and 1 for the second."""
    first, second = _material(first), _material(second)

    def paint(p):
        (a, light_a), (b, light_b) = _split(first(p)), _split(second(p))
        w = np.clip(where(p), 0, 1)[..., None]
        out = np.asarray(a, np.float32)[..., :3] * (1 - w) + np.asarray(b, np.float32)[..., :3] * w
        if light_a is None and light_b is None:
            return out
        zero = np.zeros((*p.shape, 3), np.float32)
        return out, (zero if light_a is None else light_a) * (1 - w) + (zero if light_b is None else light_b) * w
    return paint


def fade(first, second, axis: str = "y", start: float = 0.0, end: float = 1.0):
    """One material that turns into another over a whole part: dark feet on a leg, a light belly, a tail with another tip.

    axis, start, end: `first` until `start` and `second` from `end`, from 0 (lowest, right or front side of the part) to 1. A part is
    the body, or a limb with all its bones. Example: mat.fade(DARK, FUR, "y", 0.15, 0.4) on all boxes of a leg
    """
    _axis("fade", axis)

    def where(p):
        t = (p.over(axis) - start) / ((end - start) or 1e-6)
        return np.clip(t + (p.grain(77) - 0.5) * 0.35 * (np.abs(t - 0.5) < 0.6), 0, 1)
    return blend(first, second, where)


SIDES = {"up": ("y", 1), "down": ("y", -1), "west": ("x", 1), "east": ("x", -1), "south": ("z", 1), "north": ("z", -1)}


def over(material, other, side: str = "up", depth: float = 2.5, amount: float = 1.0, part: bool = False, size: float = 4.5,
         seed: int = 0):
    """Something that lies on top and hangs over the edge: snow, moss, mud on boots, icing, paint, rust that runs down, a blanket of dust.

    other: color or material. side: from where it comes: up, down, front, back, left or right. depth: how many pixels it comes over the edge, unevenly. amount: 0 to 1, how much of
    that side it covers, in patches of `size` pixels. part: count from the edge of the whole part (a body, a leg) instead of every box. Moss on stone: mat.over(mat.stone(), "#5f7d3a", amount=0.7).
    """
    side = OF_BODY.get(side, side)
    if side not in SIDES:
        raise McfaError("over", f"unknown side {side!r}", "use up, down, front, back, left or right")
    axis, sign = SIDES[side]

    def where(p):
        full = p.cloud(size, seed + 61) * 0.7 + p.cloud(size * 0.4, seed + 62) * 0.3 < 0.12 + 0.76 * amount
        if p.face == side:
            return (full | (amount >= 1)).astype(np.float32)
        t = p.over(axis) if part else p.along(axis)
        long = p.long(axis, part)
        off = ((1 - t) if sign > 0 else t) * long
        around = [k for k in "xyz" if k != axis]
        a = sum({"x": p.x, "y": p.y, "z": p.z}[k] for k in around)
        lump = hash01(np.floor(a / 1.5 + 1000.0).astype(int), np.full(p.shape, seed + 63))
        reach = depth * (0.35 + 0.7 * p.cloud(3.5, seed + 64) + 0.55 * lump)
        return ((off < reach) & (full | (amount >= 1))).astype(np.float32)
    return blend(material, other, where)


def spots(material, other, size: float = 4.0, amount: float = 0.3, seed: int = 0):
    """Spots of another material that run on across boxes. size: pixels. amount: how much of the surface they cover, about 0 to 1."""
    def where(p):
        h = p.cloud(size, seed + 31) * 0.8 + p.cloud(size / 2.2, seed + 32) * 0.2
        return (h > 0.72 - 0.44 * amount).astype(np.float32)
    return blend(material, other, where)


def stripes(material, other, axis: str = "z", every: float = 6.0, width: float = 2.0, wobble: float = 1.0, seed: int = 0):
    """Stripes of another material around a body, a tail or a sleeve. axis: the direction in which they follow each other.
    every, width: pixels from one stripe to the next, and of a stripe. wobble: how uneven they are; 0 is straight."""
    _axis("stripes", axis)

    def where(p):
        at = {"x": p.x, "y": p.y, "z": p.z}[axis] + wobble * 3.2 * (p.cloud(7, seed + 41) - 0.5)
        f = at / every - np.floor(at / every)
        return (np.abs(f - 0.5) * every < width / 2 * (1 + 0.7 * wobble * (p.cloud(5, seed + 42) - 0.5))).astype(np.float32)
    return blend(material, other, where)


def worn(material, bare=None, amount: float = 0.5, seed: int = 0):
    """Rubbed off along the edges that stand out, for armor, tools, doors and old furniture; on rounded shapes only here and there.

    bare: color or material that shows there (default a lighter tone of the material). amount: 0 to 1.
    """
    material, under = _material(material), None if bare is None else _material(bare)

    def paint(p):
        made, light = _split(material(p))
        made = np.asarray(made, np.float32)
        n = max(1, round(0.5 * p.density))
        narrow = np.clip(min(p.shape) / p.density / 4, 0.55, 1)                     # or a thin leg would be all edge
        reach = (p.rim(n) + p.rim(2 * n) * 0.35) * narrow
        w = (reach * (0.35 + 0.9 * p.cloud(3.5, seed + 51)) > 1.12 - 0.62 * amount).astype(np.float32)[..., None] if min(p.shape) > 2 else 0.0
        top = _lit(made[..., :3], np.full(p.shape, 1.38)) if under is None else np.asarray(_split(under(p))[0], np.float32)[..., :3]
        out = np.dstack([made[..., :3] * (1 - w) + top * w, made[..., 3:]])
        return out if light is None else (out, light)
    return paint


def glow(material, strength: float = 1.0, where=None):
    """Let a material, or a color, give light in its own color. where: function patch -> array 0..1 that says how much."""
    if callable(strength):
        strength, where = 1.0, strength
    material = _material(material)

    def paint(p):
        color, light = _split(material(p))
        color = np.asarray(color, np.float32)
        w = strength * (np.clip(where(p), 0, 1) if where else np.ones(p.shape))
        return color, color[..., :3] * w[..., None] + (0 if light is None else light)
    return paint


def cut(material, shape):
    """Cut a shape out of a face, for membranes, fins and leaves. shape: function patch -> array, True where it stays."""
    material = _material(material)

    def paint(p):
        color, light = _split(material(p))
        color = np.asarray(color, np.float32)[..., :3]
        out = np.dstack([np.broadcast_to(color, (*p.shape, 3)), np.where(shape(p), 255.0, 0.0)])
        return out if light is None else (out, light)
    return paint
