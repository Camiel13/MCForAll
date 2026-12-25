"""Pictures of items, put together from shapes: a rod, a blade, a ball, a plate, a gem, a pot. You say where they are and what they are made of; light, outline and colors follow from
the shape, as in the pictures of the game.

A picture is 16 by 16 pixels: x goes right, y goes up, and (0, 0) is its lower left corner. `+` puts one shape on top of another, and mod.item, block.plant and mod.block take the whole.
"""
import math
from dataclasses import dataclass, field, replace

import numpy as np

from ..errors import McfaError
from ..model import mat, tones
from ..model.paint import Patch, hash01
from . import Picture

SIZES = (16, 32)
SUN = np.array([-0.55, 0.62, 0.56]) / np.linalg.norm([-0.55, 0.62, 0.56])     # from the upper left and from the front, as in the game
RIM = 0.5


@dataclass(frozen=True)
class _Layer:
    """One shape. field: (x, y) -> how far inside in pixels, the way that its surface looks (nx, ny), and (a, b), its place on its material. look: a color or a material. relief: how much its form does
    with the light. light: tones up or down. sharp: it has no outline of its own. exact: its colors stay as they are. group: throws no shade on others with this number."""
    field: object = field(repr=False)
    look: object = "#808080"
    light: float = 0.0
    relief: float = 1.0
    glass: bool = False
    sharp: bool = False
    exact: bool = False
    group: int = 0


@dataclass(frozen=True)
class Art:
    """Shapes on top of each other. `a + b` puts b on top, `.move`, `.turn`, `.mirror` and `.grow` change the whole, `.cut(other)` takes a shape out of it, `.picture()` makes the picture."""
    layers: tuple = field(default=(), repr=False)

    def __add__(self, other) -> "Art":
        if not isinstance(other, Art):
            raise McfaError("art", f"{other!r} is not a shape", "add what art.rod, art.plate and the others return")
        return Art(self.layers + other.layers)

    def _through(self, back, turn=None) -> "Art":
        def made(layer):
            old = layer.field

            def field_(x, y):
                d, nx, ny, a, b = old(*back(x, y))
                return (d, *(turn(nx, ny) if turn else (nx, ny)), a, b)
            return replace(layer, field=field_)
        return Art(tuple(made(x) for x in self.layers))

    def move(self, x: float = 0, y: float = 0) -> "Art":
        """The same, moved. x: pixels to the right. y: pixels up."""
        return self._through(lambda a, b: (a - x, b - y))

    def turn(self, degrees: float, around=(8, 8)) -> "Art":
        """The same turned clockwise. degrees: how far; what stands upright becomes a tool in the hand with 45. around: the place that stays where it is."""
        c, s, (px, py) = math.cos(math.radians(degrees)), math.sin(math.radians(degrees)), around
        return self._through(lambda a, b: (px + (a - px) * c - (b - py) * s, py + (a - px) * s + (b - py) * c), lambda nx, ny: (nx * c + ny * s, -nx * s + ny * c))

    def mirror(self, x: float = 8) -> "Art":
        """The same as in a mirror. x: where that stands. `half + half.mirror()` is even on both sides."""
        return self._through(lambda a, b: (2 * x - a, b), lambda nx, ny: (-nx, ny))

    def grow(self, times: float, around=(8, 8)) -> "Art":
        """The same, larger or smaller. times: how much larger. around: the place that stays where it is."""
        px, py = around
        made = self._through(lambda a, b: (px + (a - px) / times, py + (b - py) / times))
        return Art(tuple(replace(x, field=lambda a, b, old=x.field: (lambda got: (got[0] * times, *got[1:]))(old(a, b))) for x in made.layers))

    def cut(self, other: "Art") -> "Art":
        """Take a shape out of this, and not out of what lies below it later. other: that shape: the hole of a ring, a bite, a keyhole."""
        if not isinstance(other, Art):
            raise McfaError("art.cut", f"{other!r} is not a shape", "give what art.ball, art.plate and the others return")

        def made(layer):
            old = layer.field

            def field_(x, y):
                d, *rest = old(x, y)
                for hole in other.layers:
                    d = np.minimum(d, -np.asarray(hole.field(x, y)[0], float))
                return (d, *rest)
            return replace(layer, field=field_)
        return Art(tuple(made(x) for x in self.layers))

    def picture(self, size: int = 16, outline: float = 1.0, colors: int = 16) -> Picture:
        """The picture. mod.item does this by itself; use it for another look. size: 16 pixels, or 32 for twice as fine. outline: how dark the edge is, 0 for none and 1 as in the game. colors: at most so many."""
        return Picture(_painted(self, size, outline, colors))


# ---------------------------------------------------------------- shapes

def _number(where: str, name: str, value, low: float, high: float) -> float:
    if not isinstance(value, (int, float)) or not low <= value <= high:
        raise McfaError(where, f"{name}={value!r} is not possible", f"use {low:g} to {high:g}")
    return float(value)


def _points(where: str, points, least: int) -> np.ndarray:
    try:
        made = np.array([[float(v) for v in p] for p in points])
        assert made.ndim == 2 and made.shape[1] == 2 and len(made) >= least and np.abs(made).max() < 200
    except (TypeError, ValueError, AssertionError):
        raise McfaError(where, f"{points!r} is not a list of places", f"give at least {least} places as (x, y), such as (2, 2)") from None
    return made


def _smooth(points: np.ndarray, closed: bool, parts: int = 6) -> np.ndarray:
    """More points on a line that flows through these."""
    n, out = len(points), []
    at = (lambda i: points[i % n]) if closed else (lambda i: points[min(max(i, 0), n - 1)])
    for i in range(n if closed else n - 1):
        a, b, c, d = at(i - 1), at(i), at(i + 1), at(i + 2)
        for t in np.linspace(0, 1, parts, endpoint=False):
            out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return np.array(out if closed else [*out, points[-1]])


def _made(where: str, field_, look, **more) -> Art:
    if not callable(look):
        mat.rgb(look)                                  # says what is wrong with a color
    return Art((_Layer(field_, look, **more),))


def rod(points, width=2.6, look="#8a6038", ends: str = "round", form: str = "round", curve: bool = True, relief: float = 1.0) -> Art:
    """Something long: a stick, a handle, a bone, a horn, a rope, a tail, a bow, a snake. `art.rod([(2, 2), (13, 13)], 2.6, mat.wood("#8a6038"))`.

    points: the places that it goes through, from its beginning to its end. width: in pixels, or a list that goes along it: `[4, 1]` gets thinner, `[3, 2, 2, 3]` is a bone. A width of 2.6 is
    the handle of a tool: a line of light between two dark ones. ends: "round", "flat", or "point" for a pointed far end. form: "round", "ridge" for two flat sides with an edge in the middle,
    as of a blade, or "flat". curve: flow through the points; False goes straight from one to the next. relief: how much its form does with the light, 0 to 2.
    """
    where = "art.rod"
    made = _points(where, points, 2)
    widths = [_number(where, "width", w, 0.5, 40) for w in (width if isinstance(width, (list, tuple)) else [width])]
    for name, value, known in (("ends", ends, ("round", "flat", "point")), ("form", form, ("round", "ridge", "flat"))):
        if value not in known:
            raise McfaError(where, f"{name}={value!r} is not known", f"use {', '.join(known)}")
    line = _smooth(made, False) if curve and len(made) > 2 else made
    steps = np.linalg.norm(np.diff(line, axis=0), axis=1)
    far = np.concatenate([[0], np.cumsum(steps)])
    if far[-1] <= 0:
        raise McfaError(where, "all of its points are the same", "give two different ones")

    def field_(x, y):
        best = None
        for k, (a, b) in enumerate(zip(line, line[1:])):
            way = b - a
            long = max(np.hypot(*way), 1e-9)
            u, v = way / long, np.array([-way[1], way[0]]) / long
            along, across = (x - a[0]) * u[0] + (y - a[1]) * u[1], (x - a[0]) * v[0] + (y - a[1]) * v[1]
            low, high = 0.0 if k or ends == "round" else -0.01, long if k < len(line) - 2 or ends == "round" else long + 0.01
            t = np.clip(along, 0, long)
            place = (far[k] + t) / far[-1]
            half = np.interp(place, np.linspace(0, 1, len(widths)), widths) / 2 if len(widths) > 1 else np.full(x.shape, widths[0] / 2)
            if ends == "point":
                left = far[-1] - far[k] - along
                half = np.minimum(half, np.maximum(left, 0) * 0.5 * widths[-1] / max(1.2 * widths[-1], 1e-6) + 0.05 * (left > 0))
            over = along - t
            apart = np.hypot(over, across)
            d = half - apart
            if ends == "flat":
                d = np.where((along < low) | (along > high), np.minimum(d, -np.abs(over) + 1e-6), half - np.abs(across))
            side = np.clip(across / np.maximum(half, 1e-6), -1, 1)
            lean = {"round": side * 0.95, "ridge": np.sign(np.round(across, 3)) * 0.62, "flat": side * 0.0}[form]
            tip = np.clip(over / np.maximum(half, 1e-6), -1, 1) * 0.8 if form == "round" else 0
            got = d, lean * v[0] + tip * u[0], lean * v[1] + tip * u[1], across, far[k] + along
            best = got if best is None else tuple(np.where(d > best[0], new, old) for new, old in zip(got, best))
        return best
    return _made(where, field_, look, relief=_number(where, "relief", relief, 0, 2))


def blade(start, end, width: float = 3.0, look=None, point: float = 1.4) -> Art:
    """The blade of a sword, a dagger or a spear: two sides that catch the light differently, and a point at the end. look: a color or a material (default: steel). point: how long the point is, times its
    width. A sword: `art.rod([(2, 2), (4.5, 4.5)], 2.6, WOOD) + art.blade((5, 5), (14.5, 14.5)) + art.rod([(3, 7), (7, 3)], 2, GOLD)`: handle, blade, and the guard on top."""
    where = "art.blade"
    (a, b), wide, long = _points(where, [start, end], 2), _number(where, "width", width, 1, 16), _number(where, "point", point, 0.2, 6)
    whole = np.hypot(*(b - a))
    if whole < 1:
        raise McfaError(where, "it begins where it ends", "give two places that lie apart")
    u = (b - a) / whole
    v = np.array([-u[1], u[0]])

    def field_(x, y):
        along, across = (x - a[0]) * u[0] + (y - a[1]) * u[1], (x - a[0]) * v[0] + (y - a[1]) * v[1]
        half = np.minimum(wide / 2, np.maximum(whole - along, 0) / long)
        d = np.minimum(np.where(along < -0.01, along, np.inf), half - np.abs(across))
        lean = np.where(np.round(across, 3) >= 0, 0.72, -0.62)
        return d, lean * v[0], lean * v[1], across, along
    return _made(where, field_, look if look is not None else mat.metal("#c9ced6"))


def ball(center=(8, 8), size=12, look="#c0392b", relief: float = 1.0) -> Art:
    """Something round: a fruit, a pearl, an eye, a bead, an egg. size: its width in pixels, or (width, height). look: a color or a material. relief: how round it looks, 0 to 2; a coin has 0.4."""
    where = "art.ball"
    (cx, cy), = _points(where, [center], 1)
    w, h = (_number(where, "size", s, 0.8, 64) / 2 for s in (size if isinstance(size, (list, tuple)) else (size, size)))

    def field_(x, y):
        a, b = (x - cx) / w, (y - cy) / h
        r = np.hypot(a, b)
        return (1 - r) * min(w, h), np.clip(a, -1, 1) * 0.97, np.clip(b, -1, 1) * 0.97, x - cx, y - cy
    return _made(where, field_, look, relief=_number(where, "relief", relief, 0, 2))


def plate(points, look="#8a9099", curve: bool = False, bevel: float = 2.0, relief: float = 1.0) -> Art:
    """A shape with an outline that you draw: the head of an axe, a shield, a coin, a letter, a hide, a leaf, a helmet. points: its corners in turn. look: a color or a material.

    curve: True flows through the points, for what grew. bevel: pixels along its edge that catch the light, such as 1 for paper and 5 for a loaf that is round all over. relief: how much that does with the light, 0 to 2.
    """
    where = "art.plate"
    made, wide = _points(where, points, 3), _number(where, "bevel", bevel, 0.3, 32)
    line = _smooth(made, True) if curve else made

    def field_(x, y):
        d, nx, ny = _inside(line, x, y)
        lean = np.clip(1 - d / wide, 0, 1) * 0.85
        return d, nx * lean, ny * lean, x, y
    return _made(where, field_, look, relief=_number(where, "relief", relief, 0, 2))


def _inside(line: np.ndarray, x, y):
    """How far inside a closed line, below 0 outside, and which way the nearest part of it looks."""
    best, nx, ny, crossed = np.full(x.shape, np.inf), np.zeros(x.shape), np.zeros(x.shape), np.zeros(x.shape, bool)
    for a, b in zip(line, np.roll(line, -1, axis=0)):
        way = b - a
        t = np.clip(((x - a[0]) * way[0] + (y - a[1]) * way[1]) / max(way @ way, 1e-9), 0, 1)
        dx, dy = a[0] + t * way[0] - x, a[1] + t * way[1] - y
        d = np.hypot(dx, dy)
        near = d < best
        best, nx, ny = np.where(near, d, best), np.where(near, dx / np.maximum(d, 1e-6), nx), np.where(near, dy / np.maximum(d, 1e-6), ny)
        if a[1] != b[1]:
            crossed ^= ((a[1] > y) != (b[1] > y)) & (x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0])
    return np.where(crossed, best, -best), nx, ny


def gem(center=(8, 8), size=(9, 11), look=None, sides: int = 8, table: float = 0.5) -> Art:
    """A cut stone: a flat face in the middle, and facets around it that each catch the light in their own way. size: (width, height). sides: 4 to 12. table: how large the face in the middle is, 0 for a point.
    look: a color or a material (default: mat.crystal)."""
    where = "art.gem"
    (cx, cy), = _points(where, [center], 1)
    w, h = (_number(where, "size", s, 2, 64) / 2 for s in (size if isinstance(size, (list, tuple)) else (size, size)))
    n, flat = int(_number(where, "sides", sides, 3, 12)), _number(where, "table", table, 0, 0.9)

    def field_(x, y):
        a, b = (x - cx) / w, (y - cy) / h
        part = np.floor((np.arctan2(a, b) / math.tau + 0.5 / n) * n) % n
        way = part / n * math.tau
        r = (a * np.sin(way) + b * np.cos(way)) / math.cos(math.pi / n)      # 1 on the edge
        lean = np.where(r > flat, 0.8, 0.12)
        own = (hash01(part.astype(int) + 7, np.full(x.shape, n)) - 0.5) * 0.25
        return (1 - r) * min(w, h), np.sin(way) * (lean + own * (r > flat)), np.cos(way) * (lean + own * (r > flat)), a * w, b * h
    return _made(where, field_, look if look is not None else mat.crystal("#4fc3d9"), relief=1.25)


GROUPS = iter(range(1, 1 << 30))


def box(center=(8, 8), size=(6, 10, 4), look="#8a9099", top=None, side=None) -> Art:
    """A block seen from a corner, as blocks lie in a slot: an ingot, a crate, a book, a cake, a slice of cheese, a chest. size: (to the right front, to the right back, high) in pixels.
    look: what it is made of; top and side: another color or material for its top and for its right side. An ingot is `art.box(size=(6, 11, 4), look=mat.metal("#c9ced6"))`."""
    where = "art.box"
    (cx, cy), = _points(where, [center], 1)
    w, d, h = (_number(where, "size", s, 0.5, 40) for s in (size if isinstance(size, (list, tuple)) and len(size) == 3 else (None,) * 3))
    a, b, up = np.array([0.88, -0.44]) * w, np.array([0.88, 0.44]) * d, np.array([0.0, 1.0]) * h
    left = np.array([cx, cy]) - (a + b + up) / 2
    group, out = -next(GROUPS), []
    for corner, one, two, light, what, sizes in ((left + up, a, b, 1.25, top or look, (w, d)), (left, a, up, 0.0, look, (w, h)), (left + a, b, up, -1.35, side or look, (d, h))):
        turned = np.linalg.inv(np.stack([one, two], 1))

        def field_(x, y, corner=corner, turned=turned, one=one, two=two, sizes=sizes):
            u, v = turned[0, 0] * (x - corner[0]) + turned[0, 1] * (y - corner[1]), turned[1, 0] * (x - corner[0]) + turned[1, 1] * (y - corner[1])
            slant = abs(one[0] * two[1] - one[1] * two[0])
            far = np.minimum(np.minimum(u, 1 - u) * slant / np.hypot(*two), np.minimum(v, 1 - v) * slant / np.hypot(*one))
            return far + 1e-3, np.zeros(x.shape), np.zeros(x.shape), (u - 0.5) * sizes[0], (v - 0.5) * sizes[1]
        out.append(_Layer(field_, what, light=light, group=group))
    return Art(tuple(out))


def ring(center=(8, 8), size=11, width: float = 2.4, look=None) -> Art:
    """A ring, a hoop, a link, a bracelet, the rim of a lens. size: its width, or (width, height). width: how thick it is. look: a color or a material (default: gold)."""
    where = "art.ring"
    (cx, cy), = _points(where, [center], 1)
    w, h = (_number(where, "size", s, 3, 64) / 2 for s in (size if isinstance(size, (list, tuple)) else (size, size)))
    half = _number(where, "width", width, 0.8, 16) / 2

    def field_(x, y):
        a, b = (x - cx) / (w - half), (y - cy) / (h - half)
        r = np.maximum(np.hypot(a, b), 1e-6)
        off = (r - 1) * (min(w, h) - half)
        side = np.clip(off / half, -1, 1) * 0.95
        return half - np.abs(off), a / r * side, b / r * side, off, np.arctan2(b, a) * w
    return _made(where, field_, look if look is not None else mat.metal("#e8b83a"))


def pot(profile, look="#b5623c", x: float = 8.0, fill=None, full: float = 0.6) -> Art:
    """Something that was turned on a wheel: a bottle, a cup, a vase, a bell, a barrel, a hat. profile: from below to above, `[(height, width), ...]` in pixels: a flask is
    `[(1, 6), (3, 10), (6, 10), (9, 4), (13, 4)]`. x: its middle. look: a color or a material; `art.glass("#cfe4ea")` to look through. fill: what is in the glass, a color or a material, up to `full` of its height."""
    where = "art.pot"
    made = _points(where, profile, 2)
    if (np.diff(made[:, 0]) < 0).any() or (made[:, 1] <= 0).any():
        raise McfaError(where, f"profile {profile!r} is not possible", "give (height, width) from below to above, with widths above 0")
    high, wide = made[:, 0], made[:, 1] / 2

    def field_(px, py, shrink=0.0, top=None):
        half = np.interp(py, high, wide) - shrink
        a = px - x
        d = np.minimum(half - np.abs(a), np.minimum(py - high[0] - shrink, (high[-1] if top is None else top) - py))
        slope = (np.interp(py + 0.5, high, wide) - np.interp(py - 0.5, high, wide))
        side = np.clip(a / np.maximum(half, 1e-6), -1, 1)
        return d, side * 0.92, np.clip(-slope * np.abs(side), -0.7, 0.7) + 0.12, a, py
    glassy = isinstance(look, Glass)
    out = Art((_Layer(field_, look.color if glassy else look, glass=glassy),))
    if fill is not None:
        level = high[0] + (high[-1] - high[0]) * _number(where, "full", full, 0.05, 1)
        inside = Art((_Layer(lambda a, b: field_(a, b, 1.0, level), fill, sharp=True),))
        surface = Art((_Layer(lambda a, b: (lambda got: (np.minimum(got[0], b - level + 1.05), *got[1:]))(field_(a, b, 1.0, level)), fill, light=1.0, relief=0.0, sharp=True),))
        out = inside + surface + out if glassy else out + inside
    return out


@dataclass(frozen=True)
class Glass:
    """What art.glass returns."""
    color: object


def glass(color="#cfe4ea") -> Glass:
    """For art.pot: glass that you look through, with its rim and a light on it."""
    mat.rgb(color)
    return Glass(color)


def leaf(start, end, width: float = 5.0, look="#5d9a3a", rib: bool = True, cuts: int = 0, bend: float = 0.0) -> Art:
    """A leaf, a petal, a feather or a flame, from its stalk to its tip: start and end are places. look: a color or a material. rib: a line through the middle. cuts: how many notches it has on its sides, for a feather or an oak. bend: pixels that its middle lies aside."""
    where = "art.leaf"
    (a, b), wide = _points(where, [start, end], 2), _number(where, "width", width, 1, 40) / 2
    whole, bow = np.hypot(*(b - a)), _number(where, "bend", bend, -20, 20)
    if whole < 1:
        raise McfaError(where, "it begins where it ends", "give two places that lie apart")
    u = (b - a) / whole
    v = np.array([-u[1], u[0]])

    def field_(x, y):
        along, across = (x - a[0]) * u[0] + (y - a[1]) * u[1], (x - a[0]) * v[0] + (y - a[1]) * v[1]
        t = np.clip(along / whole, 0, 1)
        across = across - bow * np.sin(t * math.pi)
        half = wide * np.sin(np.clip(t, 0, 1) ** 0.75 * math.pi) ** 0.7
        if cuts:                                       # slits that run up and outwards, as between the barbs of a feather
            slit = ((along - np.abs(across) * 0.9) / whole * (cuts + 0.5) + 0.5 * (across > 0)) % 1
            half = np.where((slit < min(0.4, 1.15 * cuts / whole)) & (np.abs(across) > wide * 0.3), np.minimum(half, wide * 0.3), half)
        half = np.maximum(half, 0.55 * (along > -0.5) * (along < whole))
        d = np.minimum(half - np.abs(across), np.minimum(along + 0.5, whole - along + 0.01))
        lean = np.where(np.round(across, 3) >= 0, 0.45, -0.45) if rib else np.clip(across / np.maximum(half, 1e-6), -1, 1) * 0.7
        return d, lean * v[0], lean * v[1], across, along
    return _made(where, field_, look)


def bits(center=(8, 6), size=(12, 9), look="#8a6038", each: float = 2.6, many: int = 9, heap: bool = False, seed: int = 0) -> Art:
    """Small things together: seeds, nuggets, berries, coins. size: how wide and high they lie. look: a color or a material. each: pixels of one. many: how many. heap: piled up to a point, for dust and grain."""
    where = "art.bits"
    (cx, cy), = _points(where, [center], 1)
    w, h = (_number(where, "size", s, 2, 64) / 2 for s in (size if isinstance(size, (list, tuple)) else (size, size)))
    one, count, places = _number(where, "each", each, 1, 16), int(_number(where, "many", many, 1, 60)), []
    for k in range(count):                             # as the seeds of a sunflower: everywhere as many
        a, r = k * 2.39996 + seed, math.sqrt((k + 0.35) / count)
        off = [(float(hash01(k, seed, n)) - 0.5) * one * 0.5 for n in (1, 2)]
        px, py = cx + math.cos(a) * r * max(0.0, w - one / 2) + off[0], cy + math.sin(a) * r * max(0.0, h - one / 2) + off[1]
        if heap:
            px = cx + (px - cx) * (0.98 - 0.42 * ((py - cy) / h + 1))
        places.append((px, py))
    out = plate([(cx - w, cy - h + 0.4), (cx - w * 0.7, cy - h * 0.2), (cx - w * 0.2, cy + h), (cx + w * 0.2, cy + h), (cx + w * 0.7, cy - h * 0.2), (cx + w, cy - h + 0.4)], look, bevel=h) if heap else Art()
    for k, at in enumerate(sorted(places, key=lambda p: -p[1])):
        big = one * (0.85 + 0.35 * float(hash01(k, seed, 3)))
        out = out + ball(at, (big, big * 0.95), look)
    return out


def mark(rows, at=(8, 8), **colors) -> Art:
    """Small things that you put down pixel by pixel on top of the rest: a face, a sign, a crack, a light. rows: as in item.draw, one letter is one pixel. at: the middle of it. The colors stay as you give them."""
    where = "art.mark"
    rows = [rows] if isinstance(rows, str) else list(rows)
    if not rows or not all(isinstance(r, str) for r in rows):
        raise McfaError(where, "that is not a drawing", 'give rows of characters: art.mark(["W.W", ".W."], W="#ffffff")')
    letters = sorted({c for r in rows for c in r} - {".", " "})
    if missing := [c for c in letters if c not in colors]:
        raise McfaError(where, f"{', '.join(missing)} has no color", f'add {missing[0]}="#c04020"')
    (cx, cy), = _points(where, [at], 1)
    wide, high = max(map(len, rows)), len(rows)
    left, top = round(cx - wide / 2), round(cy + high / 2)
    out = []
    for c in letters:
        def field_(x, y, c=c):
            i, j = np.floor(x - left).astype(int), np.floor(top - y).astype(int)
            on = np.zeros(x.shape, bool)
            for row, text in enumerate(rows):
                for column, one in enumerate(text):
                    if one == c:
                        on |= (i == column) & (j == row)
            return np.where(on, 1.0, -1.0), np.zeros(x.shape), np.zeros(x.shape), x, y
        out.append(_Layer(field_, colors[c], relief=0.0, sharp=True, exact=True))
    return Art(tuple(out))


# ---------------------------------------------------------------- from shapes to pixels

def _material(look, a: np.ndarray, b: np.ndarray, size: int) -> tuple[np.ndarray, "np.ndarray | None", dict]:
    """What color the material has at (a, b), how much lighter or darker than the color around it that is, and how it shines."""
    if not callable(look):
        return np.broadcast_to(mat.rgb(look), (*a.shape, 3)).astype(float), None, {}
    side, dense = 48, size / 16
    n = int(side * dense)
    # It is painted on the front of a box, with its long side up, and every pixel looks up its own place there
    made = look(Patch((-side / 2, -side / 2, -1), (side, side, 2), 0, "north", n, n, dense, way="y"))
    color = np.asarray(made[0] if isinstance(made, tuple) else made, float)[..., :3]
    i = np.clip(np.floor((side / 2 - a) * dense).astype(int), 0, n - 1)
    j = np.clip(np.floor((side / 2 - b) * dense).astype(int), 0, n - 1)
    return color[j, i], None, getattr(look, "finish", {})


def _painted(art: Art, size: int, outline: float, colors: int) -> np.ndarray:
    where = "art.picture"
    if size not in SIZES:
        raise McfaError(where, f"size={size!r} is not possible", "use 16, as in the game, or 32 for twice as fine")
    _number(where, "outline", outline, 0, 1.5)
    if not art.layers:
        raise McfaError(where, "there are no shapes", "begin with one, such as art.ball()")
    fine = size / 16
    j, i = np.mgrid[0:size, 0:size]
    x, y = (i + 0.5) / fine, 16 - (j + 0.5) / fine
    top, inside = np.full((size, size), -1), np.full((size, size), -np.inf)
    made, seen = [], np.zeros((size, size), bool)
    for k, layer in enumerate(art.layers):
        d, nx, ny, a, b = (np.broadcast_to(np.asarray(v, float), x.shape) for v in layer.field(x, y))
        d = d * fine
        on = d > 0
        made.append((layer, nx, ny, a, b))
        if layer.glass:                                # only its rim and its lights are there; what is behind it stays to be seen
            rim = on & (d <= 1.05)
            shine = on & ~rim & (d <= 2.4) & (nx < -0.25) & (y > np.median(y[on]) if on.any() else False)
            on = rim | shine | (on & (top < 0))
        top, inside = np.where(on, k, top), np.where(on, d, inside)
    there = top >= 0
    if not there.any():
        raise McfaError(where, "nothing of it lies in the picture", "x and y go from 0 to 16, with (0, 0) at the lower left")
    around = np.pad(top, 1, constant_values=-1)
    beside = {way: around[1 + way[0]:size + 1 + way[0], 1 + way[1]:size + 1 + way[1]] for way in ((-1, 0), (1, 0), (0, -1), (0, 1))}
    out, alpha, fixed = np.zeros((size, size, 3)), np.where(there, 255, 0), np.zeros((size, size), bool)
    tone, base = np.full((size, size), 3.0), np.zeros((size, size, 3))
    strong = np.ones((size, size))
    for k, one in enumerate(made):
        on = top == k
        if not on.any():
            continue
        layer, nx, ny, a, b = one
        color, _, finish = _material(layer.look, a, b, size)
        if layer.exact:
            out[on], fixed[on] = color[on], True
            continue
        middle = np.median(color[on], axis=0)
        # Its grain becomes a tone up or down, so that it does not bring a hundred colors along
        own = (color @ (0.299, 0.587, 0.114)) / max(1.0, float(middle @ (0.299, 0.587, 0.114)))
        hue = np.abs(tones.space(color)[..., 1:] - tones.space(middle)[1:]).max(-1) > 0.035
        base[on] = np.where(hue[..., None], color, middle)[on]
        n = np.stack([nx, ny], -1) * layer.relief
        long = np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-6)
        n = n / np.maximum(long / 0.98, 1)
        up = np.sqrt(np.clip(1 - (n ** 2).sum(-1), 0, 1))
        light = n[..., 0] * SUN[0] + n[..., 1] * SUN[1] + up * SUN[2]
        flat = SUN[2]
        value = 3 + np.where(light > flat, (light - flat) / (1 - flat) * 1.9, (light - flat) / (flat + 0.8) * 3.4) * finish.get("contrast", 1.0) + layer.light
        value = value + np.where(hue, 0, np.clip((own - 1) * finish.get("grain", 5.0), -1.2, 1.2))
        if shine := finish.get("shine", 0.0):
            value = value + shine * 2.2 * (light > 0.93) + shine * 0.5 * np.sign(value - 3) * (np.abs(value - 3) > 0.5)
        if layer.glass:
            value = np.where(inside > 1.05, 5.0, 2.6 + (light - flat) * 2)
            alpha[on & (inside > 2.4)] = 70
            alpha[on & (inside > 1.05) & (nx >= -0.25)] = 70
        tone[on], strong[on] = value[on], finish.get("rim", 1.0)
    whole, group = np.round(np.clip(tone, 0, 5)), np.array([m[0].group for m in made] + [0])
    # A shape on top throws a little shade on what lies to the right of it and below it
    for way in ((-1, 0), (0, -1)):
        above = beside[way]
        plain = np.array([not m[0].sharp and not m[0].glass for m in made] + [False])
        whole = np.where(there & (above > top) & plain[above] & ~fixed & ((group[above] == 0) | (group[above] != group[top])), np.minimum(whole, 2), whole)
    whole = tones.calm(whole, there & ~fixed, top)
    empty = {way: got < 0 for way, got in beside.items()}
    lit, dark = empty[-1, 0] | empty[0, -1], empty[1, 0] | empty[0, 1]
    sharp = np.array([m[0].sharp for m in made] + [False])[top]
    rim = there & ~fixed & ~sharp & (lit | dark)
    core = there & ~rim
    near = np.pad(core, 1)
    held = near[:-2, 1:-1] | near[2:, 1:-1] | near[1:-1, :-2] | near[1:-1, 2:]          # a part so thin that it has no inside keeps its color, or it would be a black line
    if outline:
        edge = np.where(dark, 0.0, 1.0)
        thin = np.where(dark & ~lit, 1.0, np.where(lit & ~dark, 3.0, 2.0))
        goal = np.where(held, edge, thin)
        whole = np.where(rim, np.round(whole + (np.minimum(goal, whole) - whole) * min(1, outline)), whole)
    for y_, x_ in zip(*np.nonzero(there & ~fixed)):
        out[y_, x_] = _ramped(base[y_, x_], strong[y_, x_])[int(np.clip(whole[y_, x_], 0, 5))]
    if (there & ~fixed).any():
        out = tones.few(out, colors, there & ~fixed)
    return np.dstack([np.clip(np.round(out), 0, 255), alpha]).astype(np.uint8) * (alpha > 0)[..., None].astype(np.uint8)


def _relief(which: np.ndarray, paint: np.ndarray, light: float = 1.0, edge: float = 1.0, grain: float = 0.0) -> np.ndarray:
    """(size, size, 4) of a picture that is flat: which color every pixel has, or -1. Patches of color stand out a little, and the whole gets an outline."""
    size, there = len(which), which >= 0
    around = np.pad(which, 1, constant_values=-1)
    up, down, left, right = around[:-2, 1:-1], around[2:, 1:-1], around[1:-1, :-2], around[1:-1, 2:]
    lit = (up != which).astype(float) + (left != which)
    dark = (down != which).astype(float) + (right != which)
    # The whole is a little round: the upper left of it catches more light
    j, i = np.mgrid[0:size, 0:size]
    if there.any():
        ys, xs = np.nonzero(there)
        far = ((xs.mean() - i) / max(1.0, np.ptp(xs) / 2) + (ys.mean() - j) / max(1.0, np.ptp(ys) / 2)) / 2
    else:
        far = np.zeros((size, size))
    dots = hash01(j + 3, i + 5, np.full((size, size), int(there.sum())))
    tone = 3 + light * (0.55 * np.clip(lit - dark, -1.6, 1.6) + 1.1 * far) + grain * 1.1 * np.where(dots > 0.86, 1, np.where(dots < 0.14, -1, 0))
    tone = tones.calm(np.round(np.clip(tone, 1, 5)), there, which)
    open_ = {"up": up < 0, "left": left < 0, "down": down < 0, "right": right < 0}
    over, under = open_["up"] | open_["left"], open_["down"] | open_["right"]
    rim = there & (over | under)
    inner = np.pad(there & ~rim, 1)
    held = inner[:-2, 1:-1] | inner[2:, 1:-1] | inner[1:-1, :-2] | inner[1:-1, 2:]
    goal = np.where(held, np.where(under, 0, 1), np.where(under & ~over, 1, np.where(under, 2, 3)))
    if edge:
        tone = np.where(rim, np.round(tone + (np.minimum(goal, tone) - tone) * min(1, edge)), tone)
    out = np.zeros((size, size, 4), np.uint8)
    for y, x in zip(*np.nonzero(there)):
        out[y, x] = (*np.clip(np.round(_ramped(paint[which[y, x]])[int(np.clip(tone[y, x], 0, 5))]), 0, 255), 255)
    return out


_RAMPS = {}


def _ramped(color, contrast: float = 1.0) -> np.ndarray:
    key = (*(int(round(float(v) / 4)) * 4 for v in color), float(contrast))
    if key not in _RAMPS:
        _RAMPS[key] = tones.ramp(key[:3], contrast)
    return _RAMPS[key]


__all__ = ["Art", "Glass", "ball", "bits", "blade", "box", "gem", "glass", "leaf", "mark", "plate", "pot", "ring", "rod"]
