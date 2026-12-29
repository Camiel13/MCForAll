"""What a material gets to work with: one cube face as arrays of texels with their place on the model."""
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from .geometry import NORMALS, face_corners
from .pose import rotation_matrix

GOES_ON = 0.8      # pixels lower that a surface may go on beyond an edge, without the edge standing out
SOFT = 0.6         # how much a step in a rounded shape counts as an edge


def bright(color) -> np.ndarray:
    """Colors with a part above 255 go towards white and keep their hue. Cut off, brass would turn lime green."""
    over = np.maximum(color.max(-1, keepdims=True) / 255.0, 1.0)
    color = color / over
    return color + (255.0 - color) * (1 - 1 / over) * 0.6


def hash01(*coords) -> np.ndarray:
    """Deterministic noise 0..1 from whole coordinates."""
    primes = (73856093, 19349663, 83492791, 2654435761)
    v = np.zeros(np.broadcast(*coords).shape or (1,), np.uint64)
    for c, p in zip(coords, primes):
        v ^= np.asarray(c).astype(np.int64).astype(np.uint64) * np.uint64(p)
    v = (v ^ (v >> np.uint64(13))) * np.uint64(1274126177)
    v ^= v >> np.uint64(16)
    v = (v & np.uint64(0xFFFF)).astype(np.float32) / 65535.0
    return v if np.broadcast(*coords).shape else v[0]


@dataclass
class Beside:
    """What else a bone has around a box. soft: the box is part of a rounded shape. solid: points -> whether another box is there."""
    soft: bool
    solid: Callable


class Patch:
    """One face to paint. A material is a function `patch -> colors` returning shape `(height, width, 3 or 4)` in `0..255`,
    or `(colors, glow)` where `glow` is an RGB array of shape `(height, width, 3)` in `0..255` (not a 2D 0..1 mask).

    u, v: place on the face, 0..1 from the texture's top-left corner. x, y, z: place on the model in pixels,
    so patterns can run on across faces and cubes. i, j: texel column and row. face, width, height, density.
    longest: "x", "y" or "z", the longest side of the box, or of the whole shape that it is a piece of (shape.loft, shape.round, a beam).
    root: the pivot of the bone that the box is on, or None.
    right, down: the directions on the model in which the texture runs, as (x, y, z).
    looks: the way that this side looks, as (x, y, z), with the slope of its box: p.looks[1] is 1 on top, -1 below and 0.7 on a slope between top and side.
    tile: 16 for a block, whose pattern has to go on where the next one begins, or 0. noise, grain and cloud do that by themselves; for rows and columns there are fit and turn.
    shaded: the model paints light and shadow over the material (Model(shade=...)), so it needs none of its own.
    """

    def __init__(self, origin, size, inflate, face: str, width: int, height: int, density: float, part=None, shaded: bool = False, beside=None, way: "str | None" = None, root=None, tile: int = 0, run: "tuple | None" = None, turn: "tuple | None" = None):
        p0, p1, p2 = (np.array(p, np.float32) for p in face_corners(origin, size, inflate, face))
        self.j, self.i = np.mgrid[0:height, 0:width]
        self.u, self.v = (self.i + 0.5) / width, (self.j + 0.5) / height
        at = p0 + self.u[..., None] * (p1 - p0) + self.v[..., None] * (p2 - p0)
        self.x, self.y, self.z = at[..., 0], at[..., 1], at[..., 2]
        self.face, self.width, self.height, self.density = face, width, height, density
        self.shape = (height, width)
        self._low = [o - inflate for o in origin]
        self._long = [s + 2 * inflate for s in size]
        self._part = part if part is not None else (self._low, [a + b for a, b in zip(self._low, self._long)])
        self.shaded, self._beside, self._corners = shaded, beside, (p0, p1, p2)
        self.root, self.tile = root, tile
        self.right, self.down = ((v - p0) / max(float(np.linalg.norm(v - p0)), 1e-6) for v in (p1, p2))       # which way the texture runs over the model
        self.longest = way or ("y" if tile and max(self._long) - min(self._long) < 0.01 else None) or "xyz"[max(range(3), key=lambda k: (self._long[k], -k))]
        self._run = run
        self.looks = rotation_matrix(*turn) @ np.array(NORMALS[face], float) if turn else np.array(NORMALS[face], float)

    def horn(self, axis: str, up: bool) -> tuple:
        """(share, pixels): how far this is along something that ends in a point. All pieces of one shape.horn count together; of any other box axis is its long side, and the point is at its high end with up."""
        if self._run is not None and self.longest in "xyz":
            low, high, whole = self._run
            at = low + (high - low) * self.along(self.longest)
            return np.clip(at / max(whole, 1e-6), 0, 1), at
        return self.along(axis) if up else 1 - self.along(axis), {"x": self.x, "y": self.y, "z": self.z}[axis]

    def noise(self, seed: int = 0) -> np.ndarray:
        """Noise 0..1 per texel that is the same wherever faces meet."""
        return hash01(*self._dots(self.density), np.full(self.shape, seed))

    def _dots(self, per: float) -> list:
        """The number of every dot, so many per pixel, which begins again after a block."""
        g = [np.floor(a * per + 1000.001).astype(int) for a in (self.x, self.y, self.z)]
        return [a % max(1, round(self.tile * per)) for a in g] if self.tile else g

    def fit(self, size: float, even: bool = False) -> float:
        """The size nearest to this one that goes a whole number of times into a block. even: an even number of times, for rows that lie aside in turn. Without tile it is the size itself."""
        if not self.tile:
            return size
        many = max(1, round(self.tile / size))
        return self.tile / (max(2, 2 * round(self.tile / size / 2)) if even else many)

    def turn(self, number: np.ndarray, size: float) -> np.ndarray:
        """The numbers of rows or columns of this size, which begin again after a block."""
        return number % round(self.tile / size) if self.tile else number

    def grain(self, seed: int = 0) -> np.ndarray:
        """Like noise, but mostly in dots of half a pixel, so that it stays calm with many texels per pixel."""
        if self.density <= 2:
            return self.noise(seed)
        return 0.7 * hash01(*self._dots(2), np.full(self.shape, seed)) + 0.3 * self.noise(seed)

    def cloud(self, size: float, seed: int = 0) -> np.ndarray:
        """Smooth noise 0..1 with spots of about `size` pixels, that runs on across faces."""
        size = self.fit(size)
        p = [a / size + 500.0 for a in (self.x, self.y, self.z)]
        low = [np.floor(a).astype(int) for a in p]
        f = [a - b for a, b in zip(p, low)]
        f = [a * a * (3 - 2 * a) for a in f]
        total = np.zeros(self.shape, np.float32)
        for corner in range(8):
            d = [(corner >> k) & 1 for k in range(3)]
            weight = np.prod([a if k else 1 - a for a, k in zip(f, d)], axis=0)
            total += weight * hash01(*(self.turn(a + k, size) for a, k in zip(low, d)), np.full(self.shape, seed))
        return total

    def flat(self):
        """(a, b): two coordinates in pixels along this face. b runs down on the sides; on top and below it runs from front to back."""
        if self.face in ("north", "south"):
            return self.x, -self.y
        return (self.z, -self.y) if self.face in ("east", "west") else (self.x, self.z)

    def along(self, axis: str) -> np.ndarray:
        """Place on the whole box along "x", "y" or "z", from 0 at the lowest side to 1 at the highest."""
        k = "xyz".index(axis)
        return np.clip(((self.x, self.y, self.z)[k] - self._low[k]) / max(self._long[k], 1e-6), 0, 1)

    def span(self, axis: str) -> tuple:
        """Where the box begins and ends along "x", "y" or "z", in the pixels of the model."""
        k = "xyz".index(axis)
        return self._low[k], self._low[k] + self._long[k]

    def over(self, axis: str) -> np.ndarray:
        """Place on the whole part along "x", "y" or "z", 0 to 1: the body, a leg from hip to toes, or a tail from root to tip."""
        k = "xyz".index(axis)
        low, high = self._part[0][k], self._part[1][k]
        return np.clip(((self.x, self.y, self.z)[k] - low) / max(high - low, 1e-6), 0, 1)

    def long(self, axis: str, part: bool = False) -> float:
        """Pixels along "x", "y" or "z" of the box, or of the whole part."""
        k = "xyz".index(axis)
        return float(self._part[1][k] - self._part[0][k]) if part else float(self._long[k])

    def edge(self, n: int = 1) -> np.ndarray:
        """Mask of the outer n texels."""
        return (self.i < n) | (self.j < n) | (self.i >= self.width - n) | (self.j >= self.height - n)

    def rim(self, n: int = 1) -> np.ndarray:
        """0..1: how much the outer n texels lie on an edge that stands out. 1 on the edge of a box, about half on the steps of a rounded shape,
        and 0 where another box of the bone goes on at the same height. For what wears off, or collects, along edges."""
        if self._beside is None:
            return self.edge(n).astype(np.float32)
        out, full = np.zeros(self.shape, np.float32), SOFT if self._beside.soft else 1.0
        p0, p1, p2 = self._corners
        across, down, at = p1 - p0, p2 - p0, np.stack([self.x, self.y, self.z], -1)
        inward = -np.array(NORMALS[self.face], np.float32) * GOES_ON
        for way, step, count in ((down, self.j, self.height), (across, self.i, self.width)):
            size = max(float(np.linalg.norm(way)), 1e-6)
            for sign in (-1, 1):
                there = step < n if sign < 0 else step >= count - n
                far = ((step[there] + 0.5) / count if sign < 0 else 1 - (step[there] + 0.5) / count) * size
                beyond = at[there] + sign * way / size * (far + 0.4)[:, None] + inward
                out[there] = np.maximum(out[there], full * ~self._beside.solid(beyond))
        return out
