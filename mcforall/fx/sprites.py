"""The small pictures that particles are made of. White, so that every effect gives them its own colors."""
import hashlib
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

from ..errors import McfaError
from ..model.paint import hash01


def _grid(size):
    j, i = np.mgrid[0:size, 0:size]
    x, y = (i + 0.5) / size * 2 - 1, (j + 0.5) / size * 2 - 1
    return x, y, np.hypot(x, y), np.arctan2(y, x)


def _noise(x, y, cells: float, seed: int):
    """Smooth noise 0..1 with about `cells` spots per side."""
    px, py = (x + 1) / 2 * cells + 50, (y + 1) / 2 * cells + 50
    ix, iy = np.floor(px), np.floor(py)
    fx, fy = px - ix, py - iy
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    out = 0
    for dx in (0, 1):
        for dy in (0, 1):
            out = out + (fx if dx else 1 - fx) * (fy if dy else 1 - fy) * hash01(ix + dx, iy + dy, np.full(x.shape, seed))
    return out


def _steps(v, n: int):
    """Few levels instead of a smooth slope, so that it fits the blocky world."""
    return np.ceil(np.clip(v, 0, 1) * n) / n


def _white(mask, shade=None):
    shade = np.ones_like(mask) if shade is None else shade
    return np.dstack([shade, shade, shade, np.clip(mask, 0, 1)])


def glow(size, k):
    _, _, r, _ = _grid(size)
    return _white(np.clip(1 - r, 0, 1) ** 2.2)


def flame(size, k):
    x, y, r, _ = _grid(size)
    edge = r + (_noise(x, y, 4, 11 + k) - 0.5) * 0.75 + (_noise(x, y, 9, 31 + k) - 0.5) * 0.35
    inside = np.clip((0.82 - edge) / 0.7, 0, 1)
    return _white(_steps(inside, 5) ** 1.2 * (r < 0.98))


FILM = 8                                                # pictures of what moves by itself: fire and puff


def fire(size, k):
    """A tongue of fire that licks up and lets go of pieces: a film that goes round."""
    x, y, _, _ = _grid(size)
    high, t = (1 - y) / 2, k / FILM                    # 0 at its foot, 1 at its top

    def torn(seed, cells):                             # noise that streams up and is back where it began after the last picture
        def at(shift):
            return _noise(x, y + shift * 2 / cells * 3, cells, seed)
        return at(t) * (1 - t) + at(t - 1) * t
    n = torn(211, 3.2) * 0.6 + torn(223, 6.5) * 0.4
    lean = (torn(239, 2.2) - 0.5) * 0.9 * high
    wide = 0.78 * np.sin(np.clip(high * 0.86 + 0.2, 0, 1) * math.pi) ** 0.8 * (1 - 0.55 * high)
    body = 1 - np.abs(x + lean) / np.maximum(wide, 0.02) + (n - 0.55) * (0.5 + 2.1 * high)
    inside = np.clip(body * 1.5, 0, 1) * np.clip((0.98 - np.hypot(x * 1.15, (y - 0.42) * 1.75) + 3 * np.clip(0.42 - y, 0, 1)) * 4, 0, 1) * np.clip((1 - high) * 6, 0, 1)
    return _white(_steps(inside, 5) ** 1.1, _steps(np.clip(1.08 - 0.42 * high + 0.25 * np.clip(body, 0, 1), 0, 1), 6))


def puff(size, k):
    """A ball of smoke that swells, curls and falls apart into shreds: a film of one life."""
    x, y, r, a = _grid(size)
    t = k / (FILM - 1)
    swell, up = 0.8 + 0.3 * t, 0.35 * t
    n = _noise(x / swell, y / swell + up, 4.2, 251) * 0.6 + _noise(x / swell, y / swell + 1.4 * up, 8.5, 263) * 0.4
    edge = 0.74 + 0.22 * min(1.0, t * 1.5) - r + (n - 0.5) * (0.5 + 0.3 * t)
    holes = np.clip((n + 0.35 * (1 - r) * (1 - t) - (-0.1 + 0.68 * t ** 1.2)) * 5, 0, 1)
    inside = np.clip(edge / 0.24, 0, 1) * holes
    ball = np.sqrt(np.clip(1 - r * r, 0, 1))
    shade = 0.74 + 0.16 * ball - 0.2 * y * (1 - 0.5 * t) + 0.3 * (n - 0.5)
    return _white(_steps(inside, 4) * (r < 0.98), _steps(np.clip(shade, 0, 1), 8))


def smoke(size, k):
    x, y, r, _ = _grid(size)
    n = _noise(x, y, 3.5, 51 + k) * 0.65 + _noise(x, y, 8, 71 + k) * 0.35
    inside = np.clip((0.86 - r - (n - 0.5) * 0.8) / 0.45, 0, 1)
    shade = 0.72 + 0.2 * (0.5 - y / 2) + 0.22 * (_noise(x, y, 5, 91 + k) - 0.5)
    return _white(_steps(inside, 4) * 0.9 * (r < 0.98), _steps(np.clip(shade, 0, 1), 8))


def spark(size, k):
    x, y, _, _ = _grid(size)
    across = np.clip(1 - np.abs(x) * size / 2.6, 0, 1)
    along = np.clip(1 - np.abs(y + 0.25) / 0.75, 0, 1) ** 0.8
    return _white(across * along)


def ember(size, k):
    x, y, _, _ = _grid(size)
    far = np.abs(x) + np.abs(y)
    return _white(np.where(far < 0.45, 1.0, np.where(far < 0.95, 0.45, 0.0)))


def ring(size, k):
    x, y, r, a = _grid(size)
    wobble = (_noise(np.cos(a), np.sin(a), 12, 7) - 0.5) * 0.05
    edge = np.clip(1 - np.abs(r - 0.86 + wobble) / 0.1, 0, 1)
    inner = np.clip(r / 0.86, 0, 1) ** 5 * (r < 0.86) * 0.4
    return _white(_steps(np.maximum(edge, inner), 6) * (r < 1))


def flash(size, k):
    x, y, r, a = _grid(size)
    rays = 0.5 + 0.5 * np.cos(a * 5 + 1.1 * np.cos(a * 3 + 1))
    return _white(np.clip(1.15 - r * (1.15 + 1.5 * (1 - rays)), 0, 1) ** 1.6)


def chunk(size, k):
    x, y, _, a = _grid(size)
    edge = np.hypot(x, y) + 0.28 * (hash01(np.floor((a + math.pi) * 1.1), np.full(a.shape, 5 + k)) - 0.5)
    shade = 0.55 + 0.45 * (hash01(*np.mgrid[0:size, 0:size], np.full(x.shape, 17 + k))) * (y < 0.2) + 0.1 * (y < -0.3)
    return _white((edge < 0.82).astype(float), np.clip(shade, 0, 1))


def cloud(size, k):
    """Fog and steam: no steps and no edge, so that many of them become one soft mass."""
    x, y, r, _ = _grid(size)
    n = _noise(x, y, 2.6, 111 + k) * 0.6 + _noise(x, y, 6, 131 + k) * 0.4
    soft = np.clip(1 - r, 0, 1)
    soft = soft * soft * (3 - 2 * soft)
    return _white(np.clip(soft * (0.55 + 0.9 * n), 0, 1), np.clip(0.86 + 0.14 * n - 0.08 * y, 0, 1))


def beam(size, k):
    """A line from bottom to top, for lightning: a narrow core in a wide glow. It ends just past its own piece."""
    x, y, _, _ = _grid(size)
    across = np.exp(-(x * size / 1.7) ** 2) + 0.28 * np.exp(-(x * size / 6.5) ** 2)
    return _white(np.clip(across, 0, 1) * np.clip((1 - np.abs(y)) * 5, 0, 1))


def shaft(size, k):
    """A curtain of light that stands on its foot and is gone at its top, to make tall: a pillar over a treasure, a gate, a searchlight."""
    x, y, _, _ = _grid(size)
    across = 0.75 * np.exp(-(x / 0.16) ** 2) + 0.42 * np.exp(-(x / 0.5) ** 2) * (np.abs(x) < 0.98)
    return _white(np.clip(across, 0, 1) * np.clip((1 + y) / 1.7, 0, 1) ** 1.3 * np.clip((1 - y) * size / 3, 0, 1))


def scorch(size, k):
    """What a blast leaves on the ground: a burnt spot with rays."""
    x, y, r, a = _grid(size)
    rays = 0.62 + 0.3 * _noise(np.cos(a), np.sin(a), 9, 271 + k) + 0.12 * _noise(np.cos(a), np.sin(a), 22, 283 + k)
    n = _noise(x, y, 9, 293 + k)
    return _white(_steps(np.clip((rays - r) * 2.6 + (n - 0.5) * 0.7, 0, 1) * (r < 0.98), 5), np.clip(0.75 + 0.5 * (n - 0.5), 0, 1))


def star(size, k):
    """A twinkle with four points."""
    x, y, r, _ = _grid(size)
    return _white(np.clip((1.02 - np.abs(x) ** 0.55 - np.abs(y) ** 0.55) * 2.6, 0, 1) + np.clip(0.5 - r, 0, 1) * 0.6)


def dot(size, k):
    x, y, r, _ = _grid(size)
    return _white((r < 0.9).astype(float), _steps(np.clip(0.95 - 0.3 * (x + y) * 0.7, 0.55, 1), 5))


def drop(size, k):
    """Water: round below, with a point on top."""
    x, y, _, _ = _grid(size)
    wide = np.where(y > 0.25, np.sqrt(np.clip(0.45 - (y - 0.25) ** 2, 0, 1)), 0.67 * np.clip((y + 1) / 1.25, 0, 1) ** 1.25)
    shine = np.hypot(x + 0.22, y - 0.2) < 0.2
    return _white((np.abs(x) < wide) * 0.85 + shine * 0.15, 0.78 + 0.22 * shine)


def leaf(size, k):
    x, y, _, _ = _grid(size)
    c, s = math.cos(0.7 + k * 0.4), math.sin(0.7 + k * 0.4)
    along, across = x * c + y * s, y * c - x * s
    wide = 0.46 * np.clip(1 - (along + 0.12) ** 2 / 0.78, 0, 1) ** (0.8 + 0.3 * k)
    vein = (np.abs(across) < 1.1 / size) & (along < 0.7)
    stem = (np.abs(across) < 1.1 / size) & (along < -0.7)
    return _white(((np.abs(across) < wide) | stem).astype(float), np.where(vein, 0.68, 0.86 + 0.14 * (across < 0)))


def flake(size, k):
    """Snow: six arms with side arms."""
    x, y, r, a = _grid(size)
    turn = np.mod(a + math.pi / 6 + k * 0.26, math.pi / 3) - math.pi / 6
    along, across = r * np.cos(turn), np.abs(r * np.sin(turn))
    thin = 1.35 / size
    arm = (across < thin) & (along < 0.95)
    side = (np.abs(across - (along - (0.45 + 0.1 * k)) * 0.9) < thin * 1.3) & (along > 0.45 + 0.1 * k) & (along < 0.78)
    return _white((arm | side | (r < 0.16)).astype(float))


def bubble(size, k):
    x, y, r, _ = _grid(size)
    rim = np.clip(1 - np.abs(r - 0.82) / 0.14, 0, 1)
    shine = np.clip(1 - np.hypot(x + 0.38, y + 0.38) / 0.22, 0, 1)
    return _white(np.clip(rim * 0.8 + shine + 0.12 * (r < 0.82), 0, 1))


def slash(size, k):
    """The mark that a blade leaves in the air: a crescent, sharp outside and at both ends."""
    x, y, r, a = _grid(size)
    way = np.abs(np.arctan2(x, -y)) / 1.45             # 0 on top, 1 at both ends
    thick = 0.24 * np.clip(1 - way ** 2, 0, 1)
    inside = np.clip((r - (0.96 - thick)) / np.maximum(thick, 0.01), 0, 1) * (r < 0.96) * (way < 1)
    return _white(_steps(inside ** 1.3, 7))


def circle(size, k):
    """A circle to cast something with: rings, a star of six points, and signs along the edge."""
    x, y, r, a = _grid(size)
    line = 1.5 / size
    rings = sum((np.abs(r - at) < line * w).astype(float) for at, w in ((0.95, 1.3), (0.76, 1), (0.3, 1)))
    star = np.zeros_like(r)
    for turn in (0, math.pi):
        far = np.max([x * math.sin(turn + i * math.tau / 3) + y * math.cos(turn + i * math.tau / 3) for i in range(3)], axis=0)
        star += np.abs(far - 0.38) < line
    part, u = np.floor(a / math.tau * 18), np.mod(a / math.tau * 18, 1)
    sign = (hash01(part, np.floor((r - 0.8) / 0.035), np.floor(u * 5)) > 0.45) & (r > 0.8) & (r < 0.9) & (u > 0.18) & (u < 0.82)
    return _white(np.clip(rings + star * (r < 0.77) + sign, 0, 1) + 0.1 * (r < 0.95))


def shard(size, k):
    """A splinter of glass, ice or crystal."""
    x, y, _, _ = _grid(size)
    lean = (0.25, -0.35, 0.05)[k % 3]
    u = x - lean * y
    wide = 0.42 * np.clip(np.minimum((y + 1) / (0.9 + 0.3 * k), (1 - y) / (1.1 - 0.3 * k)), 0, 1)
    return _white((np.abs(u) < wide) * 0.92, np.where(u < -0.05, 1.0, 0.72) - 0.12 * (y > 0.3))


def spiral(size, k):
    """A whirl: arms that wind inwards."""
    _, _, r, a = _grid(size)
    arms = 0.5 + 0.5 * np.cos(a * 3 + 7 * np.sqrt(np.maximum(r, 1e-3)) * 1.6)
    return _white(_steps(np.clip(arms * 1.3 - 0.25, 0, 1) * np.clip((1 - r) * 3, 0, 1) + np.clip(0.35 - r, 0, 1), 6) * (r < 1))


HEART = """
.XX...XX.
XXXX.XXXX
XXXXXXXXX
XXXXXXXXX
xXXXXXXXx
.xXXXXXx.
..xXXXx..
...xXx...
....x....
"""
NOTE = """
...XXXXXX
...XXXXXX
...X....X
...X....X
...X....X
...X....X
.XXX..XXX
XXXX.XXXX
.XX...XX.
"""


def _written(text: str):
    """Rows of characters as a picture: . is empty, X is there, a small letter is darker, and 1 to 9 let through what is behind."""
    rows = [r.strip() for r in (text.strip("\n").split("\n") if isinstance(text, str) else text)]
    rows = [r for r in rows if r]
    side = max([len(rows), *map(len, rows)]) if rows else 0
    if not 2 <= side <= 64:
        raise McfaError("fx.sprite", f"it is {side} characters wide or high", "draw it with 2 to 64 rows of characters, such as [\".X.\", \"XXX\", \".X.\"]")
    art = np.zeros((side, side, 4))
    top, left = (side - len(rows)) // 2, (side - max(map(len, rows))) // 2
    for j, row in enumerate(rows):
        for i, c in enumerate(row):
            if c not in ". ":
                art[top + j, left + i] = (*[0.68 if c.islower() else 1.0] * 3, int(c) / 10 if c.isdigit() else 1.0)
    return art


@dataclass(frozen=True)
class Sprite:
    """A picture of your own for particles, from fx.sprite. cover: how much it still covers what is behind it when it gives light."""
    name: str
    size: int
    cover: float
    dull: bool
    pictures: tuple = field(repr=False, compare=False)

    def __lt__(self, other):
        return str(self) < str(other)

    def __str__(self):
        return self.name


def sprite(*frames, size: int = 16, cover: float = 0.6, light: bool = False) -> Sprite:
    """A picture of your own for fx.particles(sprite=...). With more frames, every particle takes one of them.

    Each frame is rows of characters: "." is empty, "X" is there, a small letter is darker, and 1 to 9 let through what is behind it:
    `fx.sprite([".X.X.", "XXXXX", ".xXx.", "..x.."])`. Or a function (x, y, r, a) -> how much is there, 0 to 1, with x and y from -1 to 1 (y goes down),
    r the distance from the middle and a the angle; `size` is then its size in pixels: `fx.sprite(lambda x, y, r, a: r < 0.8)`. Or the path of a .png, square
    or with its frames below each other. Particles give it their color, so draw in white, or use color="#ffffff" for a .png with colors of its own.
    light: whether it gives light when the particle does not say so. cover: 0 is pure light, 1 also covers what is behind it.
    """
    where, out = "fx.sprite", []
    if not frames:
        raise McfaError(where, "there is no picture in it", 'give rows of characters: fx.sprite([".X.", "XXX", ".X."])')
    if not 2 <= size <= 64 or not 0 <= cover <= 1:
        raise McfaError(where, f"size={size}, cover={cover} is not possible", "use a size of 2 to 64 pixels, and cover from 0 to 1")
    from ..project import own_file
    for f in frames:
        if callable(f):
            mask = np.asarray(f(*_grid(size)), float) * np.ones((size, size))
            out.append(_white(mask))
        elif isinstance(f, (list, tuple)) or isinstance(f, str) and "\n" in f:
            out.append(_written(f))
        else:
            path = own_file(f)
            if not path.is_file():
                raise McfaError(where, f"{path} does not exist", "give the path of a .png, or a list with rows of characters")
            art = np.asarray(Image.open(path).convert("RGBA"), float) / 255
            high, wide = art.shape[:2]
            if high % wide or not 2 <= wide <= 64:
                raise McfaError(where, f"{path} is {wide}x{high} pixels", "make it square, 2 to 64 pixels, or put square frames below each other")
            out += list(art.reshape(high // wide, wide, wide, 4))
    side = max(len(a) for a in out)
    pictures = []
    for a in out:                                      # one size for all frames, in the middle
        art, at = np.zeros((side, side, 4)), (side - len(a)) // 2
        art[at:at + len(a), at:at + len(a)] = a
        pictures.append(art)
    name = "own_" + hashlib.sha256(np.round(np.array(pictures) * 255).astype(np.uint8).tobytes() + f"{cover:g}".encode()).hexdigest()[:12]
    return Sprite(name, side, float(cover), not light, tuple(pictures))


# How much a sprite that gives light still covers what is behind it. Pure light turns pink and white against a bright sky.
COVER = {"flame": 0.7, "fire": 0.7, "puff": 0.85, "shaft": 0.15, "ember": 0.6, "spark": 0.3, "ring": 0.25, "beam": 0.35, "star": 0.3, "slash": 0.35, "circle": 0.4, "spiral": 0.4, "bubble": 0.4,
         **dict.fromkeys(("dot", "drop", "leaf", "flake", "shard", "heart", "note"), 0.8)}
# What does not give light by itself
DULL = {"smoke", "puff", "scorch", "chunk", "dot", "drop", "leaf", "flake", "shard", "bubble", "heart", "note"}
# name: (function, pixels per side, variants)
SPRITES = {"glow": (glow, 32, 1), "flame": (flame, 32, 4), "smoke": (smoke, 32, 4), "spark": (spark, 16, 1), "ember": (ember, 6, 1),
           "ring": (ring, 64, 1), "flash": (flash, 48, 1), "chunk": (chunk, 8, 4), "fire": (fire, 32, FILM), "puff": (puff, 32, FILM), "shaft": (shaft, 32, 1), "scorch": (scorch, 48, 2),
           "cloud": (cloud, 48, 3), "beam": (beam, 32, 1), "star": (star, 15, 1), "dot": (dot, 8, 1), "drop": (drop, 12, 1), "leaf": (leaf, 14, 3), "flake": (flake, 15, 2),
           "bubble": (bubble, 14, 1), "slash": (slash, 64, 1), "circle": (circle, 96, 1), "shard": (shard, 12, 3), "spiral": (spiral, 48, 1),
           "heart": (lambda size, k: _written(HEART), 9, 1), "note": (lambda size, k: _written(NOTE), 9, 1)}


def art(sprite) -> tuple:
    """(function, pixels per side, variants) of a sprite of the tool or of your own."""
    return ((lambda size, k: sprite.pictures[k]), sprite.size, len(sprite.pictures)) if isinstance(sprite, Sprite) else SPRITES[sprite]


def cover(sprite) -> float:
    return sprite.cover if isinstance(sprite, Sprite) else COVER.get(sprite, 0)


def gives_light(sprite) -> bool:
    return not sprite.dull if isinstance(sprite, Sprite) else sprite not in DULL


def check_name(where: str, name):
    if not isinstance(name, Sprite) and name not in SPRITES:
        raise McfaError(where, f"unknown sprite {name!r}", f"use one of: {', '.join(SPRITES)}, or draw one with fx.sprite([...])")
    return name


THIN = 1.5          # Bedrock mixes light and Java the numbers of colors, so what is faint and gives light is far too strong there: 0.1 over black looks like 0.35. This power of its opacity comes closest, from night to day


class Sheet:
    """All sprites of a mod in one texture. `java` adds and mixes in one go: its color is multiplied by its opacity, and a
    sprite that gives light has little opacity. `bedrock` has ordinary transparency, and below the same pictures those of `own`: a quarter turned
    for what looks along its way (that game puts the width of a picture along it, and Java the height), or with a hole for a glow around something (`Emitter.hollow`)."""

    def __init__(self, emitters):
        """emitters: all of the mod, with what they leave behind. The Java game draws only squares, so a long, thin particle is a square with empty space beside its
        picture: that space is here."""
        self.place: dict[tuple[str, bool], tuple[int, int, int, int, int]] = {}   # x, y, size, step, frames
        beside: dict = {}
        for e in emitters:
            beside[e.sprite, e.light] = max(beside.get((e.sprite, e.light), 1.0), e.longest())
        used = sorted(((n, light, math.ceil(art(n)[1] * (tall - 1) / 2) + 1) for (n, light), tall in beside.items()), key=lambda u: (-art(u[0])[1], u[2], str(u[0]), u[1]))
        x = y = row = 0
        width = 64
        while width * width < sum((art(n)[1] + 2) * (art(n)[1] + 2 * b) * art(n)[2] for n, _, b in used) * 1.3 or width < max([0] + [(art(n)[1] + 2 * b) * art(n)[2] for n, _, b in used]):
            width *= 2
        for name, light, b in used:
            _, size, frames = art(name)
            if x + (size + 2 * b) * frames > width:
                x, y, row = 0, y + row, 0
            self.place[name, light] = (x + b, y + 1, size, size + 2 * b, frames)
            x, row = x + (size + 2 * b) * frames, max(row, size + 2)
        height = 16
        while height < y + row:
            height *= 2
        self.bedrock = np.zeros((height, width, 4), np.uint8)
        self.java = np.zeros((height, width, 4), np.uint8)
        for (name, light), (x, y, size, step, frames) in self.place.items():
            for k in range(frames):
                picture = art(name)[0](size, k)
                at = slice(y, y + size), slice(x + k * step, x + k * step + size)
                self.bedrock[at] = np.round(self._there(picture, light) * 255)
                flat = picture[..., :3] * picture[..., 3:]
                self.java[at] = np.round(np.clip(np.dstack([flat, picture[..., 3] * (cover(name) if light else 1)]), 0, 1) * 255)
        self.own: dict[tuple, tuple[int, int, int, int, int]] = {}                    # by sprite, light and how
        x, y, row = 0, height, 0
        for key in sorted({(e.sprite, e.light, how) for e in emitters if (how := self.how(e))}, key=lambda k: (list(self.place).index(k[:2]), str(k[2]))):
            _, _, size, _, frames = self.place[key[:2]]
            if x + (size + 2) * frames > width:
                x, y, row = 0, y + row, 0
            self.own[key] = (x + 1, y + 1, size, size + 2, frames)
            x, row = x + (size + 2) * frames, max(row, size + 2)
        if self.own:
            while height < y + row:
                height *= 2
            self.bedrock = np.vstack([self.bedrock, np.zeros((height - len(self.bedrock), width, 4), np.uint8)])
        for (name, light, how), (x, y, size, step, frames) in self.own.items():
            for k in range(frames):
                picture = np.round(self._there(art(name)[0](size, k), light) * 255)
                if how == "along":
                    picture = np.rot90(picture, -1)                                   # its top to the right
                else:
                    far = np.hypot(*(np.mgrid[:size, :size] + 0.5 - size / 2)) / (size / 2)
                    picture[..., 3] *= np.clip((far / how - 0.7) / 0.7, 0, 1)         # nothing in the middle, and all of it from a little outside the edge
                self.bedrock[y:y + size, x + k * step:x + k * step + size] = np.round(picture)

    @staticmethod
    def _there(picture, light: bool):
        """A picture as Bedrock needs it, from 0 to 1."""
        picture = np.clip(picture, 0, 1)
        return np.dstack([picture[..., :3], picture[..., 3] ** THIN]) if light else picture

    @staticmethod
    def how(e) -> "str | float | None":
        """Which picture of its own Bedrock needs for these particles, if any."""
        return "along" if e.facing == "speed" else round(e.hollow * 16) / 16 or None
