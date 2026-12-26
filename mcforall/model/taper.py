"""Pieces that end thinner than they begin, made of boxes whose sides run from edge to edge: what bodies, limbs, horns, claws and jaws are made of."""
import math

import numpy as np

from . import ir
from .builder import FINE, along, rounded, settle
from .pose import euler, rotation_matrix

LEAST = 0.3        # pixels that a side has to come in before it gets a box of its own, and at least this part of its size
SHARE = 0.055


def boxed(bone, size, material, center, frame) -> None:
    turn = tuple(float(np.round(v, 3)) + 0.0 for v in euler(frame))
    settle(bone, size, material, center, turn if any(turn) else None)


def lean(bone, a, b, first, last, material, axis: str, more=(0.0, 0.0), sides=None) -> None:
    """A square piece from point a to point b, from the size `first` to the size `last`: one box when they hardly differ, else two that lie along opposite sides, those that come together most.
    more: pixels that it goes on at both ends. sides: directions of width and height at both ends, when the piece is one of a row."""
    one = Slice(np.array(a, float), np.array(b, float), first, last, axis)
    one.sides = sides or one.sides
    taper = np.abs(one.first - one.last) / 2
    if bone.model.detail == ir.Detail.LITE or taper.max() < LEAST / 2:
        size, center, turn = along(tuple(one.a), tuple(one.b), tuple(float(v) for v in (one.first + one.last) / 2), axis, more)
        settle(bone, size, material, center, turn)
        return
    if max(one.first[k] / one.last[k] for k in (0, 1)) > 1.7 or min(one.first[k] / one.last[k] for k in (0, 1)) < 0.6:        # the two would leave a slit between them at the thick end
        size, center, turn = along(tuple(one.a), tuple(one.b), tuple(float(v) * 0.9 for v in (one.first + one.last) / 2), axis, more)
        settle(bone, size, material, center, turn)
    i = 0 if taper[0] > 1.3 * taper[1] else 1
    for sign in (1, -1):
        one.plate(bone, material, i, sign, 0.0, more)


def bends(line, length: float, near: float) -> set:
    """Where to cut a line so that straight pieces stay this many pixels near it: many where it bends, few where it runs straight."""
    fine = np.linspace(0, length, 129)
    rows = np.array([line(s) for s in fine]) * (1, 1, 1, 0.5, 0.5)
    gone = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(rows[:, :3], axis=0), axis=1))])          # the line may run slower at its ends, which is no bend
    out, todo = {0, 128}, [(0, 128)]
    while todo:
        a, b = todo.pop()
        u = ((gone[a:b + 1] - gone[a]) / max(gone[b] - gone[a], 1e-9))[:, None]
        off = np.abs(rows[a:b + 1] - rows[a] * (1 - u) - rows[b] * u)
        off = np.linalg.norm(off[:, :3], axis=1) + off[:, 3:].max(1)
        k, sizes = a + int(off.argmax()), rows[[a, b], 3:] * 2
        # A piece that ends much thinner than it begins shows open corners, because its sides are as broad all along
        if off.max() <= near and b - a > 4 and (np.abs(sizes[0] - sizes[1]) > np.maximum(1.6, 0.4 * sizes.max(0))).any():
            size = rows[a:b + 1, 3:].sum(1)
            k = a + int(np.abs(size - size[[0, -1]].mean()).argmin())
            k = min(max(k, a + 1), b - 1)
        elif off.max() <= near:
            continue
        if k not in (a, b):
            out.add(k)
            todo += [(a, k), (k, b)]
    return {float(fine[k]) for k in out}


class Slice:
    """A piece of a loft between two cross-sections, each with a size of its own: its sides run from the edge of one to the edge of the other."""

    def __init__(self, a, b, first, last, axis: str):
        self.a, self.b, self.first, self.last, self.axis = a, b, np.array(first, float), np.array(last, float), axis
        _, _, turn = along(tuple(a), tuple(b), (1, 1), axis)
        self.turn = rotation_matrix(*turn) if turn else np.eye(3)
        self.long = "xyz".index(axis)
        self.way = (self.b - self.a) / max(np.linalg.norm(self.b - self.a), 1e-9)
        self.over = {"x": (1, 2), "y": (0, 2), "z": (0, 1)}[axis]              # which axis of a box is its width, and which its height
        self.sides = [[self.turn[:, k], self.turn[:, k]] for k in self.over]                # directions of width and height at both ends

    def meet(self, other: "Slice") -> None:
        for i in (0, 1):
            both = self.sides[i][1] + other.sides[i][0]
            both = both / np.linalg.norm(both)
            self.sides[i] = [self.sides[i][0], both]
            other.sides[i] = [both, other.sides[i][1]]

    def stand(self, way, much: float) -> None:
        """Let both ends look along this way instead of along the slice itself. much: 0 to 1."""
        straight = Slice(self.a, self.a + way, self.first, self.first, self.axis).turn
        for i, k in enumerate(self.over):
            for end in (0, 1):
                side = self.sides[i][end] * (1 - much) + straight[:, k] * much
                self.sides[i][end] = side / np.linalg.norm(side)

    def askew(self, i: int) -> float:
        """Degrees that the ends of a side stand askew on the slice."""
        return max(math.degrees(math.acos(np.clip(d @ self.turn[:, self.over[i]], -1, 1))) for d in self.sides[i])

    def plate(self, bone, material, i: int, sign: int, narrow: float, more) -> None:
        """A box of which one side is exactly that side of the slice. i: 0 for the width, 1 for the height; narrow: pixels off both edges."""
        a, b = (p + s * w[i] / 2 * sign for p, s, w in ((self.a, self.sides[i][0], self.first), (self.b, self.sides[i][1], self.last)))
        way = b - a
        length = np.linalg.norm(way)
        if way @ self.way < 0.25 * np.linalg.norm(self.b - self.a):              # the inside of a sharp bend: the pieces beside it are there already
            return
        other, less = self.over[1 - i], 0.0
        side = self.sides[1 - i][0] + self.sides[1 - i][1]
        side = side / np.linalg.norm(side)
        if self.askew(1 - i) > 12:                     # it stands upright while the slice climbs: a turned plate would stick out with its corners
            less = abs(way @ side)
            way = way - (way @ side) * side
            length = np.linalg.norm(way)
            way = way / length
        else:
            way = way / length
            side = self.turn[:, other] - (self.turn[:, other] @ way) * way
            side = side / np.linalg.norm(side)
        frame = np.zeros((3, 3))
        frame[:, self.long] = way * (1 if way @ self.turn[:, self.long] > 0 else -1)
        frame[:, other] = side
        out = self.turn[:, self.over[i]] * sign
        out = out - (out @ way) * way - (out @ side) * side
        out = out / np.linalg.norm(out)
        frame[:, self.over[i]] = out * sign
        size = [0.0] * 3
        steep = abs(self.first[i] - self.last[i]) / 2 / max(length, 1e-6)                      # a thick plate that leans sticks out at the end with its inner corner
        deep = min(min(self.first[i], self.last[i]) * 0.9, max(0.8, 0.5 / max(steep, 1e-6)))
        size[self.long], size[other], size[self.over[i]] = length + sum(more), max(0.3, (self.first[1 - i] + self.last[1 - i]) / 2 - 2 * narrow - less), deep
        boxed(bone, size, material, (a + b) / 2 + way * (more[1] - more[0]) / 2 - out * deep / 2, frame)

    def slant(self, bone, material, p: int, q: int, broad, sink: float = 0.06) -> None:
        """The slanting side between two sides of the slice, from the edge of one to the edge of the other. p, q: 1 or -1, on which side of the width and of the height. broad: how
        broad the sides are, (across the width, across the height)."""
        ends, edges = [], []
        for i, (m, w) in enumerate(((self.a, self.first), (self.b, self.last))):
            wide, high = self.sides[0][i] * p, self.sides[1][i] * q
            one, two = m + wide * broad[0] / 2 + high * w[1] / 2, m + wide * w[0] / 2 + high * broad[1] / 2
            ends.append((one + two) / 2)
            edges.append(two - one)
        way = ends[1] - ends[0]
        length = np.linalg.norm(way)
        if way @ self.way < 0.25 * np.linalg.norm(self.b - self.a):
            return
        way, across = way / length, (edges[0] + edges[1]) / 2
        across = across - (across @ way) * way
        size, frame = [0.0] * 3, np.zeros((3, 3))
        size[self.long], size[self.over[1]] = length, float(np.linalg.norm(across)) * 0.98
        across = across / np.linalg.norm(across)
        out = np.cross(way, across)
        out = out * (1 if out @ (self.sides[0][0] * p + self.sides[1][0] * q) > 0 else -1)
        size[self.over[0]] = deep = min(size[self.over[1]] * 0.7 + 0.3, min(*self.first, *self.last) * 0.45)
        frame[:, self.long] = way * (1 if way @ self.turn[:, self.long] > 0 else -1)
        frame[:, self.over[0]], frame[:, self.over[1]] = out, across
        if np.linalg.det(frame) < 0:
            frame[:, self.over[1]] *= -1
        boxed(bone, size, material, (ends[0] + ends[1]) / 2 - out * (deep / 2 + sink), frame)

    def build(self, bone, material, off: float, more) -> None:
        detail, middle = bone.model.detail, (self.first + self.last) / 2
        cut, askew = off * min(middle), [self.askew(i) for i in (0, 1)]
        least = max(LEAST, SHARE * max(middle)) * detail.pick(1, 1, 0.6)
        taper = [abs(self.first[i] - self.last[i]) / 2 + (least if askew[i] > 12 else 0) for i in (0, 1)]
        if detail == ir.Detail.LITE or max(taper) < least:
            size, center, turn = along(tuple(self.a), tuple(self.b), tuple(float(v) for v in middle), self.axis, more)
            rounded(bone, size, material, center, turn, self.axis, 0.0 if cut < FINE and detail != ir.Detail.LITE else cut)
            return
        round_ = cut >= detail.pick(9, FINE, FINE * 0.7) and max(askew) <= 12
        if not round_ and max(askew) <= 12:            # sharp, but no side may stick out of the one beside it where the piece is thin
            cut = float(min(max(abs(self.first - self.last)) / 4 + 0.08, 0.3 * min(middle)))
        for i in (1, 0):
            if taper[i] < least:
                size = [float(v) for v in middle]
                size[1 - i] -= 2 * cut
                size, center, turn = along(tuple(self.a), tuple(self.b), tuple(size), self.axis, more)
                settle(bone, size, material, center, turn)
            else:
                for sign in (1, -1):
                    self.plate(bone, material, i, sign, cut, more)
        if round_:
            broad = [float(middle[i]) - 2 * cut for i in (0, 1)]
            for p in (1, -1):
                for q in (1, -1):
                    self.slant(bone, material, p, q, broad)
        steep = max(abs(self.first - self.last)) / 2 / max(np.linalg.norm(self.b - self.a), 1e-6)
        if max(askew) > 18 or steep > 0.3:             # what is left open inside
            size = [float(v) * math.cos(math.radians(min(60, d))) - (0.84 if max(askew) > 12 else 1.2) * cut for v, d in zip(np.minimum(self.first, self.last), askew)]
            size, center, turn = along(tuple(self.a), tuple(self.b), tuple(size), self.axis, more)
            settle(bone, size, material, center, turn)
