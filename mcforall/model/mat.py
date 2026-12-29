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
        shade, edge = (v if v is not None else 0.0 if p.shaded else old for v, old in zip(asked, (0.0, 0.0) if p.tile else (0.22, 0.12)))
        side = p.face not in ("up", "down")
        light = 1.0 + (p.grain(1) - 0.5) * grain * 2
        if side:
            light = light * (1.0 + shade * (0.5 - p.v))
        light = np.where(p.edge() & (min(p.shape) > 2), light * (1.0 - edge), light)
        return _lit(base, light)
    return _with(paint, loose=True)


def _ramp(value, *colors) -> np.ndarray:
    """Blend through colors: value 0 is the first, 1 the last."""
    stops = np.array([rgb(c) for c in colors])
    at = np.clip(value, 0, 1) * (len(stops) - 1)
    low = np.minimum(at.astype(int), len(stops) - 2)
    f = (at - low)[..., None]
    return stops[low] * (1 - f) + stops[low + 1] * f


def _with(paint, **finish):
    """How a material answers to light in the picture of an item, see item/art.py. shine: a bright spot, 0 to 1. contrast: between its light and dark sides. rim: how dark its outline is. grain: how much of its pattern is left there."""
    paint.finish = finish
    return paint


def _loose(look) -> bool:
    """Whether a block of it may lie turned in the world, as stone and sand of the game do: it has no rows, boards or edges that have to meet those of the next one."""
    return not callable(look) or bool(getattr(look, "finish", {}).get("loose"))


def _dots(p) -> tuple:
    """Column and row of every texel on the side of a block, 0 to 16 from the upper left as the texture runs: what is lit from above and from the left can use them."""
    at = np.stack([p.x, p.y, p.z], -1) + (8.0, 0.0, 8.0)
    return tuple((at @ way) % 16 for way in (p.right, p.down))


def _patches(u, v, wide: float, high: float, seed: int) -> np.ndarray:
    """Smooth noise 0..1 on the side of a block, in patches of about wide by high pixels, that goes on in the next block."""
    many = [max(1, round(16 / s)) for s in (wide, high)]
    x, y = u / 16 * many[0] - 0.5, v / 16 * many[1] - 0.5             # the middle of a patch is as it is, also when it is one texel
    i, j = np.floor(x).astype(int), np.floor(y).astype(int)
    f, g = (a * a * (3 - 2 * a) for a in (x - i, y - j))
    corner = lambda a, b: hash01((i + a) % many[0], (j + b) % many[1], np.full(u.shape, seed))     # noqa: E731
    return (corner(0, 0) * (1 - f) + corner(1, 0) * f) * (1 - g) + (corner(0, 1) * (1 - f) + corner(1, 1) * f) * g


def _spread(many: int, seed: int) -> list:
    """Places on the side of a block, 0 to 16, each as far from the others as a dozen tries can find, also over the edge."""
    out, tries = [], np.arange(12)
    for k in range(many):
        x, y = (16 * hash01(tries, np.full(12, k), np.full(12, seed + j)) for j in (5, 6))
        far = np.min([np.hypot((x - a + 8) % 16 - 8, (y - b + 8) % 16 - 8) for a, b in out], 0) if out else -tries
        best = int(far.argmax())
        out.append((float(x[best]), float(y[best])))
    return out


def _order(h) -> np.ndarray:
    """0..1 for every texel by how high it comes among the others, so that a share of them is always that share."""
    out = np.empty(h.size)
    out[np.argsort(h, axis=None, kind="stable")] = (np.arange(h.size) + 0.5) / h.size
    return out.reshape(h.shape)


def _block_lit(color, light) -> np.ndarray:
    """Colors on the side of a block, so much lighter or darker (1 is as they are). Grey stays grey, a shadow on yellow or brown gets redder and not green, and what gets lighter gets paler before it is
    cut off. Dark colors get wider steps, or nobody sees them."""
    from .tones import YELLOWS, space
    color = np.asarray(color, np.float32)[..., :3]
    at, light = space(color), np.asarray(light, np.float32)
    full, hue = np.hypot(at[..., 1], at[..., 2]), np.arctan2(at[..., 2], at[..., 1])
    warm = np.where((hue > YELLOWS[0]) & (hue < YELLOWS[1]), -2.0, 1.0)[..., None] * (WARM - 1) * np.clip(full / 0.10, 0, 1)[..., None]
    light = np.maximum(1 + (light - 1) * np.clip(0.66 / np.maximum(at[..., 0], 0.05), 1.0, 1.8), 0.0)[..., None]
    out = color * light ** (1 + warm)
    over = np.maximum(out.max(-1, keepdims=True) - 255, 0)
    return np.clip(np.minimum(out, 255) + over * 0.9, 0, 255)


def _toned(base, h, shares, lights, contrast: float) -> np.ndarray:
    """A color in a few tones, as the game paints: each of `lights` on its share of the texels, from the lowest h to the highest."""
    at = np.minimum(np.searchsorted(np.cumsum(shares), _order(h)), len(lights) - 1)
    return _block_lit(np.broadcast_to(base, (*h.shape, 3)), 1 + (np.asarray(lights)[at] - 1) * contrast)


def _stones(u, v, size: float, seed: int) -> tuple:
    """Uneven pieces on the side of a block: how far every texel is from the border, from the middle of its piece, the number of the piece from 0 to 1, and (x, y) from its middle, in pixels."""
    many = max(2, round(16 / size))
    step = 16 / many
    grid = np.array([(a, b) for b in range(-1, many + 1) for a in range(-1, many + 1)])
    same = grid % many
    aside = np.where(grid[:, 1] % 2 == 1, 0.25, -0.25) * (many % 2 == 0)           # as in a wall, or four of them meet in one point
    points = (grid + 0.5 + np.stack([aside, np.zeros(len(grid))], -1)
              + 0.62 * (np.stack([hash01(same[:, 0], same[:, 1], np.full(len(grid), seed + k)) for k in (11, 12)], -1) - 0.5)) * step
    own = hash01(same[:, 0], same[:, 1], np.full(len(grid), seed + 13))
    away = np.stack([u, v], -1)[..., None, :] - points
    far = (away ** 2).sum(-1)
    first = far.argmin(-1)[..., None]
    near, point = np.take_along_axis(far, first, -1), points[first[..., 0]]
    apart = np.sqrt(((points - point[..., None, :]) ** 2).sum(-1))
    np.put_along_axis(apart, first, 1.0, -1)
    gap = (far - near) / (2 * apart)
    np.put_along_axis(gap, first, 99.0, -1)
    return gap.min(-1), np.sqrt(near[..., 0]), own[first[..., 0]], np.take_along_axis(away, first[..., None], -2)[..., 0, :]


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
    asked, broad = shade, size

    def paint(p):
        shade = asked if asked is not None else 0.0 if p.shaded else 0.2
        a, b = p.flat()
        size, high = p.fit(broad), p.fit(broad * 0.85, even=True)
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
        own = hash01(p.turn(col, size).astype(int) + 900, p.turn(row, high).astype(int) + 900, np.full(p.shape, seed))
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
    broad = size

    def paint(p):
        a, b = p.flat()
        size, high = p.fit(broad), p.fit(broad * 1.25, even=True)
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
        own = hash01(p.turn(col, size).astype(int) + 900, p.turn(row, high).astype(int) + 900, np.full(p.shape, seed))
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
            wave = a / p.fit(fold) + 0.9 * p.cloud(fold * 2.5, seed + 1) + (0 if p.tile else 0.02 * b)
            light += 0.13 * np.sin(wave * 2 * np.pi)
        else:
            light += (p.cloud(max(fold, 3.0), seed + 1) - 0.5) * 0.14
        return _lit(base, 1 + (light - 1) * contrast)
    return _with(paint, contrast=0.75, grain=4.0)


def metal(base="#8a9099", shine: float = 0.5, contrast: float = 1.0, seed: int = 0):
    """Brushed metal: fine lines along the box, and a soft band of light over every face. shine: strength of that band, 0 to 1.
    contrast: see scales. With mat.worn it gets bare edges."""
    base = rgb(base)

    def paint(p):
        a, b = p.flat()
        long, across = (a, b) if p.width >= p.height else (b, a)
        fine, run = p.fit(1 / min(p.density, 2)), p.fit(5.0)
        line = p.turn(np.floor(across / fine + 1024.001), fine).astype(int)
        part = p.turn(np.floor(long / run + 1024 + hash01(line, np.full(p.shape, seed)) * 7), run).astype(int)
        light = 0.97 + (hash01(line, part, np.full(p.shape, seed + 1)) - 0.5) * 0.10 + (p.cloud(7, seed + 2) - 0.5) * 0.08
        band = p.v + 0.35 * (p.u - 0.5) if p.face not in ("up", "down") else 0.5 * (p.u + p.v)
        if p.tile:                                      # a band that goes on over the next block
            band = (p.u + p.v) % 1
        light += 0.42 * shine * np.exp(-((band - 0.27) / 0.13) ** 2) + 0.16 * shine * np.exp(-((band - 0.62) / 0.06) ** 2) - 0.10 * shine
        return _lit(base, 1 + (light - 1) * contrast)
    return _with(paint, shine=0.8 * shine + 0.3, contrast=1.15, grain=2.0, rim=1.2)


def wood(base="#8a5f38", plank: float = 0.0, axis: "str | None" = None, contrast: float = 1.0, seed: int = 0):
    """Wood with its grain along the longest side of the box, and rings on the ends.

    plank: pixels per plank, with a dark line in between; 0 for one piece. axis: "x", "y" or "z", when the grain should run another
    way. contrast: see scales.
    """
    base, boards = rgb(base), plank

    def paint(p):
        way, plank = axis or ("x" if p.tile and boards and p.face not in ("east", "west") else "z" if p.tile and boards else p.longest), p.fit(boards) if boards else 0.0
        long = {"x": p.x, "y": p.y, "z": p.z}[way]
        face = {"north": "z", "south": "z", "east": "x", "west": "x", "up": "y", "down": "y"}[p.face]
        others = [k for k in "xyz" if k not in (way, face)]
        across = {"x": p.x, "y": p.y, "z": p.z}[others[0]]
        board = p.turn(np.floor(across / plank + 512.0), plank) if plank else np.zeros(p.shape)
        own = hash01(board.astype(int), np.full(p.shape, seed + 7))
        light = 1.0 + (own - 0.5) * (0.22 if plank else 0.0)
        if face == way:                                                         # the end of a beam
            other = {"x": p.x, "y": p.y, "z": p.z}[others[1]]
            ring = np.hypot(across - across.mean(), other - other.mean()) * 1.0 + 0.8 * p.cloud(4, seed)
            light += 0.10 * np.sin(ring * 2 * np.pi / 1.9) + 0.04
        else:
            bend = 1.3 * p.cloud(9, seed) + own * 9
            wave = across + bend + (0 if p.tile else 0.03 * long)
            apart = p.fit(1.7)
            line = np.abs(wave / apart - np.round(wave / apart)) * apart
            light += np.where(line < 0.55 / min(p.density, 2) + 0.12, -0.13, 0.03)
            fiber, run = p.fit(1 / min(p.density, 2)), p.fit(6)
            fiber = p.turn(np.floor(across / fiber + 1024.001), fiber).astype(int)
            streak = fiber, p.turn(np.floor(long / run + 512 + hash01(fiber) * 5), run).astype(int)
            light += (hash01(*streak, np.full(p.shape, seed + 1)) - 0.5) * 0.12
        if plank and face != way:
            f = across / plank + 512.0 - np.floor(across / plank + 512.0)
            light = np.where(f < 1.01 / (p.density * plank), 0.62, light)
        return _lit(base, 1 + (light - 1) * contrast)
    return _with(paint, contrast=0.9, grain=5.0)


def stone(base="#83858a", size: float = 5.0, crack: float = 0.35, contrast: float = 1.0, seed: int = 0):
    """Rock in a few flat tones, with cracks. size: pixels of a patch. crack: 0 (none) to 1. contrast: see scales."""
    base = rgb(base)

    def paint(p):
        if p.tile:                                      # short level strokes in five tones, as the stone of the game
            u, v = _dots(p)
            h = _patches(u, v, size * 0.8, 1, seed) + 0.6 * _patches(u, v, 2, 1, seed + 1) + 0.25 * _patches(u, v, size, size, seed + 2)
            return _toned(base, h, (0.03 + 0.12 * crack, 0.24, 0.38, 0.24, 1), (0.80, 0.90, 1.0, 1.08, 1.17), contrast)
        h = p.cloud(size, seed) * 0.6 + p.cloud(size / 2.4, seed + 1) * 0.4 + (p.grain(seed + 2) - 0.5) * 0.10
        light = 0.84 + 0.075 * np.floor(np.clip(h, 0.15, 0.85) * 6)
        a, b = p.flat()
        # Two sets of crooked lines, each of them only here and there
        for k, line in enumerate((a + 0.5 * b, a - 0.8 * b)):
            line = line / (size * 2.2) + 1.1 * p.cloud(size * 0.8, seed + 3 + k) if not p.tile else (a + (b if k else -b)) / 16 + 1.1 * p.cloud(size * 0.8, seed + 3 + k)
            near = np.abs(line - np.round(line)) * size * 1.6
            there = p.cloud(size * 1.5, seed + 5 + k) < 0.30 + 0.35 * crack
            light = np.where((near < 0.30) & there & (crack > 0), 0.76 if p.tile else 0.66, light)
        return _lit(base, 1 + (light - 1) * contrast)
    return _with(paint, contrast=0.95, grain=4.0, loose=True)


def soil(base="#8a6040", contrast: float = 1.0, clump: float = 2.2, seed: int = 0):
    """Loose ground in small dots: earth, sand, gravel, snow, ash, the top of grass, powder. clump: pixels of what holds together, 1 for sand and 4 for gravel. contrast: see scales; 0.5 for sand and snow.
    A block of earth with grass on it: `mat.over(mat.soil("#8a6040"), mat.soil("#6fa84a"))`."""
    base = rgb(base)

    def paint(p):
        if p.tile:                                      # small dots, and a few that stand out
            u, v = _dots(p)
            h = hash01(u.astype(int), v.astype(int), np.full(p.shape, seed)) * 0.8 + _patches(u, v, max(1.0, clump), max(1.0, clump), seed + 1) * 0.8
            return _toned(base, h, (0.12, 0.26, 0.34, 0.20, 1), (0.72, 0.86, 1.0, 1.12, 1.28), contrast)
        h = p.noise(seed) * 0.55 + p.cloud(max(1.0, clump), seed + 1) * 0.75 + p.cloud(max(3.0, clump * 2.5), seed + 2) * 0.2
        light = 0.80 + 0.10 * np.floor(np.clip((h - 0.42) / 0.66, 0, 0.999) * 5)
        return _lit(base, 1 + (light - 1) * contrast)
    return _with(paint, contrast=0.8, grain=6.0, loose=True)


def planks(base="#a9824c", wide: float = 4.0, nails: bool = True, contrast: float = 1.0, seed: int = 0):
    """A floor or a wall of boards: a dark line between them, ends that lie at another place in every row, and nails. wide: pixels of a board. One piece of wood is mat.wood, a trunk mat.bark."""
    grain, rgb_ = wood(base, wide, None, contrast, seed), rgb(base)

    def paint(p):
        a, b = p.flat()
        high = p.fit(wide)
        row = np.floor(b / high + 512.0)
        y = (b / high + 512.0 - row) * high
        row = p.turn(row, high)
        texel, long = 1 / p.density, 16.0
        x = (a - np.floor(hash01(row.astype(int), np.full(p.shape, seed + 21)) * 4 + (row % 2) * 8) + 0.001) % long
        own = hash01(row.astype(int), np.floor((a + 512) / long).astype(int) * (0 if p.tile else 1), np.full(p.shape, seed + 22))
        streak = p.turn(np.floor((a + 512 + 9 * own + 3 * np.floor(y / texel + 0.01)) / 4), 4.0).astype(int)
        light = 1.02 + 0.10 * np.floor((hash01(streak, np.floor(b * p.density + 4096.001).astype(int) % max(1, round(16 * p.density)), np.full(p.shape, seed + 23)) - 0.5) * 3.99) / 1.5 + (own - 0.5) * 0.10
        light = np.where(y < texel * 1.01, light + 0.10, light)
        light = np.where((y > high - texel * 1.01), 0.62, light)
        end = x < texel * 1.01
        light = np.where(end, 0.70, light)
        if nails and high >= 3:
            nail = (np.abs(x - 2.5 * texel) < 0.51 * texel) | (np.abs(x - long + 1.5 * texel) < 0.51 * texel)
            light = np.where(nail & (np.abs(y - 1.5 * texel) < 0.51 * texel), 0.82, light)
        return _lit(rgb_, 1 + (light - 1) * contrast)
    paint.wood = grain
    return _with(paint, contrast=0.9, grain=5.0)


def cobble(base="#7f7f7f", size: float = 5.0, moss=None, amount: float = 0.35, contrast: float = 1.0, seed: int = 0):
    """Round stones in a wall or a road, each with its light above and its shade below. base: a color, or a list of which every stone gets one. size: pixels of a stone.
    moss: color or material that grows on them, on `amount` (0 to 1) of the surface. contrast: see scales. Flat cells without light are mat.cells."""
    fill = _each(base)

    def paint(p):
        if p.tile:
            u, v = _dots(p)
            border, near, own, away = _stones(u, v, size, seed)
            out, shine = fill(p, own)
            # Every stone: light in its upper left, shade in its lower right and a dark line around it, all a little loose
            slope = -(away[..., 0] * 0.6 + away[..., 1]) / size * 2.1 + (hash01(u.astype(int), v.astype(int), np.full(p.shape, seed + 2)) - 0.5) * 0.9
            tone = np.select([slope > 0.72, slope > 0.28, slope > -0.35], [1.34, 1.16, 0.98], 0.82) + 0.08 * np.round(own * 2 - 1)
            tone = np.where((border < 0.62) & (slope < 0.62), 0.66, tone)
            out = _block_lit(out, 1 + (tone - 1) * contrast)
            return out if shine is None else (out, shine)
        near, border, own, way = _cells(p, size, seed)
        broad = p.fit(size)
        aside, below = (sum(way[k] * v[k] for k in range(3)) for v in (p.right, p.down))
        slope = np.clip((-below * 0.9 - aside * 0.45) * 1.5, -1, 1) * np.clip(near / broad * 2.2, 0, 1)
        light = 0.98 + 0.30 * slope + (hash01((own * 65535).astype(int), np.full(p.shape, seed + 1)) - 0.5) * 0.16 + (p.noise(seed + 2) - 0.5) * 0.10
        light = np.where(border < max(0.42, 0.5 / p.density), 0.72, light)
        out, shine = fill(p, own)
        out = bright(out * np.maximum(1 + (light - 1) * contrast, 0)[..., None] ** WARM)
        return out if shine is None else (out, shine)
    made = _with(paint, contrast=0.95, grain=4.0, loose=True)
    return made if moss is None else _with(spots(made, moss, size * 1.2, amount, seed), contrast=0.95, grain=4.0, loose=True)


NUGGETS = ((".53", "432", "21."), ("54.", ".32"), (".4", "53", "2."), ("543", ".21"), ("4",), ("53", "42", ".1"), ("42",), (".54", "432"))       # lumps of ore as tones of the ramp: light in the upper left


def _nuggets(p, lumps: int, size: float, seed: int) -> tuple:
    """Lumps on the side of a block, away from its edge as in the game, or a wall of them shows where every block ends: (tone of the ramp or 0, which texels lie in their shadow)."""
    u, v = (a.astype(int) for a in _dots(p))
    tone, shapes = np.zeros((16, 16), int), NUGGETS if size > 2.2 else NUGGETS[4:7]
    for k, (x, y) in enumerate(_spread(lumps, seed)):
        x, y = int(1 + x * 0.78), int(1 + y * 0.78)
        for j, row in enumerate(shapes[(k + seed) % len(shapes)]):
            for i, c in enumerate(row):
                if c != "." and 0 <= (a := x + i) < 16 and 0 <= (b := y + j) < 16:
                    tone[b, a] = int(c)
    dark = np.zeros((16, 16), bool)
    dark[1:, 1:] = tone[:-1, :-1] > 0
    return tone[v % 16, u % 16], dark[v % 16, u % 16]


def ore(gem="#f6c445", rock=None, lumps: int = 7, size: float = 3.4, glow: float = 0.0, seed: int = 0):
    """Stone with lumps of something in it: gold, coal, rubies, crystals. Every lump has a light side, a dark side and a shadow in the stone. gem: its color. rock: color or material around it (default stone).
    lumps: how many on every side of a block. size: pixels of a lump. glow: light of its own, 0 to 1. Example: `mod.block("ruby_ore", mat.ore("#d0204a"))`."""
    from .tones import ramp
    under, tones = _material(rock if rock is not None else stone("#7f7f7f", crack=0)), ramp(rgb(gem))
    if not 1 <= lumps <= 20 or not 1 <= size <= 16:
        raise McfaError("ore", f"lumps={lumps!r}, size={size!r} is not possible", "use 1 to 20 lumps of 1 to 16 pixels")

    def paint(p):
        a, b = p.flat()
        out, light = _split(under(p))
        out = np.array(np.asarray(out, np.float32)[..., :3])
        side = ("north", "south", "east", "west", "up", "down").index(p.face)
        if p.tile and size < 5:                         # so few texels are drawn, not calculated
            tone, shade = _nuggets(p, int(lumps), size, 97 * seed)
            on = tone > 0
            out = np.where((shade & ~on)[..., None], _block_lit(out, 0.80), out)
            out = np.where(on[..., None], tones[tone], out)
            if not glow and light is None:
                return out
            return out, tones[tone] * (on * glow)[..., None] + (0 if light is None else light * ~on[..., None])
        lay, turned = np.full(p.shape, -9.0), (np.sign(a[0, -1] - a[0, 0]) or 1, np.sign(b[-1, 0] - b[0, 0]) or 1)       # light from the upper left, whichever way the texture runs
        slope, shade = np.zeros(p.shape), np.zeros(p.shape, bool)
        for k in range(int(lumps)):
            # On a crooked grid of five places over the block, so that they are never all in one corner
            turn = (k * 0.618034 + 0.13 * side + 0.31 * seed) % 1.0
            x0, y0 = 16 * turn, 16 * ((k + 0.5) / lumps + 0.2 * float(hash01(k, side, seed + 5)))
            dx, dy = (a - x0 + 8) % 16 - 8, (b - y0 + 8) % 16 - 8
            lean = (float(hash01(k, side, seed + 6)) - 0.5) * 1.6
            big = size / 2 * (0.75 + 0.5 * float(hash01(k, side, seed + 7)))
            u, v = dx + lean * dy, dy - lean * dx * 0.3
            d = big - np.maximum(np.abs(u) * 0.72 + np.abs(v) * 0.42, np.abs(v)) - (p.noise(seed + 8) - 0.5) * 0.7
            slope = np.where(d > lay, (-dx * turned[0] * 0.6 - dy * turned[1]) / big, slope)
            lay = np.maximum(lay, d)
            shade |= (big - np.maximum(np.abs(u - 0.8 * turned[0]) * 0.72 + np.abs(v - turned[1]) * 0.42, np.abs(v - turned[1])) > 0)
        on = lay > 0
        tone = np.clip(np.round(3 + slope * 2.1 + (p.noise(seed + 9) - 0.5) * 0.8), 1, 5).astype(int)
        out = np.where((shade & ~on)[..., None], out * 0.66, out)
        out = np.where(on[..., None], tones[tone], out)
        if not glow:
            return out
        return out, tones[tone] * (on * glow)[..., None] + (0 if light is None else light * ~on[..., None])
    return _with(paint, loose=_loose(under))


def panel(material="#c8c8c8", size: float = 16.0, bevel: float = 1.0, contrast: float = 1.0):
    """Smooth plates with a light edge above and to the left, and a dark one below and to the right: a block of metal, of gems or of polished stone, a tile, a crate. material: color or material of the plate.
    size: pixels of a plate, 16 for a whole block. bevel: pixels of its edge. contrast: see scales."""
    under = _material(material if callable(material) else color(material, 0.03, 0, 0))

    def paint(p):
        a, b = p.flat()
        broad = p.fit(size)
        half = 8.0 if p.tile else 0.0                    # a block goes from -8 to 8, and up from 0
        x, y = ((a + half) / broad + 512.0) % 1 * broad, ((b + half * (p.face in ("up", "down"))) / broad + 512.0) % 1 * broad
        x, y = (broad - v if way < 0 else v for v, way in ((x, float(a[0, -1] - a[0, 0])), (y, float(b[-1, 0] - b[0, 0]))))
        w = max(bevel, 1 / p.density) * 1.01
        out, light = _split(under(p))
        rise = np.where((x < w) | (y < w), 0.24, 0.0)
        rise = np.where((x > broad - w) | (y > broad - w), -0.30, rise)
        rise = np.where((x < w) & (y < w), 0.42, rise)
        inner = (x >= w) & (y >= w) & (x <= broad - w) & (y <= broad - w)
        rise = rise + np.where(inner & ((x + y) / broad < 0.62) & ((x + y) / broad > 0.44), 0.09, 0) + np.where(inner & ((x + y) / broad > 1.5), -0.06, 0)
        if p.tile and broad >= 8:                        # light that falls over it aslant, in stripes with loose ends, and a glint in the upper left corner
            slant = (x + y) / broad + 0.05 * (np.floor(hash01(np.floor((x - y) / 2 + 64).astype(int), np.full(p.shape, 7)) * 3) - 1)
            stripe = np.select([(slant > 0.38) & (slant < 0.66), (slant > 0.95) & (slant < 1.12), slant > 1.42], [0.12, 0.12, -0.09], 0.0)
            glint = (x < w + 3) & (y < 2 * w) | (y < w + 3) & (x < 2 * w)
            rise = np.where(inner, np.where(glint, 0.30, stripe), rise)
        out = np.asarray(out, np.float32)[..., :3]
        out = _block_lit(out, 1 + rise * contrast) if p.tile else bright(out * np.maximum(1 + rise * contrast, 0)[..., None] ** WARM)
        return out if light is None else (out, light)
    return _with(paint, shine=0.6, contrast=1.1, grain=2.0)


def _cells(p, size: float, seed: int):
    """Divide space in cells around loose points, so that a pattern runs on over edges and boxes: how far each texel is from its point, how far from the
    border with the next cell (both in pixels), the number of the cell from 0 to 1, and where in the cell it is (x, y, z in cells)."""
    size = p.fit(size)
    at = np.stack([p.x, p.y, p.z]) / size + 512.0
    low = np.floor(at).astype(int)
    step = np.stack(np.meshgrid(*[np.arange(-1, 2)] * 3, indexing="ij")).reshape(3, 27, 1, 1)
    grid = low[:, None] + step
    same = p.turn(grid, size)                          # the number of a cell, also on the other side of a block
    points = np.stack([hash01(*same, np.full(grid.shape[1:], seed + k)) for k in range(3)]) + grid
    away = ((points - at[:, None]) ** 2).sum(0)
    first = away.argmin(0)[None]
    near = np.take_along_axis(away, first, 0)
    point = np.take_along_axis(points, first[None], 1)
    # The border between two points is the plane in the middle; the nearest of those planes counts
    apart = np.sqrt(((points - point) ** 2).sum(0))
    np.put_along_axis(apart, first, 1.0, 0)
    gap = (away - near) / (2 * apart)
    np.put_along_axis(gap, first, 9.0, 0)
    mine = np.take_along_axis(same, first[None], 1)[:, 0]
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
    asked = wide, high

    def paint(p):
        a, b = p.flat()
        wide, high = p.fit(asked[0]), p.fit(asked[1], even=bool(shift % 1))
        row = np.floor(b / high + 512.0)
        run = a / wide + (row % 2) * shift + 512.0
        col = np.floor(run)
        x, y = (run - col) * wide, (b / high + 512.0 - row) * high                 # pixels from its left and its top
        own = hash01(p.turn(col, wide).astype(int), p.turn(row, high).astype(int), np.full(p.shape, seed))
        texel = 1 / p.density
        line = max(gap, texel * 0.99) if gap else 0
        seams = (x < line) | (y < line)
        few = p.tile and p.tile ** 2 / wide / high <= 4            # two or three bricks on a block would make stripes over a wall
        light = 1 + (own - 0.5) * (0.7 if few else 1 if p.tile else 2) * vary + (p.grain(seed + 1) - 0.5) * 0.10
        if p.tile:                                      # a lit row on top, a dark one below, and dots in between
            u, v = _dots(p)
            light = 1 + (own - 0.5) * (0.4 if few else 0.7) * vary + np.array((-0.06, 0.0, 0.05))[np.digitize(_order(_patches(u, v, 2, 1, seed + 1)), (0.25, 0.7))]
        light = np.where((y < line + texel) | (x < line + texel), light * (1.16 if p.tile else 1.10), light)
        light = np.where((y > high - texel * 1.01) | (x > wide - texel * 1.01), light * (0.82 if p.tile else 0.86), light)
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
    return _with(paint, contrast=0.85, grain=4.0)


def bark(base="#6b5138", ridge: float = 2.6, axis: "str | None" = None, contrast: float = 1.0, seed: int = 0):
    """Bark of a tree: rough ridges along the longest side, that split and join, with dark grooves between. ridge: pixels from one to the next.
    axis: see wood, and the ends show rings as wood does. contrast: see scales. With moss: mat.over(mat.bark(), "#5f7d3a", "north")."""
    rings, base = wood(bright(rgb(base) * 1.25), 0.0, axis, contrast, seed), rgb(base)
    broad = ridge

    def paint(p):
        way = axis or p.longest
        if {"north": "z", "south": "z", "east": "x", "west": "x", "up": "y", "down": "y"}[p.face] == way:
            return rings(p)
        long = {"x": p.x, "y": p.y, "z": p.z}[way]
        around = {"x": (p.y, p.z), "y": (p.x, p.z), "z": (p.x, p.y)}[way]
        ridge, high = p.fit(broad), p.fit(broad * 3.2)
        run = (around[0] + around[1]) / ridge + 1.5 * p.cloud(ridge * 2.6, seed) + 0.25 * np.sin(long / (16 / math.tau if p.tile else 5.0) + 6 * p.cloud(7, seed + 1)) + 512.0
        col = np.floor(run)
        f = run - col
        col = p.turn(col, ridge)
        part = long / high + hash01(col.astype(int), np.full(p.shape, seed)) * 5 + 512.0
        crack = part - np.floor(part) < max(0.09, 0.8 / (p.density * ridge * 3.2))
        own = hash01(col.astype(int), p.turn(np.floor(part), high).astype(int), np.full(p.shape, seed + 2))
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
    return _with(paint, loose=True)


def crystal(base="#7fd0ff", size: float = 6.0, shine: float = 0.6, glow: float = 0.25, seed: int = 0):
    """Ice, glass or a gem: flat facets that each catch the light another way, with bright edges. size: pixels of a facet. shine: how much facets differ.
    glow: light of its own, 0 to 1. Box shapes in the game are solid: let it seem clear with a light color, some glow, and a small box in it that sticks out."""
    base = rgb(base)

    def paint(p):
        if p.tile:                                      # facets of loose texels, and a few that catch the light
            u, v = _dots(p)
            border, _, own, away = _stones(u, v, size * 0.75, seed)
            h = own * 1.2 - (away[..., 0] + away[..., 1]) / size * 1.1 + 0.9 * hash01(u.astype(int), v.astype(int), np.full(p.shape, seed + 2)) + 0.3 * (border < 0.7)
            light = np.array((0.68, 0.84, 1.0, 1.18, 1.5))[np.minimum(np.searchsorted(np.cumsum((0.13, 0.27, 0.35, 0.19)), _order(h)), 4)]
            out = _block_lit(np.broadcast_to(base, (*p.shape, 3)), 1 + (light - 1) * shine / 0.6)
            return (out, out * (glow * np.clip(light, 0.4, 1.3))[..., None]) if glow else out
        _, border, own, way = _cells(p, size, seed)
        turn = own * 6.283
        slope = way[0] * np.cos(turn) + way[1] * np.sin(turn) + way[2] * np.cos(turn * 2.3)
        light = 0.98 + shine * ((hash01((own * 65535).astype(int), np.full(p.shape, seed + 1)) - 0.5) * 0.75 + 0.45 * slope)
        edge = np.clip(1.25 - border / max(0.35, 0.5 / p.density), 0, 1)
        light = light + edge * 0.45 * shine
        light = np.where(p.edge() & (min(p.shape) > 3), light + 0.22 * shine, light)
        out = _lit(base, light)
        return (out, out * (glow * np.clip(light, 0.4, 1.6))[..., None]) if glow else out
    return _with(paint, shine=1.0, contrast=1.2, grain=2.0)


def recolor(block: str, to=None, contrast: float = 1.0, glow: float = 0.0):
    """A block of the game with other colors, dot for dot: `mod.block("frost_magma", mat.recolor("magma_block", "#3ab8ff"))`. The quickest way to a block that belongs in the game; `mcfa texture magma_block` shows
    its parts, and what it becomes. Also for stairs, fences, a rock in mat.ore, or a creature.

    block: a name of the game, such as "oak_planks". to: one color, for what is colored in it: the gems of an ore and not its stone, the grass and not the earth. A list has one for each part, None for what stays:
    `mat.recolor("magma_block", ["#26301f", "#8aff4a"])`. A dict says which: `mat.recolor("grass_block", {"#845e42": "#4a3a5a"})` changes what looks most like the first color. Without `to` it is the block itself.
    contrast: how far light and dark are apart, 1 as in the game. glow: light of what has the most color in it, 0 to 1.
    The picture stays the work of Mojang: read the usage guidelines of Minecraft before you publish a mod with it, or use a material of your own. What moves in the game, such as magma, stands still.
    """
    from . import recolor as game
    where = f"mat.recolor({block!r})"
    if not 0 <= contrast <= 3 or not 0 <= glow <= 1:
        raise McfaError(where, f"contrast={contrast!r}, glow={glow!r} is not possible", "use a contrast of 0 to 3 and a glow of 0 to 1")
    sides = game.changed(where, block, to, contrast)

    def paint(p):
        # Where on the block of the game this is: it begins again every 16 pixels, and lies the same way on every side
        half = np.array([8.0, 0.0, 8.0])
        at = np.stack([p.x, p.y, p.z], -1) + half
        i, j = (np.floor((at @ way) % 16 + 1e-3).astype(int) % 16 for way in (p.right, p.down))
        art, main = sides[p.face]
        out = art[j, i]
        return (out, out[..., :3] * (glow * main[j, i])[..., None]) if glow else out
    paint.exact = True                                  # as many colors as the game gave it
    return _with(paint, contrast=0.9, grain=4.0, loose=game.turned(block))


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
    """Horn that gets lighter towards its point, with growth rings. On shape.horn it finds the point by itself. On a box, axis is its long side, and with up the point is at the high end."""
    base, tip = rgb(base), rgb(tip)

    def paint(p):
        t, c = p.horn(axis, up)
        f = c / rings - np.floor(c / rings)
        light = np.where(f < 1.0 / (p.density * rings) * 1.01, 0.72, 0.96 + 0.16 * f) * (1 + (p.noise(seed) - 0.5) * 0.16)
        light *= np.where(p.edge() & (min(p.shape) > 3), 0.88, 1.0)
        return _ramp(t ** 1.3, base, tip) * light[..., None]
    return paint


def claw(base="#1d1a18", tip="#8d8375", axis: str = "z", up: bool = False, seed: int = 0):
    """A smooth, hard claw with a light ridge and a pale point. axis and up: see horn."""
    base, tip = rgb(base), rgb(tip)

    def paint(p):
        t = p.horn(axis, up)[0]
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
    return _with(paint, loose=_loose(first) and _loose(second))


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


def coat(base="#8a5f38", kind=None, belly=None, back=None, socks=None, tip=None, patches=None, amount: float = 0.35, size: float = 7.0, ragged: float = 1.0, seed: int = 0):
    """The colors of an animal over its whole body, in one material for all of its boxes: a darker back, a lighter belly, and what you ask for besides. From far away it is this that shows what it is and which
    way its body goes, more than any texture. `COAT = mat.coat("#8a5f38", socks="#2f2018")`.

    base: its color. kind: the material that all of it is made of, a function that takes a color (default mat.fur): `mat.coat("#4a6b3c", mat.scales)`, or with settings of your own `lambda c: mat.fur(c, 5)`.
    belly, back: colors below and above (default: a lighter and a darker tone of base; False for none). socks: color of the lowest quarter of its legs. tip: color of the last quarter of a tail and of ears.
    patches: a color in large spots, as of a cow, on `amount` (0 to 1) of it, `size` pixels large. ragged: how uneven the borders are; 0 is straight.
    """
    from .tones import shifted
    make = kind or fur
    try:
        fits = callable(make(base))
    except (TypeError, AttributeError):                # a material that is ready, or no function at all
        fits = False
    if not fits:
        raise McfaError("coat", f"kind={kind!r} is not possible", "give a function that takes a color and returns a material, such as mat.fur or mat.scales, without brackets")
    layers = {"base": make(rgb(base))}
    for name, given, own in (("belly", belly, shifted(rgb(base), 0.19, 1.3)), ("back", back, shifted(rgb(base), -0.10, 0.95)), ("socks", socks, False), ("tip", tip, False), ("patches", patches, False)):
        color = own if given is None else given
        if color is not False:
            layers[name] = make(rgb(color))

    def paint(p):
        long = [p.long(k, True) for k in "xyz"]
        limb = long[1] > 1.3 * max(long[0], long[2])                      # a leg, an arm, a neck
        tail = long[2] > 2.2 * max(long[0], long[1])
        y = p.over("y")
        # The border runs up and down in steps of a pixel, and every lock of hair goes its own way
        off = ragged * (0.16 * (p.cloud(4.5, seed + 71) - 0.5) + 0.7 * (hash01(*(np.floor(v / 1.5 + 1000.0).astype(int) for v in (p.x, p.z)), np.full(p.shape, seed + 72)) - 0.5) / max(long[1], 4.0))
        out, light = _split(layers["base"](p))
        out = np.array(np.asarray(out, np.float32)[..., :3])
        under = p.face == "down" and not limb
        where = {"belly": (y + off < 0.30) | under if not limb else np.zeros(p.shape, bool), "back": (y + off > 0.80) & (not under) if not limb else np.zeros(p.shape, bool),
                 "patches": p.cloud(size, seed + 73) * 0.8 + p.cloud(size / 2.2, seed + 74) * 0.2 > 0.72 - 0.44 * amount, "socks": (y + off < 0.27) & limb,
                 "tip": (p.over("z") + off > 0.74) & tail | (y + off > 0.74) & (limb and long[1] < 9)}
        for name in ("back", "patches", "belly", "socks", "tip"):
            if name in layers:
                over, hot = _split(layers[name](p))
                out = np.where(where[name][..., None], np.asarray(over, np.float32)[..., :3], out)
                light = light if hot is None else np.where(where[name][..., None], hot, 0 if light is None else light)
        return out if light is None else (out, light)
    return paint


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
    """Spots of another material that run on across boxes. size: pixels. amount: how much of the surface they cover, about 0 to 1. On a block they are darker at their edge and lighter in their middle.
    Cracks that glow are mat.veins."""
    under, on = _material(material), _material(other)

    def paint(p):
        if not p.tile:
            return usual(p)
        u, v = _dots(p)
        own = hash01(u.astype(int), v.astype(int), np.full(p.shape, seed + 33))
        # Spread over the side, or half of a wall is spots and the other half has none
        away = np.min([np.hypot((u - x + 8) % 16 - 8, (v - y + 8) % 16 - 8) / (0.7 + 0.6 * hash01(k, seed + 34)) for k, (x, y) in
                       enumerate(_spread(max(1, round(256 * amount / (0.8 * size * size))), seed + 31))], 0)
        h = -away / size + 0.35 * own + 0.3 * _patches(u, v, 2, 2, seed + 32)
        order = _order(h)
        here, deep = order > 1 - amount, np.clip((order - 1 + amount) / max(amount, 1e-6), 0, 1)
        tone = np.select([deep > 0.78, deep > 0.36], [1.25, 1.0], 0.66)
        (low, dim), (high, shine) = _split(under(p)), _split(on(p))
        out = np.where(here[..., None], _block_lit(high, tone), np.asarray(low, np.float32)[..., :3])
        if dim is None and shine is None:
            return out
        none = np.zeros((*p.shape, 3), np.float32)
        return out, np.where(here[..., None], none if shine is None else shine * np.minimum(tone, 1.0)[..., None], none if dim is None else dim)

    def where(p):
        h = p.cloud(size, seed + 31) * 0.8 + p.cloud(size / 2.2, seed + 32) * 0.2
        return (h > 0.72 - 0.44 * amount).astype(np.float32)
    usual = blend(under, on, where)
    return paint


def veins(rock="#3a2320", hot="#ff7a1e", size: float = 5.5, width: float = 1.3, glow: float = 0.0, seed: int = 0):
    """Lines that divide a surface in pieces, bright where they meet: magma, a cracked floor with light below it, gold in marble, runes that ran together. `mat.veins("#26302a", "#7dff5a", glow=0.6)`.

    rock: color or material of the pieces. hot: color of the lines. size: pixels of a piece. width: pixels of a line. glow: light of the lines, 0 to 1. Exactly the magma of the game in another color is mat.recolor("magma_block", ...).
    """
    from .tones import ramp
    if not 2 <= size <= 16 or not 0.3 <= width <= 6 or not 0 <= glow <= 1:
        raise McfaError("veins", f"size={size!r}, width={width!r}, glow={glow!r} is not possible", "use 2 to 16 pixels for the pieces, 0.3 to 6 for the lines and 0 to 1 for the light")
    under, tones = _material(rock) if callable(rock) else None, ramp(rgb(hot))
    dark = ramp(rgb(rock)) if under is None else None

    def paint(p):
        if p.tile:
            u, v = _dots(p)
            border, near, _, _ = _stones(u, v, size, seed)
            own = hash01(u.astype(int), v.astype(int), np.full(p.shape, seed + 3))
        else:
            near, border, _, _ = _cells(p, size, seed)
            own = p.noise(seed + 3)
        line = border < width / 2 + 0.12 * (own - 0.5)
        if under is None:                                # a piece is warmest beside the lines
            out = dark[np.select([near < size * 0.2, border < width / 2 + 0.8, own > 0.75], [1, 3, 3], 2)]
            light = None
        else:
            out, light = _split(under(p))
        heat = near / size - border / width * 0.25 + (own - 0.5) * 0.25            # far from the middle of every piece the lines meet
        out = np.where(line[..., None], tones[np.select([heat > 0.78, heat > 0.60, heat > 0.42], [5, 4, 3], 2)], np.asarray(out, np.float32)[..., :3])
        if not glow and light is None:
            return out
        return out, np.where(line[..., None], out * glow, 0 if light is None else light)
    return _with(paint, contrast=0.9, grain=4.0, loose=True)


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
    """Cut a shape out of a face, for membranes, fins and leaves. shape: function patch -> array, True where it stays. What has holes already keeps them."""
    material = _material(material)

    def paint(p):
        color, light = _split(material(p))
        color = np.asarray(color, np.float32)
        there = color[..., 3] if color.shape[-1] == 4 else 255.0
        out = np.dstack([np.broadcast_to(color[..., :3], (*p.shape, 3)), np.where(shape(p), there, 0.0)])
        return out if light is None else (out, light)
    return paint
